import os, re, threading, unittest
from unittest.mock import patch
from pathlib import Path
from memoria_v2 import AudioRAM
from contexto import Contexto
from dialogo import preparar
from medir_v11 import CASOS
from medir_500ms import CASOS as basicas
from voz_progresiva import Turno, pausa_natural
from oido_v2 import Ambiente
from nucleo import Gestor, detectar
from monitor import registro

class Conversacion(unittest.TestCase):
    def setUp(self):
        self.c=Contexto(True)
        for _,q in basicas*2+CASOS*2:self.c.guardar(q,"Respuesta de prueba")
        self.c.guardar("¿Qué es una brújula? Responde en dos frases.","Indica el norte.")
        self.q="¿Y para qué sirve eso? Responde en dos frases."
    def preparar(self,q):
        return preparar(self.c,q,"natural")[1:]
    def test_brujula(self):
        p,m=self.preparar(self.q)
        self.assertEqual(m["turnos"],1)
        self.assertIn("Indica el norte.",str(p))
        self.assertNotIn("arcoíris",str(p))
        self.assertEqual(m["memoria_turnos"],19)
        self.assertEqual(p["messages"][-1]["content"],self.q)
    def test_referencia(self):
        with patch.dict(os.environ,{"BB8_MEMORIA_V2":"0"}):
            self.assertEqual(self.preparar(self.q)[1]["turnos"],5)
    def test_cadena(self):
        self.c.guardar(self.q,"Orientarse.")
        p,m=self.preparar("¿Cómo funciona?")
        self.assertEqual(m["turnos"],2)
        self.assertIn("Indica el norte.",str(p))
    def test_recuerdo(self):
        self.assertFalse(self.preparar("¿Recuerdas lo primero que dije?")[1]["inmediato"])
    def test_comparar(self):
        self.assertFalse(self.preparar("¿Y si comparas los dos anteriores?")[1]["inmediato"])
    def test_formato(self):
        self.assertNotIn("norte",str(self.preparar("¿Cómo funciona una batería? Responde en dos frases.")[0]))
    def test_corte(self):
        s="El motor convierte la energía en movimiento, mientras la batería lo alimenta."
        bloques=[]
        t=Turno(lambda x,*_:bloques.append(x) or True,lambda:False)
        for x in s:t.fragmento(x)
        t.cerrar(s)
        self.assertEqual(len(bloques),2)
        self.assertEqual(" ".join(bloques),s)
    def test_sin_corte(self):
        for s in ("Valor 3,14", "¿Es posible que ocurra lo siguiente, aunque no lo sepa?", "https://ejemplo.es, y además"):
            self.assertEqual(pausa_natural(s),0)

class RAM(unittest.TestCase):
    def setUp(self):
        self.hora=0
        self.c=AudioRAM(lambda:self.hora)
        self.c.ajustar(30,10*1024**3)
        self.c.guardar("hola",b"1234",0)
    def test_exactitud(self):
        self.assertIsNone(self.c.buscar("Hola"))
        self.assertEqual(self.c.buscar("hola"),b"1234")
        self.assertNotIn("hola",str(self.c.estado()))
    def test_expira(self):
        self.hora=601
        self.assertIsNone(self.c.buscar("hola"))
        self.assertEqual(self.c.bytes,0)
    def test_presion(self):
        self.c.ajustar(61,5*1024**3)
        self.assertEqual(self.c.bytes,0)
    def test_tope(self):
        self.assertEqual(self.c.maximo,256*1024**2)
        self.c.guardar("grande",bytes(2097153),0)
        self.assertEqual(self.c.bytes,4)
    def test_memoria_disponible(self):
        self.c.ajustar(30,1024**3)
        self.assertEqual(self.c.maximo,0)
    def test_vaciar_en_curso(self):
        self.c.vaciar()
        self.c.guardar("hola",b"1234",0)
        self.assertIsNone(self.c.buscar("hola"))
    def test_concurrentes(self):
        def lote(k):
            for i in range(200):self.c.guardar(str((i,k)),b"xx",0)
        h=[threading.Thread(target=lote,args=(k,)) for k in range(4)]
        for t in h:t.start()
        for t in h:t.join()
        self.assertEqual(self.c.bytes,1024)
    def test_csv(self):
        self.assertEqual(registro(dict(rendimiento=self.c.estado()),1,None)["rend_audio_bytes"],4)
    def test_residencia(self):
        with patch.dict(os.environ,{},clear=True):
            def fake(p,c):yield dict(done=True,message=dict(content="OK"))
            g=Gestor(fake,iniciar=False)
            for ram,ttl in [(30,"300s"),(65,"180s"),(79,0)]:
                g.actualizar(detectar(cpu=30,ram=ram,temperatura=65,vision_fresca=True))
                g.submit("qwen2.5:3b",{})
                g.paso()
                self.assertEqual(g.historial[-1]["ttl"],ttl)

class Panel(unittest.TestCase):
    def test_ids(self):
        html=Path(__file__).with_name("panel.html").read_text()
        ids=re.findall(' id="([^"]+)"',html.split('<script>')[0])
        self.assertEqual(len(ids),len(set(ids)))
        self.assertFalse(set(re.findall(r"\$\('([^']+)'\)",html))-set(ids))
    def test_sin_micro_extra(self):
        with patch.dict(os.environ,{},clear=True):
            a=Ambiente()
            a.ofrecer(bytes(4000),True)
            self.assertIsNone(a.hilo)
            self.assertFalse(a.bloque)
    def test_descarta(self):
        a=Ambiente()
        a.vad=True
        a.bloque.extend(b"abcd")
        a.ofrecer(bytes(4000),False)
        self.assertFalse(a.bloque)
