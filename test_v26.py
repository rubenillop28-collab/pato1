import unittest, tempfile, zipfile, json
from pathlib import Path
from unittest.mock import patch
import numpy as np
import laboratorio as lab
from vision26 import Escena
from dialogo import ruta,directa

class Vision(unittest.TestCase):
    def setUp(self):
        self.x=np.full((60,80),90,dtype=np.uint8)
        self.e=Escena()
    def test_iluminacion(self):
        self.assertEqual(self.e.comparar(self.x+15,self.x),(0,0))
    def test_saturacion(self):
        self.assertGreaterEqual(self.e.comparar(self.x+40,self.x)[0],4)
    def test_movimiento(self):
        a=self.x.copy()
        a[:10,:10]+=40
        self.assertGreaterEqual(self.e.comparar(a,self.x)[0],4)
    def test_persona(self):
        p=[dict(nombre="persona",caja=(20,30,40,50))]
        for i in range(4):self.e.personas(p,640,480)
        self.assertEqual(self.e.quietos,3)
        p[0]["caja"]=(40,30,60,50)
        self.e.personas(p,640,480)
        self.assertEqual(self.e.quietos,0)
    def test_ruido(self):
        for _ in range(10):self.e.comparar(self.x+np.indices(self.x.shape)[0]%2,self.x)
        self.assertLess(self.e.ruido,2)
    def test_forma(self):
        with self.assertRaises(ValueError):self.e.comparar(self.x[:10],self.x)

class Estudio(unittest.TestCase):
    def test_rutas(self):
        for b in range(8):
            for tipo,tema,i,p in lab.plan(b):
                self.assertEqual(ruta(p,"natural")[0],lab.MODELOS[i])
                self.assertIsNone(directa(p,"natural"))
    def test_equilibrio(self):
        for b in range(8):
            self.assertEqual(len(lab.plan(b)),12)
            self.assertEqual(len(set(lab.orden(b))),4)
        self.assertEqual(sum(list(lab.orden(b))[0][1]=="2.5" for b in range(8)),4)
    def test_preguntas(self):
        for b in range(8):
            anteriores=set()
            for tipo,_,_,q in lab.plan(b):
                self.assertEqual(tipo=="repetida",q in anteriores)
                anteriores.add(q)
    def datos(self):
        return [dict(bloque=b,pos=1,condicion="frio",tipo="inicio",modelo="modelo",pregunta="q",estado="ok",
            version=v,primer_wav_ms=t,total_ms=t+100) for b in range(8) for v,t in [("2.5",500),("2.6",400)]]
    def test_pares(self):
        r=list(lab.resumen(self.datos()))[0]
        self.assertEqual(r["ic95_sup"],-100)
        self.assertEqual(r["pares"],8)
    def test_recorte(self):
        a=self.datos()
        a[0]["estado"]="recortada"
        self.assertEqual(next(lab.resumen(a))["excluidos"],1)
    def test_sin_pareja(self):
        self.assertEqual(next(lab.resumen(self.datos()[:1]))["pares"],0)
    def test_no_tocar_ajeno(self):
        with patch.object(lab,"residentes",return_value={"otro"}),patch.object(lab,"api") as api:
            with self.assertRaises(RuntimeError):lab.limpiar()
            api.assert_not_called()
    def test_zip(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"AB"
            (p/"a").mkdir(parents=True)
            (p/"a"/"turnos.jsonl").write_text("".join(json.dumps(i)+"\n" for i in self.datos()[:2]))
            lab.guardar(p,dict(completo=False))
            with zipfile.ZipFile(p.with_suffix(".zip")) as z:
                self.assertIn("resumen.csv",z.namelist())
                self.assertIn("Primer audio",z.read("graficos.html").decode())
                self.assertFalse(json.loads(z.read("ensayo.json"))["completo"])
