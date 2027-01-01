import os
import sys
import threading
import unittest
from unittest.mock import patch
from contexto import Contexto
from dialogo import preparar, perfil
from monitor import registro
from nucleo import Gestor, Cancelado
from voz_progresiva import Turno, corte, ejecutar, terminar_recorte

class Voz(unittest.TestCase):
    def setUp(self):
        self.bloques=[]
        self.cancel=threading.Event()
        self.llego=threading.Event()
        def salida(texto, detenido, inicio):
            inicio()
            self.bloques.append(texto)
            self.llego.set()
            return True
        self.salida=salida
        self.t=Turno(salida,self.cancel.is_set)

    def test_anticipa_y_no_repite(self):
        self.t.fragmento("Hay una taza.")
        self.t.fragmento(" Es roja.")
        self.assertTrue(self.llego.wait(2))
        self.t.cerrar("Hay una taza. Es roja.")
        self.assertEqual(self.bloques,["Hay una taza.","Es roja."])
        self.assertIsNotNone(self.t.datos["aplay_ms"])

    def test_decimal(self):
        self.assertFalse(corte("La distancia es 3.14 metros."))
        self.assertFalse(corte("La distancia es 3."))

    def test_abreviatura(self):
        self.assertFalse(corte("Hola, soy el Dr. Pérez"))

    def test_un_bloque(self):
        t=Turno(self.salida,self.cancel.is_set,False)
        t.fragmento("Tengo una taza. Es azul.")
        t.cerrar("Tengo una taza. Es azul.")
        self.assertEqual(self.bloques,["Tengo una taza. Es azul."])

    def test_cola_acotada(self):
        texto=" ".join(f"Esta es la frase {i}." for i in range(10))
        for c in texto:
            self.t.fragmento(c)
        self.t.cerrar(texto)
        self.assertLessEqual(len(self.bloques),4)
        self.assertEqual(" ".join(self.bloques),texto)

    def test_cancelar_cola(self):
        self.t.fragmento("Veo una pelota. Es verde.")
        self.assertTrue(self.llego.wait(2))
        self.cancel.set()
        self.t.cerrar("Veo una pelota. Es verde.")
        self.assertEqual(self.bloques,["Veo una pelota."])
        self.assertEqual(self.t.datos["estado"],"cancelado")

    def test_sin_texto(self):
        self.t.cerrar()
        self.assertIsNone(self.t.datos["aplay_ms"])

    def test_interrumpir_proceso(self):
        self.assertFalse(ejecutar([sys.executable,"-c","import time;time.sleep(10)"],
                                   self.cancel.is_set,2,iniciado=self.cancel.set))

    def test_entrada_subproceso(self):
        self.assertTrue(ejecutar([sys.executable,"-c","import sys;assert sys.stdin.read()=='sí'"],
                                 self.cancel.is_set,3,entrada="sí"))

    def test_fallo_audio(self):
        t=Turno(lambda *a:False,self.cancel.is_set)
        t.cerrar("Hola")
        self.assertEqual(t.datos["estado"],"error_audio")

    def test_recorte(self):
        self.assertEqual(terminar_recorte("Soy un droide. Ahora mismo estoy"),"Soy un droide.")

    def test_presupuesto(self):
        f="Explica la robótica en tres frases"
        _,a,_=preparar(Contexto(True),f,"adaptativo")
        _,b,_=preparar(Contexto(True),f,"natural")
        self.assertGreater(b["options"]["num_predict"],a["options"]["num_predict"])
        self.assertIn("exactamente tres",b["messages"][0]["content"])

    def test_gestor_anticipa(self):
        def fake(p,c):
            self.assertNotIn("al_texto",p)
            yield {"message":{"content":"  Esta es la primera. Otra"}}
            self.assertTrue(self.llego.wait(2))
            yield {"message":{"content":" frase."},"done":True}
        g=Gestor(fake,iniciar=False)
        tr=g.submit("test",{},al_texto=self.t.fragmento)
        g.paso()
        self.t.cerrar(tr.futuro.result())
        self.assertEqual(self.bloques,["Esta es la primera.","Otra frase."])

    def test_cancelacion_gestor(self):
        def fake(p,c):
            self.cancel.set()
            yield {"message":{"content":"No debería sonar. Jamás."},"done":True}
        g=Gestor(fake,iniciar=False)
        tr=g.submit("test",{},externo=self.cancel,al_texto=self.t.fragmento)
        g.paso()
        with self.assertRaises(Cancelado):
            tr.futuro.result()
        self.t.cerrar(fallo=True)
        self.assertFalse(self.bloques)

    def test_csv_privado(self):
        self.t.cerrar("mensaje privado")
        f=registro({"voz_turno":self.t.datos},1,None)
        self.assertEqual(f["voz_bloques"],1)
        self.assertNotIn("mensaje privado",str(f))

    def test_perfil_natural(self):
        with patch.dict(os.environ, {"BB8_DIALOGO":"natural"}):
            self.assertEqual(perfil(),"natural")

class Integracion(unittest.TestCase):
    def probar(self, anticipar):
        # Cargar las funciones reales de la app sin inicializar YOLO o la cámara.
        import ast
        from pathlib import Path
        from types import SimpleNamespace
        raiz=ast.parse(Path(__file__).with_name("app.py").read_text(encoding="utf-8"))
        nombres={"hablar_respuesta","responder","responder_interno"}
        cuerpo=[n for n in raiz.body if isinstance(n,ast.FunctionDef) and n.name in nombres]
        oido=[]
        def emitir(texto,cancelar,inicio,robot):
            inicio()
            oido.append(texto)
            return True
        def fake(payload, cancel):
            yield {"message":{"content":"La mesa es azul. La"}}
            yield {"message":{"content":" silla es roja."},"done":True}
        from dialogo import directa
        from nucleo import Cancelado
        import re
        class SinEspera(threading.Event):
            def wait(self,*args): return False
        class GestorPrueba(Gestor):
            def chat(self,*args,**kwargs):
                t=self.submit(*args,**kwargs)
                self.paso()
                return t.futuro.result()
        from audio_panel import permitir_anticipo
        import time
        entorno=dict(permitir_anticipo=permitir_anticipo,time=time,voz_corte=SinEspera(),modo_voz="humana",activo=True,emergencia=False,
                     voz_lock=threading.Lock(),SIMULACION=True,seguridad=SimpleNamespace(moviendo=False),
                     os=os,Turno=Turno,voz_secuencia=0,emitir=emitir,sonando=False,
                     contexto_dialogo=Contexto(True),contestar_local=directa,PERFIL_DIALOGO="natural",
                     pide_mirar=lambda _:False,consulta_de_datos=lambda _:None,orden_de_movimiento=lambda _:None,
                     objetos=[],vision_t=time.monotonic(),re=re,preparar=preparar,gestor=GestorPrueba(fake,iniciar=False),
                     Cancelado=Cancelado)
        exec(compile(ast.Module(body=cuerpo,type_ignores=[]),"app.py","exec"),entorno)
        with patch.dict(os.environ,{"BB8_VOZ_PROGRESIVA":"1"}):
            resultado=entorno["hablar_respuesta"]("Describe dos muebles",anticipar=anticipar)
        self.assertEqual(resultado,"La mesa es azul. La silla es roja.")
        self.assertEqual(" ".join(oido),resultado)
        self.assertEqual(len(entorno["contexto_dialogo"].historial),1)
        self.assertFalse(entorno["sonando"])
        return len(oido)

    def test_anticipada(self):
        self.assertEqual(self.probar(True),2)

    def test_completa(self):
        self.assertEqual(self.probar(False),1)
