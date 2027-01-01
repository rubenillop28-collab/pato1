"""Compara ZIP de ensayos. --hilos ejecuta un ensayo local aislado con pato parado."""
import argparse
import csv
import io
import statistics
import subprocess
import time
import zipfile
from datetime import datetime
from pathlib import Path
from residencia21 import MODELOS

def leer(z,prefijo):
    miembros=[m for m in z.infolist() if Path(m.filename).name.startswith(prefijo) and m.filename.endswith(".csv")]
    if len(miembros)!=1 or miembros[0].file_size>64*1024**2:raise ValueError("CSV ausente, duplicado o demasiado grande")
    return list(csv.DictReader(io.StringIO(z.read(miembros[0]).decode("utf-8-sig"))))

def resumir(r):
    validas=[x for x in r if x["estado"] in ("ok","recortada")]
    cargas=[float(x["carga_ms"]) for x in validas if x.get("carga_ms")]
    tiempos=[float(x["http_ms"]) for x in validas if x.get("http_ms")]
    cambios=sum(a.get("hilos")!=b.get("hilos") for a,b in zip(validas,validas[1:]) if a.get("hilos") and b.get("hilos"))
    return dict(n=len(tiempos),recortes=sum(x["estado"]=="recortada" for x in r),
                media_ms=round(statistics.mean(tiempos),2) if tiempos else None,
                mediana_ms=round(statistics.median(tiempos),2) if tiempos else None,
                cambios_hilos=cambios,cargas_lentas=sum(x>=500 for x in cargas),cargas_medidas=len(cargas))

def comparar(rutas):
    for ruta in rutas:
        with zipfile.ZipFile(ruta) as z:
            r=leer(z,"comparacion_integrada_")
            print(Path(ruta).name,resumir(r))
            for x in leer(z,"flujo_"):
                if x["caso"]=="seguimiento":print("Seguimiento (ms)",x["total_cliente_ms"],"turnos",x["turnos"],x["estado"])

def hilos():
    import psutil
    from inferencia import transporte_chat
    def verificar():
        status=subprocess.run(["systemctl","is-active","pato"],capture_output=True,text=True)
        if status.stdout.strip()!="inactive":raise SystemExit("Se requiere pato inactivo para el ensayo aislado.")
        temperaturas=psutil.sensors_temperatures()
        sensor=temperaturas.get("k10temp") or temperaturas.get("cpu_thermal")
        if not sensor or not 0<sensor[0].current<75 or psutil.virtual_memory().percent>=73:
            raise SystemExit("Sin margen térmico o de RAM. Revisa los sensores.")
    verificar()
    archivo=datetime.now().strftime("hilos_v21_%Y%m%d_%H%M%S_%f.csv")
    with open(archivo,"x",newline="") as f:
        w=csv.writer(f)
        w.writerow("bloque perfil indice hilos carga_ms prompt_ms http_ms tokens".split())
        for bloque,perfil in enumerate(("fijo","alterno","alterno","fijo"),1):
            # Igualar modelo, consulta y configuración de partida. Índice 0 es calentamiento.
            for i,n in enumerate([2]+([2,2,2,2] if perfil=="fijo" else [1,2,1,2])):
                verificar()
                p=dict(model=MODELOS[0],messages=[dict(role="user",content="Explica brevemente qué es una brújula.")],
                       stream=True,keep_alive="30m",options=dict(num_ctx=2048,num_thread=n,num_predict=12,temperature=0,seed=19))
                inicio=time.monotonic()
                final=None
                for d in transporte_chat(p,lambda:time.monotonic()-inicio>90):
                    if d.get("error"):raise RuntimeError(d["error"])
                    if d.get("done"):final=d
                if not final:raise RuntimeError("Respuesta incompleta")
                ms=lambda k:round(final[k]/1e6,2) if final.get(k) is not None else None
                w.writerow([bloque,perfil,i,n,ms("load_duration"),ms("prompt_eval_duration"),round((time.monotonic()-inicio)*1000,2),final.get("eval_count")])
                f.flush()
                time.sleep(1)
    with open(archivo) as f:rows=list(csv.DictReader(f))
    for perfil in ("fijo","alterno"):
        print(perfil,resumir([dict(x,estado="ok") for x in rows if x["perfil"]==perfil and x["indice"]!="0"]))
    print(archivo)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("zip",nargs="*")
    p.add_argument("--hilos",action="store_true")
    args=p.parse_args()
    if args.hilos:hilos()
    else:comparar(args.zip or sorted(Path(".").glob("BB8_metricas_v2[01]_*.zip"))[-2:])
