import threading, unittest
from nucleo import Gestor, detectar, Cancelado, Saturado
from seguridad import Seguridad

class Reloj:
    def __init__(self): self.t=100
    def __call__(self): return self.t

class TestGestor(unittest.TestCase):
    def setUp(self):
        self.payloads=[]
        def fake(payload, cancel):
            self.payloads.append(payload)
            yield {"message":{"content":"hola"}}
            yield {"done":True,"eval_count":10,"eval_duration":500000000,"load_duration":200000000}
        self.g=Gestor(fake,iniciar=False)
        self.g.actualizar(detectar(vision_fresca=True))
    def test_prioridad(self):
        b=self.g.submit("fondo",{},30)
        a=self.g.submit("plan",{},5)
        self.g.paso(); self.g.paso()
        self.assertEqual(self.payloads[0]["model"],"plan")
        self.assertEqual(a.futuro.result(),"hola")
        self.assertEqual(b.futuro.result(),"hola")
    def test_ttl_y_metricas(self):
        a=self.g.submit("chat",{},10); self.g.paso()
        self.assertEqual(self.payloads[0]["keep_alive"],"90s")
        self.assertTrue(self.payloads[0]["stream"])
        self.assertEqual(self.g.estado()["inferencias"][-1]["tokens_s"],20)
        self.assertEqual(self.g.estado()["inferencias"][-1]["carga_ms"],200)
    def test_fondo_descarga(self):
        self.g.submit("fondo",{},30); self.g.paso()
        self.assertEqual(self.payloads[0]["keep_alive"],0)
    def test_ram(self):
        self.g.actualizar(detectar(ram=self.g.ram_max))
        with self.assertRaises(Saturado): self.g.submit("x",{})
    def test_cpu(self):
        self.g.actualizar(detectar(cpu=99,vision_fresca=True))
        with self.assertRaises(Saturado): self.g.submit("x",{},30)
        self.g.submit("chat",{},10)
    def test_movimiento(self):
        self.g.actualizar(detectar(movimiento=True,vision_fresca=True))
        with self.assertRaises(Saturado): self.g.submit("x",{},30)
    def test_cancelacion(self):
        t=self.g.submit("x",{})
        self.g.cancelar(); self.g.paso()
        with self.assertRaises(Cancelado): t.futuro.result()
        self.assertEqual(self.payloads,[])
    def test_cancel_externo(self):
        e=threading.Event()
        t=self.g.submit("x",{},externo=e)
        e.set(); self.g.paso()
        with self.assertRaises(Cancelado): t.futuro.result()
    def test_preempcion(self):
        t=self.g.submit("fondo",{},30)
        self.g.actual=t
        self.g.submit("chat",{},10)
        self.assertTrue(t.cancel.is_set())
    def test_temperatura(self):
        self.g.actualizar(detectar(temperatura=99))
        with self.assertRaises(Saturado): self.g.submit("x",{})
    def test_cancel_durante_stream(self):
        e=threading.Event()
        def fake(payload, cancel):
            yield {"message":{"content":"parcial"}}
            e.set()
            yield {"done":True}
        g=Gestor(fake,iniciar=False)
        t=g.submit("x",{},externo=e)
        g.paso()
        with self.assertRaises(Cancelado): t.futuro.result()
        self.assertEqual(g.estado()["inferencias"][-1]["estado"],"cancelado")
    def test_stream_incompleto(self):
        g=Gestor(lambda p,c:iter([{"message":{"content":"parcial"}}]),iniciar=False)
        t=g.submit("x",{})
        g.paso()
        with self.assertRaises(RuntimeError): t.futuro.result()
    def test_contexto(self):
        self.assertEqual(detectar(emergencia=True,movimiento=True).modo,"emergencia")
        self.assertEqual(detectar(activo=False).modo,"reposo")

class TestSeguridad(unittest.TestCase):
    def setUp(self):
        self.r=Reloj(); self.ordenes=[]
        self.s=Seguridad(lambda x:self.ordenes.append(x) or True,self.r)
    def test_sin_vision(self):
        self.assertFalse(self.s.orden("F"))
        self.assertEqual(self.ordenes,["S"])
    def test_caducidad(self):
        self.s.actualizar_vision(self.r(),False)
        self.assertTrue(self.s.orden("F"))
        self.r.t+=.7; self.s.tick()
        self.assertEqual(self.ordenes,["F","S"])
    def test_obstaculo(self):
        self.s.actualizar_vision(self.r(),False)
        self.s.orden("F"); self.s.actualizar_vision(self.r(),True); self.s.tick()
        self.assertEqual(self.ordenes[-1],"S")
        self.assertFalse(self.s.orden("R"))
    def test_emergencia_latch(self):
        self.s.actualizar_vision(self.r(),False)
        self.s.actualizar_pico(True,True)
        self.s.actualizar_pico(True,False)
        self.assertFalse(self.s.orden("F"))
        self.assertFalse(self.s.rearmar(False))
        self.assertTrue(self.s.rearmar(True))
        self.assertTrue(self.s.orden("F"))
    def test_pico_ausente(self):
        self.s.simulacion=False
        self.s.actualizar_vision(self.r(),False)
        self.assertFalse(self.s.orden("F"))
    def test_vision_antigua(self):
        self.s.actualizar_vision(self.r()-1,False)
        self.assertFalse(self.s.orden("B"))
    def test_cancel(self):
        e=threading.Event();e.set()
        self.s.actualizar_vision(self.r(),False)
        self.assertFalse(self.s.orden("F",e))
    def test_fallo_transporte(self):
        self.s.enviar=lambda x: False
        self.s.actualizar_vision(self.r(),False)
        self.assertFalse(self.s.orden("F"))
        self.assertFalse(self.s.moviendo)

if __name__=="__main__": unittest.main()
