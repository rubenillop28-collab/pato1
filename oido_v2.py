"""Clasificación de apoyo opcional sobre ventanas de un segundo, sin actuadores."""
import os,queue,threading,time
from pathlib import Path

class Ambiente:
    def __init__(self):
        self.vad=os.getenv("BB8_SILERO","0")=="1"
        self.ruta=os.getenv("BB8_YAMNET_ONNX","")
        self.cola=queue.Queue(1)
        self.bloque=bytearray()
        self.ultimo=0
        self.resultado={}
        self.v="pendiente" if self.vad else "desactivado"
        self.y="pendiente" if self.ruta else "desactivado"
        self.hilo=None

    def ofrecer(self,pcm,permitido):
        if not (self.vad or self.ruta):return
        if not permitido:
            self.bloque.clear()
            return
        if self.hilo is None:
            self.hilo=threading.Thread(target=self.worker,daemon=True)
            self.hilo.start()
        self.bloque.extend(pcm)
        if len(self.bloque)>=32000:
            try:self.cola.put_nowait((time.monotonic(),bytes(self.bloque[:32000])))
            except queue.Full:pass
            del self.bloque[:32000]

    def estado(self):
        return dict(silero=self.v,yamnet=self.y,**(self.resultado if time.monotonic()-self.ultimo<3 else {}))

    def worker(self):
        import numpy as np
        vad=red=None
        if self.vad:
            try:
                import torch
                from silero_vad import load_silero_vad
                vad=load_silero_vad()
                self.v="activo"
            except Exception as e:self.v=type(e).__name__
        if self.ruta:
            try:
                import onnxruntime as ort
                op=ort.SessionOptions()
                op.intra_op_num_threads=op.inter_op_num_threads=1
                ses=ort.InferenceSession(self.ruta,op,providers=["CPUExecutionProvider"])
                entrada=ses.get_inputs()[0]
                etiquetas=Path(self.ruta+".txt").read_text(encoding="utf-8").splitlines()
                red=ses
                self.y="activo"
            except Exception as e:self.y=type(e).__name__
        while True:
            t,pcm=self.cola.get()
            if time.monotonic()-t>1.5:continue
            x=np.frombuffer(pcm,dtype="<i2").astype("float32")/32768
            d={}
            if vad is not None:
                try:
                    vad.reset_states()
                    with torch.inference_mode():
                        d["voz_prob"]=round(max(float(vad(torch.from_numpy(x[i:i+512]),16000).item()) for i in range(0,15489,512)),3)
                except Exception as e:self.v=type(e).__name__;vad=None
            if red is not None:
                try:
                    pred=red.run(None,{entrada.name:x if len(entrada.shape)==1 else x[None,:]})[0]
                    if pred.shape[-1]!=len(etiquetas):raise ValueError("Clases incompatibles")
                    scores=pred.reshape(-1,len(etiquetas)).mean(axis=0)
                    d.update(evento=etiquetas[int(scores.argmax())][:60],puntuacion=round(float(scores.max()),3))
                except Exception as e:self.y=type(e).__name__;red=None
            self.resultado=d
            self.ultimo=t
