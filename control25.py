"""Planificación local sin E/S ni acceso a actuadores."""
import time
import math

def zonas(valores):
    """16 diferencias medias absolutas de brillo, frente al último análisis."""
    if len(valores)!=16 or any(not math.isfinite(x) or x<0 for x in valores):
        return None,0
    activas=sum(x>=8 for x in valores)
    # Un cambio localizado puede quedar oculto en la media global.
    pico=max(valores)
    if pico>=12 or activas>=3 or sum(valores)>=16*6:
        return max(4,pico),activas
    return min(3.9,sum(valores)/16),activas

class Inicio:
    def __init__(self,reloj=time.monotonic):
        self.reloj=reloj
        self.t=reloj()
        self.fase="modelos"
        self.activas=0
        self.ligera=False
        self.completas=0
    def voz(self,preparado):
        if preparado or self.reloj()-self.t>=70:
            self.fase="voz"
            return True
        return False
    def reducir(self,sim,habilitado,prioridad,emergencia,persona,cambio,fresca):
        return bool(sim and habilitado and not prioridad and not emergencia and not persona
                    and fresca and cambio is not None and 0<=cambio<4)
    def estado(self):
        return dict(fase=self.fase,zonas=self.activas,ligera=self.ligera,completas=self.completas)

class Recuperacion:
    """Permite una promoción durante una conversación, con enfriamiento entre intentos."""
    def __init__(self):
        self.desde=None
        self.siguiente={}
    def observar(self,s,media,ahora,bloqueo):
        bien=(s.activo and not s.movimiento and not s.emergencia and s.vision_fresca
              and s.temperatura is not None and 0<s.temperatura<70 and 0<s.ram<70
              and media<72 and not bloqueo)
        if not bien:self.desde=None
        elif self.desde is None:self.desde=ahora
    def permitir(self,modelo,ahora):
        return (self.desde is not None and ahora-self.desde>=5
                and ahora>=self.siguiente.get(modelo,0))
    def promover(self,modelo,ahora):
        self.siguiente[modelo]=ahora+90
