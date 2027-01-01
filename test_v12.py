import os
import unittest
from unittest.mock import patch
from contexto import Contexto
from dialogo import preparar
from medir_v11 import CASOS
from medir_500ms import CASOS as CORTAS
from medir_v12 import resumen
from nucleo import Gestor, detectar
from rendimiento import tamano_yolo
from monitor import registro

class Tema(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{"BB8_FILTRO_TEMA":"1","BB8_DEDUP_CONTEXTO":"1"})
        env.start()
        self.addCleanup(env.stop)
        self.c=Contexto(True)
    def preguntar(self,q):
        return preparar(self.c,q,"natural")[1:]
    def test_historial(self):
        for _,q in CORTAS*2: self.c.guardar(q,"Respuesta")
        for _,q in CASOS*2:
            p,m=self.preguntar(q)
            self.assertEqual(p["messages"][-1]["content"],q)
            self.assertEqual(m["turnos"],0)
            self.c.guardar(q,"Respuesta")
        self.assertEqual(len(self.c.historial),18)
        self.assertGreater(m["ahorro_caracteres"],0)
    def test_anterior(self):
        self.c.guardar(CASOS[0][1],"Nubes")
        with patch.dict(os.environ,{"BB8_FILTRO_TEMA":"0"}):
            self.assertEqual(self.preguntar(CASOS[1][1])[1]["turnos"],1)
    def test_pronombre(self):
        self.c.guardar("He comprado un microcontrolador","Pico")
        for q in ["¿Para qué sirve ese dispositivo?","¿Y cómo funciona?","¿Para qué sirve? Responde en una frase."]:
            self.assertIn("Pico",str(self.preguntar(q)[0]))
    def test_memoria_lejana(self):
        self.c.guardar("Mi robot naranja se llama Lolo","Vale")
        for i in range(10): self.c.guardar("pregunta neutra "+str(i),"sí")
        self.assertIn("Lolo",str(self.preguntar("¿Cómo se llama mi robot naranja?")[0]))
    def test_escena(self):
        _,p,m=preparar(self.c,"¿Qué es eso?","natural","libro",False,True)
        self.assertNotIn("libro",str(p))
    def test_privado(self):
        self.c.guardar("CLAVE_PRIVADA","dato privado")
        p,m=self.preguntar(CASOS[0][1])
        self.assertNotIn("CLAVE_PRIVADA",str(m))
        self.assertNotIn("ahorro_caracteres",str(p))
    def test_formato(self):
        self.c.guardar("¿Qué es un oso? Contesta en dos frases.","Un animal")
        p,m=self.preguntar("¿Qué es una estrella? Contesta en dos frases.")
        self.assertEqual(m["turnos"],0)
        self.assertIn("dos frases",p["messages"][-1]["content"])

class Carga(unittest.TestCase):
    def test_precarga_persona(self):
        g=Gestor(iniciar=False)
        g.actualizar(detectar(vision_fresca=True,cpu=40,ram=30,temperatura=65))
        g.presencia=True
        with patch.dict(os.environ,{"BB8_PRECARGA_PRESENCIA":"1"}):
            self.assertFalse(g.permitido(30))
            t=g.submit("qwen2.5:1.5b",{},prioridad=30,contexto={"precarga":True})
            g.actual=t
            g.actualizar(detectar(vision_fresca=True,peticion=True))
            self.assertTrue(t.cancel.is_set())
    def test_undo(self):
        with patch.dict(os.environ,{"BB8_PRECARGA_PRESENCIA":"0"}):
            self.assertFalse(Gestor.es_precarga(30,"qwen2.5:1.5b",{"precarga":True}))
    def test_tamano(self):
        self.assertEqual(tamano_yolo(True,True,False,False,True),352)
        for args in [(False,True,False,False,True),(True,True,True,False,True),(True,True,False,True,True),(True,False,False,False,True),(True,True,False,False,False)]:
            self.assertEqual(tamano_yolo(*args),416)
    def test_registro(self):
        d=registro({"contexto":{"ultimo":{"ahorro_caracteres":95}},"voz_turno":{"espera_ms":22,"sintesis_ms":80}},0,None)
        self.assertEqual((d["ctx_ahorro_caracteres"],d["voz_espera_ms"],d["voz_sintesis_ms"]),(95,22,80))
    def test_resumen(self):
        self.assertIn("Sin consultas",resumen([]))
        self.assertIn("incompletas",resumen([{"estado":"ok"}]))

class Integracion(unittest.TestCase):
    def test_audio_cache_sin_bloqueo(self):
        from piper_rapido import Motor, FIJAS
        from pathlib import Path
        from tempfile import TemporaryDirectory
        m=Motor()
        m.cache[FIJAS[0]]=b"prueba"
        with TemporaryDirectory() as d,patch("piper_rapido.MODELO",__file__),patch.dict(os.environ,{"BB8_PIPER_RAPIDO":"1"}):
            destino=Path(d)/"salida"
            m.lock=None
            self.assertFalse(m.generar(FIJAS[0],destino,lambda:True))
            self.assertTrue(m.generar(FIJAS[0],destino,lambda:False))
            self.assertEqual(destino.read_bytes(),b"prueba")
            self.assertEqual(m.uso.espera_ms,0)

    def test_exportacion(self):
        import medir_v12 as mod
        import tempfile,io,zipfile
        from contextlib import contextmanager,redirect_stdout
        @contextmanager
        def chdir(d):
            origen=os.getcwd()
            try:
                os.chdir(d)
                yield
            finally:
                os.chdir(origen)
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d,chdir(d),redirect_stdout(io.StringIO()):
            Path("lat.csv").write_text("caso,estado\nlluvia,ok\n")
            Path("integrada.csv").write_text("estado,http_ms,primer_texto_ms,prompt_ms,tokens_s\nok,1000,100,99,10\n")
            with patch.object(mod,"sesion",return_value="abc"),patch.object(mod.medir_500ms,"main",return_value="lat.csv"),patch.object(mod.medir_v11,"main",return_value="integrada.csv"),patch.object(mod.time,"sleep"),patch.object(mod,"urlopen",return_value=io.BytesIO(b"sesion,cpu\nabc,50\n")):
                mod.main()
            with zipfile.ZipFile(next(Path(".").glob("*.zip"))) as z:
                self.assertEqual(len(z.namelist()),3)
                self.assertIsNone(z.testzip())
