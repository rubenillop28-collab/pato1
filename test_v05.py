import csv
import io
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from inferencia import seleccionar,transporte_chat,PeticionInterrumpida,PlazoAgotado,TiempoSinDatos
from nucleo import Gestor,detectar,Cancelado
from telemetria import Procesos,RegistroContinuo,sesiones,csv_bytes,exportar
from monitor import resumen

class Politica(unittest.TestCase):
    def test_selectores(self):
        for frase in ("¿Por qué llueve?","Explícame cómo funciona un motor","Compara una CPU y una GPU","Calcula 3+4"):
            self.assertEqual(seleccionar(frase)[0],"qwen2.5:3b")
        self.assertEqual(seleccionar("Buenos días")[0],"qwen2.5:1.5b")
    def test_presupuesto_por_modelo(self):
        with patch.dict(os.environ,{"BB8_OLLAMA_HILOS":"2","BB8_OLLAMA_HILOS_TEXTO":"2","BB8_OLLAMA_HILOS_VISUAL":"2","BB8_OLLAMA_HILOS_COMPARTIDOS":"1"}):
            g=Gestor(iniciar=False)
        g.actualizar(detectar(cpu=40,vision_fresca=True,peticion=True))
        self.assertEqual(g.elegir_hilos(10,modelo="qwen2.5:1.5b"),2)
        self.assertEqual(g.elegir_hilos(10,modelo="qwen3-vl:2b-instruct"),2)
        self.assertEqual(g.elegir_hilos(30,modelo="qwen3-vl:2b-instruct"),1)
        g.actualizar(detectar(cpu=95,vision_fresca=True))
        self.assertEqual(g.elegir_hilos(10,modelo="qwen2.5:3b"),1)
    def test_movimiento_prioritario(self):
        g=Gestor(iniciar=False)
        g.actualizar(detectar(cpu=20,movimiento=True,vision_fresca=True))
        self.assertEqual(g.elegir_hilos(10,modelo="qwen2.5:1.5b"),g.hilos_compartidos)
    def test_ttl_y_tiempos(self):
        class R:
            t=10.
            def __call__(self):return self.t
        r=R();payloads=[]
        def fake(p,c):
            payloads.append(p);r.t+=.2
            yield {"message":{"content":""}}
            r.t+=.3
            yield {"message":{"content":"hola"}}
            r.t+=.5
            yield {"done":True,"prompt_eval_count":22,"prompt_eval_duration":300000000,"eval_duration":500000000,"eval_count":2}
        g=Gestor(fake,reloj=r,iniciar=False)
        t=g.submit("qwen2.5:1.5b",{});g.paso()
        self.assertEqual(t.futuro.result(),"hola")
        self.assertEqual(payloads[0]["keep_alive"],g.ttl_texto)
        i=g.historial[-1]
        self.assertEqual(i["primer_fragmento_ms"],200)
        self.assertEqual(i["primer_texto_ms"],500)
        self.assertEqual(i["prompt_tokens"],22)
        self.assertEqual(i["prompt_ms"],300)
    def test_plazo_diferente_de_cancelacion(self):
        class R:
            t=10.
            def __call__(self):return self.t
        r=R()
        g=Gestor(lambda p,c:iter([]),reloj=r,iniciar=False)
        t=g.submit("qwen",{},timeout=1);r.t=12;g.paso()
        with self.assertRaises(PlazoAgotado):t.futuro.result()
        self.assertEqual(g.historial[-1]["error_tipo"],"PlazoAgotado")
        self.assertEqual(g.historial[-1]["estado"],"error")
    def test_fondo_no_se_cancela_por_un_pico(self):
        class R:
            t=10.
            def __call__(self):return self.t
        r=R();g=Gestor(reloj=r,iniciar=False)
        g.actualizar(detectar(cpu=30,vision_fresca=True))
        t=g.submit("x",{},30);g.actual=t
        g.actualizar(detectar(cpu=98,vision_fresca=True))
        self.assertFalse(t.cancel.is_set())
        for _ in range(25):
            r.t+=.2;g.actualizar(detectar(cpu=98,vision_fresca=True))
        self.assertTrue(t.cancel.is_set())

class Red(unittest.TestCase):
    def setUp(self):
        self.recibido=threading.Event()
        self.liberar=threading.Event()
        self.modo="normal"
        parent=self
        class H(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                parent.recibido.set()
                if parent.modo=="cabecera":parent.liberar.wait(5)
                try:
                    self.send_response(200);self.send_header("Content-Type","application/x-ndjson");self.end_headers()
                    if parent.modo=="linea":
                        self.wfile.write(b'{"message":');self.wfile.flush();parent.liberar.wait(5)
                    else:
                        self.wfile.write(b'{"message":{"content":"hola"}}\n{"done":true}\n')
                        self.wfile.flush()
                except OSError:pass
        self.s=ThreadingHTTPServer(("127.0.0.1",0),H)
        self.h=threading.Thread(target=self.s.serve_forever,kwargs={"poll_interval":.05},daemon=True);self.h.start()
    def tearDown(self):
        self.liberar.set();self.s.shutdown();self.s.server_close();self.h.join()
    def test_stream_real_local(self):
        self.assertEqual(list(transporte_chat({},lambda:False,port=self.s.server_port))[-1]["done"],True)
    def comprobar_cancel(self,modo):
        self.modo=modo
        cancel=threading.Event();errores=[]
        def leer():
            try:list(transporte_chat({},cancel.is_set,port=self.s.server_port))
            except Exception as e:errores.append(e)
        h=threading.Thread(target=leer,daemon=True);h.start()
        self.assertTrue(self.recibido.wait(1));time.sleep(.12)
        cancel.set();h.join(1)
        self.assertFalse(h.is_alive())
        self.assertIsInstance(errores[0],PeticionInterrumpida)
    def test_cancelacion_sin_cabecera(self):self.comprobar_cancel("cabecera")
    def test_cancelacion_linea_incompleta(self):self.comprobar_cancel("linea")
    def test_espera_sin_datos(self):
        self.modo="cabecera"
        with self.assertRaises(TiempoSinDatos):
            list(transporte_chat({},lambda:False,port=self.s.server_port,espera=1))

class Exportacion(unittest.TestCase):
    def test_sesiones_y_eventos_fuera_de_orden(self):
        with tempfile.TemporaryDirectory() as d:
            r=RegistroContinuo(d);id1=r.sesion
            r.escribir({"version":"0.5","ia":{"inferencias":[{"id":2,"estado":"ok","mensaje":"privado"}]}},0)
            r.escribir({"version":"0.5","ia":{"inferencias":[{"id":2,"estado":"ok"},{"id":1,"estado":"error"}]}},1)
            r.cerrar()
            r=RegistroContinuo(d);r.escribir({"version":"0.5"},0);id2=r.sesion;r.cerrar()
            self.assertEqual([x["id"] for x in sesiones(d)],[id2,id1])
            data,id=csv_bytes(d,id1);self.assertEqual(id,id1)
            self.assertNotIn(b"privado",data)
            filas=list(csv.DictReader(io.StringIO(data.decode())))
            self.assertEqual([json.loads(f["ia_eventos"])[0]["id"] for f in filas],[2,1])
            self.assertEqual(len(list(csv.DictReader(io.StringIO(csv_bytes(d)[0].decode())))),1)
            with self.assertRaises(ValueError):csv_bytes(d,"no-existe")
    def test_runner_descendiente(self):
        p=Procesos();p.ncpu=4
        class R:
            t=10.
            def __call__(self):return self.t
        p.reloj=R()
        def info(pid,ppid,nombre,total):
            return SimpleNamespace(info={"pid":pid,"ppid":ppid,"name":nombre,"create_time":1,
                "cpu_times":SimpleNamespace(user=total,system=0),"memory_info":SimpleNamespace(rss=2**20)})
        p.psutil=SimpleNamespace(Process=lambda pid:SimpleNamespace(children=lambda **kw:[]),
            process_iter=lambda *a,**kw:[info(p.pid,0,"python",p.reloj.t),info(p.pid+1,0,"ollama",0),
                info(p.pid+2,p.pid+1,"runner",2*p.reloj.t)],Error=RuntimeError)
        p.muestrear();p.reloj.t+=1;p.muestrear()
        self.assertEqual(p.estado()["cpu_ollama"],50)
        self.assertEqual(p.estado()["procesos_ollama"],2)
    def test_frescura_actividad(self):
        filas=[{"situacion":"reposo"},{"situacion":"observando","perfil":"inicio"},{"situacion":"observando","vision_edad_ms":300}]
        self.assertEqual(resumen(filas)["vision_fresca_activa_pct"],100)

if __name__=="__main__":unittest.main()
