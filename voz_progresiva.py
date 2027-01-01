"""Salida de audio local. El lector de Ollama nunca espera a Piper."""
import os
from piper_rapido import motor
import shutil
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

def corte(texto):
    """Exigir una palabra posterior para distinguir final de frase y decimal."""
    for m in re.finditer(r'[.!?]+[»”"]?(?=\s+\S)', texto):
        tramo = texto[:m.end()].strip()
        if len(tramo) < 10 or re.search(r'(?i)\b(?:sr|sra|dr|dra|etc|ej|aprox|pág|ud|[a-z])\.$', tramo):
            continue
        if '://' in tramo or '```' in tramo:
            return 0
        return m.end()
    return 0

def pausa_natural(texto):
    if any(x in texto for x in ("://","@",chr(96),"¿","¡","(",")")):return 0
    m=re.search(r"[,;](?=\s+(?:pero|aunque|mientras|porque|así|por eso|y|que)\s)",texto,re.I)
    if m and len(texto[:m.start()].split())>=6 and m.start()>=30:return m.end()
    # Una pausa larga seguida de un conector inequívoco puede salir antes.
    if not re.search(r"[0-9./]",texto):
        enlace=re.search(r"[,;](?=\s+(?:sin embargo|por tanto|por ejemplo|además|entonces|después|también|luego)\s)",texto,re.I)
        if enlace and enlace.start()>=26 and len(texto[:enlace.start()].split())>=5:
            return enlace.end()
    # Esperar el inicio de la segunda cláusula, sin cortar cifras o direcciones.
    if not re.search(r"[0-9./]",texto):
        for pausa in re.finditer(r"[;,](?=\s+\w+\s+\w)",texto):
            previo=texto[:pausa.start()]
            if len(previo)>=35 and len(previo.split())>=7:
                return pausa.end()
    # Solo partir una cláusula ya larga. Evitar cifras, abreviaturas y el inicio de frase.
    if len(texto)>=48 and not re.search(r"[0-9./]",texto.rstrip("." )):
        enlace=re.search(r"\s+(?=(?:pero|aunque|mientras|porque|para que|de modo que|por lo que)\s+\S+\s)",texto,re.I)
        if enlace and len(texto[:enlace.start()].split())>=7:
            return enlace.start()
    return 0

def ejecutar(args, cancelar, segundos, entrada=None, iniciado=None):
    if cancelar():
        return False
    with subprocess.Popen(args,stdin=subprocess.PIPE if entrada else subprocess.DEVNULL,
                          text=True) as hijo:
        try:
            if iniciado:
                iniciado()
            fin=time.monotonic()+segundos
            while not cancelar():
                if time.monotonic() >= fin:
                    raise subprocess.TimeoutExpired(args,segundos)
                try:
                    hijo.communicate(input=entrada,timeout=.05)
                except subprocess.TimeoutExpired:
                    entrada=None
                    continue
                if hijo.returncode:
                    raise subprocess.CalledProcessError(hijo.returncode,args)
                return not cancelar()
            return False
        finally:
            if hijo.poll() is None:
                hijo.terminate()
                try:
                    hijo.wait(timeout=.3)
                except subprocess.TimeoutExpired:
                    hijo.kill()
                    hijo.wait()

def emitir(texto, cancelar, inicio, robot=None, panel=None):
    with tempfile.TemporaryDirectory(prefix="bb8-") as tmp:
        wav=os.path.join(tmp,"voz.wav")
        if cancelar(): return False
        if robot:
            motor.uso.tipo="pitidos"
            robot(texto,wav)
        elif not motor.generar(texto,wav,cancelar):
            if cancelar(): return False
            args=[sys.executable,"-m","piper","-m","es_ES-davefx-medium.onnx","-f",wav]
            nice=shutil.which("nice")
            if nice and os.getenv("BB8_PIPER_NICE","1")=="1":
                args=[nice,"-n","5",*args]
            if not ejecutar(args,cancelar,60,entrada=texto):
                return False
        if cancelar(): return False
        listo=getattr(motor.uso,"listo",None)
        if listo: listo()
        if panel is not None:
            panel.capturar(wav)
            if panel.destino=="navegador":
                return not panel.aviso
        return ejecutar(["aplay","-q",wav],cancelar,30,iniciado=inicio)

class Turno:
    """Hasta tres bloques anticipados y un resto, en orden, sin repetir texto."""
    def __init__(self, salida, cancelado, progresivo=True):
        self.salida=salida
        self.cancelado=cancelado
        self.progresivo=progresivo
        self.inicio=time.monotonic()
        self.cola=queue.Queue(5)
        self.abortar=threading.Event()
        self.pendiente=""
        self.enviados=0
        self.consumido=0
        self.hilo=None
        self.datos={"estado":"pensando","bloques":0,"progresivo":progresivo,
                    "frase_ms":None,"aplay_ms":None,"total_ms":None}
    def ms(self):
        return round((time.monotonic()-self.inicio)*1000,1)
    def cancelado_ahora(self):
        return self.abortar.is_set() or self.cancelado()
    def reproducir(self):
        def inicio():
            if self.datos["aplay_ms"] is None:
                self.datos["aplay_ms"]=self.ms()
            self.datos["estado"]="reproduciendo"
        try:
            while not self.cancelado_ahora():
                bloque=self.cola.get()
                if bloque is None or self.cancelado_ahora():
                    break
                self.datos["estado"]="sintetizando"
                def listo():
                    if self.datos.get("wav_ms") is None:
                        self.datos["wav_ms"]=self.ms()
                motor.uso.listo=listo
                motor.uso.tipo=None
                motor.uso.espera_ms=motor.uso.sintesis_ms=None
                exito=self.salida(bloque,self.cancelado_ahora,inicio)
                if self.datos["bloques"]==0:
                    self.datos["motor"]=motor.uso.tipo
                    self.datos["espera_ms"]=motor.uso.espera_ms
                    self.datos["sintesis_ms"]=motor.uso.sintesis_ms
                if not exito:
                    if not self.cancelado_ahora():
                        self.datos["estado"]="error_audio"
                    return
                self.datos["bloques"]+=1
                self.datos["estado"]="esperando"
        except Exception as exc:
            self.datos["estado"]="error_audio"
            print("Fallo de voz:",type(exc).__name__,flush=True)
    def enviar(self,bloque):
        if not bloque.strip() or self.cancelado_ahora():
            return
        if self.hilo is None:
            self.datos["frase_ms"]=self.ms()
            self.hilo=threading.Thread(target=self.reproducir,daemon=True)
            self.hilo.start()
        self.cola.put_nowait(bloque.strip())
        self.enviados+=1
    def fragmento(self,parte):
        if not self.progresivo or self.cancelado_ahora() or self.enviados>=3:
            return
        self.pendiente+=parte
        n=corte(self.pendiente)
        if not n and not self.enviados and os.getenv("BB8_PAUSA_NATURAL","1")=="1":
            n=pausa_natural(self.pendiente)
        if n:
            self.enviar(self.pendiente[:n])
            self.consumido+=n
            self.pendiente=self.pendiente[n:]
    def cerrar(self,texto="",fallo=False):
        if fallo:
            self.abortar.set()
        if not self.cancelado_ahora():
            if self.consumido and texto.startswith("Me he quedado a medias."):
                self.enviar(texto)
            else:
                self.enviar(texto[self.consumido:])
        if self.hilo:
            self.cola.put_nowait(None)
            self.hilo.join()
        if self.cancelado_ahora():
            self.datos["estado"]="cancelado"
        elif self.datos["estado"]!="error_audio":
            self.datos["estado"]="ok" if self.enviados else "sin_texto"
        self.datos["total_ms"]=self.ms()

def terminar_recorte(texto):
    """Si se agotó el presupuesto, evitar leer la cola inconclusa."""
    t=texto.strip()
    if t.endswith((".", "!", "?", "»", "”")):
        return texto
    desde=0
    while True:
        n=corte(t[desde:])
        if not n:
            break
        desde+=n
    if desde:
        return t[:desde]
    return "Me he quedado a medias. ¿Me lo preguntas de otra forma?"
