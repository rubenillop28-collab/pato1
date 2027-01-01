import unittest
from contexto import Contexto,respuesta_directa,IDENTIDAD_COMPACTA
from nucleo import Gestor

class TestContexto(unittest.TestCase):
    def test_prefijo_estable(self):
        c=Contexto(True)
        a,_=c.construir("explica un motor","qwen2.5:3b","botella",True)
        b,_=c.construir("explica un motor","qwen2.5:3b","persona",True)
        self.assertEqual(a,b);self.assertEqual(a[0]["content"],IDENTIDAD_COMPACTA)
    def test_escena_solo_si_relevante(self):
        c=Contexto(True)
        a,m=c.construir("eso","qwen2.5:1.5b","libro",False,True)
        self.assertNotIn("libro",str(a));self.assertFalse(m["escena"])
        a,m=c.construir("eso","qwen2.5:1.5b","libro",True,True)
        self.assertIn("libro",str(a));self.assertTrue(m["escena"])
    def test_memoria_relevante(self):
        c=Contexto(True)
        c.guardar("Mi perro se llama Nilo","Nilo, entendido")
        for i in range(7):c.guardar("pregunta neutra "+str(i),"respuesta")
        ms,_=c.construir("¿Recuerdas cómo se llama mi perro?","qwen2.5:1.5b")
        self.assertIn("Nilo",str(ms));self.assertEqual(c.estado()["memoria_turnos"],8)
    def test_referencia_mantiene_ejemplos(self):
        c=Contexto(False)
        a,m=c.construir("hola","qwen2.5:1.5b","libro",True)
        self.assertEqual(m["modo"],"referencia");self.assertEqual(len(a),8)
    def test_ahorro_caracteres_primer_turno(self):
        a,m=Contexto(True).construir("Hola amigo","qwen2.5:1.5b")
        b,n=Contexto(False).construir("Hola amigo","qwen2.5:1.5b")
        self.assertLess(m["caracteres"],n["caracteres"])
    def test_respuestas_exactas(self):
        self.assertIsNotNone(respuesta_directa("¡Hola!"))
        self.assertIsNone(respuesta_directa("Hola, ¿puedes explicar un motor?"))
        self.assertIsNone(respuesta_directa("avanza"))
    def test_meta_no_enviada(self):
        enviados=[]
        def fake(p,c):
            enviados.append(p);yield {"done":True,"message":{"content":"hola"}}
        g=Gestor(fake,iniciar=False);g.submit("test",{},contexto={"modo":"selectivo","caracteres":123});g.paso()
        self.assertNotIn("contexto",enviados[0]);self.assertEqual(g.historial[-1]["contexto"]["caracteres"],123)

if __name__=="__main__":unittest.main()
