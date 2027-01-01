"""Audio limitado a la petición en curso, sin rutas públicas ni archivos persistentes."""
import base64
import os

class AudioPanel:
    def __init__(self, destino, limite=8*1024*1024):
        if destino not in ("beelink","navegador","ambos"):
            raise ValueError("Salida no válida")
        self.destino=destino
        self.restante=limite
        self.bloques=[]
        self.aviso=""

    def capturar(self,ruta):
        if self.destino=="beelink" or self.aviso:
            return
        with open(ruta,"rb") as f:
            datos=f.read(self.restante+1)
        if len(datos)>self.restante or len(self.bloques)>=4:
            self.bloques.clear()
            self.aviso="El audio supera el límite del panel."
            return
        self.restante-=len(datos)
        self.bloques.append(base64.b64encode(datos).decode("ascii"))

    def respuesta(self, cancelado=False):
        if cancelado or self.destino=="beelink":
            return {}
        return {"audio":self.bloques,"aviso_audio":self.aviso or
                ("" if self.bloques else "No se generó audio. Revisa Piper y el registro de pato.")}

def permitir_anticipo(cpu,edad_ms,movimiento):
    return not movimiento and cpu < 85 and edad_ms is not None and 0 <= edad_ms < 650

def pausa_estudio(fallos):
    return min(900,120*2**min(3,max(0,fallos-1)))
