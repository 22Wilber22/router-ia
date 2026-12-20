import unittest
from datetime import datetime, timedelta
from cuotas import distribute


class Quotas(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(director="codex", equipo=["claude","gemini"], skills=[],
                        proveedores={n:dict(limite=None,usado=0) for n in ["codex","claude","gemini"]})
        self.later = datetime.now().astimezone()+timedelta(days=2)
        self.rows = {"codex":[("300",0,self.later)], "claude":[("300",90,self.later),("10080",20,self.later)],
                     "gemini":[("weekly",80,self.later)]}

    def test_fallback(self):
        self.assertEqual(distribute(self.cfg,self.rows),{"gemini":80,"claude":20})
        self.assertEqual(self.cfg["director"],"gemini")

    def test_unknown(self):
        self.rows["gemini"]=[]
        self.assertEqual(distribute(self.cfg,self.rows),{"claude":100})

    def test_no_budget(self):
        self.cfg["proveedores"]["claude"]["limite"]=0
        self.rows["gemini"]=[]
        with self.assertRaises(ValueError):
            distribute(self.cfg,self.rows)

    def test_reset(self):
        self.rows["gemini"]=[("weekly",20,datetime.now().astimezone()+timedelta(hours=1))]
        self.assertGreater(distribute(self.cfg,self.rows)["gemini"],50)

    def test_reserve_and_return(self):
        from copy import deepcopy
        self.cfg["proveedores"]["claude"]["reserva_pct"]=20
        self.assertEqual(distribute(deepcopy(self.cfg),self.rows),{"gemini":100})
        self.rows["claude"][1]=("10080",100,self.later)
        self.assertIn("claude",distribute(deepcopy(self.cfg),self.rows))

    def test_director_and_weights(self):
        self.rows["codex"]=[("300",20,self.later)]
        self.cfg["proveedores"]["codex"]["reserva_pct"]=20
        self.cfg["proveedores"]["gemini"]["reserva_pct"]=60
        self.assertEqual(distribute(self.cfg,self.rows),{"claude":50,"gemini":50})
        self.assertNotEqual(self.cfg["director"],"codex")
