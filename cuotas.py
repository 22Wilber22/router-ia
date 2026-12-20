import json
import os
import pty
import re
import select
import signal
import subprocess
import termios
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
ENV = {key: os.environ[key] for key in ("HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG") if key in os.environ}
ENV["TERM"] = "xterm-256color"


def gemini():
    raw = subprocess.check_output(["agy", "usage", "--json"], cwd=BASE, env=ENV,
                                  timeout=20, stderr=subprocess.DEVNULL)
    groups = json.loads(raw)["command"]["data"]["groups"]
    return [(b["window"], 100*b["remaining_fraction"], datetime.fromisoformat(b["reset_time"]))
            for group in groups if "gemini" in group["name"].lower() for b in group["buckets"]]


def codex():
    messages = [
        {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "router", "version": "1"}}},
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read", "params": {}},
    ]
    with subprocess.Popen(["codex", "app-server"], cwd=BASE, env=ENV,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, bufsize=1) as proc:
        try:
            for msg in messages:
                proc.stdin.write(json.dumps(msg)+"\n")
                proc.stdin.flush()
                if "id" not in msg:
                    continue
                deadline = time.monotonic()+10
                while select.select([proc.stdout], [], [], max(0,deadline-time.monotonic()))[0]:
                    data = json.loads(proc.stdout.readline())
                    if data.get("id")==msg["id"]:
                        break
                else:
                    raise TimeoutError()
            limits = data["result"]["rateLimits"]
            return [(str(w["windowDurationMins"]), 100-w["usedPercent"], datetime.fromtimestamp(w["resetsAt"]).astimezone())
                    for w in (limits.get("primary"), limits.get("secondary")) if w]
        finally:
            proc.kill()


def claude_screen():
    master, slave = pty.openpty()
    try:
        termios.tcsetwinsize(slave,(45,130))
        with subprocess.Popen(["claude","--tools","","--strict-mcp-config","--setting-sources","user","/usage"],
                              cwd=BASE,env=ENV,stdin=slave,stdout=slave,stderr=slave,start_new_session=True) as proc:
            try:
                deadline=time.monotonic()+18
                data=b""
                while time.monotonic()<deadline:
                    if select.select([master],[],[],0.5)[0]:
                        data+=os.read(master,65536)
                    if data.count(b"Resets")>=2:
                        time.sleep(1)
                        termios.tcsetwinsize(slave,(46,132))
                        os.kill(proc.pid,signal.SIGWINCH)
                        time.sleep(.5)
                        while time.monotonic()<deadline and select.select([master],[],[],.15)[0]:
                            data+=os.read(master,65536)
                        break
                return " ".join(re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]"," ",data.decode(errors="replace")).split())
            finally:
                os.killpg(proc.pid,signal.SIGKILL)
    finally:
        os.close(master)
        os.close(slave)


def parse_claude(screen):
    # shortcut: /usage es una pantalla de texto, revisar si Claude cambia sus etiquetas.
    pattern = (r"Current (session|week \(all models\))[^%]{0,120}?(\d+)% used Resets "
               r"(?:(\w{3}) (\d+) at )?(\d+)(?::(\d+))?(am|pm) \(([^)]+)\)")
    windows = {}
    for label, used, month, day, hour, minute, period, zone in re.findall(pattern, screen):
        now = datetime.now(ZoneInfo(zone))
        dt = now.replace(hour=int(hour)%12 + 12*(period=="pm"), minute=int(minute or 0),
                         second=0, microsecond=0)
        if month:
            number = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(month)+1
            dt = dt.replace(year=now.year+int(number<now.month), month=number, day=int(day))
        elif dt <= now:
            dt += timedelta(days=1)
        key = "300" if label=="session" else "10080"
        if now < dt <= now+timedelta(hours=6 if key=="300" else 169):
            windows[key] = (key,100-int(used),dt)
    if len(windows)!=2:
        raise ValueError("Claude no mostró ambas ventanas")
    return list(windows.values())


def read_one(name):
    try:
        rows = {"codex":codex, "claude":lambda:parse_claude(claude_screen()), "gemini":gemini}[name]()
        if all(0<=left<=100 and dt.timestamp()>time.time() for _,left,dt in rows):
            return rows
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        pass
    return []


def consult(names):
    selected = sorted(set(names) & {"codex","claude","gemini"})
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(selected, pool.map(read_one, selected)))


def describe(rows):
    labels = {"300":"5 h", "10080":"Semana", "weekly":"Semana"}
    return "    ·    ".join(f"{labels.get(window,window)}  {round(left,2):g}% → {dt.astimezone():%d/%m %H:%M}"
                           for window,left,dt in rows) or "Sin datos verificables"


def usable(rows, reserve):
    return max(0, min((row[1] for row in rows), default=0) - reserve)


class NoQuota(ValueError):
    pass


def distribute(cfg, quotas):
    scores = {}
    for name in set(cfg["equipo"]) | {cfg["director"]}:
        p = cfg["proveedores"][name]
        if p["limite"] is not None and p["limite"]-p["usado"] <= p.get("reserva",0)+384:
            continue
        if name not in quotas:
            scores[name] = 100
            continue
        rows = quotas[name]
        available = usable(rows, p.get("reserva_pct", 0))
        if available:
            # Hasta un 10 % de preferencia si la ventana restrictiva vence en menos de un día.
            _, _, reset = min(rows, key=lambda row: (row[1],row[2]))
            seconds = max(0,reset.timestamp()-time.time())
            scores[name] = available*(1+0.1*max(0,1-seconds/86400))
    team = [name for name in cfg["equipo"] if name in scores]
    if not team:
        raise NoQuota("No hay agentes con cuota verificable por encima de la reserva y saldo local suficiente.")
    if cfg["director"] not in scores:
        cfg["director"] = max(team,key=scores.get)
    cfg["equipo"] = sorted(team, key=scores.get, reverse=True)
    total = sum(scores[n] for n in team)
    weights = {n:round(100*scores[n]/total,2) for n in team}
    cfg["skills"].append("Reparte el esfuerzo según estos porcentajes orientativos de carga, respetando además los límites de tokens. Asigna las partes más pequeñas a los de menor porcentaje. "+json.dumps(weights))
    return weights
