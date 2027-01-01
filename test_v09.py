import os
import unittest
from unittest.mock import patch
from contexto import Contexto
from dialogo import directa, preparar, ruta, perfil
from evaluar_dialogo import CASOS, evaluar
from monitor import registro
from nucleo import Gestor

class Dialogo(unittest.TestCase):
    def test_suma(self):
        self.assertEqual(directa("¿Cuánto es 17 más 25?", "adaptativo"),"42")

    def test_resta(self):
        self.assertEqual(directa("2-7","adaptativo"),"-5")

    def test_producto(self):
        self.assertEqual(directa("Calcula 7 por 9","adaptativo"),"63")

    def test_no_interceptar(self):
        for t in ("hola, avanza","3.14+5","3+4 y gira","2**8","9/0","4+5=9","3+2+1","-3+4"):
            self.assertIsNone(directa(t,"adaptativo"))

    def test_compatibilidad(self):
        self.assertIsNone(directa("17+25","v08"))
        self.assertEqual(ruta("Por qué llueve","v08")[:2],("qwen2.5:3b",120))

    def test_explicacion(self):
        self.assertEqual(ruta("Por qué llueve","adaptativo")[0],"qwen2.5:1.5b")

    def test_razonamiento(self):
        self.assertEqual(ruta("Explícalo paso a paso","adaptativo")[0],"qwen2.5:3b")

    def test_reduccion(self):
        self.assertLess(evaluar("adaptativo", CASOS[2])["caracteres"],evaluar("v08", CASOS[2])["caracteres"])

    def test_memoria(self):
        c=Contexto(True)
        c.guardar("Mi perro se llama Nilo","Nilo")
        for i in range(9):
            c.guardar("dato "+str(i),"sí")
        _,payload,meta=preparar(c,"¿Cómo se llama mi perro?","adaptativo")
        self.assertIn("Nilo", str(payload))
        self.assertNotIn("Nilo", str(meta))

    def test_escena_caducada(self):
        _,payload,_=preparar(Contexto(True),"¿Qué hay aquí?","adaptativo","llave",False,True)
        self.assertNotIn("llave",str(payload))

    def test_fallo_perfil(self):
        with patch.dict(os.environ,{"BB8_DIALOGO":"desconocido"}):
            with self.assertRaises(ValueError):
                perfil()

    def test_fin_csv(self):
        def fake(payload, cancel):
            yield {"done":True,"done_reason":"length","message":{"content":"texto"}}
        g=Gestor(fake,iniciar=False)
        f=evaluar("adaptativo",CASOS[3],g)
        self.assertEqual(f["fin"],"length")
        fila=registro({"ia":g.estado()},1,None)
        self.assertEqual(fila["ia_motivo"],"explicacion")
        self.assertEqual(fila["ia_fin"],"length")

    def test_local_sin_llamada(self):
        g=Gestor(iniciar=False)
        self.assertEqual(evaluar("adaptativo",CASOS[1],g)["estado"],"local")
        self.assertFalse(g.historial)
