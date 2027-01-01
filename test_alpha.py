import ast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from cerebro import Cerebro,Agenda,Ruta,respuesta_estado
from percepcion import Rastreador,Profundidad
from monitor import registro
from nucleo import detectar,Gestor

class Decision(unittest.TestCase):
    def setUp(self):
        self.t=10
        self.c=Cerebro(lambda:self.t)
        self.c.configurar(True)

    def paso(self,n=1,**kw):
        self.t+=.25
        self.c.actualizar(detectar(vision_fresca=True,**kw),self.t,n)
        return self.c.estado()

    def llegada(self):
        for i in range(3):
            self.paso()
        return self.c.estado()

    def test_distintas(self):
        for _ in range(10):
            self.c.actualizar(detectar(vision_fresca=True),10,1)
        self.assertEqual(self.c.llegadas,0)
        self.assertTrue(self.llegada()["saludo"])

    def test_desconexion(self):
        self.llegada()
        self.c.actualizar(detectar(),0,0)
        self.assertFalse(self.c.estado()["saludo"])
        self.assertIsNone(self.c.estado()["personas"])
        self.assertEqual(self.llegada()["llegadas"],1)

    def test_pausa_saludos(self):
        self.llegada()
        for _ in range(23):
            self.paso(0)
        e=self.llegada()
        self.assertEqual(e["llegadas"],2)
        self.assertFalse(e["saludo"])

    def test_silencio(self):
        self.c.configurar(False)
        self.assertFalse(self.llegada()["saludo"])

    def test_interrupcion(self):
        self.llegada()
        self.assertFalse(self.paso(movimiento=True)["saludo"])
        self.assertFalse(self.paso(emergencia=True)["fondo"])

    def test_ahorro(self):
        self.assertFalse(self.paso(0,cpu=99)["ahorro"])
        for _ in range(9):
            self.paso(0,cpu=90)
        self.assertTrue(self.paso(0)["ahorro"])
        for _ in range(32):
            self.paso(0)
        self.assertFalse(self.c.ahorro)
        self.assertTrue(self.c.fondo)

    def test_gestor(self):
        g=Gestor(iniciar=False)
        g.actualizar(detectar(vision_fresca=True))
        g.presencia=True
        self.assertFalse(g.permitido(30))
        self.assertTrue(g.permitido(10))
        g.ahorro=True
        self.assertEqual(g.elegir_hilos(10,2,"qwen2.5:1.5b"),1)

    def test_ambiente(self):
        self.c.audio(0)
        self.c.audio(8000)
        self.c.audio(8500)
        self.assertEqual(self.c.estado()["pico_audio"],1)
        self.t+=2
        self.assertEqual(self.paso()["sonido"],"sin datos")

    def test_web(self):
        for x in [-1,True,"12",700000]:
            with self.assertRaises(ValueError):
                self.c.reproduccion(x)
        self.c.reproduccion(123)
        fila=registro({"cerebro":self.c.estado()},1,None)
        self.assertEqual(fila["alpha_web_ms"],123)
        self.assertNotIn("alpha_saludo",fila)

    def test_dialogo(self):
        self.assertIn("reciente",respuesta_estado("¿Cuántas personas ves?",{}))
        self.assertIn("una persona",respuesta_estado("¿Cuántas personas ves?",self.llegada()))
        self.assertIsNone(respuesta_estado("avanza",{}))

class Modulos(unittest.TestCase):
    def test_notas(self):
        with tempfile.TemporaryDirectory() as ruta:
            a=Agenda(ruta)
            a.operar("guardar","gira ' a la derecha")
            self.assertEqual(Agenda(ruta).operar("leer"),["gira ' a la derecha"])
            for i in range(23):
                a.operar("guardar",str(i))
            self.assertEqual(len(a.operar("leer")),20)
            self.assertEqual(a.operar("borrar"),[])
            with self.assertRaises(ValueError):
                a.operar("guardar"," ")

    def test_pico(self):
        self.assertEqual(Ruta.pico(b"O"),(True,False,True))
        self.assertEqual(Ruta.pico(b"E"),(True,True,False))
        self.assertFalse(any(Ruta.pico(b"?")))

    def test_bloqueo(self):
        raiz=ast.parse(Path(__file__).with_name("app.py").read_text())
        asignaciones=[n.value for n in ast.walk(raiz) if isinstance(n,ast.Assign) and any(getattr(x,"id","")=="SIMULACION" for x in n.targets)]
        self.assertEqual([ast.literal_eval(x) for x in asignaciones],[True])

    def test_rastreo(self):
        modelo=Mock()
        modelo.track.return_value=["pista"]
        r=Rastreador(modelo,True)
        self.assertEqual(r.ejecutar("img"),"pista")
        modelo.track.side_effect=ImportError
        modelo.return_value=["normal"]
        self.assertEqual(r.ejecutar("img"),"normal")
        self.assertFalse(r.activo)

    def test_ausencia(self):
        p=Profundidad("",lambda:True)
        p.ofrecer(None)
        self.assertIsNone(p.lectura())
        self.assertTrue(p.cola.empty())

    def test_mapa(self):
        import numpy as np
        a=np.zeros((12,12))
        self.assertIsNone(Profundidad.indice(a))
        a[4:8,4:8]=1
        self.assertEqual(Profundidad.indice(a),1)
        a[0,0]=np.nan
        with self.assertRaises(ValueError):
            Profundidad.indice(a)

class Evaluacion(unittest.TestCase):
    def test_separacion(self):
        from evaluar_alpha import resumir
        filas=[dict(caso="saludo",estado="ok",motor="cache",http_ms=1),
               dict(caso="abierta",estado="ok",motor="residente",http_ms=2200),
               dict(caso="abierta",estado="error",motor="",http_ms=0)]
        self.assertEqual(list(resumir(filas)),[("saludo",1,1,1,1,1),("abierta",2,1,2200,0,0)])

    def test_endpoint(self):
        from types import SimpleNamespace
        raiz=ast.parse(Path(__file__).with_name("app.py").read_text())
        fn=next(x for x in raiz.body if getattr(x,"name","")=="opciones_alpha")
        fn.decorator_list=[]
        req=SimpleNamespace(is_json=True,headers={},get_json=lambda **kw:{})
        entorno=dict(request=req,jsonify=lambda **kw:kw,cerebro=Cerebro())
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"app.py","exec"),entorno)
        f=entorno["opciones_alpha"]
        self.assertEqual(f("leer")[1],403)
        req.headers["X-BB8"]="panel"
        self.assertEqual(f("borrar")[1],400)
        self.assertEqual(f("audio")[1],400)
        req.get_json=lambda **kw:{"activo":True}
        self.assertTrue(f("iniciativa")["ok"])
        self.assertTrue(entorno["cerebro"].iniciativa)

class Optimizacion(unittest.TestCase):
    def setUp(self):
        import os
        from unittest.mock import patch
        pr=patch.dict(os.environ,{"BB8_DEDUP_CONTEXTO":"1","BB8_RECUPERAR_HILOS":"1"})
        pr.start()
        self.addCleanup(pr.stop)
        self.g=Gestor(iniciar=False)
        self.g.ahorro=True

    def hilos(self,**cambios):
        datos=dict(cpu=49,ram=31,temperatura=65,vision_fresca=True,peticion=True)
        datos.update(cambios)
        self.g.actualizar(detectar(**datos))
        return self.g.elegir_hilos(10,2,"qwen2.5:1.5b")

    def test_recuperar(self):
        self.assertEqual(self.hilos(),2)
        self.assertFalse(self.g.permitido(30))

    def test_margen(self):
        for d in [dict(cpu=80),dict(ram=76),dict(temperatura=74),dict(temperatura=None),dict(vision_fresca=False),dict(movimiento=True)]:
            self.assertEqual(self.hilos(**d),1)

    def test_ahorro_anterior(self):
        import os
        os.environ["BB8_RECUPERAR_HILOS"]="0"
        self.assertEqual(self.hilos(),1)

    def contexto(self,pregunta):
        from contexto import Contexto
        c=Contexto(True)
        c.guardar(pregunta,"Respuesta anterior")
        return c.construir(pregunta,"qwen2.5:1.5b",optimizar=True)[1]

    def test_repetida(self):
        m=self.contexto("¿Por qué llueve? Responde en una frase.")
        self.assertEqual((m["turnos"],m["memoria_turnos"]),(0,1))

    def test_seguimiento(self):
        self.assertEqual(self.contexto("¿Por qué dices eso?")["turnos"],1)

    def test_contexto_anterior(self):
        import os
        os.environ["BB8_DEDUP_CONTEXTO"]="0"
        self.assertEqual(self.contexto("¿Por qué llueve? Responde en una frase.")["turnos"],1)
