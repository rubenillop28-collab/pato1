"""Política de movimiento fail-closed. No sustituye al watchdog de la Pico."""
import time, threading, math

class Seguridad:
    def __init__(self, enviar, reloj=time.monotonic, simulacion=True):
        self.enviar = enviar
        self.reloj = reloj
        self.simulacion = simulacion
        self.lock = threading.RLock()
        self.vision = self.latido = self.vence = None
        self.obstaculo = True
        self.emergencia = False
        self.moviendo = False
        self.cancel_movimiento = None
        self.razon = "Sin datos"
        self.activo = True

    def actualizar_vision(self, instante, obstaculo):
        with self.lock:
            self.vision, self.obstaculo = instante, obstaculo
            if self.moviendo:
                razon = self.permitido()
                if razon: self.parar(razon)
    def actualizar_pico(self, ok, emergencia=False):
        with self.lock:
            self.latido = self.reloj() if ok else None
            if emergencia: self.emergencia = True; self.parar("Emergencia")
    def rearmar(self, pico_ok):
        with self.lock:
            if pico_ok and not self.moviendo:
                self.emergencia = False
                return True
            return False
    def permitido(self):
        ahora = self.reloj()
        if not self.activo or self.emergencia: return "Desactivado o emergencia"
        if self.vision is None or not math.isfinite(self.vision) or not 0 <= ahora-self.vision <= .8: return "Visión ausente o antigua"
        if not self.simulacion and (self.latido is None or not 0 <= ahora-self.latido <= .8): return "Sin confirmación Pico"
        if self.obstaculo: return "Obstáculo"
        return ""
    def parar(self, razon="Parada solicitada"):
        with self.lock:
            self.moviendo = False
            self.vence = None
            self.cancel_movimiento = None
            self.razon = razon
            return self.enviar("S")
    def orden(self, letra, cancel=None):
        with self.lock:
            if letra == "S": return self.parar()
            if letra not in ("F","B","L","R"): return False
            razon = self.permitido()
            if cancel is not None and cancel.is_set(): razon = "Cancelado"
            if razon: self.parar(razon); return False
            # Prototipo físico solamente en banco; visión frontal no cubre todos los ejes.
            if not self.enviar(letra): self.parar("Fallo de transporte"); return False
            self.moviendo = True
            self.cancel_movimiento = cancel
            self.vence = self.reloj()+.65
            self.razon = "Movimiento limitado"
            return True
    def tick(self):
        with self.lock:
            if self.moviendo:
                razon = self.permitido()
                if self.cancel_movimiento is not None and self.cancel_movimiento.is_set():
                    razon = "Cancelado"
                if razon or self.reloj() >= self.vence: self.parar(razon or "Orden caducada")
