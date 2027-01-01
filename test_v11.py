import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from adaptativo import PoliticaVision
from nucleo import Gestor,detectar,Cancelado
from rendimiento import Costes,foco_texto,margen_precarga
from monitor import registro
from medir_v11 import fila_ia
from seguridad import Seguridad

class Reparto(unittest.TestCase):
    def setUp(self):
        self.t=10.
        self.p=PoliticaVision(lambda:self.t)
        self.job=SimpleNamespace(prioridad=10,modelo="qwen2.5:1.5b")
        self.p.iniciar()
        self.t+=.1
        self.p.terminar(10)

    def test_foco(self):
        self.assertTrue(foco_texto(self.job,True,False,False,True))
        self.assertFalse(self.p.decidir(0,foco=True).ejecutar)
        self.assertEqual(self.p.estado()["perfil"],"foco texto")
        self.assertEqual(self.p.estado()["jpeg_hz_objetivo"],4)

    def test_prioridades(self):
        for args in [(False,False,False,True),(True,True,False,True),(True,False,True,True),(True,False,False,False)]:
            self.assertFalse(foco_texto(self.job,*args))
        self.assertFalse(foco_texto(self.job,True,False,False,True,False))
        self.t+=.03
        self.assertTrue(self.p.decidir(6,foco=True).ejecutar)
        self.assertTrue(self.p.decidir(0,prioridad=True,foco=True).ejecutar)

    def test_vision_caducada(self):
        s=Seguridad(lambda _:True,lambda:self.t)
        s.actualizar_vision(10,False)
        self.t=11
        self.assertFalse(s.orden("F"))
        self.assertTrue(self.p.decidir(0,foco=True).ejecutar)

    def test_costes(self):
        c=Costes()
        self.assertEqual(c.medir("yolo",lambda:5),5)
        with self.assertRaises(ValueError):
            c.medir("yolo",lambda:int("a"))
        f=registro({"rendimiento":c.estado(1)},0,None)
        self.assertEqual(f["rend_yolo_n"],2)
        self.assertEqual(f["rend_cache_voz"],1)
        self.assertGreaterEqual(f["rend_yolo_wall_ms"],0)

class Calentar(unittest.TestCase):
    def setUp(self):
        self.payload=[]
        def transporte(p,_):
            self.payload.append(p)
            yield {"done":True,"message":{"content":"Hola"}}
        self.g=Gestor(transporte,iniciar=False)
        self.g.actualizar(detectar(cpu=40,ram=30,temperatura=65,vision_fresca=True))
        self.g.ps_error=None
        self.modelo="qwen2.5:1.5b"

    def test_margen(self):
        self.assertTrue(margen_precarga(self.g.s,40))
        self.assertFalse(margen_precarga(self.g.s,65))
        self.assertFalse(margen_precarga(detectar(cpu=40,ram=30,vision_fresca=True),40))

    def test_ttl(self):
        t=self.g.submit(self.modelo,{},prioridad=30,contexto={"precarga":True})
        self.g.paso()
        self.assertEqual(t.futuro.result(),"Hola")
        self.assertEqual(self.payload[0]["keep_alive"],self.g.ttl_texto)
        self.assertEqual(self.payload[0]["options"]["num_thread"],min(self.g.hilos_max,self.g.hilos_texto))

    def test_cancelar_cola(self):
        t=self.g.submit(self.modelo,{},prioridad=30,contexto={"precarga":True})
        self.g.submit(self.modelo,{})
        self.g.paso();self.g.paso()
        with self.assertRaises(Cancelado):t.futuro.result()

    def test_no_desplazar_otro_modelo(self):
        t=self.g.submit(self.modelo,{},prioridad=30,contexto={"precarga":True})
        self.g.residentes=[{"modelo":"otro"}]
        self.g.paso()
        self.assertTrue(t.futuro.exception())
        self.assertFalse(self.payload)

    def test_correlacion(self):
        a={"ia":{"inferencias":[{"id":1,"prioridad":30,"estado":"ok"}]}}
        b={"ia":{"inferencias":a["ia"]["inferencias"]+[{"id":2,"prioridad":10,"estado":"ok"}]}}
        self.assertEqual(fila_ia(a,b)["id"],2)
        b["ia"]["inferencias"].append({"id":3,"prioridad":10,"estado":"ok"})
        self.assertFalse(fila_ia(a,b))
