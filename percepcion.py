"""Extensiones optativas. La profundidad relativa nunca da permiso de movimiento."""
import os
import time
import threading
import queue
from pathlib import Path

class Rastreador:
    def __init__(self,modelo,activar=False):
        self.modelo=modelo
        self.activo=activar
        self.estado="pendiente" if activar else "ropa"

    def ejecutar(self,img,**opciones):
        if self.activo:
            try:
                r=self.modelo.track(img,tracker="bytetrack.yaml",persist=True,**opciones)[0]
                self.estado="ByteTrack"
                return r
            except Exception as exc:
                self.activo=False
                self.estado="ropa · "+type(exc).__name__
        return self.modelo(img,**opciones)[0]

class Profundidad:
    def __init__(self,ruta,permitido):
        self.estado="inactiva"
        self.valor=None
        self.instante=0
        self.ultimo=-100.
        self.permitido=permitido
        self.cola=queue.Queue(1)
        self.ruta=ruta
        if ruta:
            if not Path(ruta).is_file():
                self.estado="falta ONNX"
                return
            self.estado="esperando"
            threading.Thread(target=self.worker,daemon=True).start()

    def ofrecer(self,img):
        t=time.monotonic()
        if self.estado not in ("esperando","lista") or t-self.ultimo<10 or not self.permitido():
            return
        self.ultimo=t
        try:
            self.cola.put_nowait((t,img))
        except queue.Full:
            pass

    @staticmethod
    def indice(mapa):
        import numpy as np
        a=np.asarray(mapa).squeeze()
        if a.ndim!=2 or min(a.shape)<8 or not np.isfinite(a).all():
            raise ValueError("Mapa inválido")
        p,q=np.percentile(a,[5,95])
        if q<=p:
            return None
        h,w=a.shape
        centro=a[h//3:2*h//3,w//3:2*w//3]
        return round(float(np.clip((np.median(centro)-p)/(q-p),0,1)),3)

    def worker(self):
        net=None
        while True:
            t,img=self.cola.get()
            if not self.permitido():
                continue
            self.estado="calculando"
            try:
                import cv2
                import numpy as np
                if net is None:
                    net=cv2.dnn.readNetFromONNX(self.ruta)
                a=cv2.resize(img,(518,518))[:,:,::-1].astype(np.float32)/255
                a=(a-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
                net.setInput(np.ascontiguousarray(a.transpose(2,0,1)[None]))
                v=self.indice(net.forward())
                if self.permitido():
                    self.valor,self.instante=v,t
                self.estado="lista"
            except Exception as exc:
                self.estado="error · "+type(exc).__name__
                return

    def lectura(self):
        return self.valor if self.permitido() and time.monotonic()-self.instante<12 else None
