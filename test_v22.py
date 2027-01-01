import os,unittest
from unittest.mock import patch
import test_v21
from nucleo import Saturado,Cancelado
from residencia21 import MODELOS,Reserva
from dialogo import ruta,preparar
from contexto import Contexto
from voz_progresiva import pausa_natural,Turno
from rendimiento import foco_texto
from monitor import registro
import medir_v22 as m

class Inicio(unittest.TestCase):
    setUp=test_v21.Plan.setUp
    avanzar=test_v21.Plan.avanzar
    resident=test_v21.Plan.resident
    def iniciar(self):
        self.r=Reserva(self.g,lambda:self.t,lambda:self.local,perfil="natural")
        self.resident(*MODELOS)
    def test_prefijo(self):
        self.iniciar()
        self.avanzar(12)
        self.g.chat.assert_called_once()
        modelo,p=self.g.chat.call_args.args
        self.assertEqual(modelo,MODELOS[0])
        self.assertEqual(p["messages"][0],preparar(Contexto(),"¿Por qué llueve? Responde en una frase.","natural")[1]["messages"][0])
        self.assertEqual(p["options"]["num_predict"],1)
        self.assertTrue(self.r.informe()["listo"])
    def test_ausencia(self):
        self.iniciar()
        self.resident(*MODELOS[:2])
        self.local.pop(MODELOS[2])
        self.avanzar()
        self.g.chat.assert_not_called()
        self.assertIn("no instalado",self.r.informe()["motivo"])
    def test_cpu(self):
        self.iniciar()
        self.g.s.cpu=95
        self.avanzar()
        self.assertIn("CPU",self.r.informe()["motivo"])
        self.g.chat.assert_not_called()
    def test_vision(self):
        self.iniciar()
        self.g.s.vision_fresca=False
        self.avanzar()
        self.assertIn("visión",self.r.informe()["motivo"])
    def test_cancelacion(self):
        self.iniciar()
        self.g.chat.side_effect=Cancelado()
        self.avanzar(100)
        self.assertEqual(self.g.chat.call_count,3)
        self.assertFalse(self.r.informe()["listo"])
    def test_ps(self):
        self.iniciar()
        self.avanzar()
        self.t+=13
        self.assertFalse(self.r.informe()["listo"])
    def test_desactivado(self):
        os.environ["BB8_PREFIJO"]="0"
        self.iniciar()
        self.avanzar()
        self.g.chat.assert_not_called()
        self.assertEqual(self.r.informe()["prefijo"],"omitido")
    def test_gestor(self):
        self.iniciar()
        self.avanzar()
        a=self.g.chat.call_args
        t=self.g.submit(*a.args,prioridad=30,contexto=a.kwargs["contexto"])
        self.g.paso()
        t.futuro.result()
        self.assertEqual(self.payload[0]["options"]["num_predict"],1)
        self.assertIsNone(self.g.historial[-1]["tokens_s"])
    def test_desalojo(self):
        self.iniciar()
        self.avanzar()
        a=self.g.chat.call_args
        t=self.g.submit(*a.args,prioridad=30,contexto=a.kwargs["contexto"])
        self.resident(MODELOS[0])
        self.g.paso()
        with self.assertRaises(Saturado):t.futuro.result()
    def test_prioridad(self):
        self.iniciar()
        self.avanzar()
        a=self.g.chat.call_args
        t=self.g.submit(*a.args,prioridad=30,contexto=a.kwargs["contexto"])
        self.assertTrue(foco_texto(t,True,False,False,True))
        self.assertFalse(foco_texto(t,True,True,False,True))
        self.assertFalse(foco_texto(t,False,False,False,True))
    def test_telemetria(self):
        self.iniciar()
        self.avanzar()
        self.assertTrue(registro(dict(ia={},arranque=self.r.informe()),1,1)["arranque_listo"])

class Medicion(unittest.TestCase):
    def test_rutas(self):
        for modelo,p in m.PRUEBA:self.assertEqual(ruta(p,"natural")[0],modelo)
    def test_no_fisico(self):
        with patch.object(m,"pedir",return_value=dict(simulacion=False,activo=True)):
            with self.assertRaises(SystemExit):m.esperar(0)
    def test_plazo(self):
        with patch.object(m,"pedir",return_value=dict(simulacion=True,activo=True,version="2.2")),patch.object(m.time,"monotonic",side_effect=[0,181]):
            with self.assertRaises(SystemExit):m.esperar()
    def test_pausa(self):
        s="El viento mueve las aspas del molino, estas transmiten la fuerza."
        bloques=[]
        t=Turno(lambda x,*_:bloques.append(x) or True,lambda:False)
        for x in s:t.fragmento(x)
        t.cerrar(s)
        self.assertEqual(len(bloques),2)
        self.assertEqual(" ".join(bloques),s)
        self.assertFalse(pausa_natural("La medida de la pieza es de 3,14 metros cuadrados"))
