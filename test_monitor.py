import unittest
from monitor import registro,resumen
class TestMonitor(unittest.TestCase):
    def test_base(self):
        r=registro({"cpu":80,"ia":{}},1,2.1)
        self.assertEqual(r["version"],"0.2")
        self.assertIsNone(r["perfil"])
    def test_frescura(self):
        r=resumen([{"cpu":80,"vision_edad_ms":200},{"cpu":90,"vision_edad_ms":None}])
        self.assertEqual(r["cpu"]["media"],85)
        self.assertEqual(r["vision_fresca_muestras_pct"],50)
    def test_vacio(self):
        self.assertIsNone(resumen([])["vision_fresca_muestras_pct"])
