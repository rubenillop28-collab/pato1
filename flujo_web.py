"""Audio NDJSON por petición. Máximo cuatro WAV y un cierre."""
import json
import queue
import threading
from audio_panel import AudioPanel

class Corte:
    def __init__(self, general):
        self.general=general
        self.local=threading.Event()

    def is_set(self):
        return self.general.is_set() or self.local.is_set()

class PanelFlujo(AudioPanel):
    flujo=True

    def __init__(self, eventos, corte):
        super().__init__("navegador")
        self.eventos=eventos
        self.corte=corte

    def capturar(self, ruta):
        super().capturar(ruta)
        if not self.aviso and not self.corte.is_set():
            self.eventos.put_nowait({"wav":self.bloques[-1]})

def transmitir(frase, general, reserva, responder, vigente):
    eventos=queue.Queue(5)
    corte=Corte(general)
    panel=PanelFlujo(eventos,corte)

    def trabajo():
        cierre={"fin":True,"error":True,"texto":"No se pudo completar la respuesta."}
        try:
            if not reserva.acquire(blocking=False):
                cierre["texto"]="Espera, todavía estoy contestando."
                return
            try:
                if not corte.is_set() and vigente():
                    texto=responder(frase,corte,anticipar=True,panel=panel)
                    cierre=dict(fin=True,texto=f"Tú: {frase}\nBB-8: {texto}",
                                aviso_audio=panel.aviso,error=bool(panel.aviso or not panel.bloques))
            finally:
                reserva.release()
        except Exception as exc:
            print("Flujo interrumpido:", type(exc).__name__, flush=True)
        finally:
            eventos.put_nowait(cierre)

    threading.Thread(target=trabajo,daemon=True).start()
    try:
        while True:
            if corte.is_set() or not vigente():
                yield b'{"fin":true,"error":true,"texto":"Cancelado."}\n'
                return
            try:
                dato=eventos.get(timeout=.25)
            except queue.Empty:
                yield b'\n'
                continue
            if corte.is_set() or not vigente():
                continue
            yield (json.dumps(dato,ensure_ascii=False)+"\n").encode()
            if dato.get("fin"):
                return
    finally:
        corte.local.set()
