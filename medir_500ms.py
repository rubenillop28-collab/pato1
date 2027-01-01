"""Prueba del servicio local en simulación. No reproduce sonido ni acciona motores."""
import csv
import json
import time
from datetime import datetime
from urllib.request import Request, urlopen

CASOS=[("saludo","Hola"),("identidad","¿Quién eres?"),("cortesia","Muchas gracias"),
       ("calculo","¿Cuánto es 17 más 25?"),("abierta","¿Por qué llueve? Responde en una frase.")]

def pedir(ruta, datos=None):
    carga=json.dumps(datos).encode() if datos is not None else None
    solicitud=Request("http://127.0.0.1:5000/"+ruta,data=carga,headers={"Content-Type":"application/json"})
    with urlopen(solicitud,timeout=240) as r:
        return json.load(r)

def main():
    estado=pedir("estado")
    if estado.get("simulacion") is not True or not estado.get("activo") or estado.get("emergencia"):
        raise SystemExit("Se necesita el servicio activo en simulación sin emergencia.")
    archivo=datetime.now().strftime("latencia_%Y%m%d_%H%M%S_%f.csv")
    print("Midiendo con el panel local sin reproducción. Archivo:",archivo,flush=True)
    with open(archivo,"x",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["ronda","caso","estado","motor","respuesta_ms","wav_ms","http_ms","objetivo_500ms"])
        for ronda in (1,2):
            for caso,pregunta in CASOS:
                previo=pedir("estado")
                if previo.get("simulacion") is not True or previo.get("emergencia") or not previo.get("activo"):
                    raise SystemExit("Se interrumpe por cambio de estado.")
                inicio=time.monotonic()
                r=pedir("voz",dict(frase=pregunta,modo="humana",destino="navegador",anticipar=False))
                ms=round(1000*(time.monotonic()-inicio),2)
                voz=pedir("estado").get("voz_turno") or {}
                ok=bool(r.get("audio")) and voz.get("estado")=="ok" and voz.get("id")!= (previo.get("voz_turno") or {}).get("id") and voz.get("destino")=="navegador"
                fila=[ronda,caso,"ok" if ok else "sin audio o turno no válido",
                      voz.get("motor") if ok else None,voz.get("respuesta_ms") if ok else None,
                      voz.get("wav_ms") if ok else None,ms,ms<=500 if ok else None]
                w.writerow(fila)
                f.flush()
                print(*fila,flush=True)
                time.sleep(1)
    return archivo

if __name__=="__main__":
    main()
