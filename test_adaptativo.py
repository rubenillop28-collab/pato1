import unittest, threading
from adaptativo import PoliticaVision, CacheJPEG, estado_modelos
from nucleo import Gestor, detectar
from seguridad import Seguridad

class Reloj:
    def __init__(self):self.t=10.
    def __call__(self):return self.t
    def avanzar(self,s):self.t+=s

class TestPolitica(unittest.TestCase):
    def setUp(self):
        self.r=Reloj(); self.p=PoliticaVision(self.r)
    def inferencia(self):
        self.p.iniciar();self.r.avanzar(.1);self.p.terminar()
    def test_primera_captura(self):
        self.assertTrue(self.p.decidir(0).ejecutar)
    def test_estatico_espera(self):
        self.inferencia()
        self.assertFalse(self.p.decidir(0).ejecutar)
        self.r.avanzar(.21)
        self.assertTrue(self.p.decidir(0).ejecutar)
    def test_cambio_prioriza(self):
        self.inferencia();self.r.avanzar(.021)
        self.assertTrue(self.p.decidir(6).ejecutar)
        self.assertEqual(self.p.estado()["perfil"],"escena cambiante")
    def test_presion_histeresis(self):
        self.p.recursos(96)
        self.r.avanzar(.9);self.p.recursos(96)
        self.assertFalse(self.p.presion)
        self.r.avanzar(.2);self.p.recursos(96)
        self.assertTrue(self.p.presion)
        self.inferencia()
        self.r.avanzar(.21)
        self.assertFalse(self.p.decidir(0).ejecutar)
        self.assertEqual(self.p.estado()["jpeg_hz_objetivo"],4)
        for _ in range(25):
            self.r.avanzar(.2);self.p.recursos(60)
        self.assertFalse(self.p.presion)
    def test_prioridad_no_reduce(self):
        self.p.presion=True
        self.inferencia();self.r.avanzar(.021)
        self.assertTrue(self.p.decidir(0,prioridad=True).ejecutar)
    def test_emergencia_no_reduce(self):
        self.inferencia();self.r.avanzar(.021)
        self.assertTrue(self.p.decidir(0,emergencia=True).ejecutar)
    def test_desactivada(self):
        self.p.habilitada=False
        self.inferencia();self.r.avanzar(.021)
        self.assertTrue(self.p.decidir(0).ejecutar)
    def test_sin_metrica(self):
        self.inferencia();self.r.avanzar(.021)
        self.assertTrue(self.p.decidir(None).ejecutar)
    def test_renovacion_maxima(self):
        self.p.presion=True;self.p.iniciar();self.r.avanzar(.6);self.p.terminar()
        self.r.avanzar(.26)
        self.assertTrue(self.p.decidir(0).ejecutar)
    def test_sin_falsear_seguridad(self):
        ordenes=[]
        s=Seguridad(lambda x:ordenes.append(x) or True,self.r)
        s.actualizar_vision(self.r(),False)
        self.inferencia()
        self.p.decidir(0)
        self.r.avanzar(.9)
        self.assertFalse(s.orden("F"))
    def test_reset(self):
        self.inferencia();self.p.reset()
        self.assertTrue(self.p.decidir(0).ejecutar)

class TestCache(unittest.TestCase):
    def setUp(self):
        self.r=Reloj();self.c=CacheJPEG(self.r);self.calls=[]
    def codificar(self):
        self.calls.append(1);return b"jpg"
    def test_misma_imagen(self):
        self.c.obtener(1,10,self.codificar)
        self.r.avanzar(1)
        self.c.obtener(1,10,self.codificar)
        self.assertEqual(len(self.calls),1)
    def test_limite_fps(self):
        self.c.obtener(1,5,self.codificar)
        self.r.avanzar(.1)
        self.assertEqual(self.c.obtener(2,5,self.codificar)[0],1)
        self.r.avanzar(.2)
        self.assertEqual(self.c.obtener(2,5,self.codificar)[0],2)
        self.assertEqual(self.c.estado(),{"codificaciones":2,"reusos":1})
    def test_concurrentes(self):
        h=[threading.Thread(target=self.c.obtener,args=(1,10,self.codificar)) for _ in range(8)]
        for t in h:t.start()
        for t in h:t.join()
        self.assertEqual(len(self.calls),1)
    def test_invalidar(self):
        self.c.obtener(1,10,self.codificar);self.c.invalidar();self.c.obtener(1,10,self.codificar)
        self.assertEqual(len(self.calls),2)
    def test_fallo(self):
        self.assertEqual(self.c.obtener(1,10,lambda:None),(None,None))

class TestModelos(unittest.TestCase):
    def test_estados(self):
        m=estado_modelos(["a","b","c","d"],[{"modelo":"b","bytes":123}], "a",["c"])
        self.assertEqual([x["estado"] for x in m],["ejecutando","preparado","en cola","no residente"])
    def test_error_no_inventa(self):
        self.assertEqual(estado_modelos(["a"],[],None,[],"offline")[0]["estado"],"desconocido")
    def test_gestor_cola(self):
        g=Gestor(iniciar=False)
        g.actualizar(detectar(vision_fresca=True))
        g.submit("qwen2.5:3b",{})
        m={x["modelo"]:x["estado"] for x in g.estado()["modelos"]}
        self.assertEqual(m["qwen2.5:3b"],"en cola")
        self.assertEqual(m["qwen2.5:1.5b"],"desconocido")

if __name__=="__main__":unittest.main()
