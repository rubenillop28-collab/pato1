import os, json, threading, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from flujo_web import transmitir
from piper_rapido import Motor
from rendimiento import reducir_carga
from nucleo import Gestor, detectar

class Web(unittest.TestCase):
    def setUp(self):
        self.event=threading.Event()
        self.lock=threading.Lock()
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wav=Path(tmp.name)/"test.wav"
        self.wav.write_bytes(b"abc")

    def flujo(self,fn):
        return transmitir("hola",self.event,self.lock,fn,lambda:True)

    def test_orden(self):
        def fn(frase,corte,anticipar,panel):
            panel.capturar(self.wav)
            panel.capturar(self.wav)
            return "vale"
        eventos=[json.loads(x) for x in self.flujo(fn) if x.strip()]
        self.assertEqual(eventos[:2],[{"wav":"YWJj"}]*2)
        self.assertTrue(eventos[-1]["fin"])
        self.assertFalse(eventos[-1]["error"])
        self.assertFalse(self.lock.locked())

    def test_anticipo_desconexion(self):
        salida=threading.Event()
        def fn(frase,corte,anticipar,panel):
            panel.capturar(self.wav)
            if corte.local.wait(2):salida.set()
            return "fin"
        flujo=self.flujo(fn)
        self.assertIn("wav",json.loads(next(x for x in flujo if x.strip())))
        flujo.close()
        self.assertTrue(salida.wait(1))
        self.assertFalse(self.event.is_set())

    def test_ocupado(self):
        with self.lock:
            self.assertTrue(json.loads(next(self.flujo(None)))["error"])
            self.assertTrue(self.lock.locked())

    def test_cancelar(self):
        self.event.set()
        self.assertTrue(json.loads(next(self.flujo(None)))["error"])

    def test_limite(self):
        def fn(frase,corte,anticipar,panel):
            for _ in range(5):panel.capturar(self.wav)
            return "fin"
        ev=[json.loads(x) for x in self.flujo(fn) if x.strip()]
        self.assertEqual(len(ev),5)
        self.assertTrue(ev[-1]["error"])

class Memoria(unittest.TestCase):
    def setUp(self):
        self.m=Motor()
        self.m.presion(30)
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.wav=Path(t.name)/"x"
        self.wav.write_bytes(b"abcd")

    def test_lru(self):
        self.m.tope=8
        for n in ("1","2"):self.m.recordar(n,self.wav)
        self.m.recuperar("1")
        self.m.recordar("3",self.wav)
        self.assertIsNone(self.m.recuperar("2"))
        self.assertEqual(self.m.estadisticas()["wav_bytes"],8)

    def test_presion(self):
        self.m.recordar("3",self.wav)
        self.m.presion(70)
        self.m.presion(65)
        self.m.recordar("5",self.wav)
        self.assertFalse(self.m.numeros)
        self.m.presion(55)
        self.m.recordar("5",self.wav)
        self.assertEqual(self.m.recuperar("5"),b"abcd")

    def test_privacidad(self):
        for t in ("hola","1234","1.2","texto 88","-5"):self.m.recordar(t,self.wav)
        self.assertFalse(self.m.numeros)

    def test_cache(self):
        self.m.recordar("8",self.wav)
        with patch("piper_rapido.MODELO",__file__):
            self.assertTrue(self.m.generar("8",self.wav,lambda:False))
            self.assertEqual(self.m.uso.tipo,"cache_numero")

    def test_carga(self):
        self.assertTrue(reducir_carga("auto",90,80))
        self.assertFalse(reducir_carga("auto",90,50))
        self.assertFalse(reducir_carga("0",99,99))

    def test_ttl(self):
        def fake(payload,_):
            yield dict(done=True,message={"content":"x"})
        with patch.dict(os.environ,{},clear=True):
            g=Gestor(fake,iniciar=False)
            for ram,ttl in [(30,"600s"),(65,"180s"),(76,0)]:
                g.actualizar(detectar(cpu=39,ram=ram,temperatura=65,vision_fresca=True))
                t=g.submit("qwen2.5:1.5b",{})
                g.paso()
                self.assertEqual(t.futuro.result(),"x")
                self.assertEqual(g.historial[-1]["ttl"],ttl)
