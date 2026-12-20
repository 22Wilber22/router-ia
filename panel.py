import difflib
import json
import os
import queue
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import font, filedialog, messagebox, ttk

base = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(base))
import tema
import cuotas
import adjuntos
import cola
from chats import Chats
from proyectos import GENERAL, project_key, destination, new_project, mentioned_files
import re
import time
from copy import deepcopy
from PIL import ImageGrab, Image

pending = cola.Queue(base)
chats = Chats(pending.db)
chat_id = None
drafts = {}
active = None
current_id = None
pictures = []

config = json.loads((base / "agentes.json").read_text())
names = list(config["proveedores"])
events = queue.Queue()
answers = queue.Queue()
root = tk.Tk()
tema.apply(root)
if sys.platform == "darwin":
    try:
        from AppKit import NSApplication, NSImage
    except ImportError:
        pass
    else:
        icon = NSImage.alloc().initWithContentsOfFile_(str(base / "Router IA.app/Contents/Resources/Router.icns"))
        if icon:
            NSApplication.sharedApplication().setApplicationIconImage_(icon)
AUTO_MODEL = "Automático"
NO_MCP = "Sin consulta"
root.title("Router IA")
root.geometry("1160x790")
root.minsize(980, 690)
project = tk.StringVar(value=GENERAL)
files = tk.StringVar()
director = tk.StringVar(value=config["director"])
demo = tk.BooleanVar(value=False)
status = tk.StringVar(value="Listo")
workers, models = {}, {}


ledger = base / "consumo.json"
usage = json.loads(ledger.read_text()) if ledger.exists() else {}
limits, consumed, remaining, bars = {}, {}, {}, {}
for name in names:
    usage.setdefault(name, {"usado": 0, "limite": None, "estimado": False})


def refresh(name):
    data = usage[name]
    amount = data["usado"]
    value = limits[name].get().strip()
    cap = int(value) if value.isascii() and value.isdecimal() and len(value)<=12 else None
    consumed[name].set(("≈ " if data["estimado"] else "") + f"{amount:,}")
    remaining[name].set(("Error" if value else "Sin límite") if cap is None else f"{max(0,cap-amount):,}")
    bars[name]["value"] = 0 if cap is None else min(100, 100*amount/cap) if cap else 100


def persist():
    try:
        with tempfile.NamedTemporaryFile("w", dir=base, delete=False) as tmp:
            json.dump(usage, tmp)
        os.replace(tmp.name, ledger)
        return True
    except OSError as error:
        messagebox.showerror("No se guardó el consumo", str(error))
        return False


def save_limits():
    values = {n: field.get().strip() for n, field in limits.items()}
    for name, value in values.items():
        if value and not (value.isascii() and value.isdecimal() and len(value)<=12):
            messagebox.showwarning("Límite inválido", f"{name} requiere un entero de hasta 12 dígitos o un campo vacío.")
            return False
    for name, var in reserves.items():
        value = var.get().strip()
        if not (value.isascii() and value.isdecimal() and len(value)<=3 and int(value)<=100):
            messagebox.showwarning("Reserva inválida", f"{name} requiere un porcentaje entero entre 0 y 100.")
            return False
    for name, var in reserves.items():
        usage[name]["reserva_pct"] = int(var.get())
    for name, value in values.items():
        usage[name]["limite"] = int(value) if value else None
    if persist():
        status.set("Límites guardados")
        return True


def reset():
    if messagebox.askyesno("Reiniciar consumo", "¿Poner a cero los contadores locales de todas las IA? Se conservan los límites."):
        for name in names:
            usage[name].update(usado=0, estimado=False)
            refresh(name)
        persist()


def refresh_sidebar():
    rows = chats.list()
    projects["values"] = list(dict.fromkeys([GENERAL, *(path for _,path,_ in rows)]))
    if threads.get_children():
        threads.delete(*threads.get_children())
    for key,path,title in rows:
        if path==project.get():
            short = title
            while thread_font.measure(short)>194:
                short = short[:-1]
            threads.insert("", "end", iid=str(key), text=short+"…" if short!=title else title)
            if key==chat_id:
                heading.set(title)
    if chat_id and threads.exists(str(chat_id)):
        threads.selection_set(str(chat_id))
        threads.see(str(chat_id))


def show_chat(key):
    global chat_id
    if bar.winfo_manager():
        root.bell()
        return
    if key != chat_id:
        drafts[chat_id if chat_id is not None else key] = (prompt.get("1.0","end-1c"),files.get(),pictures[:])
        for _,_,button in pictures:
            button.pack_forget()
        text, paths, images = drafts.pop(key, ("","",[]))
        files.set(paths)
        pictures[:] = images
        for _,_,button in pictures:
            button.pack(side="left")
        prompt.delete("1.0","end")
        prompt.insert("1.0",text)
        chat_id = key
    _,path,title = next(row for row in chats.list() if row[0]==key)
    project.set(path)
    heading.set(title)
    refresh_sidebar()
    render()
    prompt.focus_set()


def open_project(path):
    if not path or bar.winfo_manager():
        return
    path = project_key(path)
    key = next((key for key,folder,_ in chats.list() if folder==path),None)
    show_chat(key or chats.create(path))


def folder():
    open_project(filedialog.askdirectory())


def new_chat():
    if not bar.winfo_manager():
        show_chat(chats.create(project.get()))


def render():
    output.configure(state="normal")
    output.delete("1.0","end")
    history = list(chats.history(chat_id))
    if history:
        welcome.place_forget()
        if not scroll.winfo_manager():
            scroll.pack(side="right",fill="y",before=output)
    else:
        scroll.pack_forget()
        welcome.place(relx=.5,rely=.46,anchor="center")
        welcome.lift()
    for question, simulated, replies, state in history:
        output.insert("end","Tú · Simulación\n" if simulated else "Tú\n","you")
        output.insert("end",question+"\n","question")
        for author, body in replies:
            output.insert("end",author+"\n",("author",author))
            output.insert("end",body+"\n","answer")
        if state!="Finalizado":
            output.insert("end",state+"\n","note")
    output.configure(state="disabled")
    output.see("end")


def note_reply(author, body):
    chats.reply(active["turn"],author,body)
    if chat_id==active["chat"]:
        render()


def attach():
    if project.get()==GENERAL:
        folder()
    if project.get()==GENERAL:
        return
    paths = filedialog.askopenfilenames(initialdir=project.get())
    chosen = [os.path.relpath(p, project.get()) for p in paths]
    if any("," in p or p.startswith("..") for p in chosen):
        messagebox.showerror("Archivos", "Elige archivos del proyecto sin comas en el nombre.")
    elif chosen:
        files.set(",".join(chosen))


def add_images(sources):
    for source in sources:
        try:
            if len(pictures)>=5:
                raise ValueError("Puedes adjuntar hasta cinco imágenes por tarea.")
            encoded, preview = adjuntos.prepare(source)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            messagebox.showerror("No se pudo adjuntar", str(error))
            return
        button = ttk.Button(thumbs, image=preview, text="×", compound="left")
        entry = (encoded, preview, button)
        button.configure(command=lambda item=entry: remove_image(item))
        pictures.append(entry)
        button.pack(side="left")


def remove_image(item):
    pictures.remove(item)
    item[2].destroy()


def paste(event):
    try:
        image = ImageGrab.grabclipboard()
    except (OSError, subprocess.SubprocessError):
        image = None
    if isinstance(image, Image.Image):
        add_images([image])
        return "break"
    if isinstance(image, list) and image and all(Path(p).suffix.lower() in (".png",".jpg",".jpeg",".webp") for p in image):
        add_images(image)
        return "break"
    try:
        text = root.clipboard_get()
    except tk.TclError:
        return "break"
    if prompt.tag_ranges("sel"):
        prompt.delete("sel.first", "sel.last")
    prompt.insert("insert", text)
    return "break"


def queue_view():
    window = tk.Toplevel(root)
    window.title("Tareas en cola · próxima consulta")
    listing = tk.Listbox(window,width=76,height=10)
    listing.pack(fill="both",expand=True)
    rows = pending.rows()
    for key, due, title in rows:
        when = time.strftime("%d/%m %H:%M",time.localtime(due)) if due is not None else ("En ejecución" if key==current_id else "Revisar")
        listing.insert("end",f"{key}   {when}    {title}")

    def change(action):
        if not listing.curselection():
            return
        key = rows[listing.curselection()[0]][0]
        if key!=current_id:
            if action==pending.remove:
                turn = pending.turn(key)
                if turn:
                    chats.state(turn,"Retirada de la cola")
                    render()
            action(key)
        window.destroy()

    ttk.Button(window,text="Reintentar ahora",command=lambda:change(pending.retry)).pack(side="left")
    ttk.Button(window,text="Quitar de la cola",command=lambda:change(pending.remove)).pack(side="right")


def dispatch(job,key=None):
    global active,current_id
    active,current_id = job,key
    cfg = deepcopy(job["cfg"])
    rules = base / "AGENTS.md"
    if rules.is_file():
        cfg["skills"].append(rules.read_text(encoding="utf-8"))
    if job["path"]==GENERAL:
        cfg["skills"].append("Chat sin proyecto. Da la respuesta completa en resumen y devuelve archivos vacío. No afirmes haber accedido a una carpeta.")
    if "chat" not in job:
        job["chat"] = chats.create(job["path"])
        job["turn"] = chats.start(job["chat"],job["path"],job["args"][-1],False)
    chats.state(job["turn"],"En curso")
    if "-demo" not in job["args"][:-1]:
        cfg.update(chats.context(job["chat"],job["turn"]))
        if "resumir" in cfg:
            write("El orquestador actualizará el resumen de esta conversación al planificar.")
    refresh_sidebar()
    if chat_id==job["chat"]:
        render()
    for name, provider in cfg["proveedores"].items():
        data = usage[name]
        provider.update(usado=data["usado"], limite=data["limite"], reserva_pct=data.get("reserva_pct",20))
    for widget in budget_controls:
        widget.state(["disabled"])
    launch.state(["disabled"])
    status.set("Consultando cuotas…" if job["auto"] else "Planificando…")
    write(("Reanudando • " if key else "Tarea • ")+job["args"][-1])
    threading.Thread(target=run,args=(cfg,job["path"],job["args"],job["auto"]),daemon=True).start()


def schedule():
    rows = pending.rows()
    queue_button.configure(text=f"Cola ({len(rows)})")
    if any(due is not None and due<=time.time() for _,due,_ in rows) and not launch.instate(["disabled"]):
        item = pending.claim()
        if item:
            dispatch(item[1],item[0])
    root.after(1500,schedule)


def update_quotas():
    query_button.state(["disabled"])
    launch.state(["disabled"])
    status.set("Consultando cuotas…")
    def query():
        events.put({"cuotas": cuotas.consult(names), "manual":True})
    threading.Thread(target=query, daemon=True).start()


def run(settings, path, args, auto):
    try:
        if auto:
            selected = set(settings["equipo"]) | {settings["director"]}
            data = cuotas.consult(selected)
            events.put({"cuotas": data, "manual":False})
            try:
                weights = cuotas.distribute(settings, data)
            except cuotas.NoQuota:
                events.put({"espera":cola.next_check(data)})
                return
            director_id = settings["director"]
            settings["revalidar"] = director_id in data and director_id in weights
            for n in sorted(selected-set(settings["equipo"])-{settings["director"]}):
                events.put("Se omite " + n + " por reserva, cuota desconocida o límite local.")
            events.put("Director • " + settings["director"] + "\nCarga propuesta • " +
                       "   ".join(f"{n} {w:g}%" for n,w in weights.items()))
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as log:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(json.dumps(settings))
            cmd = [base / "router", "-config", cfg, "-panel"]
            if path!=GENERAL:
                cmd.append("-aplicar")
            else:
                path = tmp
            with subprocess.Popen([*cmd,*args], cwd=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log, text=True, start_new_session=True) as proc:
                delayed = None
                for line in proc.stdout:
                    if not line.startswith("{"):
                        events.put(line)
                        continue
                    event = json.loads(line)
                    if "revalidar" in event:
                        name = event["revalidar"]
                        rows = cuotas.read_one(name)
                        events.put({"cuotas": {name:rows}, "manual":False})
                        available = cuotas.usable(rows, settings["proveedores"][name]["reserva_pct"])
                        proc.stdin.write("s\n" if available else "n\n")
                        proc.stdin.flush()
                        if not available and len(settings["equipo"])==1:
                            delayed = cola.next_check({name:rows})
                        if not available:
                            events.put(f"{name} queda en pausa después de planificar.")
                        continue
                    events.put(event)
                    if "ruta" in event:
                        accepted = answers.get()
                        proc.stdin.write("s\n" if accepted else "n\n")
                        proc.stdin.flush()
                if proc.wait():
                    if delayed:
                        events.put({"espera":delayed})
                        return
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace")[-900:])
        events.put("Finalizado")
    except Exception as err:
        events.put(err)


def start():
    task = prompt.get("1.0", "end").strip()
    team = [n for n in names if workers[n].get()]
    if pictures and not task:
        task = "Analiza las imágenes adjuntas."
    if not task or not team:
        messagebox.showwarning("Faltan datos", "Escribe un mensaje y elige al menos un agente.")
        return
    if not save_limits():
        return
    try:
        target = destination(task)
        if not target and project.get()==GENERAL and not demo.get() and re.match(
                r"(?i)^(?:crea|inicia|genera) (?:un |el )?(?:nuevo )?proyecto\b", task):
            target = new_project()
        if target and target!=project.get():
            if project.get()==GENERAL and chat_id is not None:
                chats.link(chat_id,target)
                project.set(target)
                refresh_sidebar()
            else:
                images = pictures[:]
                pictures.clear()
                prompt.delete("1.0","end")
                show_chat(chats.create(target))
                pictures.extend(images)
                prompt.insert("1.0",task)
            files.set("")
        if project.get()!=GENERAL and not Path(project.get()).is_dir():
            raise ValueError("La carpeta del proyecto ya no existe.")
    except (OSError,ValueError) as error:
        messagebox.showerror("Proyecto",str(error))
        return
    cfg = dict(config, director=director.get(), equipo=team, skills=skills.get("1.0", "end").splitlines())
    cfg["proveedores"] = {n: dict(p, reserva_pct=usage[n].get("reserva_pct",0), usado=usage[n]["usado"], limite=usage[n]["limite"], modelos=[models[n].get().strip()] if models[n].get().strip() not in ("", AUTO_MODEL)
                                   else p["modelos"]) for n, p in config["proveedores"].items()}
    selected = files.get().strip(",") if project.get()!=GENERAL else ""
    attached = ",".join(dict.fromkeys(filter(None,selected.split(",")+mentioned_files(project.get(),task))))
    args = ["-leer", attached]
    if demo.get():
        args.append("-demo")
    elif mcp.get() not in ("", NO_MCP):
        args.extend(["-mcp", mcp.get()])
    args.extend(["--", task])
    cfg["imagenes"] = [entry[0] for entry in pictures]
    if chat_id is None:
        open_project(project.get())
    question = task
    if attached:
        question += "\nArchivos: "+attached
    if pictures:
        question += f"\nImágenes adjuntas: {len(pictures)}"
    turn = chats.start(chat_id,project.get(),question,demo.get())
    dispatch(dict(cfg=cfg,path=project.get(),args=args,auto=automatic.get() and not demo.get(),chat=chat_id,turn=turn))
    for entry in pictures[:]:
        remove_image(entry)
    prompt.delete("1.0","end")


def write(text):
    activity.configure(state="normal")
    activity.insert("end",text+"\n\n")
    activity.see("end")
    activity.configure(state="disabled")


def review(event):
    if chat_id!=active["chat"]:
        show_chat(active["chat"])
    bar.pack(fill="x", before=output)
    projects.state(["disabled"])
    path_label.configure(text=event["ruta"])
    write("Revisar • " + event["ruta"])
    output.configure(state="normal")
    start_line=output.index("end-1c")
    lines = difflib.unified_diff(event["antes"].splitlines(True), event["contenido"].splitlines(True),
                                 "Original", "Propuesta")
    for line in lines:
        output.insert("end", line.rstrip("\n") + "\n", line[:1])
    output.configure(state="disabled")
    output.yview(start_line)


def decide(accepted):
    bar.pack_forget()
    projects.state(["!disabled"])
    note_reply("Archivos",("Aprobado • " if accepted else "Descartado • ") + path_label.cget("text"))
    write(("Aprobado • " if accepted else "Descartado • ") + path_label.cget("text"))
    answers.put(accepted)


def poll():
    global active,current_id
    while not events.empty():
        item = events.get()
        waiting = isinstance(item,dict) and "espera" in item
        if waiting or isinstance(item, Exception) or item == "Finalizado":
            if waiting:
                try:
                    pending.wait(active,item["espera"],current_id)
                except cola.sqlite3.Error as err:
                    item = RuntimeError(f"No se pudo guardar la tarea en cola: {err}")
                    waiting = False
            if waiting:
                when = time.strftime("%H:%M:%S",time.localtime(item["espera"]))
                status.set("En cola · "+when)
                write("Sin cuota disponible o saldo local suficiente. Próxima consulta a las "+when)
            else:
                if current_id and item=="Finalizado":
                    pending.remove(current_id)
                status.set("Error" if isinstance(item, Exception) else "Finalizado")
                write(str(item))
            state = "En cola · próxima consulta "+when if waiting else ("Error · "+str(item)[:250] if isinstance(item,Exception) else "Finalizado")
            chats.state(active["turn"],state)
            if active["chat"]==chat_id:
                render()
            active,current_id = None,None
            launch.state(["!disabled"])
            for widget in budget_controls:
                widget.state(["!disabled"])
        elif isinstance(item, str):
            write(item)
        elif "cuotas" in item:
            for n, rows in item["cuotas"].items():
                last_rows[n] = rows
                show_quota(n)
            if item["manual"]:
                query_button.state(["!disabled"])
                launch.state(["!disabled"])
                status.set("Consulta terminada")
            else:
                status.set("Planificando…")
        elif "memoria" in item:
            try:
                if chats.save_summary(active["chat"],item["hasta"],item["memoria"]):
                    write("Resumen guardado para las próximas consultas de este chat.")
            except cola.sqlite3.Error as error:
                write(f"No se pudo guardar el resumen: {error}")
        elif "tokens" in item:
            name = item["proveedor"]
            usage[name]["usado"] += item["tokens"]
            usage[name]["estimado"] |= item["estimado"]
            refresh(name)
            persist()
            sign = "≈ " if item["estimado"] else ""
            write(f'{name.upper()}  +{sign}{item["tokens"]:,} tokens')
        elif "ruta" in item:
            status.set("Revisión")
            review(item)
        elif "Agente" in item:
            status.set("Ejecutando…")
            write(f'{item["Agente"].upper()}  /  {item["Modelo"]}\n{item["Tarea"]}')
        else:
            note_reply(item["agente"].capitalize(),item["resumen"])
            write(item["agente"].upper() + "  •  " + item["resumen"])
    root.after(120, poll)


def login():
    commands = {"Claude": "claude auth login --claudeai", "Gemini": "agy login", "ChatGPT": "codex login"}
    menu = tk.Menu(root, tearoff=False)
    for name, cmd in commands.items():
        script = 'tell application "Terminal" to do script "export PATH=$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:$PATH; ' + cmd + '"'
        menu.add_command(label=name, command=lambda s=script: subprocess.Popen(["osascript", "-e", s, "-e", 'tell application "Terminal" to activate']))
    menu.tk_popup(root.winfo_pointerx(),root.winfo_pointery())


settings = tk.Toplevel(root)
settings.title("Ajustes y actividad")
settings.geometry("810x730")
settings.configure(bg=tema.PAPER)
settings.withdraw()
settings.protocol("WM_DELETE_WINDOW", settings.withdraw)
tabs = ttk.Notebook(settings)
tabs.pack(fill="both", expand=True, padx=14, pady=14)
left = ttk.Frame(tabs,padding=14)
budgets = ttk.Frame(tabs,padding=14)
activity = tk.Text(tabs,wrap="word",font=("Menlo",13),padx=14,pady=14)
tabs.add(left,text="Agentes")
tabs.add(budgets,text="Cuotas y límites")
tabs.add(activity,text="Actividad")
def open_settings():
    settings.deiconify()
    settings.lift()
sidebar = tk.Frame(root,bg=tema.SIDE,padx=16,pady=16,width=268)
sidebar.pack(side="left",fill="y")
sidebar.pack_propagate(False)
right = ttk.Frame(root)
right.pack(side="right",fill="both",expand=True)
brand=tk.Frame(sidebar,bg=tema.SIDE)
brand.pack(fill="x",pady=(3,19))
tema.mark(brand,33,tema.SIDE,tema.MINT).pack(side="left")
tk.Label(brand,text="Router IA",font=(tema.FONT,21,"bold"),fg="white",bg=tema.SIDE).pack(side="left",padx=8)


def side_title(text):
    tk.Label(sidebar,text=text,font=(tema.FONT,11,"bold"),fg="#a5bece",bg=tema.SIDE).pack(anchor="w",pady=(18,6))


def title(parent, text):
    ttk.Label(parent, text=text, font=("Helvetica Neue", 16, "bold")).pack(anchor="w", pady=(6, 9))


title(left, "Orquestador")
ttk.Combobox(left, values=names, textvariable=director, state="readonly").pack(fill="x")
title(left, "Agentes y modelos")
for name in names:
    row = ttk.Frame(left)
    row.pack(fill="x", pady=3)
    workers[name] = tk.BooleanVar(value=name in config["equipo"])
    ttk.Checkbutton(row, text=name.capitalize(), variable=workers[name], width=9).pack(side="left")
    choices = config["proveedores"][name]["modelos"]
    models[name] = ttk.Combobox(row, values=[AUTO_MODEL, *choices], width=24)
    models[name].current(0)
    models[name].pack(side="right")
ttk.Label(left, text="Marca al director si también debe ejecutar.", foreground="#455e72").pack(anchor="w", pady=6)
title(left, "Instrucciones compartidas")
skills = tk.Text(left,relief="flat",highlightbackground="#c7d6de",highlightthickness=1, width=32, height=4, wrap="word", font=("Helvetica Neue", 14), padx=8, pady=8)
skills.insert("1.0", "\n".join(config["skills"]))
skills.pack(fill="x")
title(left, "Consulta MCP")
mcp = ttk.Combobox(left, values=[NO_MCP, *config["mcp"]], state="readonly")
mcp.current(0)
mcp.pack(fill="x")
ttk.Button(left, text="Editar agentes.json", command=lambda: subprocess.Popen(["open", "-e", base / "agentes.json"])).pack(pady=12)
ttk.Label(left, text="Reabre la app tras editar el archivo.\nLas CLI consumen cuota del plan.\nSe actualiza al terminar cada llamada.\nUna llamada puede superar el límite.", foreground="#455e72").pack(anchor="w")
ttk.Button(sidebar,text="＋  Nueva conversación",style="New.TButton",command=new_chat).pack(fill="x")
side_title("PROYECTO")
projects=ttk.Combobox(sidebar,textvariable=project,state="readonly")
projects.pack(fill="x",pady=(0,6))
projects.bind("<<ComboboxSelected>>",lambda e:open_project(project.get()))
nav=tk.Frame(sidebar,bg=tema.SIDE)
nav.pack(fill="x")
ttk.Button(nav,text="Abrir carpeta",style="Side.TButton",command=folder).pack(side="left",expand=True,fill="x",padx=(0,4))
ttk.Button(nav,text="General",style="Side.TButton",command=lambda:open_project(GENERAL)).pack(side="right",expand=True,fill="x")
side_title("CONVERSACIONES")
thread_font=font.Font(family=tema.FONT,size=14)
threads=ttk.Treeview(sidebar,show="tree",selectmode="browse",style="Side.Treeview",height=3)
threads.column("#0",width=210)
threads.pack(fill="both",expand=True)
def select_chat(event):
    selected=threads.selection()
    if selected and int(selected[0])!=chat_id:
        if bar.winfo_manager():
            threads.selection_set(str(chat_id))
        else:
            show_chat(int(selected[0]))
threads.bind("<<TreeviewSelect>>",select_chat)
side_title("ORQUESTADOR")
ttk.Combobox(sidebar,values=names,textvariable=director,state="readonly").pack(fill="x")
side_title("AGENTES")
team_grid=tk.Frame(sidebar,bg=tema.SIDE)
team_grid.pack(fill="x",pady=(0,14))
team_grid.columnconfigure((0,1),weight=1)
for i,name in enumerate(names):
    ttk.Checkbutton(team_grid,text=name.capitalize(),variable=workers[name],style="Side.TCheckbutton").grid(row=i//2,column=i%2,sticky="w")
ttk.Button(sidebar,text="Ajustes y actividad",style="Side.TButton",command=open_settings).pack(fill="x",pady=(0,5))
ttk.Button(sidebar,text="Iniciar sesión",style="Side.TButton",command=login).pack(fill="x")


def view_summary():
    saved = pending.db.execute("SELECT body FROM summaries WHERE chat=?", (chat_id,)).fetchone()
    window = tk.Toplevel(root)
    window.title("Memoria de la conversación")
    window.geometry("580x460")
    frame = ttk.Frame(window, padding=22)
    frame.pack(fill="both", expand=True)
    title(frame, "Resumen guardado" if saved else "Ejemplo de resumen automático")
    caption = heading.get() if saved else "Este chat aún no tiene resumen. El ejemplo es ficticio y no se envía a las IA."
    ttk.Label(frame, text=caption, wraplength=510).pack(anchor="w",pady=(0,14))
    body = tk.Text(frame, wrap="word", font=("Helvetica Neue",16), padx=16, pady=16,
                   spacing2=5, height=8, width=38, relief="flat")
    body.pack(expand=True, fill="both")
    body.insert("1.0", saved[0] if saved else (
        "Objetivo\nCrear una tienda en línea para una cafetería.\n\n"
        "Decisiones\nUsar Go y SQLite. Permitir pedidos sin crear una cuenta.\n\n"
        "Avances\nEl catálogo está listo. Se verificó el cálculo del subtotal en carrito.go.\n\n"
        "Pendiente\nAñadir el selector de hora de recogida y probar pedidos fuera de horario."))
    body.configure(state="disabled")
    ttk.Button(frame,text="Volver al chat",command=window.destroy).pack(anchor="e",pady=(12,0))
    window.lift()
    window.focus_force()


heading=tk.StringVar(value="Nueva conversación")
header=tk.Frame(right,bg="white",padx=22,pady=13)
header.pack(fill="x")
queue_button=ttk.Button(header,text="Cola",style="Tool.TButton",command=queue_view)
queue_button.pack(side="right")
ttk.Button(header,text="Ver resumen",style="Tool.TButton",command=view_summary).pack(side="right",padx=4)
tk.Label(header,textvariable=heading,font=(tema.FONT,18,"bold"),bg="white",fg=tema.INK,anchor="w").pack(fill="x")
tk.Label(header,textvariable=project,font=(tema.FONT,12),bg="white",fg=tema.MUTED,anchor="w").pack(fill="x")
tk.Frame(right,height=1,bg="#dce5eb").pack(fill="x")
transcript=ttk.Frame(right)
transcript.pack(fill="both",expand=True)
output=tk.Text(transcript,width=38,height=6,wrap="word",bg=tema.PAPER,fg=tema.INK,padx=38,pady=18,
               font=(tema.FONT,16),relief="flat",highlightthickness=0,spacing2=5)
scroll=ttk.Scrollbar(transcript,command=output.yview)
output.configure(yscrollcommand=scroll.set)
output.pack(expand=True,fill="both")
output.tag_configure("you",foreground=tema.ACCENT,justify="right",spacing1=18,spacing3=7,font=(tema.FONT,14,"bold"))
output.tag_configure("question",background="#dcf3eb",justify="right",lmargin1=90,lmargin2=90,rmargin=10,spacing1=7,spacing3=9)
output.tag_configure("author",foreground=tema.ACCENT,spacing1=22,spacing3=6,font=(tema.FONT,15,"bold"))
for speaker,color in (("Claude","#a24b24"),("Gemini","#395bb1"),("Local","#6a4fa0")):
    output.tag_configure(speaker,foreground=color)
output.tag_configure("answer",rmargin=55,spacing3=7)
output.tag_configure("note",foreground=tema.MUTED,spacing1=10,font=(tema.FONT,14))

welcome=ttk.Frame(transcript)
tema.mark(welcome,58,tema.PAPER,tema.ACCENT).pack(pady=(0,16))
ttk.Label(welcome,text="¿En qué trabajamos?",font=(tema.FONT,30,"bold")).pack()
ttk.Label(welcome,text="Empieza con una pregunta, una captura o la ruta de un proyecto.",foreground=tema.MUTED).pack(pady=(8,22))
quick=ttk.Frame(welcome)
quick.pack()
def suggest(text):
    prompt.insert("insert",text)
    prompt.focus_set()

for label,text in [("Planificar un proyecto","Quiero planificar un proyecto para "),("Revisar código","Revisa este código y dime qué mejorarías:\n"),("Trabajar en una carpeta","Trabaja en ")]:
    ttk.Button(quick,text=label,command=lambda value=text:suggest(value)).pack(side="left",padx=4)

composer=tk.Frame(right,bg="white",highlightthickness=1,highlightbackground="#c7d6de",padx=12,pady=10)
composer.pack(fill="x",padx=26)
attachments=tk.Frame(composer,bg="white")
ttk.Label(attachments,text="Archivos",background="white").pack(side="left",padx=6)
ttk.Entry(attachments,textvariable=files).pack(side="left",fill="x",expand=True)
ttk.Button(attachments,text="Quitar",style="Tool.TButton",command=lambda:files.set("")).pack(side="right")
thumbs=tk.Frame(composer,bg="white")
thumbs.pack(fill="x")
def attachment_row(*args):
    if files.get():
        attachments.pack(fill="x",before=thumbs,pady=(0,6))
    else:
        attachments.pack_forget()
files.trace_add("write",attachment_row)
prompt = tk.Text(composer,height=3,width=40,wrap="word",padx=6,pady=7,font=(tema.FONT,16),
                 borderwidth=0,highlightthickness=0)
prompt.pack(fill="x")
hint=tk.Label(prompt,text="Escribe un mensaje o pega una captura…",font=(tema.FONT,16),
              bg="white",fg="#687e8d",padx=0,pady=0)
hint.bind("<Button-1>",lambda e:prompt.focus_set())


def show_hint(event=None):
    if prompt.compare("end-1c","==","1.0"):
        hint.place(x=9,y=7)
    else:
        hint.place_forget()
    prompt.edit_modified(False)


prompt.bind("<<Modified>>",show_hint)
show_hint()
prompt.bind("<FocusIn>",lambda e:composer.configure(highlightbackground=tema.ACCENT))
prompt.bind("<FocusOut>",lambda e:composer.configure(highlightbackground="#c7d6de"))
prompt.bind("<<Paste>>",paste)
prompt.bind("<Command-v>",paste)
def send_shortcut(event):
    launch.invoke()
    return "break"


prompt.bind("<Return>", send_shortcut)
prompt.bind("<Shift-Return>", lambda event: None)
prompt.bind("<Command-Return>", send_shortcut)
row = tk.Frame(composer,bg="white")
row.pack(fill="x",pady=(4,0))
launch=ttk.Button(row,text="Enviar  ↑",style="Primary.TButton",command=start)
launch.pack(side="right")
ttk.Button(row,text="＋ Imagen",style="Tool.TButton",command=lambda:add_images(filedialog.askopenfilenames(filetypes=[("Imágenes","*.png *.jpg *.jpeg *.webp")]))).pack(side="left")
ttk.Button(row,text="Archivos",style="Tool.TButton",command=attach).pack(side="left")
ttk.Button(row,text="Pegar",style="Tool.TButton",command=lambda:paste(None)).pack(side="left")
ttk.Checkbutton(row,text="Simular sin IA",style="Composer.TCheckbutton",variable=demo).pack(side="right",padx=14)
footer=ttk.Frame(right)
footer.pack(fill="x",padx=28,pady=(8,14))
ttk.Label(footer,textvariable=status,foreground=tema.ACCENT,font=(tema.FONT,13,"bold")).pack(side="left")
ttk.Label(footer,text="Enter para enviar   ·   Shift + Enter para otra línea",foreground=tema.MUTED,font=(tema.FONT,12)).pack(side="right")
title(budgets,"Suscripciones")
ttk.Label(budgets,text="Porcentaje disponible y próximo reinicio en la hora de tu Mac.",foreground=tema.MUTED).pack(anchor="w")
quota_box = ttk.Frame(budgets,padding=(0,8))
quota_box.pack(fill="x",pady=4)
ttk.Separator(budgets).pack(fill="x",pady=10)
title(budgets,"Presupuesto local de tokens")
budget = ttk.Frame(budgets)
budget.pack(fill="x")
budget.columnconfigure(4, weight=1)
automatic = tk.BooleanVar(value=True)
quota_text, reserves, last_rows = {}, {}, {}


def show_quota(name):
    if name in last_rows:
        rows = last_rows[name]
        value = reserves[name].get().strip()
        paused = rows and value.isdecimal() and len(value)<=3 and not cuotas.usable(rows, int(value))
        quota_text[name].set(("Pausa · " if paused else "") + cuotas.describe(rows))



ttk.Checkbutton(quota_box, text="Repartir según cuota", variable=automatic).grid(row=0,column=0,columnspan=2,sticky="w")
query_button = ttk.Button(quota_box, text="Consultar suscripciones", command=update_quotas)
query_button.grid(row=0,column=2,sticky="e")
ttk.Label(quota_box,text="Reserva %").grid(row=0,column=3,padx=4)
quota_box.columnconfigure(1,weight=1)
budget_controls = [query_button]
for i, n in enumerate(("codex", "claude", "gemini"),1):
    reserves[n] = tk.StringVar(value=str(usage[n].get("reserva_pct",20)))
    field = ttk.Spinbox(quota_box, from_=0, to=100, width=5, textvariable=reserves[n])
    field.grid(row=i,column=3,pady=4)
    reserves[n].trace_add("write", lambda *args, name=n: show_quota(name))
    budget_controls.append(field)
    quota_text[n] = tk.StringVar(value="Disponible → próximo reinicio local")
    ttk.Label(quota_box,text=n.capitalize(),width=10).grid(row=i,column=0,sticky="w")
    ttk.Label(quota_box,textvariable=quota_text[n]).grid(row=i,column=1,columnspan=2,sticky="w")
for col, label in enumerate(["Tokens", "Consumidos", "Límite", "Disponibles", "Uso del límite"]):
    ttk.Label(budget, text=label, font=("Helvetica Neue", 13, "bold")).grid(row=0, column=col, sticky="w", padx=5)
for i, name in enumerate(names, 1):
    limits[name] = tk.StringVar(value="" if usage[name]["limite"] is None else str(usage[name]["limite"]))
    consumed[name], remaining[name] = tk.StringVar(), tk.StringVar()
    ttk.Label(budget, text=name.capitalize()).grid(row=i, column=0, sticky="w", padx=5)
    ttk.Label(budget, textvariable=consumed[name], width=14).grid(row=i, column=1)
    field = ttk.Entry(budget, textvariable=limits[name], width=12)
    field.grid(row=i, column=2, padx=4,pady=5)
    budget_controls.append(field)
    ttk.Label(budget, textvariable=remaining[name], width=14).grid(row=i, column=3, padx=5)
    bars[name] = ttk.Progressbar(budget, maximum=100)
    bars[name].grid(row=i, column=4, sticky="ew", padx=5)
    limits[name].trace_add("write", lambda *args, n=name: refresh(n))
    refresh(name)
actions = ttk.Frame(budgets)
actions.pack(fill="x", pady=5)
for label, callback in [("Guardar límites", save_limits), ("Reiniciar", reset)]:
    button = ttk.Button(actions, text=label, command=callback)
    button.configure(style="Primary.TButton" if label=="Guardar límites" else "TButton")
    button.pack(side="right",padx=3)
    budget_controls.append(button)
ttk.Label(actions,text="Vacío = sin límite · 0 = excluir · ≈ estimado",foreground=tema.MUTED).pack(side="left")
ttk.Label(budgets,text="La reserva protege parte de cada suscripción. Una llamada en curso puede superar el límite local.",wraplength=690,foreground=tema.MUTED).pack(anchor="w",pady=12)
bar = ttk.Frame(transcript)
ttk.Button(bar,text="Guardar archivo",style="Primary.TButton",command=lambda:decide(True)).pack(side="right")
ttk.Button(bar,text="Descartar",command=lambda:decide(False)).pack(side="right")
path_label=ttk.Label(bar)
path_label.pack(side="left")
output.tag_configure("+", foreground="#147459")
output.tag_configure("-", foreground="#b2372d")
root.protocol("WM_DELETE_WINDOW", lambda: root.bell() if launch.instate(["disabled"]) else root.destroy())
open_project(GENERAL)
poll()
schedule()
if "--resumen" in sys.argv:
    root.after(500,view_summary)
root.mainloop()
