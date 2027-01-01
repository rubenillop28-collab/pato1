import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from piper_rapido import Motor, FIJAS
from dialogo import directa
from monitor import registro

DOBLE="""
import time
class PiperVoice:
    @staticmethod
    def load(modelo): return PiperVoice()
    def synthesize_wav(self,texto,w):
        if texto=='lento': time.sleep(10)
        w.setparams((1,2,22050,0,'NONE','NONE'))
        w.writeframes(bytes(440))
"""

class Rapido(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d=Path(tmp.name)
        (d/"piper.py").write_text(DOBLE)
        self.wav=str(d/"prueba.wav")
        modelo=d/"modelo.onnx"
        modelo.touch()
        env=patch.dict(os.environ,{"PYTHONPATH":str(d),"BB8_PIPER_RAPIDO":"1"})
        env.start()
        self.addCleanup(env.stop)
        m=patch("piper_rapido.MODELO",str(modelo))
        m.start()
        self.addCleanup(m.stop)
        self.m=Motor()
        self.addCleanup(self.m.cerrar)

    def voz(self,t):
        return self.m.generar(t,self.wav,lambda:False)

    def test_reutiliza(self):
        self.assertTrue(self.voz("abc"))
        pid=self.m.hijo.pid
        self.assertTrue(self.voz("def"))
        self.assertEqual(pid,self.m.hijo.pid)
        self.assertFalse(self.m.cache)

    def test_segundo_desde_cache(self):
        self.assertTrue(self.voz(FIJAS[0]))
        self.m.cerrar()
        self.assertTrue(self.voz(FIJAS[0]))
        self.assertEqual(self.m.uso.tipo,"cache")
        self.assertIsNone(self.m.hijo)

    def test_cancelar(self):
        self.assertTrue(self.voz("listo"))
        evento=threading.Event()
        t=threading.Timer(.1,evento.set)
        t.start()
        self.assertFalse(self.m.generar("lento",self.wav,evento.is_set))
        self.assertIsNone(self.m.hijo)
        self.assertTrue(self.voz("otra"))

    def test_sin_api(self):
        with patch("builtins.print"), patch.object(self.m,"iniciar",side_effect=OSError()):
            self.assertFalse(self.voz("abc"))
            self.assertTrue(self.m.fallo)

    def test_desactivar(self):
        with patch.dict(os.environ,{"BB8_PIPER_RAPIDO":"0"}):
            self.assertFalse(self.voz("abc"))
            self.assertIsNone(self.m.hijo)

    def test_sin_interceptar(self):
        for f in ("gracias, avanza","hola explica eso","hasta luego y gira","¿qué ves?"):
            self.assertIsNone(directa(f,"natural"))

    def test_frases(self):
        for f in ("¿Cómo estás hoy?","Hola","Gracias","Adiós","¿Quién eres?"):
            self.assertIn(directa(f,"natural"),FIJAS)

    def test_telemetria(self):
        datos=registro({"voz_turno":{"motor":"cache","wav_ms":3,"respuesta_ms":1}},1,None)
        self.assertEqual(datos['voz_motor'],'cache')
        self.assertEqual(datos['voz_wav_ms'],3)
        self.assertEqual(datos['voz_respuesta_ms'],1)
