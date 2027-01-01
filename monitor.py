"""Mide V0.2, V0.3 y V0.4 sin mover el robot. Python estándar."""
import argparse,csv,json,math,statistics,time,urllib.request
from pathlib import Path

from cerebro import CAMPOS as ALPHA
from rendimiento import CAMPOS as REND
VOZ=("espera_ms","sintesis_ms","id","motor","wav_ms","respuesta_ms","destino","criterio","modo","progresivo","estado","bloques","frase_ms","aplay_ms","total_ms")
SONDA=("motivo","periodo_ms","muestras","omitidos","p95_ms","max_ms")
CAMPOS=["ruido26","luz26","pico26","quietos26","fase25","zonas25","ligera25","completas25","cpu_ollama_pid"]+["local_"+x for x in SONDA]+["ia_perfil_hilos","ia_espera_perfil_ms","ia_cambio_hilos","termica_reducida","arranque_prefijo3","arranque_prefijo3_ms"]+["arranque_"+x for x in ("listo","motivo","prefijo","prefijo_ms","listo_s")]+["reserva_estado","reserva_residentes","reserva_hilos","reserva_ram_libre","ctx_ahorro_caracteres","ctx_turnos_base","segundo","perfil_dialogo","ia_fin","ia_motivo","version","cpu","ram","temperatura","fps","vision_ms","inferencias_sostenidas_hz",
        "vision_edad_ms","selector_us","situacion","perfil","cpu_media","intentos","omitidas",
        "jpeg_codificaciones","jpeg_reusos","cola","modelo","tokens_s","estado_ia","latencia_http_ms",
        "presion","hilos_activos","ia_id","ia_error_tipo","ia_ok","ia_error","ia_cancelado",
        "cpu_robot","cpu_ollama","rss_robot_mb","rss_ollama_mb","procesos_robot","procesos_ollama",
        "medidos_robot","medidos_ollama","renovaciones_urgentes","coste_ms",
        "ia_modelo_ultimo","ia_total_ms","ia_carga_ms","ia_cola_ms","ia_tokens","ia_hilos_ultimo","cpu_pico_1s","activo","ia_primer_fragmento_ms","ia_primer_texto_ms",
        "ia_prompt_tokens","ia_prompt_ms","ia_generacion_ms","ia_eventos","sesion","utc_epoch","contexto_modo","contexto_caracteres","contexto_turnos","contexto_memoria_turnos","contexto_directas"]

CAMPOS.extend("voz_"+k for k in VOZ)

CAMPOS.extend("alpha_"+k for k in ALPHA)
CAMPOS.extend("rend_"+k for k in REND)

def registro(d,t,latencia):
    a=d.get("adaptativo",{});j=d.get("jpeg",{});ia=d.get("ia",{}); inf=ia.get("inferencias",[])
    cx=d.get("contexto",{});ultimo_cx=cx.get("ultimo",{})
    p=d.get("procesos",{});tot=ia.get("totales",{});ultima=inf[-1] if inf else {}
    arranque=d.get("arranque") or {}
    control=d.get("control25") or {}
    return dict(**{k+"26":control.get(k) for k in ("ruido","luz","pico","quietos")},fase25=control.get("fase"),zonas25=control.get("zonas"),
                ligera25=control.get("ligera"),completas25=control.get("completas"),
                cpu_ollama_pid=p.get("cpu_ollama_pid"),**{"local_"+x:(d.get("margen_local") or {}).get(x) for x in SONDA},
                ia_perfil_hilos=ultima.get("perfil_hilos"),ia_espera_perfil_ms=ultima.get("espera_perfil_ms"),
                ia_cambio_hilos=ultima.get("cambio_hilos"),termica_reducida=ia.get("termica_reducida"),
                arranque_prefijo3=arranque.get("prefijo3"),arranque_prefijo3_ms=arranque.get("prefijo3_ms"),
                **{"arranque_"+x:(d.get("arranque") or {}).get(x) for x in ("listo","motivo","prefijo","prefijo_ms","listo_s")},reserva_estado=d.get("estado_reserva"),
                reserva_residentes="|".join(str(m.get("modelo")) for m in ia.get("residentes",[])) if not ia.get("error_residencia") else None,
                reserva_hilos=d.get("hilos_estables"),reserva_ram_libre=d.get("ram_libre"),ctx_ahorro_caracteres=ultimo_cx.get("ahorro_caracteres"),ctx_turnos_base=ultimo_cx.get("turnos_base"),**{"rend_"+k:d.get("rendimiento",{}).get(k) for k in REND},**{"alpha_"+k:d.get("cerebro",{}).get(k) for k in ALPHA},**{"voz_"+k:d.get("voz_turno",{}).get(k) for k in VOZ},segundo=round(t,2),perfil_dialogo=d.get("perfil_dialogo"),ia_fin=ultima.get("fin"),ia_motivo=(ultima.get("contexto") or {}).get("motivo"),version=d.get("version","0.2"),activo=d.get("activo"),cpu=d.get("cpu"),ram=d.get("ram"),
        cpu_pico_1s=d.get("cpu_pico_1s"),temperatura=d.get("temperatura"),fps=d.get("fps"),vision_ms=d.get("vision_ms"),
        inferencias_sostenidas_hz=d.get("inferencias_sostenidas_hz"),vision_edad_ms=d.get("vision_edad_ms"),
        selector_us=d.get("selector_us"),situacion=ia.get("situacion"),perfil=a.get("perfil"),
        cpu_media=a.get("cpu_media"),intentos=a.get("intentos"),omitidas=a.get("fotogramas_omitidos"),
        jpeg_codificaciones=j.get("codificaciones"),jpeg_reusos=j.get("reusos"),cola=ia.get("cola"),
        modelo=ia.get("trabajo"),tokens_s=inf[-1].get("tokens_s") if inf else None,
        estado_ia=inf[-1].get("estado") if inf else None,latencia_http_ms=round(latencia,1) if latencia is not None else None,
        presion=a.get("presion"),hilos_activos=ia.get("hilos_activos"),
        ia_id=ultima.get("id"),ia_error_tipo=ultima.get("error_tipo"),
        ia_modelo_ultimo=ultima.get("modelo"),ia_total_ms=ultima.get("total_ms"),
        ia_carga_ms=ultima.get("carga_ms"),ia_cola_ms=ultima.get("cola_ms"),
        ia_tokens=ultima.get("tokens"),ia_hilos_ultimo=ultima.get("hilos"),
        ia_primer_fragmento_ms=ultima.get("primer_fragmento_ms"),ia_primer_texto_ms=ultima.get("primer_texto_ms"),
        ia_prompt_tokens=ultima.get("prompt_tokens"),ia_prompt_ms=ultima.get("prompt_ms"),
        ia_generacion_ms=ultima.get("generacion_ms"),
        contexto_modo=ultimo_cx.get("modo"),contexto_caracteres=ultimo_cx.get("caracteres"),
        contexto_turnos=ultimo_cx.get("turnos"),contexto_memoria_turnos=cx.get("memoria_turnos"),
        contexto_directas=cx.get("totales",{}).get("directas",0) if cx else None,
        ia_ok=tot.get("ok",0) if "totales" in ia else None,
        ia_error=tot.get("error",0) if "totales" in ia else None,
        ia_cancelado=tot.get("cancelado",0) if "totales" in ia else None,
        renovaciones_urgentes=a.get("renovaciones_urgentes"),coste_ms=a.get("coste_ms"),
        **{k:p.get(k) for k in ("cpu_robot","cpu_ollama","rss_robot_mb","rss_ollama_mb",
           "procesos_robot","procesos_ollama","medidos_robot","medidos_ollama")})

def resumen(filas):
    out={}
    for k in ("cpu","ram","temperatura","fps","vision_ms","inferencias_sostenidas_hz","vision_edad_ms","selector_us","latencia_http_ms","cpu_robot","cpu_ollama","rss_robot_mb","rss_ollama_mb","coste_ms","cpu_pico_1s"):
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
    activas=[f for f in filas if f.get("situacion")!="reposo" and f.get("perfil")!="inicio" and str(f.get("activo")).lower()!="false"]
    frescas_activas=0
    for f in activas:
        try: frescas_activas+=0<=float(f["vision_edad_ms"])<=800
        except (ValueError,TypeError,KeyError): pass
    out["vision_fresca_activa_pct"]=round(100*frescas_activas/len(activas),1) if activas else None
    for umbral in (80,85,90):
        presentes=0;altos=0;racha=0;max_racha=0;prev=None
        for f in filas:
            try:
                cpu=float(f["cpu"]);t=float(f.get("segundo",0))
                if not math.isfinite(cpu): raise ValueError()
            except (TypeError,ValueError,KeyError):
                racha=0;prev=None;continue
            presentes+=1
            if prev is not None and (t-prev>1.5 or t<prev): racha=0
            racha=racha+1 if cpu>=umbral else 0
            altos+=cpu>=umbral
            max_racha=max(max_racha,racha);prev=t
        out[f"cpu_ge_{umbral}"]={"muestras":altos,"pct":round(100*altos/presentes,2) if presentes else None,
                                  "racha_muestras":max_racha}
    for key in ("ia_ok","ia_error","ia_cancelado","intentos","omitidas","renovaciones_urgentes"):
        try:
            ini,fin=int(filas[0][key]),int(filas[-1][key])
            if fin>=ini: out[key+"_delta"]=fin-ini
        except (TypeError,ValueError,KeyError,IndexError): pass
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--segundos",type=int,default=60)
    p.add_argument("--salida",default="medicion.csv")
    p.add_argument("--comparar",nargs=2,metavar=("BASE","NUEVA"))
    p.add_argument("--exportar",nargs="?",const="telemetria",metavar="DIRECTORIO")
    p.add_argument("--sesion",help="ID de una sesión anterior")
    p.add_argument("--listar",action="store_true",help="Listar sesiones disponibles")
    a=p.parse_args()
    if a.listar:
        from telemetria import sesiones
        print(json.dumps(sesiones(a.exportar or "telemetria"),indent=2,ensure_ascii=False))
        return
    if a.exportar:
        from telemetria import exportar
        try: n=exportar(a.exportar,a.salida,a.sesion)
        except FileExistsError: p.error("El archivo ya existe; usa otro nombre con --salida.")
        except (ValueError,OSError) as e: p.error(str(e))
        with open(a.salida,encoding="utf-8",newline="") as f: informe=resumen(list(csv.DictReader(f)))
        print(json.dumps({"muestras":n,"metricas":informe},ensure_ascii=False,indent=2))
        return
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
        try:
            while time.monotonic()-inicio<a.segundos:
                ahora=time.monotonic()
                try:
                    with urllib.request.urlopen("http://127.0.0.1:5000/estado",timeout=3) as r:d=json.load(r)
                    fila=registro(d,ahora-inicio,(time.monotonic()-ahora)*1000)
                    filas.append(fila);w.writerow(fila);f.flush()
                except Exception as e:
                    fallos+=1;print("Muestra no disponible:",e,flush=True)
                time.sleep(max(0,1-(time.monotonic()-ahora)))
        except KeyboardInterrupt: pass
    print(json.dumps({"muestras":len(filas),"fallos":fallos,"metricas":resumen(filas)},indent=2,ensure_ascii=False))
    print("Guardado:",Path(a.salida).resolve())
if __name__=="__main__":main()
