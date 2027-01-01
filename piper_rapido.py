"""Un proceso Piper local reutilizable. El audio precalculado es solo de frases públicas."""
from memoria_v2 import AudioRAM
import atexit
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave

MODELO="es_ES-davefx-medium.onnx"
FIJAS=("¡Hola! Qué bien tenerte por aquí.", "Soy BB-8, un robot casero que piensa dentro de su mini PC.",
       "¡De nada!", "¡Hola! Aquí estoy, con ganas de conversar.",
       "Hola, ¿me oyes bien?", "Sí", "¡Hasta luego!", "¡Aquí estoy!",
       "Mi inteligencia funciona en local, dentro de mi ordenador.")

def servicio(fd):
    with socket.socket(fileno=fd) as canal:
        if os.getenv("BB8_PIPER_NICE","1")=="1":
            os.nice(5)
        try:
            from piper import PiperVoice
        except ImportError:
            from piper_tts import PiperVoice
        voz=PiperVoice.load(MODELO)
        if not hasattr(voz,"synthesize_wav"):
            return
        with canal.makefile("rb") as lector:
            for linea in lector:
                texto,ruta=json.loads(linea)
                with wave.open(ruta,"wb") as w:
                    voz.synthesize_wav(texto,w)
                canal.sendall(b"K")

class Motor:
    def __init__(self):
        self.lock=threading.RLock()
        self.canal=self.hijo=None
        self.cache={}
        self.ram=AudioRAM()
        self.guard=threading.Lock()
        self.numeros={}
        self.habilitada=False
        self.aciertos=self.descartados=0
        self.tope=8*1024*1024
        self._inicializar()

    def presion(self,ram):
        with self.guard:
            if not 0<ram<70 or os.getenv("BB8_CACHE_NUMEROS","1")!="1":
                self.descartados+=len(self.numeros)
                self.numeros.clear()
                self.habilitada=False
            elif ram<60:
                self.habilitada=True

    def estadisticas(self):
        with self.guard:
            return dict(wav_bytes=sum(map(len,self.numeros.values())),wav_numeros=len(self.numeros),
                        wav_aciertos=self.aciertos,wav_descartados=self.descartados)

    def recordar(self,texto,ruta):
        if not (texto.isascii() and texto.isdecimal() and len(texto)<=3): return
        with self.guard:
            if not self.habilitada or Path(ruta).stat().st_size>512000: return
            dato=Path(ruta).read_bytes()
            if len(dato)>self.tope:return
            self.numeros.pop(texto,None)
            while self.numeros and (len(self.numeros)>=128 or sum(map(len,self.numeros.values()))+len(dato)>self.tope):
                del self.numeros[next(iter(self.numeros))]
                self.descartados+=1
            self.numeros[texto]=dato

    def recuperar(self,texto):
        with self.guard:
            dato=self.numeros.pop(texto,None)
            if dato is not None:
                self.numeros[texto]=dato
                self.aciertos+=1
            return dato

    def _inicializar(self):
        self.precargando=True
        self.fallo=False
        self.uso=threading.local()
        self.ocupado=threading.Event()
    def cerrar(self):
        with self.lock:
            if self.canal:
                self.canal.close()
                self.canal=None
            if self.hijo:
                if self.hijo.poll() is None:
                    self.hijo.terminate()
                    try: self.hijo.wait(timeout=.4)
                    except subprocess.TimeoutExpired: self.hijo.kill()
                self.hijo.wait()
                self.hijo=None
    def iniciar(self):
        a,b=socket.socketpair()
        self.canal=a
        with b:
            self.hijo=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),str(b.fileno())],
                        pass_fds=(b.fileno(),),stdin=subprocess.DEVNULL)
        a.settimeout(.05)
    def generar(self,texto,ruta,cancelar,fondo=False):
        self.uso.tipo="cli"
        self.uso.espera_ms=None
        self.uso.sintesis_ms=None
        entrada=time.monotonic()
        if os.getenv("BB8_PIPER_RAPIDO","1")!="1" or not Path(MODELO).is_file():
            return False
        # Bytes inmutables de frases públicas: no esperar al sintetizador ni
        # interrumpir una precarga en marcha para leer un audio ya listo.
        if cancelar(): return False
        version=self.ram.generacion
        dato=self.cache.get(texto)
        numero=dato is None
        if numero: dato=self.recuperar(texto)
        dinamico=dato is None
        if dinamico: dato=self.ram.buscar(texto)
        if dato is not None:
            if cancelar(): return False
            Path(ruta).write_bytes(dato)
            self.uso.tipo="cache_ram" if dinamico else "cache_numero" if numero else "cache"
            self.uso.espera_ms=0.
            return True
        if not fondo: self.ocupado.set()
        try:
            with self.lock:
                t=time.monotonic()
                self.uso.espera_ms=round((t-entrada)*1000,2)
                if cancelar(): return False
                if texto in self.cache:
                    Path(ruta).write_bytes(self.cache[texto])
                    self.uso.tipo="cache"
                    return True
                if self.fallo or len(texto)>8000: return False
                try:
                    if not self.canal: self.iniciar()
                    self.canal.sendall(json.dumps([texto,ruta],ensure_ascii=False).encode()+b"\n")
                    fin=time.monotonic()+60
                    while True:
                        if cancelar():
                            self.cerrar()
                            return False
                        if time.monotonic()>fin: raise TimeoutError()
                        try: marca=self.canal.recv(1)
                        except socket.timeout: continue
                        if marca!=b"K": raise OSError("Piper sin respuesta")
                        break
                    with wave.open(ruta,"rb") as w:
                        if not w.getnframes(): raise ValueError("Audio vacío")
                    if texto in FIJAS and Path(ruta).stat().st_size<=512000:
                        self.cache[texto]=Path(ruta).read_bytes()
                    self.recordar(texto,ruta)
                    if (self.ram.maximo and texto not in FIJAS and not texto.isdecimal()
                            and not cancelar() and Path(ruta).stat().st_size<=2097152):
                        self.ram.guardar(texto,Path(ruta).read_bytes(),version)
                    self.uso.sintesis_ms=round((time.monotonic()-t)*1000,2)
                    self.uso.tipo="residente"
                    return True
                except (OSError,ValueError,EOFError,wave.Error,subprocess.SubprocessError) as e:
                    self.cerrar()
                    self.fallo=True
                    print("Piper residente no disponible, se usará la CLI:",type(e).__name__,flush=True)
                    return False
        finally:
            if not fondo: self.ocupado.clear()
    def precargar(self,disponible,interrumpir=lambda:False,limite=None):
        fin=time.monotonic()+limite if limite is not None else float("inf")
        try:
            if os.getenv("BB8_PREPARAR_VOZ","1")!="1" or os.getenv("BB8_PIPER_RAPIDO","1")!="1" or not Path(MODELO).is_file(): return
            time.sleep(2)
            with tempfile.TemporaryDirectory(prefix="bb8-pre-") as d:
                for texto in FIJAS:
                    for _ in range(30):
                        if time.monotonic()>=fin:return
                        if texto in self.cache: break
                        if disponible() and not self.ocupado.is_set():
                            if self.generar(texto,os.path.join(d,"f.wav"),
                                     lambda: time.monotonic()>=fin or self.ocupado.is_set() or interrumpir(),True):
                                break
                            if self.fallo: return
                        time.sleep(1)
                    time.sleep(.3)
        finally:
            self.precargando=False


motor=Motor()
atexit.register(motor.cerrar)
if __name__=="__main__":
    servicio(int(sys.argv[1]))
