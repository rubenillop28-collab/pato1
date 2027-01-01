"""Orquestador local: independiente de Flask, cámara y arquitectura CPU."""
from residencia21 import MODELOS
from control25 import Recuperacion
from margen23 import Termica, URGENTE
import json, os, queue, threading, time, urllib.request
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass, field
from collections import deque, Counter
from adaptativo import estado_modelos
from inferencia import transporte_chat, PlazoAgotado

class Cancelado(RuntimeError): pass
class Saturado(RuntimeError): pass

@dataclass
class Situacion:
    modo: str = "observando"
    cpu: float = 0
    ram: float = 0
    temperatura: float | None = None
    emergencia: bool = False
    movimiento: bool = False
    hablando: bool = False
    peticion: bool = False
    activo: bool = True
    vision_fresca: bool = False

def detectar(**d):
    s = Situacion(**d)
    s.modo = ("emergencia" if s.emergencia else "reposo" if not s.activo else
              "desplazamiento" if s.movimiento else "conversacion" if s.hablando or s.peticion else
              "observando")
    return s

@dataclass(order=True)
class Trabajo:
    prioridad: int
    secuencia: int
    modelo: str = field(compare=False)
    payload: dict = field(compare=False)
    cancel: threading.Event = field(compare=False)
    externo: object = field(compare=False)
    futuro: Future = field(compare=False)
    creado: float = field(compare=False)
    limite: float = field(compare=False)
    contexto: dict | None = field(compare=False,default=None)

    al_texto: object = field(compare=False,default=None)

class Gestor:
    def __init__(self, transporte=None, reloj=time.monotonic, iniciar=True, optimizado=False, estable=False, recuperar=False):
        self.recuperacion=Recuperacion() if recuperar else None
        self.optimizado=optimizado
        self.estable=bool(optimizado and estable and os.getenv("BB8_HILOS_ESTABLES","1")=="1")
        self.ultimo_fin={}
        self.politica_hilos="inactivo"
        self.ultimo_ps=float("-inf")
        self.reloj = reloj
        self.transporte = transporte or self.http
        self.cola = queue.PriorityQueue(maxsize=12)
        self.lock = threading.RLock()
        self.s = Situacion()
        self.actual = None
        self.seq = 0
        self.historial = deque(maxlen=50)
        self.totales = Counter()
        self.ahorro = False
        self.presencia = False
        self.termica=Termica()
        self.bloqueo_fondo=""
        self.ultimo_hilo={}
        self.hilos_activos = None
        self.hilos_max = int(os.getenv("BB8_OLLAMA_HILOS","2"))
        self.hilos_compartidos = int(os.getenv("BB8_OLLAMA_HILOS_COMPARTIDOS","1"))
        self.cpu_alta = float(os.getenv("BB8_CPU_ALTA","78"))
        self.cpu_media = None
        self.fondo_alta_desde = None
        self.hilos_texto = int(os.getenv("BB8_OLLAMA_HILOS_TEXTO","2"))
        self.hilos_visual = int(os.getenv("BB8_OLLAMA_HILOS_VISUAL","2"))
        self.hilos_plan = int(os.getenv("BB8_OLLAMA_HILOS_PLAN","2"))
        self.ttl_texto = os.getenv("BB8_OLLAMA_TTL_TEXTO","180s")
        if min(self.hilos_texto,self.hilos_visual,self.hilos_plan)<1:
            raise ValueError("Perfil de hilos inválido")
        if not 1 <= self.hilos_compartidos <= self.hilos_max:
            raise ValueError("Hilos Ollama inválidos")
        self.residentes = []
        self.ps_error = "Pendiente de consulta"
        self.propios = set()
        self.conocidos = {"qwen2.5:1.5b","qwen2.5:3b","qwen3-vl:2b-instruct"}
        self.ram_max = float(os.getenv("BB8_RAM_MAX", "85"))
        self.cpu_fondo = float(os.getenv("BB8_CPU_FONDO", "65"))
        self.temp_max = float(os.getenv("BB8_TEMP_MAX", "85"))
        if iniciar:
            threading.Thread(target=self.worker, daemon=True).start()

    def actualizar(self, s):
        with self.lock:
            self.s = s
            self.cpu_media=s.cpu if self.cpu_media is None else .25*s.cpu+.75*self.cpu_media
            if self.recuperacion:
                self.recuperacion.observar(s,self.cpu_media,self.reloj(),self.bloqueo_fondo)
            self.termica.actualizar(s,self.cpu_media,self.reloj(),self.temp_max)
            fondo=self.actual is not None and self.actual.prioridad>=30
            calentando=fondo and self.es_precarga(self.actual.prioridad,self.actual.modelo,self.actual.contexto)
            if fondo and self.cpu_media>=85:
                if self.fondo_alta_desde is None: self.fondo_alta_desde=self.reloj()
            else: self.fondo_alta_desde=None
            fondo_alta=self.fondo_alta_desde is not None and self.reloj()-self.fondo_alta_desde>=2
            if self.actual and (s.emergencia or not s.activo or s.ram >= self.ram_max or (s.temperatura is not None and s.temperatura >= self.temp_max) or
                (fondo and (self.bloqueo_fondo in URGENTE or (self.presencia and not calentando) or self.ahorro or s.ram>=self.ram_max-8 or s.modo!="observando" or not s.vision_fresca or fondo_alta))):
                self.actual.cancel.set()

    @staticmethod
    def es_precarga(prioridad,modelo,contexto):
        return (prioridad==30 and (modelo==MODELOS[0] or (modelo in MODELOS and (contexto or {}).get("multiple") is True)) and (contexto or {}).get("precarga") is True
                and os.getenv("BB8_PRECARGA_PRESENCIA","1")=="1")

    def permitido(self, prioridad, precarga=False):
        s = self.s
        if not s.activo or s.emergencia or s.ram >= self.ram_max:
            return False
        if s.temperatura is not None and s.temperatura >= self.temp_max:
            return False
        if prioridad >= 30:
            return (not self.bloqueo_fondo and (not self.presencia or precarga) and not self.ahorro and s.cpu < self.cpu_fondo and s.ram < self.ram_max - 8
                    and s.modo == "observando" and s.vision_fresca)
        return True

    def elegir_hilos(self, prioridad, solicitado=None, modelo=None):
        # La petición fija su presupuesto al comenzar; nunca se reinicia una
        # respuesta ya iniciada solo para cambiar el número de hilos.
        with self.lock:
            s=self.s
            presion=max(s.cpu,self.cpu_media or 0)>=self.cpu_alta
            # Recuperar el presupuesto solo con margen actual. El estudio sigue suspendido.
            recuperar=(os.getenv("BB8_RECUPERAR_HILOS","1")=="1" and prioridad==10
                       and modelo=="qwen2.5:1.5b" and s.modo=="conversacion"
                       and s.activo and not s.emergencia and s.vision_fresca
                       and max(s.cpu,self.cpu_media or 0)<70 and 0<s.ram<min(68,self.ram_max-8)
                       and s.temperatura is not None and 0<s.temperatura<min(70,self.temp_max-5))
            compartido=((self.ahorro and not recuperar) or prioridad>=30 or presion or s.movimiento)
            if compartido: limite=self.hilos_compartidos
            elif prioridad<=5: limite=self.hilos_plan
            elif modelo in ("qwen2.5:1.5b","qwen2.5:3b"): limite=self.hilos_texto
            elif modelo=="qwen3-vl:2b-instruct": limite=self.hilos_visual
            else: limite=self.hilos_compartidos if s.vision_fresca or s.modo=="conversacion" else self.hilos_max
            limite=min(limite,self.hilos_max)
            return max(1,min(limite,int(solicitado if solicitado is not None else limite)))

    def cancelar(self):
        with self.lock:
            if self.actual: self.actual.cancel.set()
            with self.cola.mutex:
                for t in self.cola.queue: t.cancel.set()

    def submit(self, modelo, payload, prioridad=10, externo=None, timeout=120, contexto=None, al_texto=None):
        with self.lock:
            if not self.permitido(prioridad,self.es_precarga(prioridad,modelo,contexto)): raise Saturado("IA en espera por recursos o situación")
            self.seq += 1
            t = Trabajo(prioridad, self.seq, modelo, payload, threading.Event(),
                        externo, Future(), self.reloj(), self.reloj()+timeout,contexto,al_texto)
            if prioridad < 30:
                if self.actual and self.actual.prioridad >= 30:
                    self.actual.cancel.set()
                with self.cola.mutex:
                    for pendiente in self.cola.queue:
                        if pendiente.prioridad>=30 and (pendiente.contexto or {}).get("precarga") is True:
                            pendiente.cancel.set()
            try: self.cola.put_nowait(t)
            except queue.Full: raise Saturado("Cola de IA llena")
            return t

    def cancel_manual(self,t):
        return t.cancel.is_set() or (t.externo is not None and t.externo.is_set())
    def cancelado(self,t):
        return self.cancel_manual(t) or self.reloj()>=t.limite
    def verificar(self,t):
        if self.cancel_manual(t): raise Cancelado("Petición cancelada")
        if self.reloj()>=t.limite: raise PlazoAgotado("Plazo total de la petición agotado")

    def chat(self, modelo, payload, prioridad=10, externo=None, timeout=120, contexto=None, al_texto=None):
        t = self.submit(modelo, payload, prioridad, externo, timeout, contexto, al_texto)
        while True:
            if t.futuro.done(): return t.futuro.result()
            self.verificar(t)
            try: return t.futuro.result(timeout=.1)
            except TimeoutError:
                if t.futuro.done(): return t.futuro.result()

    def worker(self):
        while True: self.paso()

    def en_racha(self,modelo):
        return (self.ultimo_hilo.get(modelo)==1 and
                self.reloj()-self.ultimo_fin.get(modelo,float("-inf"))<45)

    def puede_esperar(self,t):
        s=self.s
        return (self.estable and t.modelo in MODELOS[:2] and t.prioridad==10
                and self.ultimo_hilo.get(t.modelo)==2 and self.termica.reducido
                and s.activo and not s.emergencia and not s.movimiento and s.vision_fresca
                and s.temperatura is not None and 0<s.temperatura<min(80,self.temp_max-2)
                and 0<s.ram<min(73,self.ram_max-10) and self.bloqueo_fondo not in URGENTE
                and self.cola.empty() and self.reloj()+.15<t.limite)

    def esperar_recuperacion(self,t):
        # Ceder como máximo 1,2 s, sin mantener el bloqueo del gestor.
        antes=time.monotonic()
        for _ in range(24):
            with self.lock:
                self.verificar(t)
                if not self.puede_esperar(t):break
                self.politica_hilos="esperando margen"
            restante=1.2-(time.monotonic()-antes)
            if restante<=0 or t.cancel.wait(min(.05,restante)):break
        return round(1000*(time.monotonic()-antes),1)

    def fijar(self,t,hilos,opciones):
        s=self.s
        if not self.estable or t.modelo not in MODELOS[:2] or (t.prioridad>=30 and not (t.contexto or {}).get("precarga")):
            return hilos,"adaptativo"
        if (self.termica.reducido or self.bloqueo_fondo in URGENTE or s.movimiento or not s.vision_fresca
                or s.temperatura is None or not 0<s.temperatura<min(75,self.temp_max-5)
                or not 0<s.ram<min(73,self.ram_max-10) or (self.cpu_media or 0)>=92):
            return 1,"protección"
        n=max(1,min(2,self.hilos_max,self.hilos_texto,int(opciones.get("num_thread",2))))
        if self.en_racha(t.modelo):
            if (self.recuperacion and n==2 and t.prioridad==10 and not self.bloqueo_fondo
                    and self.recuperacion.permitir(t.modelo,self.reloj())):
                self.recuperacion.promover(t.modelo,self.reloj())
                return 2,"recuperación con margen"
            return 1,"estable hasta 45 s de reposo"
        return n,"estable"

    def paso(self):
        t = self.cola.get()
        inicio = self.reloj()
        estado, final, texto = "error", {}, ""
        error_tipo, hilos, anterior = None, None, None
        espera_perfil=0
        perfil_hilos=None
        primer_fragmento, primer_texto = None, None
        flujo=None
        try:
            with self.lock:
                self.actual = t
                self.fondo_alta_desde=None
            if self.estable:espera_perfil=self.esperar_recuperacion(t)
            with self.lock:
                self.propios.add(t.modelo)
                self.conocidos.add(t.modelo)
                self.verificar(t)
                if not self.permitido(t.prioridad,self.es_precarga(t.prioridad,t.modelo,t.contexto)): raise Saturado("Presión de recursos")
                multi=(self.optimizado and t.prioridad==30 and t.modelo in MODELOS
                       and (t.contexto or {}).get("multiple") is True and (t.contexto or {}).get("precarga") is True)
                prefijo=multi and (t.contexto or {}).get("calentar_prefijo") is True
                presentes={x["modelo"] for x in self.residentes} if multi else set()
                if multi and (not self.cola.empty() or self.ps_error or self.reloj()-self.ultimo_ps>12 or
                              presentes-set(MODELOS) or self.s.movimiento
                              or (prefijo and (t.modelo not in MODELOS[:2] or presentes!=set(MODELOS)))
                              or (not prefijo and t.modelo in presentes)
                              or self.s.temperatura is None or not 0<self.s.temperatura<70
                              or not 0<self.s.ram<min(73,self.ram_max-10)
                              or self.s.cpu>=65 or self.cpu_media is None or self.cpu_media>=60):
                    raise Saturado("Margen de precarga insuficiente")
                precarga=(not multi and t.prioridad==30 and t.modelo=="qwen2.5:1.5b"
                          and (t.contexto or {}).get("precarga") is True)
                if precarga and (self.ps_error or self.residentes or self.s.temperatura is None or self.s.temperatura>=70 or max(self.s.cpu,self.cpu_media or 100)>=55 or not 0<self.s.ram<68):
                    raise Saturado("Residencia cambió antes de preparar")
                ttl = 0 if self.s.ram >= self.ram_max-10 or t.prioridad >= 30 else self.ttl_texto if t.modelo in ("qwen2.5:1.5b","qwen2.5:3b") else "90s"
                if precarga and self.s.ram<self.ram_max-10:
                    ttl=self.ttl_texto
                if (ttl and not precarga and t.modelo=="qwen2.5:1.5b" and 0<self.s.ram<60
                        and "BB8_OLLAMA_TTL_TEXTO" not in os.environ):
                    ttl=os.getenv("BB8_TTL_AMPLIO","600s")
                if (ttl and not precarga and 0<self.s.ram<50 and t.prioridad==10
                        and t.modelo in ("qwen2.5:3b","qwen3-vl:2b-instruct")
                        and os.getenv("BB8_RESERVA_MODELOS","1")=="1" and "BB8_OLLAMA_TTL_TEXTO" not in os.environ):
                    ttl="300s"
                if (self.optimizado and (multi or t.prioridad<30 or t.modelo in {m["modelo"] for m in self.residentes}) and t.modelo in MODELOS and 0<self.s.ram<min(73,self.ram_max-10)
                        and os.getenv("BB8_RESERVA_MODELOS","1")=="1"):
                    ttl=os.getenv("BB8_OLLAMA_TTL_TEXTO",os.getenv("BB8_TTL_RESIDENTE","30m"))
                elif multi:
                    ttl=self.ttl_texto
            payload = dict(t.payload, model=t.modelo, stream=True, keep_alive=ttl)
            opciones = dict(payload.get("options", {}))
            opciones.setdefault("num_ctx", 2048)
            hilos = self.elegir_hilos(t.prioridad, opciones.get("num_thread"), t.modelo)
            # Una precarga usa el mismo presupuesto que el texto, para evitar otra
            # configuración del runner; solo se admite con amplio margen.
            if precarga:
                hilos=min(self.hilos_max,self.hilos_texto)
            if (self.optimizado and (multi or t.prioridad<30) and os.getenv("BB8_HILOS_ESTABLES","1")=="1" and t.modelo in MODELOS
                and not self.s.movimiento and not self.s.emergencia and self.s.activo
                and self.s.temperatura is not None and 0<self.s.temperatura<min(75,self.temp_max-5)
                and 0<self.s.ram<min(73,self.ram_max-10) and self.s.vision_fresca
                and (self.cpu_media or 0)<92):
                fijo=self.hilos_visual if t.modelo==MODELOS[2] else self.hilos_texto
                hilos=max(1,min(self.hilos_max,fijo,int(opciones.get("num_thread",fijo))))
            if self.optimizado and (self.termica.reducido or self.bloqueo_fondo in URGENTE):
                hilos=min(hilos,self.hilos_compartidos)
            if self.optimizado and t.modelo in MODELOS:
                hilos=min(hilos,2)
            with self.lock:
                self.verificar(t)
                hilos,perfil_hilos=self.fijar(t,hilos,opciones)
                self.politica_hilos=perfil_hilos
                anterior=self.ultimo_hilo.get(t.modelo)
                opciones["num_thread"]=hilos
                self.hilos_activos=hilos
            payload["options"] = opciones
            flujo=self.transporte(payload, lambda: self.cancelado(t))
            for parte in flujo:
                self.verificar(t)
                if primer_fragmento is None: primer_fragmento=self.reloj()
                if parte.get("error"): raise RuntimeError("Error comunicado por Ollama")
                contenido=(parte.get("message") or {}).get("content") or ""
                if contenido and primer_texto is None: primer_texto=self.reloj()
                if contenido and t.al_texto:
                    # Igualar el strip del resultado final, incluso con espacios iniciales.
                    nueva = contenido if texto.strip() else contenido.lstrip()
                    if nueva: t.al_texto(nueva)
                texto += contenido
                if parte.get("done"):
                    final = parte
                    break
            self.verificar(t)
            if not final: raise RuntimeError("Respuesta Ollama incompleta")
            if (final.get("done_reason")=="length" and t.contexto
                    and t.contexto.get("perfil")=="natural"):
                from voz_progresiva import terminar_recorte
                texto=terminar_recorte(texto)
            if t.modelo in MODELOS:
                with self.lock:
                    self.ultimo_hilo[t.modelo]=hilos
                    self.ultimo_fin[t.modelo]=self.reloj()
            estado = "ok"
            t.futuro.set_result(texto.strip())
        except Exception as e:
            if self.cancel_manual(t): e=Cancelado("Petición cancelada")
            elif self.reloj()>=t.limite: e=PlazoAgotado("Plazo total de la petición agotado")
            estado = "cancelado" if isinstance(e, Cancelado) else "error"
            error_tipo=type(e).__name__
            t.futuro.set_exception(e)
        finally:
            if hasattr(flujo,"close"):
                try: flujo.close()
                except Exception: pass
            dur = final.get("eval_duration") or 0
            with self.lock:
                self.totales[estado]+=1
                self.historial.append({"id":t.secuencia,"modelo":t.modelo,"estado":estado,
                    "perfil_hilos":perfil_hilos,"espera_perfil_ms":espera_perfil,
                    "cambio_hilos":anterior!=hilos if anterior is not None else None,
                    "error_tipo":error_tipo,"hilos":hilos,"prioridad":t.prioridad,"contexto":t.contexto,
                    "ttl":locals().get("ttl"),"cola_ms":round((inicio-t.creado)*1000,1),
                    "total_ms":round((self.reloj()-inicio)*1000,1),
                    "carga_ms":round(final["load_duration"]/1e6,1) if isinstance(final.get("load_duration"),(int,float)) else None,
                    "primer_fragmento_ms":round((primer_fragmento-inicio)*1000,1) if primer_fragmento is not None else None,
                    "primer_texto_ms":round((primer_texto-inicio)*1000,1) if primer_texto is not None else None,
                    "prompt_tokens":final.get("prompt_eval_count"),
                    "prompt_ms":round(final["prompt_eval_duration"]/1e6,1) if isinstance(final.get("prompt_eval_duration"),(int,float)) else None,
                    "generacion_ms":round(dur/1e6,1) if dur else None,
                    "fin":final.get("done_reason"),
                    "tokens":final.get("eval_count",0),
                    "tokens_s":round(final.get("eval_count",0)*1e9/dur,2) if dur and not (t.contexto or {}).get("precarga") else None})
                self.actual = None
                self.hilos_activos = None
            self.cola.task_done()

    @staticmethod
    def http(payload, cancelado):
        yield from transporte_chat(payload,cancelado)

    def residentes_poll(self):
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/ps",timeout=2) as r:
                modelos=json.load(r).get("models",[])
            with self.lock:
                self.residentes=[{"modelo":m.get("name",m.get("model")), "bytes":m.get("size"),"bytes_gpu":m.get("size_vram")} for m in modelos]
                self.ps_error=None
                self.ultimo_ps=self.reloj()
        except Exception as e:
            with self.lock:
                self.ps_error=str(e)
                self.residentes=[]
        # TTL evita acumulación. Si RAM está alta y no hay tarea activa,
        # descarga proactivamente solo modelos usados por este gestor.
        with self.lock:
            if self.actual or not self.cola.empty() or self.s.ram < self.ram_max-5: return
            candidatos=[m["modelo"] for m in self.residentes if m["modelo"] in self.propios]
        for modelo in candidatos:
            with self.lock:
                if self.actual or not self.cola.empty(): break
                try:
                    req=urllib.request.Request("http://127.0.0.1:11434/api/generate",data=json.dumps({"model":modelo,"keep_alive":0}).encode(),headers={"Content-Type":"application/json"})
                    with urllib.request.urlopen(req,timeout=2) as r: r.read()
                except Exception: pass

    def estado(self):
        with self.lock:
            with self.cola.mutex:
                pendientes=[t.modelo for t in self.cola.queue if not self.cancelado(t)]
            modelos=estado_modelos(self.conocidos,self.residentes,self.actual.modelo if self.actual else None,pendientes,self.ps_error)
            return {"modelos":modelos,"situacion":self.s.modo,"trabajo":self.actual.modelo if self.actual else None,
                    "perfil_hilos":self.politica_hilos,"sesion_estable":self.estable,"termica_reducida":self.termica.reducido,"cola":self.cola.qsize(),"residentes":list(self.residentes),"error_residencia":self.ps_error,"ram_max":self.ram_max,"cpu_fondo":self.cpu_fondo,
                    "inferencias":list(self.historial)[-10:],"totales":dict(self.totales),
                    "hilos_activos":self.hilos_activos,"hilos_max":self.hilos_max,
                    "hilos_compartidos":self.hilos_compartidos,"cpu_media":self.cpu_media}
