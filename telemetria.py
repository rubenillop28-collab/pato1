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
import io
from collections import deque

from monitor import CAMPOS, registro

_IO=threading.RLock()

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
            procs=list(psutil.process_iter(["pid","ppid","name","create_time","cpu_times","memory_info"],ad_value=None))
        except (psutil.Error,OSError):
            with self.lock: self.datos={}
            self.prev={}
            return
        # Identificar el árbol entero: un runner puede llamarse "runner",
        # no "ollama". No se consultan ni registran argumentos de procesos.
        infos=[p.info for p in procs if p.info]
        ollama={d["pid"] for d in infos if (d.get("name") or "").lower().startswith("ollama")}
        while True:
            hijos={d["pid"] for d in infos if d.get("ppid") in ollama}
            if hijos<=ollama: break
            ollama.update(hijos)
        nuevo={}
        desglose={}
        suma={k:{"cpu":0.0,"rss":0,"n":0,"medidos":0} for k in ("robot","ollama")}
        for d in infos:
            tipo="ollama" if d["pid"] in ollama else "robot" if d["pid"] in grupo else None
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
                uso=100*(total-anterior[1])/(ahora-anterior[0])/self.ncpu
                r["cpu"]+=uso
                if tipo=="ollama":
                    desglose[str(d["pid"])]=round(uso,2)
                r["medidos"]+=1
        self.prev=nuevo
        datos={"cpu_ollama_pid":json.dumps(desglose)}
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
        self.eventos_vistos=deque(maxlen=256)
        self.handler=RotatingFileHandler(self.directorio/"rendimiento.jsonl",maxBytes=max_bytes,backupCount=copias,encoding="utf-8")
    def escribir(self, datos, segundo):
        fila=registro(datos,segundo,None)
        fila["sesion"]=self.sesion
        fila["utc_epoch"]=round(time.time(),3)
        claves=("id","fin","modelo","estado","error_tipo","hilos","cambio_hilos","perfil_hilos","espera_perfil_ms","prioridad","cola_ms","total_ms",
                "contexto","carga_ms","primer_fragmento_ms","primer_texto_ms","prompt_tokens","prompt_ms","generacion_ms","tokens","tokens_s")
        eventos=[{k:i.get(k) for k in claves} for i in datos.get("ia",{}).get("inferencias",[])
                 if isinstance(i.get("id"),int) and i["id"] not in self.eventos_vistos]
        if eventos: fila["ia_eventos"]=json.dumps(eventos,ensure_ascii=False)
        # Lista blanca: no chat, imágenes ni objetos.
        with _IO:
            self.handler.emit(logging.LogRecord("telemetria",logging.INFO,"",0,json.dumps(fila,ensure_ascii=False),(),None))
        self.eventos_vistos.extend(e["id"] for e in eventos)
    def cerrar(self): self.handler.close()

def leer_filas(directorio):
    """Lectura acotada a los cuatro ficheros conocidos, sin rutas del cliente."""
    base=Path(directorio)/"rendimiento.jsonl"
    filas=[]
    with _IO:
        for ruta in [Path(str(base)+f".{i}") for i in (3,2,1)]+[base]:
            try:
                with ruta.open(encoding="utf-8") as reader:
                    for linea in reader:
                        try:
                            fila=json.loads(linea)
                            if isinstance(fila,dict) and isinstance(fila.get("sesion"),str): filas.append(fila)
                        except json.JSONDecodeError: continue
            except FileNotFoundError: continue
    return filas

def sesiones(directorio):
    grupos={}
    for f in leer_filas(directorio):
        id=f["sesion"]
        g=grupos.setdefault(id,{"id":id,"version":f.get("version"),"inicio":f.get("utc_epoch"),"muestras":0})
        g["muestras"]+=1
        g["segundos"]=f.get("segundo")
    return list(reversed(list(grupos.values())))

def filas_sesion(directorio,sesion=None):
    filas=leer_filas(directorio)
    if not filas: raise ValueError("No hay mediciones")
    id=sesion or filas[-1]["sesion"]
    salida=[f for f in filas if f["sesion"]==id]
    if not salida: raise ValueError("Sesión no disponible")
    return salida

def escribir_csv(f,filas):
    w=csv.DictWriter(f,fieldnames=CAMPOS,extrasaction="ignore");w.writeheader();w.writerows(filas)

def csv_bytes(directorio,sesion=None):
    filas=filas_sesion(directorio,sesion)
    f=io.StringIO(newline="")
    escribir_csv(f,filas)
    return f.getvalue().encode("utf-8"),filas[-1]["sesion"]

def exportar(directorio,salida,sesion=None):
    filas=filas_sesion(directorio,sesion)
    with open(salida,"x",newline="",encoding="utf-8") as f: escribir_csv(f,filas)
    return len(filas)
