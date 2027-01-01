"""Ejecuta los ensayos originales y el flujo web y reúne los cinco CSV de esta sesión."""
import csv
import threading
from contextlib import contextmanager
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
    if estado.get("version")!="2.5":
        raise SystemExit("El servicio no ejecuta v2.5.")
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
    archivo=Path("flujo_v25_"+sello+".csv")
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

def esperar(segundos=180):
    limite=time.monotonic()+segundos
    while True:
        d=medir_v11.validar(pedir("estado"))
        if d.get("version")!="2.5":raise SystemExit("Se requiere v2.5")
        a=d.get("arranque") or {}
        fase=(d.get("control25") or {}).get("fase","normal")
        if a.get("listo") and fase=="normal":
            print("Preparación confirmada",a,flush=True)
            return d
        print("Pendiente",fase,a.get("motivo"),a.get("prefijo"),flush=True)
        if segundos==0:
            print("Medición sin preparación confirmada")
            return d
        if time.monotonic()>=limite:
            raise SystemExit("No se lanzaron preguntas. Revisa el motivo o usa --sin-espera para medir en frío.")
        time.sleep(3)

PRUEBA=[
    ("qwen2.5:1.5b","¿Qué es una polea? Responde en una frase."),
    ("qwen2.5:3b","Explica en detalle cómo funciona una palanca en dos frases."),
    ("qwen2.5:1.5b","¿Qué es un engranaje? Responde en una frase.")]

def cambios(sello):
    archivo=Path("cambios_v25_"+sello+".csv")
    anterior=None
    with archivo.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow("esperado modelo anterior cambio estado http_ms carga_ms prompt_ms primer_texto_ms fin".split())
        for esperado,frase in PRUEBA:
            a=medir_v11.validar(pedir("estado"))
            inicio=time.monotonic()
            r=pedir("voz",dict(frase=frase,modo="humana",destino="navegador",anticipar=False))
            ms=round((time.monotonic()-inicio)*1000,2)
            for _ in range(10):
                b=medir_v11.validar(pedir("estado"))
                ia=medir_v11.fila_ia(a,b)
                if ia:break
                time.sleep(.1)
            real=ia.get("modelo")
            voz=b.get("voz_turno") or {}
            ok=real and r.get("audio") and voz.get("estado")=="ok" and voz.get("id")!=(a.get("voz_turno") or {}).get("id")
            estado=("no válido" if not ok else "ruta distinta" if real!=esperado else
                    "recortada" if ia.get("fin")=="length" else "ok")
            cambio=real!=anterior if real and anterior else None
            w.writerow([esperado,real,anterior,cambio,estado,ms,ia.get("carga_ms"),
                        ia.get("prompt_ms"),ia.get("primer_texto_ms"),ia.get("fin")])
            print(anterior,"→",real,estado,"Carga",ia.get("carga_ms"),"Primer texto",ia.get("primer_texto_ms"),flush=True)
            anterior=real
            time.sleep(2)
    return archivo

def diagnostico(rows):
    import json
    eventos={}
    for fila in rows:
        for evento in json.loads(fila.get("ia_eventos") or "[]"):
            if evento.get("prioridad")==10:eventos[evento["id"]]=evento
    for e in eventos.values():
        if e.get("cambio_hilos") or (e.get("carga_ms") or 0)>=500:
            print("Revisar IA",e["id"],e.get("modelo"),"cambio de hilos",e.get("cambio_hilos"),"carga ms",e.get("carga_ms"))
    completas=[e for e in eventos.values() if e.get("estado")=="ok"]
    print("Consultas IA",len(completas),"Cambios de hilos",sum(e.get("cambio_hilos") is True for e in completas),
          "Cargas >=500 ms",sum((e.get("carga_ms") or 0)>=500 for e in completas),
          "Espera de protección acumulada (ms)",round(sum(e.get("espera_perfil_ms") or 0 for e in completas),1))
    ult=rows[-1]
    picos=[float(r["local_p95_ms"]) for r in rows if r.get("local_p95_ms")]
    if picos:
        print("Sonda local, peor p95 por ventana (ms)",max(picos),"ciclos omitidos de la sesión",ult.get("local_omitidos"))
    print("Preparación de prefijos (ms)",ult.get("arranque_prefijo_ms"),ult.get("arranque_prefijo3_ms"))
    return eventos

def muestrear_camara(fin,cuenta):
    # Consumir la imagen sólo en memoria, con una única petición simultánea.
    while not fin.is_set():
        inicio=time.monotonic()
        try:
            with urlopen("http://127.0.0.1:5000/foto.jpg",timeout=2) as r:
                if r.headers.get_content_type()!="image/jpeg" or r.read(2)!=b"\xff\xd8":
                    raise ValueError("No es JPEG")
                while r.read(65536):
                    if fin.is_set():return
            cuenta["ok"]+=1
        except (OSError,ValueError):
            cuenta["error"]+=1
        fin.wait(max(.1,.5-(time.monotonic()-inicio)))

@contextmanager
def video_local(usar):
    fin=threading.Event()
    cuenta=dict(ok=0,error=0)
    if usar:
        hilo=threading.Thread(target=muestrear_camara,args=(fin,cuenta),daemon=True)
        hilo.start()
    try:
        yield cuenta
    finally:
        if usar:
            fin.set()
            hilo.join(3)
            print("Peticiones de cámara local",cuenta)

def main(segundos=180,camara=False):
    inicial=esperar(segundos)
    sid=sesion()
    sello=datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    print("Reserva al comenzar",inicial.get("precarga_modelos",{}),flush=True)
    base=inicial["jpeg"].get("codificaciones",0)
    inicio_epoch=time.time()
    with video_local(camara) as cuenta:
        lat=Path(medir_500ms.main())
        time.sleep(2)
        preguntas=Path(medir_v11.main())
        flujo=medir_flujo(sello)
        rutas=cambios(sello)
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
        for x in cortas:
            if x.get("caso")=="abierta":print("Abierta, ronda",x["ronda"],x["estado"],x["http_ms"],"ms HTTP")
        valores=[float(r["http_ms"]) for r in cortas if r.get("estado")=="ok"]
        if valores:
            print(f"Media corta {statistics.mean(valores):.1f} ms, {sum(x<=500 for x in valores)}/{len(cortas)} en 500 ms o menos")
    with preguntas.open(encoding="utf-8",newline="") as f:
        print(resumen(list(csv.DictReader(f))))
    nombre="BB8_metricas_v25_"+sello+".zip"
    with zipfile.ZipFile(nombre,"x",compression=zipfile.ZIP_DEFLATED) as z:
        import json
        z.writestr("ensayo.json",json.dumps(dict(camara_local=camara,peticiones=cuenta,
                   preparado=inicial.get("arranque",{}).get("listo"),jpeg_inicial=base,
                   inicio_epoch=inicio_epoch,fin_epoch=time.time(),sesion=sid)))
        z.write(rutas,rutas.name)
        z.write(flujo,flujo.name)
        z.write(lat,lat.name)
        z.write(preguntas,preguntas.name)
        z.writestr("rendimiento_v25_"+sello+".csv",datos)
    print("Paquete listo:",nombre)
    intervalo=[r for r in rows if float(r.get("utc_epoch") or 0)>=inicio_epoch]
    if intervalo:diagnostico(intervalo)
    from comparar_v21 import comparar
    anteriores=sorted(Path(".").glob("BB8_metricas_v24_*.zip"))
    try:comparar(anteriores[-1:]+[nombre])
    except Exception as exc:print("Comparación no disponible",type(exc).__name__)
    print('En CMD de Windows: scp robot001@192.168.1.140:~/pato/'+nombre+' "%USERPROFILE%\\Downloads"')

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--sin-espera",action="store_true")
    parser.add_argument("--camara",action="store_true",help="Solicita hasta dos JPEG locales por segundo sin guardarlos")
    args=parser.parse_args()
    main(0 if args.sin_espera else 180,args.camara)
