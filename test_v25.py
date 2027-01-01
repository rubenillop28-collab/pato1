import os,unittest
from unittest.mock import patch
from control25 import zonas,Inicio,Recuperacion
from adaptativo import PoliticaVision
from nucleo import Gestor,detectar
from residencia21 import MODELOS
from monitor import registro,CAMPOS
from seguridad import Seguridad
import medir_v25

class Zonas(unittest.TestCase):
    def test_local(self):
        self.assertGreaterEqual(zonas([0]*15+[18])[0],4)
    def test_ruido(self):
        self.assertLess(zonas([5]*16)[0],4)
    def test_general(self):
        self.assertGreaterEqual(zonas([7]*16)[0],4)
    def test_invalida(self):
        for v in ([],[float("nan")]*16,[-1]*16):
            self.assertIsNone(zonas(v)[0])
    def test_prioridades(self):
        a=Inicio()
        args=[True,True,False,False,False,2,True]
        self.assertTrue(a.reducir(*args))
        for i in range(7):
            b=args.copy()
            b[i]=12 if i==5 else not b[i]
            self.assertFalse(a.reducir(*b))
    def test_urgencia(self):
        p=PoliticaVision(lambda:10)
        p.ultimo_inicio=9.95
        p.ultimo_fin=9.99
        p.captura_analizada=9.25
        p.coste=.2
        self.assertTrue(p.decidir(2,tranquila=True).ejecutar)
    def test_emergencia(self):
        p=PoliticaVision()
        self.assertEqual(p.decidir(1,emergencia=True,tranquila=True).perfil,"prioridad")
    def test_bloqueo(self):
        s=Seguridad(lambda _:True,reloj=lambda:10)
        s.activo=True
        s.actualizar_vision(10,True)
        self.assertFalse(s.orden("F"))
    def test_inicio(self):
        a=Inicio(lambda:0)
        self.assertFalse(a.voz(False))
        self.assertTrue(a.voz(True))
    def test_plazo(self):
        a=Inicio(lambda:0)
        a.reloj=lambda:71
        self.assertTrue(a.voz(False))
    def test_csv(self):
        r=registro(dict(control25=Inicio().estado(),procesos=dict(cpu_ollama_pid='{}')),0,None)
        self.assertEqual(r["fase25"],"modelos")
        self.assertEqual(r["cpu_ollama_pid"],'{}')
        self.assertTrue(set(r)<=set(CAMPOS))
    def test_medidor(self):
        estado=dict(simulacion=True,activo=True,version="2.5",arranque={"listo":True})
        with patch.object(medir_v25,"pedir",side_effect=[dict(estado,control25=dict(fase=x)) for x in ("voz","normal")]),patch.object(medir_v25.time,"sleep") as pausa,patch("builtins.print"):
            medir_v25.esperar()
            pausa.assert_called_once()

class Hilos(unittest.TestCase):
    def setUp(self):
        self.t=0
        self.r=Recuperacion()
        self.s=detectar(vision_fresca=True,temperatura=65,ram=60)
        self.r.observar(self.s,42,0,"")
    def test_espera(self):
        self.assertFalse(self.r.permitir("a",4))
        self.assertTrue(self.r.permitir("a",5))
    def test_independencia(self):
        self.r.promover("a",5)
        self.assertFalse(self.r.permitir("a",94))
        self.assertTrue(self.r.permitir("b",6))
        self.assertTrue(self.r.permitir("a",95))
    def test_calor(self):
        self.s.temperatura=74
        self.r.observar(self.s,42,5,"")
        self.assertFalse(self.r.permitir("a",6))
    def test_presion(self):
        self.r.observar(self.s,82,6,"")
        self.assertFalse(self.r.permitir("a",7))
    def test_real_gestor(self):
        with patch.dict(os.environ,{},clear=True):
            g=Gestor(lambda p,c:iter([dict(done=True,message=dict(content="ok"))]),reloj=lambda:self.t,iniciar=False,optimizado=True,estable=True,recuperar=True)
            for t,temp,n in [(0,76,1),(1,65,1),(5,65,1),(7,65,2)]:
                self.t=t
                g.actualizar(detectar(cpu=40,ram=61,temperatura=temp,vision_fresca=True))
                trabajo=g.submit(MODELOS[0],{})
                g.paso()
                trabajo.futuro.result()
                self.assertEqual(g.historial[-1]["hilos"],n)
