import sqlite3
import tempfile
import unittest
from pathlib import Path
from chats import Chats
from proyectos import GENERAL, destination, mentioned_files


class Projects(unittest.TestCase):
    def test_general_to_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            db = sqlite3.connect(":memory:")
            chats = Chats(db)
            key = chats.create(GENERAL)
            turn = chats.start(key,GENERAL,"hola",False)
            chats.state(turn,"Finalizado")
            chats.link(key,folder)
            next_turn = chats.start(key,folder,"continúa",False)
            self.assertEqual(chats.context(key,next_turn)["historial"][0]["usuario"],"hola")
            db.close()

    def test_direct_message(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve()
            (path/"README.md").touch()
            text = f"Trabaja en {path} y actualiza el README"
            self.assertEqual(destination(text),str(path))
            self.assertEqual(mentioned_files(path,text),["README.md"])
            self.assertEqual(mentioned_files(GENERAL,text),[])
            self.assertIsNone(destination("Hola, ¿qué hacemos?"))
            spaced = path/"mi proyecto"
            spaced.mkdir()
            self.assertEqual(destination(f'Trabaja en "{spaced}" y continúa'),str(spaced))
            self.assertEqual(destination(f'Continúa aquí\n{spaced}'),str(spaced))
            with self.assertRaises(ValueError):
                destination(f"Trabaja en {path}/inexistente")
