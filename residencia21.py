"""Planificador de precarga local. Una petición cada vez y confirmación por /api/ps."""
import json
import os
import time
from urllib.request import urlopen

MODELOS=("qwen2.5:1.5b","qwen2.5:3b","qwen3-vl:2b-instruct")
GIB=1024**3

def instalados():
    with urlopen("http://127.0.0.1:11434/api/tags",timeout=3) as r:
        modelos=json.load(r)["models"]
    return {m.get("name",m.get("model")):int(m.get("size") or 0) for m in modelos
            if m.get("name",m.get("model")) in MODELOS}

def cabe(tamano,libre,total,limite):
    # El tamaño en disco solo orienta. Reservar espacio adicional para contexto y ejecución.
    estimado=1.2*tamano+768*1024**2
    return tamano>0 and total>0 and libre-estimado>=max(2*GIB,total*(1-limite/100))

class Reserva:
    def __init__(self,gestor,reloj=time.monotonic,catalogo=instalados):
        self.g=gestor
        self.reloj=reloj
        self.catalogo=catalogo
        self.local={}
        self.revisar=0
        self.reintento={}
        self.fallos={}
        self.bloqueo=0
        self.estable=0
        self.pausa=0
        self.estado="iniciando"
        self.detalle={}
        self.confirmados=set()
        self.limite=min(73,gestor.ram_max-10)
        self.activo=os.getenv("BB8_PRECARGA_QWEN","1")=="1"

    def publicar(self,msg):
        self.estado=msg
        return msg

    def paso(self,libre,total,disponible):
        g=self.g
        t=self.reloj()
        if not self.activo:return self.publicar("precarga desactivada")
        if t>=self.revisar:
            self.local=self.catalogo()
            self.revisar=t+60
        with g.lock:
            if g.ps_error or t-g.ultimo_ps>12:
                self.estable=0
                self.detalle={}
                return self.publicar("esperando confirmación de Ollama")
            vivos={x["modelo"] for x in g.residentes}
            s=g.s
            listo=(disponible and not g.actual and g.cola.empty() and g.permitido(30,True)
                   and (not g.presencia or os.getenv("BB8_PRECARGA_PRESENCIA","1")=="1")
                   and 0<s.ram<self.limite and s.temperatura is not None and 0<s.temperatura<70
                   and s.cpu<65 and (g.cpu_media is not None and g.cpu_media<60))
        if self.confirmados-vivos and t<self.pausa+20:
            self.bloqueo=t+300
        self.confirmados=vivos.intersection(MODELOS)
        detalle={}
        candidato=None
        for m in MODELOS:
            if m in vivos:
                detalle[m]="en memoria"
                self.fallos.pop(m,None)
                self.reintento.pop(m,None)
            elif m not in self.local:detalle[m]="no instalado"
            elif not cabe(self.local[m],libre,total,self.limite):detalle[m]="sin margen de RAM"
            elif t<self.reintento.get(m,0):detalle[m]="esperando reintento"
            elif vivos-set(MODELOS):detalle[m]="otro modelo en uso"
            elif t<self.bloqueo:detalle[m]="pausa por desplazamiento"
            else:
                detalle[m]="pendiente"
                if candidato is None:candidato=m
        self.detalle=detalle
        self.estable=self.estable+1 if listo else 0
        if not candidato:return self.publicar(f"{len(self.confirmados)} de 3 en memoria")
        if self.estable<3 or t<self.pausa:return self.publicar("esperando margen")
        self.estable=0
        self.publicar("cargando "+candidato)
        self.detalle={**detalle,candidato:"cargando"}
        self.fallos[candidato]=self.fallos.get(candidato,0)+1
        try:
            g.chat(candidato,{"messages":[],"options":{"num_ctx":2048}},prioridad=30,
                   timeout=45,contexto={"precarga":True,"multiple":True})
            return self.publicar("verificando "+candidato)
        except Exception as exc:
            return self.publicar(candidato+" · "+type(exc).__name__)
        finally:
            self.pausa=self.reloj()+8
            self.reintento[candidato]=self.reloj()+min(300,15*2**min(5,self.fallos[candidato]-1))

    def ejecutar(self,memoria,disponible,costes):
        while self.activo:
            try:
                vm=memoria()
                self.paso(vm.available,vm.total,disponible())
            except Exception as exc:
                self.estable=0
                self.publicar("Ollama · "+type(exc).__name__)
                time.sleep(8)
            costes.precarga=self.estado
            time.sleep(1)
        costes.precarga=self.publicar("desactivada")
