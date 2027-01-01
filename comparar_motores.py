"""Benchmark aislado CPU: pesos idénticos, prompt raw, sin cámara ni motores.
No cambia el motor de producción. Sólo arranca/cierra su propio llama-server.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import statistics
import subprocess
import tempfile
import time
import threading
import urllib.request
from urllib.error import URLError
from contexto import IDENTIDAD_COMPACTA

MODELO="qwen2.5:1.5b"
BASE=Path.home()/"bb8-motores"
OLLAMA="http://127.0.0.1:11434"
PREGUNTAS=[
    "¿Qué eres?",
    "Explica en una frase por qué llueve.",
    "¿Para qué sirve un motor eléctrico?",
    "¿Qué ventajas ofrece una batería recargable?",
    "Cuenta un chiste breve sobre robots.",
]
STOP=["<|im_end|>","<|im_start|>"]
CAMPOS=["motor","orden","ronda","pregunta_id","hilos","contexto_max","batch","sha256","commit_llama",
        "total_ms","primer_texto_ms","prompt_ms","prompt_tokens","cache_tokens","generacion_ms","tokens","tokens_s","carga_ms","cpu_media","cpu_max","ram_media","muestras_recursos","arranque_servidor_ms","respuesta"]
def prompt(pregunta):
    return "<|im_start|>system\n"+IDENTIDAD_COMPACTA+"<|im_end|>\n<|im_start|>user\n"+pregunta+"<|im_end|>\n<|im_start|>assistant\n"

def request(url,payload=None,timeout=120):
    req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,
                              headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.load(r)

def stream(url,payload,sse=False):
    inicio=time.monotonic();primer=None;texto=[];final={}
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=120) as r:
        for linea in r:
            if not linea.strip():continue
            if sse:
                if not linea.startswith(b"data:"):continue
                linea=linea[5:].strip()
                if linea==b"[DONE]":break
            parte=json.loads(linea)
            if parte.get("error"):raise RuntimeError("El motor devolvió un error")
            contenido=parte.get("content" if sse else "response","")
            if contenido:
                if primer is None:primer=round((time.monotonic()-inicio)*1000,1)
                texto.append(contenido)
            if parte.get("stop" if sse else "done") is True:final=parte;break
    if not final:raise RuntimeError("Stream incompleto")
    return final,"".join(texto),primer,round((time.monotonic()-inicio)*1000,1)

def ms(value):return round(value/1e6,2) if isinstance(value,(int,float)) else None
def rate(n,t):return round(n*1000/t,2) if isinstance(n,(int,float)) and isinstance(t,(int,float)) and t>0 else None

def inferir(motor,base,pregunta,hilos):
    p=prompt(pregunta)
    if motor=="ollama":
        final,txt,prim,total=stream(base+"/api/generate",{
            "model":MODELO,"prompt":p,"raw":True,"stream":True,"keep_alive":"5m",
            "options":{"num_ctx":2048,"num_thread":hilos,"num_gpu":0,"num_batch":128,"num_predict":48,
                       "seed":42,"temperature":0,"top_k":1,"top_p":1,"repeat_penalty":1.0,"stop":STOP}})
        g=ms(final.get("eval_duration"));n=final.get("eval_count")
        return {"total_ms":total,"primer_texto_ms":prim,"prompt_ms":ms(final.get("prompt_eval_duration")),
            "prompt_tokens":final.get("prompt_eval_count"),"generacion_ms":g,"tokens":n,"tokens_s":rate(n,g),
            "carga_ms":ms(final.get("load_duration")),"respuesta":txt}
    final,txt,prim,total=stream(base+"/completion",{"prompt":p,"stream":True,"n_predict":48,
        "temperature":0,"top_k":1,"top_p":1,"seed":42,"repeat_penalty":1.0,"stop":STOP,"cache_prompt":True,"id_slot":0},True)
    t=final.get("timings",{});g=t.get("predicted_ms");n=t.get("predicted_n")
    return {"total_ms":total,"primer_texto_ms":prim,"prompt_ms":t.get("prompt_ms"),
            "prompt_tokens":t.get("prompt_n"),"cache_tokens":t.get("cache_n"),"generacion_ms":g,"tokens":n,
            "tokens_s":rate(n,g),"respuesta":txt}

def inferir_medido(motor,url,pregunta,hilos):
    """Métricas globales del SO; no atribución falsa por proceso. psutil del venv."""
    try:import psutil
    except ImportError:raise RuntimeError("Usa ~/monitor/venv/bin/python para medir CPU y RAM")
    fin=threading.Event();muestras=[]
    def tomar():
        psutil.cpu_percent()
        while not fin.wait(.2):
            muestras.append((psutil.cpu_percent(),psutil.virtual_memory().percent))
    hilo=threading.Thread(target=tomar,daemon=True);hilo.start()
    try: r=inferir(motor,url,pregunta,hilos)
    finally:fin.set();hilo.join()
    r.update(cpu_media=round(statistics.mean(x[0] for x in muestras),2) if muestras else None,
             cpu_max=max((x[0] for x in muestras),default=None),
             ram_media=round(statistics.mean(x[1] for x in muestras),2) if muestras else None,
             muestras_recursos=len(muestras))
    return r

def verificar_pesos(archivo):
    modelfile=subprocess.check_output(["ollama","show","--modelfile",MODELO],text=True,timeout=15)
    m=re.search(r"^FROM /[^\n]*/sha256-([a-f0-9]{64})\s*$",modelfile,re.M)
    if not m:raise RuntimeError("No se pudo verificar el hash del modelo local")
    with archivo.open("rb") as f:
        if f.read(4)!=b"GGUF":raise RuntimeError("El modelo no es un GGUF")
        f.seek(0)
        digest=hashlib.sha256()
        for bloque in iter(lambda:f.read(1024*1024),b""):digest.update(bloque)
        h=digest.hexdigest()
    if h!=m.group(1):raise RuntimeError("Los pesos no son idénticos; comparación cancelada")
    return h

def comprobar_robot():
    with socket.socket() as s:
        s.settimeout(.5)
        if s.connect_ex(("127.0.0.1",5000))==0:
            raise RuntimeError("BB-8 sigue activo en puerto 5000. Detén el servicio antes de medir.")
def desocupar_ollama():
    modelos=request(OLLAMA+"/api/ps").get("models",[])
    otros=[m.get("name",m.get("model")) for m in modelos if m.get("name",m.get("model"))!=MODELO]
    if otros:raise RuntimeError("Otros modelos Ollama siguen residentes. Cierra las otras cargas antes de medir: "+str(otros))
    if modelos:
        request(OLLAMA+"/api/generate",{"model":MODELO,"keep_alive":0})
        for _ in range(20):
            if not request(OLLAMA+"/api/ps").get("models"):return
            time.sleep(.5)
        raise RuntimeError("Ollama no liberó el modelo a tiempo")
def iniciar_servidor(binario,archivo,hilos,log,port=18081):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1",port))==0:raise RuntimeError("Puerto de benchmark ocupado")
    cmd=[str(binario),"-m",str(archivo),"--host","127.0.0.1","--port",str(port),
         "-c","2048","-t",str(hilos),"-tb",str(hilos),"-b","128","-ub","128","-np","1","-ngl","0"]
    p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
    url=f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            if p.poll() is not None:raise RuntimeError("llama-server terminó durante el arranque")
            try:
                if request(url+"/health",timeout=1).get("status")=="ok":return p,url
            except (OSError,URLError,ValueError):pass
            time.sleep(.5)
        raise RuntimeError("llama-server no estuvo listo a tiempo")
    except BaseException:
        detener(p);raise
def detener(p):
    if p.poll() is None:
        p.terminate()
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gguf",type=Path,default=BASE/"modelos/qwen2.5-1.5b.gguf")
    p.add_argument("--binario",type=Path,default=BASE/"llama.cpp/build/bin/llama-server")
    p.add_argument("--hilos",type=int,choices=[1,2,3,4],default=2)
    p.add_argument("--rondas",type=int,choices=range(1,4),default=1)
    p.add_argument("--orden",choices=["ollama","llama"],default="ollama")
    p.add_argument("--salida",default=time.strftime("comparacion_%Y%m%d_%H%M%S.csv"))
    a=p.parse_args()
    comprobar_robot()
    if not a.binario.is_file() or not a.gguf.is_file():p.error("Ejecuta preparar_motor.sh primero")
    if Path(a.salida).exists():p.error("El CSV ya existe; usa otro nombre")
    hash_=verificar_pesos(a.gguf)
    commit=(BASE/"llama_commit.txt").read_text().strip() if (BASE/"llama_commit.txt").exists() else "no registrado"
    orden=[a.orden,"llama" if a.orden=="ollama" else "ollama"]
    filas=[]
    with open(a.salida,"x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=CAMPOS);w.writeheader();f.flush()
        for motor in orden:
            comprobar_robot();desocupar_ollama()
            servidor=None
            with tempfile.TemporaryFile(mode="w+b") as log:
                try:
                    url=OLLAMA
                    arranque=None
                    if motor=="llama":
                        inicio=time.monotonic();servidor,url=iniciar_servidor(a.binario,a.gguf,a.hilos,log)
                        arranque=round((time.monotonic()-inicio)*1000,1)
                    # Se registra calentamiento separado (ronda 0) sin promediarlo.
                    r=inferir_medido(motor,url,"Di hola.",a.hilos)
                    w.writerow(dict(motor=motor,orden=a.orden,ronda=0,pregunta_id=0,hilos=a.hilos,
                        contexto_max=2048,batch=128,sha256=hash_,commit_llama=commit,arranque_servidor_ms=arranque,**r));f.flush()
                    for ronda in range(1,a.rondas+1):
                        for i,q in enumerate(PREGUNTAS,1):
                            comprobar_robot()
                            r=inferir_medido(motor,url,q,a.hilos)
                            fila=dict(motor=motor,orden=a.orden,ronda=ronda,pregunta_id=i,hilos=a.hilos,
                                contexto_max=2048,batch=128,sha256=hash_,commit_llama=commit,**r)
                            filas.append(fila);w.writerow(fila);f.flush()
                            print(motor,ronda,i,r["total_ms"],"ms",r["tokens_s"],"tokens/s",flush=True)
                except BaseException:
                    if motor=="llama":
                        log.seek(0,2);log.seek(max(0,log.tell()-4000));print(log.read().decode(errors="replace"))
                    raise
                finally:
                    if servidor:detener(servidor)
                    if motor=="ollama":
                        try:desocupar_ollama()
                        except Exception as e:print("No se pudo verificar descarga:",type(e).__name__)
    for motor in orden:
        m=[f for f in filas if f["motor"]==motor]
        print(motor,"media total ms:",round(statistics.mean(f["total_ms"] for f in m),1))
        cpu=[f["cpu_media"] for f in m if f["cpu_media"] is not None]
        if cpu: print(motor,"CPU media por petición (%):",round(statistics.mean(cpu),1))
    print("Guardado:",a.salida)

if __name__=="__main__":main()
