from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from flask import Flask, Response, jsonify, request
import json, os, random, shutil, subprocess, sys, threading, time, wave
import cv2
import numpy as np
import psutil
import requests
from ultralytics import YOLO

LIMITE, SIN_PC = 3.0, 15
MODELO_CHARLA = "qwen2.5:0.5b"
NOMBRES = {"clock": "reloj", "bottle": "botella", "cup": "taza", "keyboard": "teclado",
           "mouse": "ratón", "tv": "pantalla", "laptop": "portátil", "cell phone": "móvil",
           "book": "libro", "chair": "silla", "couch": "sofá", "remote": "mando",
           "person": "persona", "cat": "gato", "dog": "perro", "backpack": "mochila",
           "scissors": "tijeras", "vase": "jarrón", "potted plant": "planta",
           "dining table": "mesa", "bed": "cama", "bowl": "cuenco", "teddy bear": "peluche"}

os.chdir(os.path.dirname(os.path.abspath(__file__)))
os.makedirs("fotos", exist_ok=True)
yolo = YOLO("yolo11s.pt")
yolo(np.zeros((480, 640, 3), np.uint8), imgsz=416, verbose=False)

activo, ultimo_latido = False, 0.0
ultimo, objetos, aviso = None, [], "-"
historial, memoria = {}, []
modo_voz = "humana"
hablando = threading.Lock()
if os.path.exists("formas.jsonl"):
    with open("formas.jsonl", encoding="utf-8") as f:
        memoria = [json.loads(x) for x in f]


# ---------- CÁMARA ----------
def capturar():
    global ultimo, activo
    cam = None
    while True:
        if activo and time.time() - ultimo_latido > SIN_PC:
            activo = False
            print("Sin contacto con el PC: desactivado")
        if not activo:
            if cam:
                cam.release()
                cam = None
            ultimo = None
            time.sleep(0.5)
            continue
        if cam is None:
            cam = cv2.VideoCapture(0)
            cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        ok, img = cam.read()
        ultimo = img if ok else None
        if not ok:
            cam.release()
            cam = None
            time.sleep(1)


# ---------- VISIÓN ----------
def color_de(zona):
    h, s, v = np.median(cv2.cvtColor(zona, cv2.COLOR_BGR2HSV).reshape(-1, 3), axis=0)
    if v < 50:
        return "negro"
    if s < 40:
        return "blanco" if v > 170 else "gris"
    for tope, nombre in ((10, "rojo"), (22, "naranja" if v > 140 else "marrón"), (35, "amarillo"),
                         (85, "verde"), (130, "azul"), (160, "morado"), (170, "rosa")):
        if h < tope:
            return nombre
    return "rojo"


def forma_de(zona):
    gris = cv2.bilateralFilter(cv2.cvtColor(zona, cv2.COLOR_BGR2GRAY), 7, 60, 60)
    bordes = cv2.morphologyEx(cv2.Canny(gris, 40, 120), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(bordes, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return "no segura"
    casco = cv2.convexHull(max(cs, key=lambda c: cv2.contourArea(cv2.convexHull(c))))
    area, per = cv2.contourArea(casco), cv2.arcLength(casco, True)
    if area < 0.5 * zona.shape[0] * zona.shape[1]:
        return "no segura"
    n = len(cv2.approxPolyDP(casco, 0.03 * per, True))
    if n == 3:
        return "triangular"
    if n == 4:
        _, _, w, h = cv2.boundingRect(casco)
        return "cuadrada" if 0.9 < w / h < 1.1 else "rectangular"
    return "redonda" if 4 * np.pi * area / per ** 2 > 0.82 else "irregular"


def analizar(img):
    r = yolo(img, imgsz=416, conf=0.55, verbose=False)[0]
    salida = []
    for c, caja, p in zip(r.boxes.cls, r.boxes.xyxy, r.boxes.conf):
        x1, y1, x2, y2 = [int(v) for v in caja]
        zona = img[y1:y2, x1:x2]
        if min(zona.shape[:2]) < 20:
            continue
        nombre = NOMBRES.get(r.names[int(c)], r.names[int(c)])
        clave = (nombre, (x1 + x2) // 200, (y1 + y2) // 200)
        h = historial.setdefault(clave, deque(maxlen=7))
        dentro = zona[zona.shape[0] // 4: 3 * zona.shape[0] // 4,
                      zona.shape[1] // 4: 3 * zona.shape[1] // 4]
        h.append((forma_de(zona), color_de(dentro)))
        salida.append({"nombre": nombre, "seguridad": f"{float(p):.0%}",
                       "forma": Counter(f for f, _ in h).most_common(1)[0][0],
                       "color": Counter(k for _, k in h).most_common(1)[0][0],
                       "caja": (x1, y1, x2, y2), "lecturas": len(h)})
    return salida


def recordar(img, o):
    x1, y1, x2, y2 = o["caja"]
    zona = img[y1:y2, x1:x2]
    hist = cv2.calcHist([cv2.cvtColor(zona, cv2.COLOR_BGR2HSV)], [0, 1], None,
                        [18, 8], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
    for m in memoria:
        if m["nombre"] == o["nombre"] and cv2.compareHist(
                hist.flatten(), np.float32(m["hist"]), cv2.HISTCMP_CORREL) > 0.6:
            return "ya visto"
    if o["lecturas"] < 5 or o["nombre"] == "persona":
        return "observando"
    foto = f"fotos/{int(time.time() * 1000)}.jpg"
    cv2.imwrite(foto, zona)
    reg = {"nombre": o["nombre"], "forma": o["forma"], "color": o["color"],
           "hist": hist.flatten().tolist(), "foto": foto}
    memoria.append(reg)
    with open("formas.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    return "nuevo, guardado"


def ciclo():
    global objetos, aviso
    hilo = ThreadPoolExecutor(1)
    while True:
        if not activo or ultimo is None:
            objetos = []
            historial.clear()
            time.sleep(0.3)
            continue
        img = ultimo.copy()
        tarea = hilo.submit(analizar, img)
        try:
            lista = tarea.result(timeout=LIMITE)
            for o in lista:
                o["memoria"] = recordar(img, o)
            objetos, aviso = lista, "a tiempo"
        except TimeoutError:
            objetos, aviso = [], "descartado (más de 3 s)"
            tarea.exception()
        except Exception as e:
            aviso = f"error: {e}"
        time.sleep(0.3)


def video():
    while activo:
        if ultimo is not None:
            img = ultimo.copy()
            for o in objetos:
                x1, y1, x2, y2 = o["caja"]
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(img, o["nombre"], (x1, y1 + 22),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            yield (b"--f\r\nContent-Type: image/jpeg\r\n\r\n"
                   + cv2.imencode(".jpg", img)[1].tobytes() + b"\r\n")
        time.sleep(0.2)


# ---------- VOZ ----------
def pitidos(texto, ruta="voz.wav"):
    fs, trozos = 22050, []
    for _ in range(max(4, min(len(texto.split()), 16))):
        dur = random.uniform(0.05, 0.18)
        t = np.linspace(0, dur, int(fs * dur), False)
        f = np.linspace(random.uniform(500, 3000), random.uniform(500, 3000), t.size)
        f += random.choice([0, 150]) * np.sin(2 * np.pi * 30 * t)
        onda = np.sin(2 * np.pi * np.cumsum(f) / fs) * np.minimum(1, np.minimum(t, dur - t) * 100)
        trozos += [onda, np.zeros(int(fs * random.uniform(0.01, 0.06)))]
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes((np.concatenate(trozos) * 12000).astype(np.int16).tobytes())


def decir(texto):
    if modo_voz == "robot":
        pitidos(texto)
    else:
        subprocess.run([sys.executable, "-m", "piper", "-m", "es_ES-davefx-medium.onnx",
                        "-f", "voz.wav"], input=texto, text=True, check=True)
    subprocess.run(["aplay", "-q", "voz.wav"], check=True)


def responder(frase):
    viendo = ", ".join(o["nombre"] for o in objetos) or "nada claro"
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODELO_CHARLA, "stream": False, "keep_alive": -1,
        "options": {"num_predict": 60},
        "messages": [
            {"role": "system", "content": "Eres Pato, un robot pequeño y simpático. Responde en "
             f"español con una sola frase corta. Ahora mismo ves: {viendo}."},
            {"role": "user", "content": frase}]}, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]


def escuchar():
    from vosk import Model, KaldiRecognizer
    subprocess.run(["arecord", "-q", "-d", "4", "-f", "S16_LE", "-r", "16000", "-c", "1",
                    "oido.wav"], check=True)
    rec = KaldiRecognizer(Model("vosk-model-small-es-0.42"), 16000)
    with wave.open("oido.wav", "rb") as w:
        rec.AcceptWaveform(w.readframes(w.getnframes()))
    return json.loads(rec.FinalResult())["text"]


# ---------- WEB ----------
app = Flask(__name__)


@app.route("/video")
def ver_video():
    return Response(video(), mimetype="multipart/x-mixed-replace; boundary=f")


@app.route("/latido", methods=["POST"])
def latido():
    global ultimo_latido
    ultimo_latido = time.time()
    return "ok"


@app.route("/control/<orden>", methods=["POST"])
def control(orden):
    global activo, ultimo_latido
    ultimo_latido = time.time()
    activo = orden == "activar"
    return "ok"


@app.route("/estado")
def estado():
    temps = psutil.sensors_temperatures().get("k10temp")
    visibles = [{k: v for k, v in o.items() if k not in ("caja", "lecturas")} for o in objetos]
    return jsonify(activo=activo, limite_3s=aviso, objetos=visibles, guardados=len(memoria),
                   cpu=psutil.cpu_percent(), ram=psutil.virtual_memory().percent,
                   disco_libre_gb=round(shutil.disk_usage("/").free / 1e9, 1),
                   temperatura=temps[0].current if temps else None)


@app.route("/voz", methods=["POST"])
def voz():
    global modo_voz
    datos = request.get_json()
    modo_voz = datos.get("modo", "humana")
    if not activo:
        return jsonify(texto="Estoy en reposo: pulsa Activar.")
    if not hablando.acquire(blocking=False):
        return jsonify(texto="Espera, todavía estoy contestando.")
    try:
        frase = escuchar() if datos.get("micro") else datos.get("frase", "")
        if not frase:
            return jsonify(texto="No te he entendido.")
        texto = responder(frase)
        decir(texto)
        return jsonify(texto=f"Tú: {frase}\nPato: {texto}")
    except Exception as e:
        return jsonify(texto=f"Error: {e}")
    finally:
        hablando.release()


PAGINA = """<meta charset="utf-8"><title>Control de Pato</title>
<body style="font-family:sans-serif;background:#111;color:#eee;padding:20px">
<h1 id="h">Conectando...</h1>
<button onclick="orden('activar')" style="font-size:20px">Activar</button>
<button onclick="orden('desactivar')" style="font-size:20px">Desactivar</button>
<div style="margin-top:12px">
<select id="modo"><option value="humana">Voz humana</option><option value="robot">Sonido robot</option></select>
<input id="frase" placeholder="Escríbele a Pato" style="width:260px">
<button onclick="hablar(false)">Enviar</button>
<button onclick="hablar(true)">Escuchar (4 s)</button>
<pre id="resp" style="white-space:pre-wrap"></pre></div>
<img id="v" style="max-width:100%;margin-top:10px"><pre id="t"></pre>
<script>
async function orden(o){
  await fetch('/control/' + o, {method:'POST'});
  if (o === 'activar') v.src = '/video?' + Date.now(); else v.removeAttribute('src');
}
async function hablar(micro){
  resp.textContent = micro ? 'Escuchando...' : 'Pensando...';
  try {
    const r = await fetch('/voz', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({micro, frase: frase.value, modo: modo.value})});
    resp.textContent = (await r.json()).texto;
  } catch (e) { resp.textContent = 'Sin conexión'; }
}
// El latido va en un Worker para que no se frene al minimizar la ventana
const codigo = `setInterval(() => fetch('${location.origin}/latido', {method:'POST'}).catch(() => {}), 2000)`;
new Worker(URL.createObjectURL(new Blob([codigo])));
setInterval(async () => {
  try {
    const d = await (await fetch('/estado')).json();
    h.textContent = d.activo ? 'Pato ACTIVO' : 'Pato en reposo';
    if (d.activo && !v.getAttribute('src')) v.src = '/video?' + Date.now();
    if (!d.activo) v.removeAttribute('src');
    t.textContent = JSON.stringify(d, null, 2);
  } catch (e) { h.textContent = 'Sin conexión con el mini PC'; v.removeAttribute('src'); }
}, 1000);
</script>"""


@app.route("/")
def inicio():
    return PAGINA


for tarea in (capturar, ciclo):
    threading.Thread(target=tarea, daemon=True).start()
app.run(host="0.0.0.0", port=5000, threaded=True)
