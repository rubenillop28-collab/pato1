"""Decisiones locales sin inferencias, red ni acceso a actuadores."""
from collections import deque
from pathlib import Path
import math
import sqlite3
import threading
import time
import os

CAMPOS = ("atencion", "ahorro", "personas", "llegadas", "fondo", "sonido",
          "rms_dbfs", "pico_audio", "rastreo", "profundidad", "web_id", "web_ms")

class Agenda:
    """Solo guarda notas solicitadas. Nunca se convierten en órdenes o prompts."""
    def __init__(self, base=None):
        self.base = Path(base or Path.home()/".local/share/pato-alpha")
        self.lock = threading.Lock()

    def operar(self, accion, texto=""):
        if accion not in ("guardar", "leer", "borrar"):
            raise ValueError("Acción inválida")
        if not isinstance(texto,str) or (accion=="guardar" and not 1<=len(texto.strip())<=200):
            raise ValueError("Usa de 1 a 200 caracteres")
        with self.lock:
            self.base.mkdir(mode=0o700,parents=True,exist_ok=True)
            con=sqlite3.connect(self.base/"notas.sqlite3",timeout=1)
            try:
                with con:
                    con.execute("CREATE TABLE IF NOT EXISTS notas(id INTEGER PRIMARY KEY, texto TEXT UNIQUE)")
                    if accion=="guardar":
                        con.execute("INSERT OR REPLACE INTO notas(texto) VALUES (?)",(texto.strip(),))
                        con.execute("DELETE FROM notas WHERE id NOT IN (SELECT id FROM notas ORDER BY id DESC LIMIT 20)")
                    if accion=="borrar":
                        con.execute("DELETE FROM notas")
                    return [r[0] for r in con.execute("SELECT texto FROM notas ORDER BY id DESC")]
            finally:
                con.close()

class Cerebro:
    def __init__(self, reloj=time.monotonic):
        self.lock=threading.RLock()
        self.reloj=reloj
        self.iniciativa=False
        self.ahorro=False
        self.alta=self.baja=None
        self.marca=None
        self.presentes=0
        self.ausente=None
        self.dentro=False
        self.ultima=-math.inf
        self.llegadas=0
        self.frase=""
        self.hasta=0
        self.fondo=False
        self.ruido=-math.inf
        self.base=-56.
        self.datos=dict(atencion="iniciando", sonido="sin datos", pico_audio=0,
                        rastreo="ropa",profundidad="inactiva",web_id=0)
        self.eventos=deque(maxlen=8)

    def configurar(self, activo):
        with self.lock:
            self.iniciativa=activo
            if not activo:
                self.frase=""

    def reproduccion(self,ms):
        if type(ms) is not int or not 0<=ms<=600000:
            raise ValueError("Tiempo inválido")
        with self.lock:
            self.datos["web_id"]+=1
            self.datos["web_ms"]=ms

    def audio(self,rms):
        with self.lock:
            db=round(20*math.log10(max(1,rms)/32768),1)
            t=self.reloj()
            pico=db>max(-30,self.base+20)
            if pico and t-self.ruido>2:
                self.datos["pico_audio"]+=1
            if pico:
                self.ruido=t
            self.base=.95*self.base+.05*db
            self.datos.update(rms_dbfs=db,sonido="pico" if pico else "actividad" if db>max(-46,self.base+6) else "ambiente")
            self.audio_t=t

    def actualizar(self,s,marca,n,ocupado=False):
        with self.lock:
            t=self.reloj()
            alta=s.cpu>=85 or s.ram>=75 or (s.temperatura or 0)>=75
            baja=s.cpu<65 and s.ram<68 and (s.temperatura or 0)<70
            self.alta=(t if self.alta is None else self.alta) if alta else None
            self.baja=(t if self.baja is None else self.baja) if baja else None
            if self.alta is not None and t-self.alta>=2:
                self.ahorro=True
            if self.baja is not None and t-self.baja>=8:
                self.ahorro=False
            valida=s.activo and not s.emergencia and s.vision_fresca and 0<marca<=t and t-marca<.8
            libre=valida and s.modo=="observando" and not ocupado and not self.ahorro and not alta
            if not valida:
                self.presentes=0
                self.ausente=None
                self.marca=None
            elif marca!=self.marca:
                self.marca=marca
                if n:
                    self.ausente=None
                    self.presentes+=1
                    if self.presentes>=3 and not self.dentro:
                        self.dentro=True
                        self.llegadas+=1
                        self.eventos.append("Presencia confirmada")
                        if libre and self.iniciativa and t-self.ultima>=120:
                            self.ultima=t
                            self.frase=("¡Hola! ¿En qué te ayudo?" if self.llegadas%2 else "¡Hola de nuevo!")
                            self.hasta=t+10
                else:
                    self.presentes=0
                    if self.ausente is None:
                        self.ausente=t
                    if t-self.ausente>=5 and self.dentro:
                        self.dentro=False
                        self.eventos.append("Zona despejada")
            if not libre or not n or t>=self.hasta:
                self.frase=""
            if t-getattr(self,"audio_t",-math.inf)>1:
                self.datos.update(sonido="sin datos",rms_dbfs=None)
            self.fondo=libre and not n and not self.dentro and s.cpu<65
            modo=s.modo
            if modo=="observando":
                modo="sin visión" if not valida else "atento" if n else "curioso" if self.fondo else "observando"
            self.datos.update(atencion=modo,personas=n if valida else None,
                              llegadas=self.llegadas,ahorro=self.ahorro,fondo=self.fondo)

    def estado(self):
        with self.lock:
            return dict(self.datos,iniciativa=self.iniciativa,saludo=self.frase,eventos=list(self.eventos))

class Ruta:
    """Convierte una secuencia de lecturas simuladas en la señal de estado de Pico."""
    @staticmethod
    def pico(linea):
        return linea in (b"O",b"E"), linea==b"E", linea==b"O"

def respuesta_estado(frase,estado):
    texto=frase.lower().strip(" ¿?!.")
    if texto in ("cómo te sientes","como te sientes","en qué estás pensando","en que estas pensando"):
        if estado.get("ahorro"):
            return "Estoy tomando un respiro. He pausado las tareas de fondo."
        if estado.get("personas") is None:
            return "Estoy escuchando. Ahora mismo no tengo una imagen reciente."
        if estado["personas"]>0:
            return "Estoy atento. ¿Qué hacemos juntos?"
        return "Tengo curiosidad por lo que hay a mi alrededor."
    if texto in ("cuántas personas ves","cuantas personas ves"):
        n=estado.get("personas")
        if n is None:
            return "Ahora mismo no tengo una imagen reciente."
        return {0:"No detecto a nadie.",1:"Veo a una persona."}.get(n,f"Detecto a {n} personas.")
