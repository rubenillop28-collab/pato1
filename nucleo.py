"""Orquestador local: independiente de Flask, cámara y arquitectura CPU."""
import json, os, queue, threading, time, urllib.request
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass, field
from collections import deque, Counter
from adaptativo import estado_modelos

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

class Gestor:
    def __init__(self, transporte=None, reloj=time.monotonic, iniciar=True):
        self.reloj = reloj
        self.transporte = transporte or self.http
        self.cola = queue.PriorityQueue(maxsize=12)
        self.lock = threading.RLock()
        self.s = Situacion()
        self.actual = None
        self.seq = 0
        self.historial = deque(maxlen=50)
        self.totales = Counter()
        self.hilos_activos = None
        self.hilos_max = int(os.getenv("BB8_OLLAMA_HILOS","2"))
        self.hilos_compartidos = int(os.getenv("BB8_OLLAMA_HILOS_COMPARTIDOS","1"))
        self.cpu_alta = float(os.getenv("BB8_CPU_ALTA","78"))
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
            if self.actual and (s.emergencia or not s.activo or s.ram >= self.ram_max or (s.temperatura is not None and s.temperatura >= self.temp_max) or
                (self.actual.prioridad >= 30 and not self.permitido(30))):
                self.actual.cancel.set()

    def permitido(self, prioridad):
        s = self.s
        if not s.activo or s.emergencia or s.ram >= self.ram_max:
            return False
        if s.temperatura is not None and s.temperatura >= self.temp_max:
            return False
        if prioridad >= 30:
            return (s.cpu < self.cpu_fondo and s.ram < self.ram_max - 8
                    and s.modo == "observando" and s.vision_fresca)
        return True

    def elegir_hilos(self, prioridad, solicitado=None):
        # La petición fija su presupuesto al comenzar; nunca se reinicia una
        # respuesta ya iniciada solo para cambiar el número de hilos.
        with self.lock:
            s=self.s
            compartido=(prioridad>=30 or s.cpu>=self.cpu_alta or s.vision_fresca
                        or s.modo in ("conversacion","desplazamiento"))
            limite=self.hilos_compartidos if compartido else self.hilos_max
            return max(1,min(limite,int(solicitado if solicitado is not None else limite)))

    def cancelar(self):
        with self.lock:
            if self.actual: self.actual.cancel.set()
            with self.cola.mutex:
                for t in self.cola.queue: t.cancel.set()

    def submit(self, modelo, payload, prioridad=10, externo=None, timeout=120):
        with self.lock:
            if not self.permitido(prioridad): raise Saturado("IA en espera por recursos o situación")
            self.seq += 1
            t = Trabajo(prioridad, self.seq, modelo, payload, threading.Event(),
                        externo, Future(), self.reloj(), self.reloj()+timeout)
            if self.actual and self.actual.prioridad >= 30 and prioridad < 30:
                self.actual.cancel.set()
            try: self.cola.put_nowait(t)
            except queue.Full: raise Saturado("Cola de IA llena")
            return t

    def cancelado(self, t):
        return t.cancel.is_set() or (t.externo is not None and t.externo.is_set()) or self.reloj() >= t.limite

    def chat(self, modelo, payload, prioridad=10, externo=None, timeout=120):
        t = self.submit(modelo, payload, prioridad, externo, timeout)
        while True:
            if self.cancelado(t):
                t.cancel.set()
                raise Cancelado("Petición cancelada o vencida")
            try: return t.futuro.result(timeout=.1)
            except TimeoutError:
                if t.futuro.done(): return t.futuro.result()

    def worker(self):
        while True: self.paso()

    def paso(self):
        t = self.cola.get()
        inicio = self.reloj()
        estado, final, texto = "error", {}, ""
        error_tipo, hilos = None, None
        try:
            with self.lock:
                self.actual = t
                self.propios.add(t.modelo)
                self.conocidos.add(t.modelo)
                if self.cancelado(t): raise Cancelado("Trabajo cancelado")
                if not self.permitido(t.prioridad): raise Saturado("Presión de recursos")
                ttl = 0 if self.s.ram >= self.ram_max-10 or t.prioridad >= 30 else "90s"
            payload = dict(t.payload, model=t.modelo, stream=True, keep_alive=ttl)
            opciones = dict(payload.get("options", {}))
            opciones.setdefault("num_ctx", 2048)
            hilos = self.elegir_hilos(t.prioridad, opciones.get("num_thread"))
            opciones["num_thread"] = hilos
            with self.lock: self.hilos_activos=hilos
            payload["options"] = opciones
            for parte in self.transporte(payload, lambda: self.cancelado(t)):
                if self.cancelado(t): raise Cancelado("Trabajo interrumpido")
                if parte.get("error"): raise RuntimeError(parte["error"])
                texto += parte.get("message", {}).get("content", "")
                if parte.get("done"): final = parte
            if self.cancelado(t): raise Cancelado("Trabajo interrumpido")
            if not final: raise RuntimeError("Respuesta Ollama incompleta")
            estado = "ok"
            t.futuro.set_result(texto.strip())
        except Exception as e:
            estado = "cancelado" if self.cancelado(t) or isinstance(e, Cancelado) else "error"
            error_tipo=type(e).__name__
            t.futuro.set_exception(e)
        finally:
            dur = final.get("eval_duration") or 0
            with self.lock:
                self.totales[estado]+=1
                self.historial.append({"id":t.secuencia,"modelo":t.modelo,"estado":estado,
                    "error_tipo":error_tipo,"hilos":hilos,"prioridad":t.prioridad,
                    "cola_ms":round((inicio-t.creado)*1000,1),
                    "total_ms":round((self.reloj()-inicio)*1000,1),
                    "carga_ms":round(final.get("load_duration",0)/1e6,1),
                    "tokens":final.get("eval_count",0),
                    "tokens_s":round(final.get("eval_count",0)*1e9/dur,2) if dur else None})
                self.actual = None
                self.hilos_activos = None
            self.cola.task_done()

    @staticmethod
    def http(payload, cancelado):
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat",
             data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        # Cierre del stream al detectar cancelación. Un bloqueo de red puede durar
        # hasta el timeout de lectura; el servidor puede seguir brevemente calculando.
        with urllib.request.urlopen(req, timeout=30) as r:
            for linea in r:
                if cancelado(): raise Cancelado("Stream cancelado")
                if linea.strip(): yield json.loads(linea)

    def residentes_poll(self):
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/ps",timeout=2) as r:
                modelos=json.load(r).get("models",[])
            with self.lock:
                self.residentes=[{"modelo":m.get("name",m.get("model")), "bytes":m.get("size"),"bytes_gpu":m.get("size_vram")} for m in modelos]
                self.ps_error=None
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
                    "cola":self.cola.qsize(),"residentes":list(self.residentes),"error_residencia":self.ps_error,"ram_max":self.ram_max,"cpu_fondo":self.cpu_fondo,
                    "inferencias":list(self.historial)[-10:],"totales":dict(self.totales),
                    "hilos_activos":self.hilos_activos,"hilos_max":self.hilos_max,
                    "hilos_compartidos":self.hilos_compartidos}
