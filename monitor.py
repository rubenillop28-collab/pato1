"""Mide tanto V0.2 como V0.3 sin mover el robot. Python estándar."""
import argparse,csv,json,math,statistics,time,urllib.request
from pathlib import Path

CAMPOS=["segundo","version","cpu","ram","temperatura","fps","vision_ms","inferencias_sostenidas_hz",
        "vision_edad_ms","selector_us","situacion","perfil","cpu_media","intentos","omitidas",
        "jpeg_codificaciones","jpeg_reusos","cola","modelo","tokens_s","estado_ia","latencia_http_ms"]

def registro(d,t,latencia):
    a=d.get("adaptativo",{});j=d.get("jpeg",{});ia=d.get("ia",{}); inf=ia.get("inferencias",[])
    return dict(segundo=round(t,2),version=d.get("version","0.2"),cpu=d.get("cpu"),ram=d.get("ram"),
        temperatura=d.get("temperatura"),fps=d.get("fps"),vision_ms=d.get("vision_ms"),
        inferencias_sostenidas_hz=d.get("inferencias_sostenidas_hz"),vision_edad_ms=d.get("vision_edad_ms"),
        selector_us=d.get("selector_us"),situacion=ia.get("situacion"),perfil=a.get("perfil"),
        cpu_media=a.get("cpu_media"),intentos=a.get("intentos"),omitidas=a.get("fotogramas_omitidos"),
        jpeg_codificaciones=j.get("codificaciones"),jpeg_reusos=j.get("reusos"),cola=ia.get("cola"),
        modelo=ia.get("trabajo"),tokens_s=inf[-1].get("tokens_s") if inf else None,
        estado_ia=inf[-1].get("estado") if inf else None,latencia_http_ms=round(latencia,1))

def resumen(filas):
    out={}
    for k in ("cpu","ram","temperatura","fps","vision_ms","inferencias_sostenidas_hz","vision_edad_ms","selector_us","latencia_http_ms"):
        vals=[]
        for f in filas:
            try:
                v=float(f[k])
                if math.isfinite(v): vals.append(v)
            except (TypeError,ValueError,KeyError):pass
        if vals:
            vals.sort()
            out[k]={"media":round(statistics.mean(vals),2),"mediana":round(statistics.median(vals),2),
                    "p95":round(vals[math.ceil(.95*len(vals))-1],2),"max":round(max(vals),2),"n":len(vals)}
    # Ausencia de visión es un dato de cobertura, no un tiempo de cero.
    total=len(filas)
    frescas=0
    for f in filas:
        try:
            if 0<=float(f["vision_edad_ms"])<=800:frescas+=1
        except (ValueError,TypeError,KeyError):pass
    out["vision_fresca_muestras_pct"]=round(100*frescas/total,1) if total else None
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--segundos",type=int,default=60)
    p.add_argument("--salida",default="medicion.csv")
    p.add_argument("--comparar",nargs=2,metavar=("BASE","NUEVA"))
    a=p.parse_args()
    if a.comparar:
        informes=[]
        for archivo in a.comparar:
            with open(archivo,newline="",encoding="utf-8") as f: informes.append(resumen(list(csv.DictReader(f))))
        print(json.dumps({"base":informes[0],"nueva":informes[1]},ensure_ascii=False,indent=2))
        return
    if a.segundos<1: p.error("segundos debe ser positivo")
    inicio=time.monotonic();filas=[];fallos=0
    with open(a.salida,"x",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=CAMPOS);w.writeheader()
        while time.monotonic()-inicio<a.segundos:
            ahora=time.monotonic()
            try:
                with urllib.request.urlopen("http://127.0.0.1:5000/estado",timeout=3) as r:d=json.load(r)
                fila=registro(d,ahora-inicio,(time.monotonic()-ahora)*1000)
                filas.append(fila);w.writerow(fila);f.flush()
            except Exception as e:
                fallos+=1;print("Muestra no disponible:",e,flush=True)
            time.sleep(max(0,1-(time.monotonic()-ahora)))
    print(json.dumps({"muestras":len(filas),"fallos":fallos,"metricas":resumen(filas)},indent=2,ensure_ascii=False))
    print("Guardado:",Path(a.salida).resolve())
if __name__=="__main__":main()
