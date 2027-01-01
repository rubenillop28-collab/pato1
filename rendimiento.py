"""Instrumentación de coste por etapa. CPU del hilo llamante, no de sus workers."""
import threading
import time
from collections import defaultdict

ETAPAS=("yolo","vision","memoria","jpeg","vosk","audio")
CAMPOS=tuple(f"{e}_{k}" for e in ETAPAS for k in ("n","wall_ms","hilo_ms"))+("tamano","foco","aplazadas","precarga","cache_voz","wav_bytes","wav_aciertos","wav_numeros","wav_descartados","audio_bytes","audio_tope","audio_aciertos","audio_entradas","audio_expulsados")
class Costes:
    def __init__(self):
        self.lock=threading.Lock()
        self.totales=defaultdict(lambda:[0,0.,0.])
        self.tamano=416
        self.aplazadas=0
        self.foco=False
        self.precarga="pendiente"

    def medir(self,etapa,func,*args,**kw):
        t,c=time.perf_counter(),time.thread_time()
        try:
            return func(*args,**kw)
        finally:
            wall,hilo=(time.perf_counter()-t)*1000,(time.thread_time()-c)*1000
            with self.lock:
                r=self.totales[etapa]
                r[0]+=1
                r[1]+=wall
                r[2]+=hilo

    def estado(self,cache_voz=0):
        with self.lock:
            d={}
            for e in ETAPAS:
                n,w,h=self.totales[e]
                d.update({e+"_n":n,e+"_wall_ms":round(w,2),e+"_hilo_ms":round(h,2)})
            return dict(d,tamano=self.tamano,foco=self.foco,aplazadas=self.aplazadas,precarga=self.precarga,cache_voz=cache_voz)

def foco_texto(trabajo,simulacion,prioridad,emergencia,fresca,habilitado=True):
    return bool(habilitado and simulacion and trabajo is not None
                and (trabajo.prioridad==10 or (trabajo.prioridad==30 and
                     (getattr(trabajo,"contexto",None) or {}).get("calentar_prefijo") is True))
                and trabajo.modelo in ("qwen2.5:1.5b","qwen2.5:3b")
                and not prioridad and not emergencia and fresca)

def margen_precarga(s,media):
    return (s.activo and s.modo=="observando" and s.vision_fresca and not s.emergencia
            and 0<s.ram<68 and s.temperatura is not None and 0<s.temperatura<70
            and max(s.cpu,media if media is not None else 100)<55)

def tamano_yolo(foco,simulacion,prioridad,emergencia,ligero):
    return 352 if ligero and foco and simulacion and not prioridad and not emergencia else 416

def reducir_carga(modo,cpu,media,presion=False):
    return modo=="1" or (modo=="auto" and (presion or (cpu>=85 and media is not None and media>=75)))
