import os
import unittest
from unittest.mock import patch
from nucleo import Gestor, detectar, Cancelado, Saturado
from residencia21 import MODELOS
from rendimiento import reducir_carga
from medir_v11 import validar
from monitor import registro
import medir_v24

class Sesion(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{},clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.t=200
        self.enviados=[]
        def http(p,c):
            self.enviados.append(p["options"]["num_thread"])
            yield dict(done=True,message=dict(content="Bien"))
        self.g=Gestor(http,reloj=lambda:self.t,iniciar=False,optimizado=True,estable=True)
        self.situacion()
    def situacion(self,temp=65,cpu=40,**extra):
        self.g.actualizar(detectar(temperatura=temp,cpu=cpu,ram=60,vision_fresca=True,**extra))
    def chat(self,i=0,**datos):
        t=self.g.submit(MODELOS[i],datos)
        self.g.paso()
        t.futuro.result()
        return self.enviados[-1]
    def test_normal(self):
        for cpu in (35,80,40,90,25):
            self.situacion(cpu=cpu)
            self.assertEqual(self.chat(),2)
        self.assertFalse(self.g.historial[-1]["cambio_hilos"])
    def test_racha(self):
        self.chat()
        self.situacion(81)
        self.assertEqual(self.chat(),1)
        self.situacion()
        self.t+=5
        self.situacion()
        for _ in range(3):
            self.t+=30
            self.assertEqual(self.chat(),1)
        self.t+=45
        self.assertEqual(self.chat(),2)
    def test_independencia(self):
        self.chat(options={"num_thread":1})
        self.assertEqual(self.chat(1),2)
    def test_cancelacion(self):
        self.chat()
        self.situacion(76)
        t=self.g.submit(MODELOS[0],{})
        def cancelar(_):
            self.g.cancelar()
            return True
        with patch.object(t.cancel,"wait",side_effect=cancelar):
            self.g.paso()
        self.assertIsInstance(t.futuro.exception(),Cancelado)
        self.assertEqual(self.enviados,[2])
    def test_pico_transitorio(self):
        self.chat()
        self.situacion(76)
        t=self.g.submit(MODELOS[0],{})
        def recuperar(_):
            self.situacion()
            self.t+=4
            self.situacion()
            return False
        with patch.object(t.cancel,"wait",side_effect=recuperar):
            self.g.paso()
        self.assertEqual(self.enviados,[2,2])
    def test_presion_persistente(self):
        self.chat()
        self.situacion(76)
        t=self.g.submit(MODELOS[0],{})
        with patch.object(t.cancel,"wait",return_value=False) as espera:self.g.paso()
        self.assertEqual(espera.call_count,24)
        self.assertEqual(self.enviados,[2,1])
    def test_parada(self):
        self.situacion(85)
        with self.assertRaises(Saturado):self.chat()
    def test_movimiento(self):
        self.situacion(movimiento=True)
        self.assertEqual(self.chat(),1)
    def test_latido(self):
        self.g.bloqueo_fondo="retraso de planificación"
        self.assertEqual(self.chat(),1)
    def test_monitor(self):
        self.chat()
        datos=registro(dict(ia=self.g.estado()),1,None)
        self.assertEqual(datos["ia_perfil_hilos"],"estable")
    def test_ligero(self):
        self.assertTrue(reducir_carga("auto",60,50,True))
        self.assertFalse(reducir_carga("0",60,50,True))
    def test_diagnostico(self):
        filas=[dict(ia_eventos='[{"id":2,"estado":"ok","prioridad":10,"cambio_hilos":true,"carga_ms":2300}]')]
        with patch("builtins.print"):
            self.assertEqual(len(medir_v24.diagnostico(filas*2)),1)
    def test_aviso(self):
        with self.assertRaisesRegex(SystemExit,"Activar"):validar(dict(simulacion=True,activo=False))
        with self.assertRaisesRegex(SystemExit,"emergencia"):validar(dict(simulacion=True,activo=False,emergencia=True))
        with self.assertRaisesRegex(SystemExit,"simulación"):validar(dict(simulacion=False,activo=True))
