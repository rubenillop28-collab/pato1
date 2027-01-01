"""Ejecuta los dos ensayos originales y reúne los tres CSV de esta sesión."""
import csv
import io
import statistics
import time
import zipfile
from pathlib import Path
from datetime import datetime
from urllib.request import urlopen
import medir_500ms
import medir_v11
from medir_500ms import pedir

def sesion():
    estado=medir_v11.validar(pedir("estado"))
    if estado.get("version")!="1.2-alphaOP":
        raise SystemExit("El servicio no ejecuta v1.2-alphaOP.")
    sesiones=pedir("metricas/sesiones")
    if not sesiones or sesiones[0]["version"]!=estado["version"] or abs(time.time()-sesiones[0]["inicio"]-sesiones[0]["segundos"])>8:
        raise SystemExit("Telemetría ausente o antigua. Revisa el servicio y espera unos segundos.")
    return sesiones[0]["id"]

def resumen(filas):
    validas=[r for r in filas if r["estado"]=="ok"]
    if not validas: return "Sin consultas válidas"
    media=lambda k:statistics.mean(float(r[k]) for r in validas)
    return (f"{len(validas)}/{len(filas)} válidas | HTTP {media('http_ms')/1000:.2f} s | "
            f"Primer texto {media('primer_texto_ms')/1000:.2f} s | "
            f"Contexto {media('prompt_ms')/1000:.2f} s | {media('tokens_s'):.2f} tokens/s"
            if all(r.get('tokens_s') and r.get('prompt_ms') and r.get('primer_texto_ms') for r in validas)
            else "Hay medidas incompletas. Revisa el CSV.")

def main():
    sid=sesion()
    sello=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    lat=Path(medir_500ms.main())
    time.sleep(2)
    preguntas=Path(medir_v11.main())
    if sesion()!=sid: raise SystemExit("Sesión cambiada. Se conservan los CSV por separado.")
    with urlopen("http://127.0.0.1:5000/metricas.csv?sesion="+sid,timeout=30) as r:
        datos=r.read()
    rows=list(csv.DictReader(io.StringIO(datos.decode("utf-8"))))
    if not rows or any(d['sesion']!=sid for d in rows):
        raise SystemExit("Telemetría no válida")
    with preguntas.open(encoding="utf-8",newline="") as f:
        print(resumen(list(csv.DictReader(f))))
    nombre="BB8_metricas_v12_"+sello+".zip"
    with zipfile.ZipFile(nombre,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(lat,lat.name)
        z.write(preguntas,preguntas.name)
        z.writestr("rendimiento_v12_"+sello+".csv",datos)
    print("Paquete listo:",nombre)
    print('En CMD de Windows: scp robot001@192.168.1.140:~/pato/'+nombre+' "%USERPROFILE%\\Downloads"')

if __name__=="__main__":
    main()
