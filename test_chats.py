import sqlite3
import tempfile
import unittest
from chats import Chats


class ChatTests(unittest.TestCase):
    def test_scoping_and_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = folder+"/db"
            db = sqlite3.connect(path)
            chats = Chats(db)
            a,b,c = chats.create("/a"),chats.create("/a"),chats.create("/b")
            for chat, project, question, demo in [(a,"/a","contexto",False),(a,"/a","demo",True),
                                                   (b,"/a","privado",False),(c,"/b","otro",False)]:
                turn = chats.start(chat,project,question,demo)
                chats.reply(turn,"Claude","respuesta")
                chats.state(turn,"Finalizado")
            with self.assertRaises(ValueError):
                chats.start(a,"/b","incorrecto",False)
            queued = chats.start(a,"/a","pendiente",False)
            db.close()
            db = sqlite3.connect(path)
            chats = Chats(db)
            self.assertEqual(chats.context(a,queued+1)["historial"],[{"usuario":"contexto","respuestas":[["Claude","respuesta"]]}])
            self.assertEqual(chats.context(a,1),{})
            self.assertEqual(len(list(chats.history(a))),3)
            db.close()

    def test_incremental_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = folder+"/db"
            db = sqlite3.connect(path)
            chats = Chats(db)
            chat = chats.create(folder)
            def finish(index):
                turn = chats.start(chat,folder,str(index),False)
                chats.reply(turn,"Claude","ok")
                chats.state(turn,"Finalizado")
            for i in range(11):
                finish(i)
            self.assertNotIn("resumir",chats.context(chat,100))
            finish(11)
            first = chats.context(chat,100)
            self.assertEqual(len(first["resumir"]),8)
            self.assertEqual(len(first["historial"]),4)
            self.assertTrue(chats.save_summary(chat,first["hasta"],"primero"))
            db.close()
            db = sqlite3.connect(path)
            chats = Chats(db)
            self.assertEqual(chats.context(chat,100),dict(memoria="primero",historial=first["historial"]))
            for i in range(12,20):
                finish(i)
            second = chats.context(chat,100)
            self.assertEqual(second["resumir"][0]["usuario"],"8")
            self.assertEqual(second["memoria"],"primero")
            self.assertFalse(chats.save_summary(chat,second["hasta"]," "))
            self.assertTrue(chats.save_summary(chat,second["hasta"],"segundo"))
            self.assertFalse(chats.save_summary(chat,first["hasta"],"antiguo"))
            self.assertEqual(chats.context(chat,100)["memoria"],"segundo")
            self.assertEqual(len(list(chats.history(chat))),20)
            self.assertFalse(chats.context(chats.create(folder),100))
            db.close()

    def test_long_and_late_turn(self):
        db = sqlite3.connect(":memory:")
        chats = Chats(db)
        chat = chats.create("/a")
        late = chats.start(chat,"/a","pendiente",False)
        for i in range(4):
            chats.state(chats.start(chat,"/a","X"*3500,False),"Finalizado")
        data = chats.context(chat,10)
        chats.save_summary(chat,data["hasta"],"parcial")
        self.assertNotIn("memoria",chats.context(chat,late))
        chats.state(late,"Finalizado")
        self.assertNotIn("memoria",chats.context(chat,10))
        self.assertEqual(chats.context(chat,10)["resumir"][0]["usuario"],"pendiente")
        db.close()
