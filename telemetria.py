"""Muestreo ligero de procesos Linux y registro rotativo sin datos personales."""
import csv
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import threading
import time
import uuid

from monitor import CAMPOS, registro

class Procesos:
    """CPU normalizada sobre todos los hilos lógicos, RSS suma (no RAM única).
    Primer muestreo de cada PID sin CPU; los procesos terminados entre muestras
    pueden no aparecer. No atribuye el uso de GPU ni separa YOLO dentro de Python.
    """
    def __init__(self):
        import psutil
        self.psutil=psutil
        self.pid=os.getpid()
        self.prev={}
        self.lock=threading.Lock()
        self.datos={}
        self.reloj=time.monotonic
        self.ncpu=psutil.cpu_count() or 1

    def muestrear(self):
        ahora=self.reloj()
        psutil=self.psutil
        try:
            propio=psutil.Process(self.pid)
            grupo={self.pid}|{p.pid for p in propio.children(recursive=True)}
            procs=list(psutil.process_iter(["pid","name","create_time","cpu_times","memory_info"],ad_value=None))
        except (psutil.Error,OSError):
            with self.lock: self.datos={}
            self.prev={}
            return
        nuevo={}
        suma={k:{"cpu":0.0,"rss":0,"n":0,"medidos":0} for k in ("robot","ollama")}
        for p in procs:
            try: d=p.info
            except (psutil.Error,OSError): continue
            nombre=(d.get("name") or "").lower()
            tipo="robot" if d["pid"] in grupo else "ollama" if nombre.startswith("ollama") else None
            if tipo is None: continue
            r=suma[tipo]; r["n"]+=1
            cpu,mem=d.get("cpu_times"),d.get("memory_info")
            if mem is not None: r["rss"]+=mem.rss
            if cpu is None or d.get("create_time") is None: continue
            clave=(d["pid"],d["create_time"])
            total=cpu.user+cpu.system
            nuevo[clave]=(ahora,total)
            anterior=self.prev.get(clave)
            if anterior and ahora>anterior[0] and total>=anterior[1]:
                r["cpu"]+=100*(total-anterior[1])/(ahora-anterior[0])/self.ncpu
                r["medidos"]+=1
        self.prev=nuevo
        datos={}
        for k,r in suma.items():
            datos["cpu_"+k]=round(r["cpu"],2) if r["medidos"] else None
            datos["rss_"+k+"_mb"]=round(r["rss"]/2**20,2) if r["n"] else None
            datos["procesos_"+k]=r["n"]
            datos["medidos_"+k]=r["medidos"]
        with self.lock: self.datos=datos
    def estado(self):
        with self.lock: return dict(self.datos)

class RegistroContinuo:
    """JSONL acotado: archivo actual + 3 copias de hasta ~5 MiB cada una."""
    def __init__(self, directorio, max_bytes=5*1024*1024, copias=3):
        self.directorio=Path(directorio)
        self.directorio.mkdir(parents=True,exist_ok=True)
        self.sesion=uuid.uuid4().hex
        self.handler=RotatingFileHandler(self.directorio/"rendimiento.jsonl",maxBytes=max_bytes,backupCount=copias,encoding="utf-8")
    def escribir(self, datos, segundo):
        fila=registro(datos,segundo,None)
        fila["sesion"]=self.sesion
        fila["utc_epoch"]=round(time.time(),3)
        # registro() usa una lista blanca; no guarda chat, imágenes ni objetos.
        self.handler.emit(logging.LogRecord("telemetria",logging.INFO,"",0,json.dumps(fila,ensure_ascii=False),(),None))
    def cerrar(self): self.handler.close()

def exportar(directorio, salida):
    """Exporta solo la última sesión (incluyendo archivos rotados disponibles)."""
    base=Path(directorio)/"rendimiento.jsonl"
    archivos=sorted(base.parent.glob(base.name+".*"),key=lambda p:int(p.suffix[1:]) if p.suffix[1:].isdigit() else 0,reverse=True)+[base]
    filas=[]
    for f in archivos:
        if not f.is_file(): continue
        with f.open(encoding="utf-8") as reader:
            for linea in reader:
                try: filas.append(json.loads(linea))
                except json.JSONDecodeError: continue
    if not filas: raise ValueError("No hay mediciones")
    sesion=filas[-1].get("sesion")
    filas=[f for f in filas if f.get("sesion")==sesion]
    with open(salida,"x",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=CAMPOS,extrasaction="ignore");w.writeheader();w.writerows(filas)
    return len(filas)
