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
    def __init__(self,gestor,reloj=time.monotonic,catalogo=instalados,perfil=None,doble=False):
        self.g=gestor
        self.reloj=reloj
        self.catalogo=catalogo
        self.perfil=perfil
        self.inicio=reloj()
        self.motivo="iniciando"
        self.calentar=perfil in ("natural","adaptativo") and os.getenv("BB8_PREFIJO","1")=="1"
        self.prefijo="pendiente" if self.calentar else "omitido"
        self.presupuesto=doble
        self.doble=doble and self.calentar and os.getenv("BB8_PREFIJO_3B","1")=="1"
        self.segundo="pendiente" if self.doble else "omitido"
        self.ms3=None
        self.intentos3=0
        self.proximo3=0
        self.intentos=0
        self.proximo=0
        self.duracion=None
        self.listo_s=None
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

    def informe(self):
        with self.g.lock:
            vigente=(not self.g.ps_error and self.reloj()-self.g.ultimo_ps<=12
                     and set(MODELOS)<={x["modelo"] for x in self.g.residentes})
        listo=bool(self.activo and vigente and len(self.confirmados)==3
                   and self.prefijo in ("completado","omitido") and self.segundo in ("completado","omitido") and self.listo_s is not None)
        falta=" | ".join(m+" "+v for m,v in self.detalle.items() if v!="en memoria")
        return dict(listo=listo,prefijo3=self.segundo,prefijo3_ms=self.ms3,prefijo=self.prefijo,prefijo_ms=self.duracion,
                    listo_s=self.listo_s,motivo="" if listo else
                    " · ".join(filter(None,[self.estado,falta,self.motivo])))

    def preparar(self,t,vivos):
        grande=self.prefijo in ("completado","omitido")
        if grande and self.segundo in ("completado","omitido"):
            if self.listo_s is None:self.listo_s=round(t-self.inicio,2)
            return
        if vivos-set(MODELOS):
            self.motivo="modelo externo en uso"
            return
        intentos=self.intentos3 if grande else self.intentos
        proximo=self.proximo3 if grande else self.proximo
        if intentos>=3:
            self.motivo="agotados tres intentos de calentamiento"
            return
        if t<proximo:
            self.motivo=f"reintento de prefijo en {int(proximo-t)+1} s"
            return
        if self.motivo:return
        from contexto import Contexto
        from dialogo import preparar
        frase="Razona en pocas palabras." if grande else "Hola."
        modelo,payload,_=preparar(Contexto(),frase,self.perfil)
        payload["options"].update(num_predict=1,num_ctx=2048)
        if grande:
            self.segundo="calentando"
            self.intentos3+=1
        else:
            self.prefijo="calentando"
            self.intentos+=1
        self.publicar("preparando "+modelo)
        try:
            self.g.chat(modelo,payload,prioridad=30,timeout=55 if grande else 35,
                        contexto={"precarga":True,"multiple":True,"calentar_prefijo":True})
        except Exception as exc:
            if grande:
                self.segundo=type(exc).__name__
                self.proximo3=self.reloj()+15*self.intentos3
            else:
                self.prefijo=type(exc).__name__
                self.proximo=self.reloj()+15*self.intentos
            self.estable=0
        else:
            ms=round((self.reloj()-t)*1000,1)
            if grande:
                self.ms3=ms
                self.segundo="completado"
            else:
                self.duracion=ms
                self.prefijo="completado"
            self.estable=0
            if self.segundo in ("completado","omitido"):
                self.listo_s=round(self.reloj()-self.inicio,2)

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
                self.motivo="estado de residencia no confirmado"
                self.detalle={}
                return self.publicar("esperando confirmación de Ollama")
            vivos={x["modelo"] for x in g.residentes}
            s=g.s
            causas=[]
            if self.presupuesto and libre<3*GIB:causas.append("menos de 3 GiB disponibles")
            if disponible is not True:causas.append(str(disponible or "aplicación ocupada"))
            if not s.activo or s.emergencia or s.movimiento:causas.append("pausa, emergencia o movimiento")
            if g.actual or not g.cola.empty():causas.append("cola de IA ocupada")
            if g.presencia and os.getenv("BB8_PRECARGA_PRESENCIA","1")!="1":causas.append("presencia")
            if not s.vision_fresca:causas.append("visión antigua")
            if s.modo!="observando":causas.append(s.modo)
            if g.ahorro:causas.append("ahorro activo")
            if not 0<s.ram<self.limite:causas.append(f"RAM {s.ram:.1f}% (límite {self.limite}%)")
            if s.temperatura is None:causas.append("sin temperatura")
            elif not 0<s.temperatura<min(70,g.temp_max):causas.append(f"temperatura {s.temperatura:.1f} °C")
            if s.cpu>=min(65,g.cpu_fondo):causas.append(f"CPU {s.cpu:.1f}%")
            if g.cpu_media is None:causas.append("sin media CPU")
            elif g.cpu_media>=60:causas.append(f"media CPU {g.cpu_media:.1f}%")
            if not causas and not g.permitido(30,True):causas.append("protección del gestor")
            listo=not causas
        if MODELOS[1] in self.confirmados-vivos and self.doble:
            self.segundo="pendiente"
            self.ms3=None
            self.intentos3=0
            self.proximo3=0
        if MODELOS[0] in self.confirmados-vivos and self.calentar:
            self.prefijo="pendiente"
            self.intentos=0
            self.duracion=None
            self.proximo=0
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
            elif (not cabe(self.local[m],libre,total,self.limite)
                  or (self.presupuesto and libre-1.2*self.local[m]-768*1024**2<3*GIB)):detalle[m]="sin margen de RAM"
            elif t<self.reintento.get(m,0):detalle[m]="esperando reintento"
            elif vivos-set(MODELOS):detalle[m]="otro modelo en uso"
            elif t<self.bloqueo:detalle[m]="pausa por desplazamiento"
            else:
                detalle[m]="pendiente"
                if candidato is None:candidato=m
        self.detalle=detalle
        self.estable=self.estable+1 if listo else 0
        if t<self.pausa:causas.append(f"pausa entre cargas {int(self.pausa-t)+1} s")
        elif listo and self.estable<3:causas.append(f"estabilidad {self.estable}/3")
        self.motivo=", ".join(causas)
        if len(self.confirmados)==3:self.preparar(t,vivos)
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
                self.confirmados.clear()
                self.publicar("Ollama · "+type(exc).__name__)
                time.sleep(8)
            costes.precarga=self.estado
            time.sleep(1)
        costes.precarga=self.publicar("desactivada")
