"""Ejecuta los ensayos originales y el flujo web y reúne los cuatro CSV de esta sesión."""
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
    if estado.get("version")!="2.1":
        raise SystemExit("El servicio no ejecuta v2.1.")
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

def medir_flujo(sello):
    import json
    from urllib.request import Request
    archivo=Path("flujo_v21_"+sello+".csv")
    with archivo.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow("caso estado primer_wav_cliente_ms total_cliente_ms bloques criterio respuesta_ms turnos fin prompt_tokens prompt_ms primer_texto_ms adelanto_ms".split())
        for caso,frase in [("explicacion","¿Qué es una brújula? Responde en dos frases."),
                           ("seguimiento","¿Y para qué sirve eso? Responde en dos frases.")]:
            a=medir_v11.validar(pedir("estado"))
            datos=dict(frase=frase,modo="humana",destino="navegador",anticipar=True,flujo=True)
            req=Request("http://127.0.0.1:5000/voz",json.dumps(datos).encode(),{"Content-Type":"application/json"})
            inicio=time.monotonic()
            primero=None
            bloques=0
            ok=False
            with urlopen(req,timeout=240) as r:
                for linea in r:
                    if not linea.strip(): continue
                    evento=json.loads(linea)
                    if evento.get("wav"):
                        bloques+=1
                        if primero is None: primero=round(1000*(time.monotonic()-inicio),2)
                    if evento.get("fin"):
                        ok=not evento.get("error")
                        break
            total=round(1000*(time.monotonic()-inicio),2)
            b=medir_v11.validar(pedir("estado"))
            voz=b.get("voz_turno") or {}
            ia=medir_v11.fila_ia(a,b)
            valido=ok and bloques and ia and voz.get("estado")=="ok" and voz.get("id")!=(a.get("voz_turno") or {}).get("id")
            estado=("recortada" if ia.get("fin")=="length" else "ok") if valido else "no valido"
            w.writerow([caso,estado,primero,total,bloques,voz.get("criterio"),voz.get("respuesta_ms"),
                        (ia.get("contexto") or {}).get("turnos"),ia.get("fin"),ia.get("prompt_tokens"),
                        ia.get("prompt_ms"),ia.get("primer_texto_ms"),round(total-primero,2) if valido else None])
            print(caso,estado,"Primer WAV local (ms)",primero,"Total",total,"Bloques",bloques,flush=True)
            time.sleep(2)
    return archivo

def main():
    sid=sesion()
    sello=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    inicial=pedir("estado")
    print("Reserva al comenzar",inicial.get("precarga_modelos",{}),flush=True)
    base=inicial["jpeg"].get("codificaciones",0)
    lat=Path(medir_500ms.main())
    time.sleep(2)
    preguntas=Path(medir_v11.main())
    flujo=medir_flujo(sello)
    if sesion()!=sid: raise SystemExit("Sesión cambiada. Se conservan los CSV por separado.")
    with urlopen("http://127.0.0.1:5000/metricas.csv?sesion="+sid,timeout=30) as r:
        datos=r.read()
    rows=list(csv.DictReader(io.StringIO(datos.decode("utf-8"))))
    if not rows or any(d['sesion']!=sid for d in rows):
        raise SystemExit("Telemetría no válida")
    if int(float(rows[-1].get("jpeg_codificaciones") or 0))<=base:
        print("Aviso: no se detectó codificación JPEG nueva. Revisa la pestaña de cámara.")
    with lat.open(encoding="utf-8",newline="") as f:
        cortas=list(csv.DictReader(f))
        valores=[float(r["http_ms"]) for r in cortas if r.get("estado")=="ok"]
        if valores:
            print(f"Media corta {statistics.mean(valores):.1f} ms, {sum(x<=500 for x in valores)}/{len(cortas)} en 500 ms o menos")
    with preguntas.open(encoding="utf-8",newline="") as f:
        print(resumen(list(csv.DictReader(f))))
    nombre="BB8_metricas_v21_"+sello+".zip"
    with zipfile.ZipFile(nombre,"x",compression=zipfile.ZIP_DEFLATED) as z:
        z.write(flujo,flujo.name)
        z.write(lat,lat.name)
        z.write(preguntas,preguntas.name)
        z.writestr("rendimiento_v21_"+sello+".csv",datos)
    print("Paquete listo:",nombre)
    from comparar_v21 import comparar
    anteriores=sorted(Path(".").glob("BB8_metricas_v20_*.zip"))
    try:comparar(anteriores[-1:]+[nombre])
    except Exception as exc:print("Comparación no disponible",type(exc).__name__)
    print('En CMD de Windows: scp robot001@192.168.1.140:~/pato/'+nombre+' "%USERPROFILE%\\Downloads"')

if __name__=="__main__":
    main()
