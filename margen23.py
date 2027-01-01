"""Presupuesto para tareas opcionales y sonda local. Sin acceso a actuadores."""
from collections import deque
import math
import threading
import time

GIB=1024**3
PERIODO=.05

URGENTE=("retraso de planificación","sonda sin muestras recientes","menos de 3 GiB disponibles")

class Margen:
    """Mide el retraso de despertar de un hilo cada 50 ms, sin enviar datos."""
    def __init__(self,reloj=time.monotonic):
        self.reloj=reloj
        self.lock=threading.Lock()
        self.muestras=deque(maxlen=200)
        self.perdidos=0
        self.total=0
        self.ultimo=None
        self.alarma=0
        self.motivo="iniciando sonda"
        self.hasta=0
        self.racha=0

    def registrar(self,previsto,ahora):
        demora=max(0.,ahora-previsto)
        saltos=int(demora/PERIODO)
        with self.lock:
            self.ultimo=ahora
            self.total+=1
            self.muestras.append(1000*demora)
            self.perdidos+=saltos
            self.racha=self.racha+1 if demora>.015 else 0
            if saltos or self.racha>=3:self.alarma=ahora+5
        return previsto+(1+saltos)*PERIODO

    def ejecutar(self,parar=None):
        parar=parar or threading.Event()
        previsto=self.reloj()+PERIODO
        while not parar.wait(max(0,previsto-self.reloj())):
            previsto=self.registrar(previsto,self.reloj())

    def evaluar(self,media,libre,temp):
        ahora=self.reloj()
        with self.lock:
            causa=""
            if self.ultimo is None or ahora-self.ultimo>.15:causa="sonda sin muestras recientes"
            elif libre<3*GIB:causa="menos de 3 GiB disponibles"
            elif ahora<self.alarma:causa="retraso de planificación"
            elif temp is None or not 0<temp<73:causa="temperatura sin margen"
            elif media>=82:causa="CPU sostenida"
            if causa:
                if causa in URGENTE or self.motivo not in URGENTE or ahora>=self.hasta:self.motivo=causa
                self.hasta=ahora+2
            elif ahora>=self.hasta and media<72 and temp<70 and libre>=3.25*GIB:
                self.motivo=""
            return self.motivo

    def estado(self):
        with self.lock:
            a=sorted(self.muestras)
            return dict(motivo=self.motivo,periodo_ms=50,muestras=self.total,omitidos=self.perdidos,
                        p95_ms=round(a[math.ceil(.95*len(a))-1],3) if a else None,
                        max_ms=round(a[-1],3) if a else None)

class Termica:
    """Reducir al superar el umbral y recuperar sólo con margen continuado."""
    def __init__(self):
        self.reducido=False
        self.desde=None

    def actualizar(self,s,media,t,limite):
        if (s.temperatura is None or not 0<s.temperatura<min(75,limite-5)
                or media>=92):
            self.reducido=True
            self.desde=None
        elif self.reducido:
            if s.temperatura<min(72,limite-7) and media<80:
                if self.desde is None:self.desde=t
                if t-self.desde>=3:self.reducido=False
            else:self.desde=None
