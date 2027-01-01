import os,unittest,io,json
from unittest.mock import patch,Mock
from residencia21 import MODELOS,GIB,Reserva,cabe,instalados
from nucleo import Gestor,detectar,Cancelado
from monitor import registro
from comparar_v21 import resumir
from voz_progresiva import pausa_natural

class Plan(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{},clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.t=200
        self.payload=[]
        def http(p,c):
            self.payload.append(p)
            yield {"done":True,"message":None}
        self.g=Gestor(http,reloj=lambda:self.t,iniciar=False,optimizado=True)
        self.g.actualizar(detectar(cpu=40,ram=30,vision_fresca=True,temperatura=65))
        self.g.ps_error=None
        self.g.ultimo_ps=self.t
        self.local={m:GIB for m in MODELOS}
        self.r=Reserva(self.g,lambda:self.t,lambda:self.local)
        self.g.chat=Mock()
    def avanzar(self,n=3):
        for _ in range(n):
            self.t+=1
            self.g.ultimo_ps=self.t
            self.r.paso(10*GIB,16*GIB,True)
    def resident(self,*ms):
        self.g.residentes=[dict(modelo=m) for m in ms]
    def cargar(self,m):
        t=self.g.submit(m,{"messages":[]},30,contexto={"precarga":True,"multiple":True})
        self.g.paso()
        return t.futuro.result()
    def test_tres(self):
        for i,m in enumerate(MODELOS):
            self.resident(*MODELOS[:i])
            self.avanzar(10 if i else 3)
            self.assertEqual(self.g.chat.call_args.args[0],m)
        self.resident(*MODELOS)
        self.avanzar(10)
        self.assertEqual(self.g.chat.call_count,3)
        self.assertEqual(len(self.r.confirmados),3)
    def test_sin_descargas(self):
        self.local.clear()
        self.avanzar()
        self.g.chat.assert_not_called()
    def test_margen(self):
        self.assertFalse(cabe(4*GIB,5*GIB,16*GIB,73))
        self.assertTrue(cabe(2*GIB,10*GIB,16*GIB,73))
        self.assertFalse(cabe(0,10*GIB,16*GIB,73))
    def test_ajeno(self):
        self.resident("otro")
        self.avanzar()
        self.g.chat.assert_not_called()
    def test_reintento(self):
        self.local={MODELOS[0]:GIB}
        self.g.chat.side_effect=Cancelado()
        self.avanzar(15)
        self.assertEqual(self.g.chat.call_count,1)
        self.avanzar(4)
        self.assertEqual(self.g.chat.call_count,2)
    def test_no_bucle(self):
        self.resident(MODELOS[0])
        self.avanzar()
        self.resident(MODELOS[1])
        self.avanzar(20)
        self.assertEqual(self.g.chat.call_count,1)
    def test_sin_ps(self):
        self.g.ps_error="sin servicio"
        self.avanzar()
        self.g.chat.assert_not_called()
    def test_estabilidad(self):
        self.avanzar(2)
        self.g.chat.assert_not_called()
    def test_proteccion(self):
        for k,v in (("ram",76),("cpu",96),("vision_fresca",False),("temperatura",77),("emergencia",True),("movimiento",True)):
            d=dict(cpu=39,ram=32,vision_fresca=True,temperatura=65)
            d[k]=v
            self.g.actualizar(detectar(**d))
            self.avanzar()
        self.g.chat.assert_not_called()
    def test_carga_vacia(self):
        self.resident(MODELOS[0])
        self.assertEqual(self.cargar(MODELOS[2]),"")
        p=self.payload[-1]
        self.assertEqual(p["messages"],[])
        self.assertEqual(p["keep_alive"],"30m")
        self.assertEqual(p["options"]["num_thread"],2)
    def test_presencia(self):
        self.g.presencia=True
        self.cargar(MODELOS[1])
        self.assertFalse(self.g.permitido(30))
    def test_prioridad(self):
        t=self.g.submit(MODELOS[2],{},30,contexto=dict(precarga=True,multiple=True))
        self.g.submit(MODELOS[0],{})
        self.g.paso()
        self.g.paso()
        self.assertIsInstance(t.futuro.exception(),Cancelado)
        self.assertEqual(len(self.payload),1)
    def test_revalidacion(self):
        self.g.ultimo_ps-=20
        with self.assertRaises(RuntimeError):self.cargar(MODELOS[1])
        self.assertFalse(self.payload)
    def test_no_duplicar(self):
        self.resident(MODELOS[0])
        with self.assertRaises(RuntimeError):self.cargar(MODELOS[0])
    def test_ahorro(self):
        self.g.ahorro=True
        for temp,n in [(65,2),(77,1)]:
            self.g.actualizar(detectar(cpu=58,ram=35,temperatura=temp,vision_fresca=True))
            self.g.submit(MODELOS[0],{})
            self.g.paso()
            self.assertEqual(self.payload[-1]["options"]["num_thread"],n)
    def test_ttl_explicito(self):
        with patch.dict(os.environ,{"BB8_OLLAMA_TTL_TEXTO":"4m"}):
            self.cargar(MODELOS[0])
            self.assertEqual(self.payload[-1]["keep_alive"],"4m")
    def test_api(self):
        raw=json.dumps({"models":[{"name":MODELOS[0],"size":1000},{"name":"otro"}]}).encode()
        with patch("residencia21.urlopen",return_value=io.BytesIO(raw)):
            self.assertEqual(instalados(),{MODELOS[0]:1000})
    def test_voz(self):
        s="El motor transforma la corriente en un movimiento continuo porque la bobina gira."
        self.assertEqual(s[:pausa_natural(s)],s.split(" porque")[0])
    def test_registro(self):
        r=registro({"ia":{"residentes":[{"modelo":"m"}]},"hilos_estables":True},1,None)
        self.assertEqual(r["reserva_residentes"],"m")
    def test_comparador(self):
        x=resumir([dict(estado="ok",hilos=i,carga_ms=v,http_ms=3500) for i,v in [(2,1),(1,2450),(2,2000)]])
        self.assertEqual(x["cambios_hilos"],2)
        self.assertEqual(x["cargas_lentas"],2)
