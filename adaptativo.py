"""Políticas de carga sin dependencias de cámara ni de GPU."""
import math
import os
import threading
import time
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    ejecutar: bool
    perfil: str
    demora: float
    jpeg_hz: int

class PoliticaVision:
    """No modifica el umbral de seguridad ni inventa detecciones recientes."""
    def __init__(self, reloj=time.monotonic, habilitada=True):
        self.reloj = reloj
        self.habilitada = habilitada
        self.lock = threading.RLock()
        self.cpu_media = None
        self.presion = False
        self.desde_alta = None
        self.desde_baja = None
        self.ultimo_inicio = None
        self.ultimo_fin = None
        self.ejecutadas = 0
        self.omitidas = 0
        self.perfil = "inicio"
        self.cambio = None
        self.jpeg_hz = 12
        self.cpu_alta = float(os.getenv("BB8_CPU_ALTA","78"))
        self.cpu_baja = float(os.getenv("BB8_CPU_BAJA","65"))
        if not 0 <= self.cpu_baja < self.cpu_alta <= 100:
            raise ValueError("Umbrales CPU inválidos")
        self.coste = None
        self.captura_analizada = None
        self.urgencias = 0

    def recursos(self, cpu):
        """EMA con histéresis temporal para evitar oscilaciones."""
        with self.lock:
            ahora = self.reloj()
            if not math.isfinite(cpu): return
            self.cpu_media = cpu if self.cpu_media is None else .25*cpu + .75*self.cpu_media
            if self.cpu_media >= self.cpu_alta:
                if self.desde_alta is None: self.desde_alta = ahora
                if ahora-self.desde_alta >= 1: self.presion = True
            else: self.desde_alta = None
            if self.cpu_media <= self.cpu_baja:
                if self.desde_baja is None: self.desde_baja = ahora
                if ahora-self.desde_baja >= 3: self.presion = False
            else: self.desde_baja = None

    def decidir(self, cambio, prioridad=False, emergencia=False, conversacion=False, foco=False, tranquila=False):
        with self.lock:
            ahora = self.reloj()
            self.cambio = cambio
            # Movimiento/solicitud urgente/banco/falta de métrica: ritmo original.
            if not self.habilitada or prioridad or emergencia or cambio is None or not math.isfinite(cambio):
                perfil, espera, max_intervalo = "prioridad", .02, None
            elif cambio >= 4:
                perfil, espera, max_intervalo = "escena cambiante", .02, None
            elif tranquila:
                perfil, espera, max_intervalo = "vigilancia por zonas", .38, .56
            elif foco:
                # Solo escena estable; las renovaciones conservan la reserva de seguridad.
                perfil, espera, max_intervalo = "foco texto", .24, .50
            elif self.presion:
                perfil, espera, max_intervalo = "ahorro CPU", .25, .55
            elif conversacion:
                perfil, espera, max_intervalo = "conversacion", .10, .50
            else:
                perfil, espera, max_intervalo = "escena estable", .20, .55
            # Sin ahorro adaptativo cuando está deshabilitado: vídeo cercano al original.
            hz = (14 if not self.habilitada else 4 if self.presion or foco or tranquila else 8)
            self.perfil, self.jpeg_hz = perfil, hz
            if self.ultimo_inicio is None or self.ultimo_fin is None:
                demora = 0
            else:
                # Intervalo máximo entre intentos; no es una garantía de latencia.
                siguiente = self.ultimo_fin+espera
                if max_intervalo is not None:
                    siguiente=min(siguiente,self.ultimo_inicio+max_intervalo)
                    # Reserva 100 ms y el coste observado desde captura a fin del ciclo.
                    # No garantiza una nueva detección; el guardián sigue bloqueando
                    # movimiento si la última captura analizada supera 800 ms.
                    if self.captura_analizada is not None and self.coste is not None:
                        limite=self.captura_analizada+.8-.10-self.coste
                        if limite <= ahora and siguiente > ahora: self.urgencias+=1
                        siguiente=min(siguiente,limite)
                demora=max(0,siguiente-ahora)
            return Decision(demora <= 0, perfil, demora, hz)

    def iniciar(self):
        with self.lock:
            self.ultimo_inicio = self.reloj()
            self.ejecutadas += 1

    def terminar(self, captura=None, valido=True):
        with self.lock:
            self.ultimo_fin = self.reloj()
            if captura is not None and valido:
                coste=max(0,self.ultimo_fin-captura)
                # Reaccionar inmediatamente a una subida y olvidar lentamente.
                self.coste=coste if self.coste is None else max(coste,.85*self.coste+.15*coste)
                self.captura_analizada=captura
            elif captura is not None:
                self.captura_analizada=None
                self.ultimo_inicio=self.ultimo_fin=None

    def omitir(self):
        with self.lock: self.omitidas += 1

    def reset(self):
        with self.lock:
            self.ultimo_inicio = self.ultimo_fin = None
            self.cambio = None
            self.captura_analizada=self.coste=None

    def estado(self):
        with self.lock:
            return {"habilitada":self.habilitada,"perfil":self.perfil,
                    "cpu_media":round(self.cpu_media,1) if self.cpu_media is not None else None,
                    "presion":self.presion,"cambio":round(self.cambio,2) if self.cambio is not None and math.isfinite(self.cambio) else None,
                    "intentos":self.ejecutadas,"fotogramas_omitidos":self.omitidas,
                    "jpeg_hz_objetivo":self.jpeg_hz,"cpu_alta":self.cpu_alta,"cpu_baja":self.cpu_baja,
                    "coste_ms":round(self.coste*1000,1) if self.coste is not None else None,
                    "renovaciones_urgentes":self.urgencias}

class CacheJPEG:
    """Una codificación bajo demanda por intervalo, compartida entre clientes."""
    def __init__(self, reloj=time.monotonic):
        self.reloj=reloj
        self.lock=threading.Lock()
        self.clave=self.datos=self.instante=None
        self.codificaciones=0
        self.reusos=0

    def invalidar(self):
        with self.lock: self.clave=self.datos=self.instante=None

    def obtener(self, clave, hz, codificar):
        with self.lock:
            ahora=self.reloj()
            if self.datos is not None and (clave==self.clave or ahora-self.instante<1/max(1,hz)):
                self.reusos+=1
                return self.clave,self.datos
            datos=codificar()
            if not datos: return None,None
            self.clave,self.datos,self.instante=clave,datos,self.reloj()
            self.codificaciones+=1
            return self.clave,self.datos

    def estado(self):
        with self.lock:
            return {"codificaciones":self.codificaciones,"reusos":self.reusos}

def estado_modelos(conocidos, residentes, actual, cola, error=None):
    """No residente no significa desinstalado; /api/ps solo informa RAM."""
    cargas={x["modelo"]:x for x in residentes}
    nombres=sorted(set(conocidos)|set(cargas)|set(cola)|({actual} if actual else set()))
    return [{"modelo":n,"estado":("ejecutando" if n==actual else "en cola" if n in cola else
              "desconocido" if error else "preparado" if n in cargas else "no residente"),
             "bytes":cargas.get(n,{}).get("bytes"),"bytes_gpu":cargas.get(n,{}).get("bytes_gpu")}
             for n in nombres]
