import os, threading, time, unittest, io
from email.message import Message
from unittest.mock import patch
import test_v21
import medir_v23 as medir
from margen23 import Margen, Termica, GIB
from residencia21 import MODELOS,Reserva
from nucleo import detectar,Cancelado
from monitor import registro,CAMPOS
from contexto import Contexto
from dialogo import preparar,directa,ruta
from voz_progresiva import Turno

class Pulso(unittest.TestCase):
    def setUp(self):
        self.t=5
        self.m=Margen(lambda:self.t)
    def normal(self,cpu=40,ram=4,temp=55):
        self.m.registrar(self.t,self.t)
        return self.m.evaluar(cpu,ram*GIB,temp)
    def test_sin_sonda(self):
        self.assertIn("sonda",self.m.evaluar(40,5*GIB,50))
    def test_ausencia(self):
        self.assertFalse(self.normal())
        self.t+=.3
        self.test_sin_sonda()
    def test_periodo(self):
        self.assertAlmostEqual(self.m.registrar(3,3.126),3.15)
        self.assertEqual(self.m.estado()["omitidos"],2)
    def test_ventana(self):
        for i in range(250):self.m.registrar(i,i+.001)
        self.assertEqual(len(self.m.muestras),200)
        self.assertEqual(self.m.estado()["p95_ms"],1)
    def test_ram(self):
        self.assertIn("GiB",self.normal(ram=2.9))
        self.t+=4
        self.assertTrue(self.normal(ram=3.1))
        self.assertFalse(self.normal())
    def test_retraso(self):
        for _ in range(3):self.m.registrar(4.98,5)
        self.assertIn("retraso",self.normal())
        self.t+=6
        self.assertFalse(self.normal())
    def test_temperatura(self):
        self.assertTrue(self.normal(temp=74))
        self.t+=4
        self.assertTrue(self.normal(temp=71))
        self.assertFalse(self.normal())
    def test_cpu(self):
        self.assertTrue(self.normal(cpu=85))
        self.t+=4
        self.assertTrue(self.normal(cpu=75))
        self.assertFalse(self.normal())
    def test_termica(self):
        h=Termica()
        for instante,temp,esperado in [(0,65,False),(1,76,True),(2,66,True),(4,73,True),(5,65,True),(8,65,False)]:
            h.actualizar(detectar(temperatura=temp),48,instante,85)
            self.assertEqual(h.reducido,esperado)
    def test_hilo(self):
        fin=threading.Event()
        th=threading.Thread(target=self.m.ejecutar,args=(fin,))
        th.start()
        try:
            for i in range(100):
                if self.m.estado()["muestras"]:break
                time.sleep(.01)
            self.assertTrue(self.m.estado()["muestras"])
        finally:fin.set();th.join(1)
        self.assertFalse(th.is_alive())
    def test_registro(self):
        self.normal()
        fila=registro(dict(margen_local=self.m.estado(),ia={},arranque=dict(prefijo3="completado")),1,None)
        self.assertEqual(fila["arranque_prefijo3"],"completado")
        self.assertEqual(fila["local_periodo_ms"],50)
        self.assertTrue(set(fila)<=set(CAMPOS))

class Doble(unittest.TestCase):
    avanzar=test_v21.Plan.avanzar
    resident=test_v21.Plan.resident
    def setUp(self):
        test_v21.Plan.setUp(self)
        self.r=Reserva(self.g,lambda:self.t,lambda:self.local,"natural",True)
        self.resident(*MODELOS)
    def test_orden(self):
        self.avanzar()
        self.assertFalse(self.r.informe()["listo"])
        self.avanzar(7)
        self.assertTrue(self.r.informe()["listo"])
        self.assertEqual([x.args[0] for x in self.g.chat.call_args_list],list(MODELOS[:2]))
    def test_procesa_3b(self):
        self.avanzar(8)
        x=self.g.chat.call_args
        t=self.g.submit(*x.args,prioridad=30,contexto=x.kwargs["contexto"])
        self.g.paso()
        t.futuro.result()
        self.assertEqual(self.payload[-1]["model"],MODELOS[1])
        self.assertEqual(self.payload[-1]["options"]["num_predict"],1)
    def test_no_repite_primero(self):
        self.g.chat.side_effect=["",Cancelado(),""]
        self.avanzar(24)
        self.assertEqual([x.args[0] for x in self.g.chat.call_args_list],[MODELOS[0],MODELOS[1],MODELOS[1]])
    def test_expulsion(self):
        self.avanzar(8)
        self.resident(MODELOS[0],MODELOS[2])
        self.avanzar(1)
        self.assertFalse(self.r.informe()["listo"])
        self.assertEqual(self.r.segundo,"pendiente")
    def test_ram_real(self):
        for i in range(4):self.r.paso(2*GIB,16*GIB,True)
        self.g.chat.assert_not_called()
    def test_presupuesto(self):
        self.g.bloqueo_fondo="CPU sostenida"
        self.assertFalse(self.g.permitido(30,True))
        self.assertTrue(self.g.permitido(10))
    def test_cambio_hilos(self):
        for temp in (65,76):
            self.g.actualizar(detectar(cpu=40,ram=60,temperatura=temp,vision_fresca=True))
            self.g.submit(MODELOS[0],{})
            self.g.paso()
        self.assertTrue(self.g.historial[-1]["cambio_hilos"])
        self.assertEqual(self.g.historial[-1]["hilos"],1)
    def test_emergencia(self):
        self.g.actualizar(detectar(cpu=40,ram=60,temperatura=65,vision_fresca=True,emergencia=True))
        self.avanzar(10)
        self.g.chat.assert_not_called()

class Conversacion(unittest.TestCase):
    def test_independiente(self):
        c=Contexto(True)
        c.guardar("¿Qué es una polea?","Respuesta previa")
        modelo,p,m=preparar(c,medir.PRUEBA[1][1],"natural")
        self.assertEqual(modelo,MODELOS[1])
        self.assertEqual(m["turnos"],0)
        self.assertEqual(len(c.historial),1)
    def test_recuerdo(self):
        c=Contexto(True)
        c.guardar("Mi robot es verde","De acuerdo")
        self.assertIn("verde",str(preparar(c,"Explica en detalle cómo funciona un robot como el mío","natural")))
    def test_compacto(self):
        def sistema():return preparar(Contexto(True),"Hola","natural")[1]["messages"][0]["content"]
        with patch.dict(os.environ,{"BB8_COMPACTO":"0"}):largo=sistema()
        self.assertLess(len(sistema()),len(largo))
    def test_conversion(self):
        self.assertEqual(directa("Convierte 4 kilómetros a metros","natural"),"4000 metros.")
        self.assertIsNone(directa("Convierte 4 kilómetros a gramos","natural"))
        self.assertIsNone(directa("Pasa 4 horas a minutos y avanza","natural"))
    def test_voz(self):
        s="Este motor mueve las ruedas, además permite girar."
        bloques=[]
        t=Turno(lambda x,*_:bloques.append(x) or True,lambda:False)
        for x in s:t.fragmento(x)
        t.cerrar(s)
        self.assertEqual(len(bloques),2)
        self.assertEqual(" ".join(bloques),s)
    def test_camara(self):
        for contenido,ok in [(b'\xff\xd8imagen',1),(b'fallo',0)]:
            r=io.BytesIO(contenido)
            r.headers=Message()
            r.headers["Content-Type"]="image/jpeg"
            fin=threading.Event()
            n=dict(ok=0,error=0)
            with patch.object(medir,"urlopen",return_value=r),patch.object(fin,"wait",side_effect=lambda _:fin.set()):
                medir.muestrear_camara(fin,n)
            self.assertEqual(n["ok"],ok)
            self.assertEqual(n["error"],1-ok)
    def test_filtro(self):
        datos=[dict(ia_eventos='[{"id":1,"prioridad":30},{"id":2,"prioridad":10}]')]
        with patch("builtins.print"):
            self.assertEqual(list(medir.diagnostico(datos)),[2])
