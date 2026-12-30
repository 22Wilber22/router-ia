import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from chats import Chats
from proyectos import GENERAL, destination, mentioned_files, new_project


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

    def test_new_project_uses_env_dir(self):
        with tempfile.TemporaryDirectory() as folder:
            previous = os.environ.get("ROUTER_IA_PROJECTS_DIR")
            os.environ["ROUTER_IA_PROJECTS_DIR"] = folder
            try:
                created = Path(new_project())
                self.assertTrue(created.is_dir())
                self.assertEqual(created.parent.resolve(), Path(folder).resolve())
            finally:
                if previous is None:
                    os.environ.pop("ROUTER_IA_PROJECTS_DIR", None)
                else:
                    os.environ["ROUTER_IA_PROJECTS_DIR"] = previous

    def test_mentioned_files_blocks_symlink_escape(self):
        import os
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as proj:
            secret = Path(outside) / "secret.txt"
            secret.write_text("no leer")
            os.symlink(secret, Path(proj) / "leak.txt")
            (Path(proj) / "ok.txt").write_text("si leer")
            found = mentioned_files(proj, "Revisa leak.txt y ok.txt")
            self.assertEqual(found, ["ok.txt"])
