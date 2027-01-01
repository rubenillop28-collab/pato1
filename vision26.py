"""Escena 8x6. La cuadrícula sólo ajusta el ritmo de análisis."""
from statistics import median

class Escena:
    def __init__(self):
        self.ruido=2.
        self.anterior=None
        self.quietos=0
        self.pico=0
        self.luz=0

    def comparar(self,mini,ref):
        import numpy as np
        if mini.shape!=(60,80) or ref.shape!=mini.shape:raise ValueError("Miniatura inválida")
        delta=mini.astype('int16')-ref
        c=delta.reshape(6,10,8,10)
        self.luz=round(float(np.median(c.mean(axis=(1,3)))),1)
        if abs(self.luz)>32:return 12,48
        zonas=np.abs(c-self.luz).mean(axis=(1,3)).ravel().tolist()
        base=median(zonas)
        self.pico=round(max(zonas),2)
        umbral=min(12,max(6,2.1*self.ruido+2))
        n=sum(x>=umbral for x in zonas)
        if base<=6 and n<=2:
            self.ruido=.95*self.ruido+.05*base
        return (max(4,self.pico) if n>=2 or self.pico>=umbral+3 else min(3.9,base)),n

    def personas(self,lista,ancho,alto):
        actual=sorted(tuple(v/(ancho if i%2==0 else alto) for i,v in enumerate(o["caja"]))
                      for o in lista if o["nombre"]=="persona")
        igual=self.anterior is not None and len(actual)==len(self.anterior) and all(
            abs(a-b)<.025 for caja,previa in zip(actual,self.anterior) for a,b in zip(caja,previa))
        self.quietos=self.quietos+1 if igual else 0
        self.anterior=actual

    def estado(self):
        return dict(ruido=round(self.ruido,2),luz=self.luz,pico=self.pico,quietos=self.quietos)
