import json
from proyectos import project_key, GENERAL


class Chats:
    def __init__(self, db):
        self.db = db
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS chats(
                id INTEGER PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS turns(
                id INTEGER PRIMARY KEY, chat INTEGER NOT NULL REFERENCES chats(id),
                question TEXT NOT NULL, demo INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(length(trim(state)) > 0));
            CREATE TABLE IF NOT EXISTS replies(
                id INTEGER PRIMARY KEY, turn INTEGER NOT NULL REFERENCES turns(id),
                author TEXT NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS summaries(
                chat INTEGER PRIMARY KEY REFERENCES chats(id),
                through_turn INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_chat ON turns(chat,id);
            CREATE INDEX IF NOT EXISTS by_turn ON replies(turn,id);
        """)
        with self.db:
            self.db.execute("UPDATE turns SET state='Interrumpido' WHERE state='En curso'")

    def create(self, path):
        with self.db:
            return self.db.execute("INSERT INTO chats(project,title) VALUES(?,?)",
                                   (project_key(path),"Nueva conversación")).lastrowid

    def link(self, chat, path):
        with self.db:
            self.db.execute("UPDATE chats SET project=? WHERE id=? AND project=?",
                            (project_key(path),chat,GENERAL))

    def list(self):
        return self.db.execute("""SELECT c.id,c.project,c.title FROM chats c
            LEFT JOIN turns t ON c.id=t.chat GROUP BY c.id
            ORDER BY max(t.id) DESC,c.id DESC""").fetchall()

    def start(self, chat, path, question, demo):
        if not self.db.execute("SELECT 1 FROM chats WHERE id=? AND project=?",
                               (chat,project_key(path))).fetchone():
            raise ValueError("La conversación pertenece a otro proyecto.")
        with self.db:
            self.db.execute("""UPDATE chats SET title=? WHERE id=? AND NOT EXISTS
                (SELECT 1 FROM turns WHERE chat=?)""",(" ".join(question.split())[:60],chat,chat))
            return self.db.execute("INSERT INTO turns(chat,question,demo,state) VALUES(?,?,?,?)",
                                   (chat,question,demo,"En curso")).lastrowid

    def state(self, turn, state):
        with self.db:
            self.db.execute("UPDATE turns SET state=? WHERE id=?", (state,turn))
            # Una tarea de la cola puede completarse después de resumir turnos posteriores.
            self.db.execute("""DELETE FROM summaries WHERE through_turn>=?
                AND chat=(SELECT chat FROM turns WHERE id=? AND demo=0)""",(turn,turn))

    def reply(self, turn, author, body):
        with self.db:
            self.db.execute("INSERT INTO replies(turn,author,body) VALUES(?,?,?)",(turn,author,body))

    def replies(self, turn):
        return self.db.execute("SELECT author,body FROM replies WHERE turn=? ORDER BY id",(turn,)).fetchall()

    def history(self, chat):
        for turn, question, demo, state in self.db.execute(
                "SELECT id,question,demo,state FROM turns WHERE chat=? ORDER BY id",(chat,)):
            yield question,demo,self.replies(turn),state

    def save_summary(self, chat, through, body):
        if not body.strip() or len(body)>2400:
            return False
        with self.db:
            result = self.db.execute("""INSERT INTO summaries(chat,through_turn,body)
                SELECT chat,id,? FROM turns WHERE chat=? AND id=? AND demo=0 AND state='Finalizado'
                ON CONFLICT(chat) DO UPDATE SET through_turn=excluded.through_turn,body=excluded.body
                WHERE excluded.through_turn>summaries.through_turn""",(body,chat,through))
            return result.rowcount == 1

    def context(self, chat, before):
        saved = self.db.execute("""SELECT through_turn,body FROM summaries
            WHERE chat=? AND through_turn<?""",(chat,before)).fetchone()
        through, summary = saved or (0,"")
        rows = self.db.execute("""SELECT id,question FROM turns WHERE chat=? AND id>? AND id<?
            AND demo=0 AND state='Finalizado' ORDER BY id""",(chat,through,before))
        turns = []
        for turn, question in rows:
            replies = self.replies(turn)
            entry = {"usuario":question[:4000], "respuestas":[
                [author,body[:9000//len(replies)]] for author,body in replies]}
            turns.append((turn,entry,len(json.dumps(entry,ensure_ascii=False))))

        size = sum(n for _,_,n in turns)
        batch = []
        batch_size = 0
        if len(turns)>=12 or size>=12000:
            # Procesa los historiales antiguos en bloques acotados, sin avanzar sobre huecos.
            for row in turns:
                if len(turns)-len(batch)<=1 or (len(turns)-len(batch)<=4 and size<=6000):
                    break
                if batch and batch_size+row[2]>18000:
                    break
                batch.append(row)
                batch_size += row[2]
                size -= row[2]
        recent = []
        space = 16000
        for _,entry,n in reversed(turns[len(batch):]):
            if recent and n>space:
                break
            recent.append(entry)
            space -= n
        context = {}
        if summary:
            context["memoria"] = summary
        if recent:
            context["historial"] = recent[::-1]
        if batch:
            context["resumir"] = [entry for _,entry,_ in batch]
            context["hasta"] = batch[-1][0]
        return context
