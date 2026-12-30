import tempfile
import time
import unittest
from datetime import datetime,timedelta
from cola import Queue,next_check


class QueueTests(unittest.TestCase):
    def test_reopen_and_claim_once(self):
        with tempfile.TemporaryDirectory() as path:
            first=Queue(path)
            job={"args":["hola"],"cfg":{"imagenes":["datos"]}}
            first.wait(job,time.time()+60)
            self.assertIsNone(first.claim())
            first.db.close()
            second=Queue(path)
            key=second.rows()[0][0]
            second.retry(key)
            self.assertEqual(second.claim(),(key,job))
            self.assertIsNone(second.claim())
            second.wait(job,0,key)
            self.assertEqual(second.claim(),(key,job))
            second.remove(key)
            self.assertFalse(second.rows())
            second.db.close()

    def test_schedule(self):
        reset=datetime.now().astimezone()+timedelta(seconds=45)
        self.assertEqual(next_check({"a":[("300",20,reset)]}),reset.timestamp()+5)
        self.assertAlmostEqual(next_check({})-time.time(),300,delta=1)

    def test_empty_args_and_orphan_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            q = Queue(folder)
            q.wait({"args": []}, 0)
            claimed = q.claim()
            self.assertIsNotNone(claimed)
            q.db.close()
            # Reabrir debe recuperar la tarea huérfana (due IS NULL -> due=0)
            q2 = Queue(folder)
            recovered = q2.claim()
            self.assertIsNotNone(recovered)
            q2.db.close()
