"""Comparación emparejada. Sin cámara física, micrófono, altavoces ni acceso serie."""
import csv, io, json, os, random, statistics, subprocess, sys, tempfile, time, threading, zipfile
from pathlib import Path
from urllib.request import Request,urlopen
from collections import defaultdict
from datetime import datetime
import math

BASE=Path(__file__).resolve().parent
MODELOS=("qwen2.5:1.5b","qwen2.5:3b")
TEMAS=[
 ("lluvia","¿Por qué llueve?","¿Cómo se forma la lluvia?"),
 ("motor","¿Para qué sirve un motor eléctrico?","¿Qué función tiene un motor eléctrico?"),
 ("batería","¿Cómo funciona una batería?","¿Cómo produce electricidad una batería?"),
 ("luz","¿Por qué vemos un arcoíris?","¿Cómo se forma un arcoíris?")]
NUEVAS=["¿Qué es una nube?","¿Qué es un imán?","¿Qué es una polea?","¿Por qué flota el hielo?",
        "¿Para qué sirve un fusible?","¿Qué es una órbita?","¿Qué es un eco?","¿Por qué cambia la Luna de aspecto?"]
def plan(b):
    orden=list(range(4))
    random.Random(731+b//2).shuffle(orden)
    if b%2:orden.reverse()
    def breve(i,k):
        return TEMAS[i][0],0,TEMAS[i][k]+" Responde en una frase."
    filas=[("inicio",*breve(orden[0],1)),
           ("inicio","palanca",1,"Explica en detalle cómo funciona una palanca en dos frases.")]
    filas.extend(("fija",*breve(i,1)) for i in orden[1:])
    for j,i in enumerate(orden):
        k=1 if (b+j)%2==0 else 2
        filas.append(("repetida" if k==1 else "variante",*breve(i,k)))
    filas.append(("nueva","extra",0,NUEVAS[b%len(NUEVAS)]+" Responde en una frase."))
    filas.extend([("fija","brújula",0,"¿Qué es una brújula? Responde en dos frases."),
                  ("seguimiento","brújula",0,"¿Y para qué sirve eso? Responde en dos frases.")])
    return filas

def orden(b):
    condiciones=["frio","caliente"]
    if (b//2)%2:condiciones.reverse()
    for j,c in enumerate(condiciones):
        versiones=["2.5","2.6"]
        if (b+j)%2:versiones.reverse()
        for v in versiones:yield c,v

def api(ruta,datos=None):
    req=Request("http://127.0.0.1:11434/api/"+ruta,
                data=json.dumps(datos).encode() if datos is not None else None,
                headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=150) as r:return json.load(r)
def residentes():return {m["name"] for m in api("ps")["models"]}
def limpiar():
    activos=residentes()
    if activos-set(MODELOS)-{"qwen3-vl:2b-instruct"}:raise RuntimeError("Hay otros modelos activos")
    for m in activos:
        api("generate",dict(model=m,keep_alive=0,stream=False))
    for _ in range(50):
        if not residentes():return
        time.sleep(.2)
    raise RuntimeError("Ollama no quedó vacío")
def perfil():
    try:return subprocess.check_output(["powerprofilesctl","get"],text=True,timeout=5).strip()
    except (OSError,subprocess.SubprocessError):return "sin dato"
def firmas():
    datos={x["name"]:x["digest"] for x in api("tags")["models"]}
    return {m:datos[m] for m in MODELOS}

def simular(a):
    import numpy as np
    # Mismo campo gris con ruido y oscilación de brillo deterministas.
    rng=np.random.default_rng(413)
    y,x=np.indices((480,640))
    fondo=(65+((x//80+y//60)%2)*55).astype('int16')
    cuadros=[np.repeat((fondo+int(9*math.sin(i*.45))+rng.integers(-3,4,fondo.shape,dtype='int16')).astype('uint8')[:,:,None],3,axis=2) for i in range(32)]
    inicio=time.monotonic()
    while True:
        t=time.monotonic()
        with a.frame_lock:
            a.ultimo=cuadros[int((t-inicio)*20)%32]
            a.frame_t=t
            a.num_foto+=1
        time.sleep(.05)

def estado(a):
    if not a.SIMULACION or a.emergencia or not a.activo:raise RuntimeError("Simulación interrumpida")
    return a.datos_estado(incluir_objetos=False)
def margen(a):
    for _ in range(180):
        s=a.gestor.s
        if s.temperatura is not None and 0<s.temperatura<70 and 0<s.ram<72 and s.vision_fresca and not a.margen.motivo and not a.gestor.termica.reducido:return
        time.sleep(.5)
    raise RuntimeError("Sin margen de arranque tras 90 s")
def bloque(b,c,v,salida):
    sys.path.insert(0,str(Path.cwd()))
    import app as a
    from dialogo import preparar
    from contexto import Contexto
    from monitor import CAMPOS,registro
    if not a.SIMULACION:raise RuntimeError("Requiere simulación")
    a.inicio25.fase="normal"
    seed=713+b
    enviar=a.gestor.transporte
    def transporte(p,cancelar):
        p["options"]["seed"]=seed
        yield from enviar(p,cancelar)
    a.gestor.transporte=transporte
    for fn in (a.margen.ejecutar,lambda:simular(a),a.ciclo,a.situaciones):
        threading.Thread(target=fn,daemon=True).start()
    cliente=a.app.test_client()
    inicio=time.monotonic()
    # Misma preparación de voz en ambos brazos.
    with cliente.post("/voz",json=dict(frase="prueba",prueba=True,modo="humana",destino="navegador")) as res:
        if not res.get_json().get("audio"):raise RuntimeError("Piper no produjo audio")
    limpiar()
    if c=="caliente":
        for i,m in enumerate(MODELOS):
            margen(a)
            _,p,_=preparar(Contexto(),"Hola." if not i else "Razona en pocas palabras.","natural")
            p["options"].update(num_predict=1,num_ctx=2048,num_thread=2,seed=seed)
            if not api("chat",dict(p,model=m,stream=False,keep_alive="30m")).get("done"):raise RuntimeError("Falló preparación")
    margen(a)
    a.gestor.residentes_poll()
    if residentes()!=(set(MODELOS) if c=="caliente" else set()):raise RuntimeError("Residencia inicial incorrecta")
    fin=threading.Event()
    errores=[]
    def vigilar():
        try:
            with open(salida/"telemetria.csv","x",newline="") as f:
                w=csv.DictWriter(f,CAMPOS,extrasaction="ignore")
                w.writeheader()
                while not fin.is_set():
                    a.procesos.muestrear()
                    w.writerow(registro(estado(a),time.monotonic()-inicio,None))
                    f.flush()
                    fin.wait(1)
        except Exception as e:errores.append(str(e))
    h=threading.Thread(target=vigilar,daemon=True)
    h.start()
    try:
        time.sleep(10)
        margen(a)
        vistos=set()
        with open(salida/"turnos.jsonl","x") as f:
            for n,(tipo,tema,i,q) in enumerate(plan(b)):
                antes=estado(a)
                ids={e["id"] for e in antes["ia"]["inferencias"]}
                m=MODELOS[i]
                residente=m in residentes()
                if residente!=(c=="caliente" or m in vistos):raise RuntimeError("Cambio de residencia imprevisto")
                inicio_q=time.monotonic()
                wav=None
                ultimo={}
                with cliente.post("/voz",json=dict(frase=q,modo="humana",destino="navegador",anticipar=True,flujo=True),buffered=False) as res:
                    for linea in res.response:
                        if not linea.strip():continue
                        e=json.loads(linea)
                        if e.get("wav") and wav is None:wav=round((time.monotonic()-inicio_q)*1000,2)
                        if e.get("fin"):ultimo=e
                total=round((time.monotonic()-inicio_q)*1000,2)
                for _ in range(10):
                    despues=estado(a)
                    nuevos=[e for e in despues["ia"]["inferencias"] if e["id"] not in ids]
                    if nuevos:break
                    time.sleep(.05)
                ia=nuevos[0] if len(nuevos)==1 else {}
                ok=wav is not None and ultimo.get("error") is False and ia.get("modelo")==m and ia.get("estado")=="ok"
                fila=dict(bloque=b,version=v,condicion=c,pos=n,semilla=seed,tipo=tipo,tema=tema,pregunta=q,
                          modelo=m,residente=residente,estado=("recortada" if ia.get("fin")=="length" else "ok") if ok else "error",
                          primer_wav_ms=wav,total_ms=total,temperatura=antes["temperatura"],cpu=antes["cpu"],
                          motor=despues["voz_turno"].get("motor"),respuesta=ultimo.get("texto","").split("BB-8: ")[-1])
                for k in ("hilos","carga_ms","prompt_ms","primer_texto_ms","tokens","tokens_s","cambio_hilos","prompt_tokens","generacion_ms"):
                    fila[k]=ia.get(k)
                print(v,c,b,n,fila["estado"],wav,total,flush=True)
                f.write(json.dumps(fila,ensure_ascii=False)+"\n")
                f.flush()
                if not ok:raise RuntimeError("Consulta sin voz o sin inferencia válida")
                vistos.add(m)
                time.sleep(2)
    finally:
        fin.set()
        h.join(4)
    if errores or h.is_alive():raise RuntimeError("Telemetría incompleta")

def resumen(filas):
    grupos=defaultdict(dict)
    for x in filas:
        clave=(x["condicion"],x["tipo"],x["modelo"])
        grupos[clave].setdefault((x["bloque"],x["pos"]),{})[x["version"]]=x
    for clave,pares in sorted(grupos.items()):
        validos=[(p["2.5"],p["2.6"]) for p in pares.values() if set(p)=={"2.5","2.6"} and
                 all(x["estado"]=="ok" for x in p.values()) and p["2.5"]["pregunta"]==p["2.6"]["pregunta"]]
        for k in ("primer_wav_ms","total_ms"):
            r=dict(condicion=clave[0],tipo=clave[1],modelo=clave[2],metrica=k,pares=len(validos),excluidos=len(pares)-len(validos))
            if validos:
                dif=defaultdict(list)
                for a,b in validos:dif[a["bloque"]].append(b[k]-a[k])
                valores=[statistics.mean(z) for z in dif.values()]
                r.update(bloques=len(valores),delta_medio_ms=round(statistics.mean(valores),2))
                for i in range(2):
                    datos=sorted(p[i][k] for p in validos)
                    r["mediana_v2"+str(i+5)]=round(statistics.median(datos),2)
                    if len(datos)>=20:r["p95_v2"+str(i+5)]=datos[math.ceil(.95*len(datos))-1]
                if len(valores)>=6:
                    rng=random.Random(813)
                    dist=sorted(statistics.mean(rng.choices(valores,k=len(valores))) for _ in range(2000))
                    r.update(ic95_inf=round(dist[49],2),ic95_sup=round(dist[1949],2))
            yield r

def informe(datos,meta):
    from html import escape
    textos=['<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>BB-8 · Estudio A/B</title>',
        '<style>body{margin:4vw auto;padding:0 4vw;max-width:980px;background:#f4f6f7;color:#173548;font:16px/1.5 system-ui}article{padding:18px;background:white;border-radius:12px;margin:12px 0}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}div{display:grid;grid-template-columns:42px 1fr 78px;align-items:center;gap:8px}i{height:13px;border-radius:4px}small{color:#466073}h2{border-top:1px solid #ccc;padding-top:22px}</style>',
        '<h1>BB-8 · Comparación de versiones</h1>',
        '<b>'+('Estudio completo' if meta.get("completo") else 'Estudio parcial')+'</b>',
        '<p>Medianas en segundos. Cada gráfico tiene su propia escala. Un delta negativo indica menor tiempo medio en v2.6. El intervalo del 95 % es exploratorio y se calcula por bloques.</p>']
    for k,titulo in [("primer_wav_ms","Primer audio"),("total_ms","Respuesta completa")]:
        textos.append('<h2>'+titulo+'</h2><section>')
        for r in datos:
            if r["metrica"]!=k:continue
            textos.append('<article><b>'+escape(' · '.join(r[x] for x in ("condicion","tipo","modelo")))+'</b><p>')
            if r["pares"]:
                maximo=max(1,r["mediana_v25"],r["mediana_v26"])
                for ver,color in [("2.5","#54769c"),("2.6","#008676")]:
                    valor=r["mediana_v"+ver.replace(".","")]
                    textos.append(f'<div>v{ver}<i style="background:{color};width:{valor/maximo:.2%}"></i>{valor/1000:.2f} s</div>')
                textos.append(f'<p>Δ medio {r["delta_medio_ms"]/1000:+.2f} s')
                if "ic95_inf" in r:textos.append(f' · IC [{r["ic95_inf"]/1000:+.2f}, {r["ic95_sup"]/1000:+.2f}] s')
            textos.append(f'<br><small>{r["pares"]} pares válidos · {r["excluidos"]} excluidos</small></article>')
        textos.append('</section>')
    return ''.join(textos)+'</html>'

def guardar(raiz,meta):
    archivos=sorted(raiz.glob("*/turnos.jsonl"))
    filas=[json.loads(linea) for f in archivos for linea in f.read_text().splitlines() if linea.strip()]
    def tabla(reg):
        b=io.StringIO()
        w=csv.DictWriter(b,fieldnames=list(dict.fromkeys(k for x in reg for k in x)))
        w.writeheader()
        w.writerows(reg)
        return b.getvalue()
    destino=raiz.with_suffix(".zip")
    with zipfile.ZipFile(destino.with_suffix(".tmp"),"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("ensayo.json",json.dumps(meta,indent=2))
        datos=list(resumen(filas))
        z.writestr("resumen.csv",tabla(datos))
        z.writestr("graficos.html",informe(datos,meta))
        z.writestr("turnos.json",json.dumps(filas,ensure_ascii=False,indent=2))
        z.writestr("tiempos.csv",tabla([{k:v for k,v in x.items() if k not in ("respuesta","pregunta")} for x in filas]))
        for f in raiz.glob("*/telemetria.csv"):z.write(f,str(f.relative_to(raiz)))
    destino.with_suffix(".tmp").replace(destino)
    print(destino.name,len(filas),"turnos",flush=True)

def git(*args):
    return subprocess.check_output(["git",*args],cwd=BASE)
def comprobar():
    if os.getuid()==0:raise RuntimeError("Ejecuta con el usuario del robot.")
    versiones={v:git("rev-parse","--verify","refs/heads/v"+v+"^{commit}").decode().strip() for v in ("2.5","2.6")}
    for v,rev in versiones.items():
        if ('VERSION = "'+v+'"') not in git("show",rev+":verificar_version.py").decode():raise RuntimeError("Versión incorrecta")
    if git("branch","--show-current").decode().strip()!="v2.6":raise RuntimeError("Entra primero en la rama v2.6")
    if git("status","--porcelain","--untracked-files=no"):raise RuntimeError("Hay cambios locales sin guardar")
    for nombre in ("yolo11s.pt","es_ES-davefx-medium.onnx","es_ES-davefx-medium.onnx.json"):
        if not (BASE/nombre).is_file():raise RuntimeError("Falta "+nombre)
    return dict(revisiones=versiones,modelos=firmas(),perfil=perfil(),python=sys.version,ollama=api("version"))
def estudio(n):
    meta=comprobar()
    if subprocess.run(["systemctl","is-active","pato"],capture_output=True,text=True).stdout.strip()!="inactive":
        raise RuntimeError("El servicio debe estar detenido")
    raiz=BASE/datetime.now().strftime("BB8_AB_%Y%m%d_%H%M%S")
    raiz.mkdir()
    meta.update(bloques=n,completo=False)
    for b in range(n):
        for c,v in orden(b):
            if perfil()!=meta["perfil"] or firmas()!=meta["modelos"]:raise RuntimeError("Cambió el perfil o el modelo")
            salida=raiz/f"{b:02d}_{c}_{v}"
            salida.mkdir()
            with tempfile.TemporaryDirectory(dir=raiz) as tmp:
                with zipfile.ZipFile(io.BytesIO(git("archive","--format=zip",meta["revisiones"][v]))) as z:
                    for nombre in z.namelist():
                        if "/" not in nombre and nombre.endswith((".py",".html")):z.extract(nombre,tmp)
                for nombre in ("yolo11s.pt","es_ES-davefx-medium.onnx","es_ES-davefx-medium.onnx.json"):
                    (Path(tmp)/nombre).symlink_to(BASE/nombre)
                env={k:x for k,x in os.environ.items() if not k.startswith("BB8_")}
                env.update(BB8_MOTORES="sim",BB8_PRECARGA_QWEN="0",BB8_PREPARAR_VOZ="0",
                           PYTHONHASHSEED="42",BB8_TELEMETRIA="0",PYTHONUNBUFFERED="1")
                try:
                    subprocess.run([sys.executable,str(BASE/"laboratorio.py"),"bloque",str(b),c,v,str(salida)],
                                   env=env,cwd=tmp,timeout=1800,check=True)
                finally:guardar(raiz,meta)
    meta["completo"]=True
    guardar(raiz,meta)

if __name__=="__main__":
    if sys.argv[1]=="bloque":bloque(int(sys.argv[2]),sys.argv[3],sys.argv[4],Path(sys.argv[5]))
    elif sys.argv[1]=="comprobar":print(comprobar())
    else:estudio(int(sys.argv[1]))
