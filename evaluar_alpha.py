"""Comparación descriptiva, sin mezclar las frases en caché con preguntas abiertas."""
import csv
import statistics
import sys
import math
from collections import defaultdict

def resumir(filas):
    grupos=defaultdict(list)
    for f in filas:
        grupos[f["caso"]].append(f)
    for caso,grupo in grupos.items():
        tiempos=[]
        for fila in grupo:
            if fila["estado"]!="ok":
                continue
            t=float(fila["http_ms"])
            if math.isfinite(t) and t>=0:
                tiempos.append(t)
        yield (caso,len(grupo),len(tiempos),statistics.median(tiempos) if tiempos else None,
               sum(t<=500 for t in tiempos),sum(f["motor"]=="cache" for f in grupo if f["estado"]=="ok"))

if __name__=="__main__":
    if len(sys.argv)<2:
        raise SystemExit("Indica uno o varios CSV de latencia.")
    for ruta in sys.argv[1:]:
        print(ruta)
        with open(ruta,encoding="utf-8-sig",newline="") as fichero:
            for caso,n,ok,mediana,rapidas,cache in resumir(csv.DictReader(fichero)):
                print(f"{caso}: {ok}/{n} válidas, mediana HTTP {mediana} ms, ≤500 ms {rapidas}/{n}, caché {cache}")
