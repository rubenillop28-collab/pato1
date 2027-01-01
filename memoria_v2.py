"""Memoria volátil. Solo se reutiliza síntesis de texto idéntico."""
import hashlib
import threading
import time
from collections import OrderedDict
import re
from seleccion import FORMATO

CORTA=re.compile(r"(?:(?:y|entonces|pero) )?(?:para que (?:sirve|se usa)|como funciona|por que|que significa|como se usa|como lo hace|dime mas|explicalo|resumelo|cuanto cuesta|de que esta hecho|donde esta)(?: eso| esto| aquello)?")
def inmediato(historial,consulta,normalizar):
    if not historial or not CORTA.fullmatch(FORMATO.sub("",consulta).strip()):
        return None
    ultimo=len(historial)-1
    # Si hay una cadena de pronombres, añadir el turno que introdujo el tema.
    for i in range(ultimo,max(-1,ultimo-5),-1):
        texto=FORMATO.sub("",normalizar(historial[i][0])).strip()
        if not CORTA.fullmatch(texto):
            return {ultimo,i}
    return None

class AudioRAM:
    def __init__(self,reloj=time.monotonic):
        self.reloj=reloj
        self.lock=threading.Lock()
        self.items=OrderedDict()
        self.bytes=self.maximo=self.aciertos=self.expulsados=0
        self.generacion=0

    def quitar(self):
        _,(_,dato)=self.items.popitem(last=False)
        self.bytes-=len(dato)
        self.expulsados+=1

    def limpiar(self):
        while self.items and (self.bytes>self.maximo or len(self.items)>512 or
                              self.reloj()-next(iter(self.items.values()))[0]>=600):
            self.quitar()

    def ajustar(self,ram,disponible):
        with self.lock:
            self.maximo=min(256*1024**2,int(disponible*.05)) if 0<ram<60 and disponible>2*1024**3 else 0
            self.limpiar()

    def vaciar(self):
        with self.lock:
            self.generacion+=1
            self.items.clear()
            self.bytes=0

    def buscar(self,texto):
        clave=hashlib.sha256(texto.encode()).digest()
        with self.lock:
            self.limpiar()
            entrada=self.items.get(clave)
            if entrada:
                self.aciertos+=1
                return entrada[1]
            return None

    def guardar(self,texto,dato,generacion):
        with self.lock:
            if generacion!=self.generacion or not dato or len(dato)>min(self.maximo,2*1024**2):return
            clave=hashlib.sha256(texto.encode()).digest()
            if clave in self.items:return
            self.items[clave]=(self.reloj(),dato)
            self.bytes+=len(dato)
            self.limpiar()

    def estado(self):
        with self.lock:
            self.limpiar()
            return dict(audio_bytes=self.bytes,audio_tope=self.maximo,audio_aciertos=self.aciertos,
                        audio_entradas=len(self.items),audio_expulsados=self.expulsados)
