import json
import os
import sqlite3
import time
from pathlib import Path


def next_check(quotas):
    now = time.time()
    resets = [dt.timestamp()+5 for rows in quotas.values() for _, _, dt in rows if dt.timestamp()>now]
    return min([now+300, *resets])


class Queue:
    def __init__(self, folder):
        path = Path(folder) / ".cola.sqlite"
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.execute("CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, due REAL, title TEXT, payload TEXT)")
        # Recuperar tareas huérfanas que quedaron reclamadas (due IS NULL) tras un cierre inesperado.
        with self.db:
            self.db.execute("UPDATE tasks SET due=0 WHERE due IS NULL")

    def wait(self, job, due, current=None):
        args = job.get("args") or []
        title = str(args[-1])[:75] if args else "Sin título"
        with self.db:
            if current is None:
                self.db.execute("INSERT INTO tasks(due,title,payload) VALUES(?,?,?)",
                                (due, title, json.dumps(job)))
            else:
                self.db.execute("UPDATE tasks SET due=? WHERE id=?", (due,current))

    def rows(self):
        return self.db.execute("SELECT id,due,title FROM tasks ORDER BY id").fetchall()

    def claim(self):
        with self.db:
            row = self.db.execute("""UPDATE tasks SET due=NULL WHERE id=(
                SELECT id FROM tasks WHERE due<=? ORDER BY id LIMIT 1)
                RETURNING id,payload""",(time.time(),)).fetchone()
        if row:
            return row[0], json.loads(row[1])

    def turn(self, key):
        row = self.db.execute("SELECT payload FROM tasks WHERE id=?", (key,)).fetchone()
        return json.loads(row[0]).get("turn") if row else None

    def remove(self, key):
        with self.db:
            self.db.execute("DELETE FROM tasks WHERE id=?", (key,))

    def retry(self,key):
        with self.db:
            self.db.execute("UPDATE tasks SET due=0 WHERE id=?", (key,))
