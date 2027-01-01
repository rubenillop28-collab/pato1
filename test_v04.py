import csv
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple
from types import SimpleNamespace
from adaptativo import PoliticaVision
from nucleo import Gestor, detectar
from monitor import registro,resumen
from telemetria import Procesos,RegistroContinuo,exportar
from seguridad import Seguridad

class Reloj:
    t=10.
    def __call__(self): return self.t

class NuevasPoliticas(unittest.TestCase):
    def setUp(self):
        self.r=Reloj();self.p=PoliticaVision(self.r)
    def test_deadline_anticipa_inferencia(self):
        self.p.presion=True
        self.p.iniciar()
        self.r.t=10.30
        self.p.terminar(10.)
        self.r.t=10.41
        self.assertTrue(self.p.decidir(0).ejecutar)
        self.assertEqual(self.p.estado()["renovaciones_urgentes"],1)
    def test_fallo_reintenta_sin_renovar_vision(self):
        self.p.iniciar();self.r.t=11
        self.p.terminar(10.,False)
        self.assertTrue(self.p.decidir(0).ejecutar)
        self.assertIsNone(self.p.captura_analizada)
    def test_prioridad_movimiento_con_presion(self):
        self.p.presion=True;self.p.iniciar()
        self.r.t=10.35;self.p.terminar(10.)
        self.r.t=10.38
        self.assertEqual(self.p.decidir(0,prioridad=True).perfil,"prioridad")
        self.assertTrue(self.p.decidir(0,prioridad=True).ejecutar)
    def test_conversacion_no_es_movimiento(self):
        self.assertEqual(self.p.decidir(0,conversacion=True).perfil,"conversacion")
        self.assertEqual(self.p.decidir(5,conversacion=True).perfil,"escena cambiante")
    def test_caducidad_no_cambia(self):
        s=Seguridad(lambda x:True,self.r)
        s.actualizar_vision(10.,False)
        self.r.t=10.81
        self.assertFalse(s.orden("F"))
    def test_config_umbrales(self):
        with patch.dict(os.environ,{"BB8_CPU_ALTA":"60","BB8_CPU_BAJA":"65"}):
            with self.assertRaises(ValueError): PoliticaVision(self.r)

class Hilos(unittest.TestCase):
    def test_presupuesto_por_tarea(self):
        enviados=[]
        def fake(p,c):
            enviados.append(p);yield {"done":True,"eval_count":2,"eval_duration":1000000000}
        with patch.dict(os.environ,{"BB8_OLLAMA_HILOS":"2","BB8_OLLAMA_HILOS_COMPARTIDOS":"1"}):
            g=Gestor(fake,iniciar=False)
        g.actualizar(detectar(vision_fresca=True))
        g.submit("qwen",{"options":{"num_thread":12}});g.paso()
        g.actualizar(detectar(cpu=10))
        g.submit("qwen",{});g.paso()
        self.assertEqual([x["options"]["num_thread"] for x in enviados],[1,2])
        estado=g.estado()
        self.assertEqual(estado["totales"],{"ok":2})
        self.assertEqual([i["id"] for i in estado["inferencias"]],[1,2])
        self.assertIsNone(estado["hilos_activos"])
    def test_error_contado_una_vez(self):
        g=Gestor(lambda p,c:iter([]),iniciar=False)
        t=g.submit("a",{});g.paso()
        with self.assertRaises(RuntimeError):t.futuro.result()
        self.assertEqual(g.estado()["totales"],{"error":1})
        self.assertEqual(g.estado()["inferencias"][-1]["error_tipo"],"RuntimeError")
    def test_cancel_contado_una_vez(self):
        g=Gestor(iniciar=False)
        g.submit("a",{});g.cancelar();g.paso()
        self.assertEqual(g.estado()["totales"],{"cancelado":1})

class Telemetria(unittest.TestCase):
    def test_procesos_normalizados_y_primer_dato(self):
        p=Procesos(); p.ncpu=4; p.reloj=Reloj()
        def info(pid,nombre,total):
            return SimpleNamespace(info={"pid":pid,"name":nombre,"create_time":1,
                "cpu_times":SimpleNamespace(user=total,system=0),"memory_info":SimpleNamespace(rss=2**20)})
        p.psutil=SimpleNamespace(Process=lambda pid:SimpleNamespace(children=lambda **kw:[]),
            process_iter=lambda *a,**kw:[info(p.pid,"python",p.reloj.t),info(p.pid+1,"ollama",2*p.reloj.t)],
            Error=RuntimeError)
        p.muestrear()
        self.assertIsNone(p.estado()["cpu_robot"])
        p.reloj.t+=1;p.muestrear()
        self.assertEqual(p.estado()["cpu_robot"],25)
        self.assertEqual(p.estado()["cpu_ollama"],50)
        self.assertEqual(p.estado()["rss_robot_mb"],1)
    def test_rotacion_exportacion_ultima_sesion_y_privacidad(self):
        with tempfile.TemporaryDirectory() as d:
            r=RegistroContinuo(d,max_bytes=1800,copias=3)
            r.escribir({"cpu":1,"texto":"secreto"},0);r.cerrar()
            r=RegistroContinuo(d,max_bytes=1800,copias=3)
            for i in range(3):r.escribir({"cpu":82,"version":"0.4","chat":"secreto"},i)
            r.cerrar()
            rutas=list(Path(d).glob("*.jsonl*"))
            self.assertGreater(len(rutas),1)
            self.assertLessEqual(len(rutas),4)
            self.assertNotIn("secreto","".join(f.read_text() for f in rutas))
            salida=Path(d)/"out.csv"
            self.assertEqual(exportar(d,salida),3)
            with salida.open() as f: filas=list(csv.DictReader(f))
            self.assertEqual([int(f["cpu"]) for f in filas],[82]*3)
            with self.assertRaises(FileExistsError):exportar(d,salida)
    def test_medicion_no_confunde_cero_ausente(self):
        f=registro({"ia":{"totales":{}}},0,None)
        self.assertIsNone(f["latencia_http_ms"])
        self.assertEqual(f["ia_ok"],0)
        self.assertIsNone(f["cpu_ollama"])
    def test_racha_y_contadores(self):
        f=[{"segundo":0,"cpu":90,"ia_ok":1},{"segundo":1,"cpu":91,"ia_ok":2},
           {"segundo":5,"cpu":92,"ia_ok":4}]
        r=resumen(f)
        self.assertEqual(r["cpu_ge_90"]["racha_muestras"],2)
        self.assertEqual(r["ia_ok_delta"],3)

if __name__=="__main__":unittest.main()
