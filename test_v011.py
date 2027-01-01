import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from audio_panel import AudioPanel, permitir_anticipo, pausa_estudio
from voz_progresiva import emitir
from monitor import registro

def pitido(texto,ruta):
    Path(ruta).write_bytes(b"RIFF"+texto.encode())

class PruebasPanel(unittest.TestCase):
    def test_invalido(self):
        with self.assertRaises(ValueError): AudioPanel("otro")

    def test_navegador(self):
        p=AudioPanel("navegador")
        with patch("voz_progresiva.ejecutar") as ejecutar:
            self.assertTrue(emitir("hola",lambda:False,self.fail,pitido,p))
            ejecutar.assert_not_called()
        self.assertEqual(base64.b64decode(p.respuesta()["audio"][0]),b"RIFFhola")

    def test_ambos(self):
        p=AudioPanel("ambos")
        with patch("voz_progresiva.ejecutar",return_value=True) as ejecutar:
            emitir("uno",lambda:False,None,pitido,p)
            emitir("dos",lambda:False,None,pitido,p)
            self.assertEqual(ejecutar.call_count,2)
        self.assertEqual([base64.b64decode(x) for x in p.bloques],[b"RIFFuno",b"RIFFdos"])

    def test_cancelado(self):
        p=AudioPanel("navegador")
        emitir("hola",lambda:False,None,pitido,p)
        self.assertEqual(p.respuesta(True),{})

    def test_beelink(self):
        p=AudioPanel("beelink")
        with patch("voz_progresiva.ejecutar",return_value=True) as ejecutar:
            emitir("hola",lambda:False,None,pitido,p)
            ejecutar.assert_called_once()
        self.assertFalse(p.bloques)
        self.assertEqual(p.respuesta(),{})

    def test_limite(self):
        p=AudioPanel("navegador",3)
        self.assertFalse(emitir("hola",lambda:False,None,pitido,p))
        self.assertFalse(p.bloques)
        self.assertTrue(p.aviso)

    def test_fallo_piper(self):
        p=AudioPanel("navegador")
        with patch("voz_progresiva.motor.generar",return_value=False), patch("voz_progresiva.ejecutar",return_value=False):
            self.assertFalse(emitir("hola",lambda:False,None,None,p))
        self.assertTrue(p.respuesta()["aviso_audio"])

    def test_aislamiento(self):
        a,b=AudioPanel("navegador"),AudioPanel("navegador")
        emitir("hola",lambda:False,None,pitido,a)
        self.assertFalse(b.bloques)

    def test_carga(self):
        self.assertTrue(permitir_anticipo(50,300,False))
        for args in [(85,300,False),(50,650,False),(50,None,False),(20,10,True)]:
            self.assertFalse(permitir_anticipo(*args))

    def test_pausa(self):
        self.assertEqual([pausa_estudio(n) for n in (1,2,3,4,99)],[120,240,480,900,900])

    def test_registro(self):
        fila=registro({"voz_turno":{"destino":"ambos","criterio":"habilitada","audio":"privado"}},1,None)
        self.assertEqual(fila["voz_destino"],"ambos")
        self.assertNotIn("privado",str(fila))
