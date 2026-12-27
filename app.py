from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from flask import Flask, Response, jsonify, request
import glob, json, os, random, re, shutil, subprocess, sys, threading, time, wave
import cv2
import numpy as np
import psutil
import requests
import serial
import unicodedata
from ultralytics import YOLO

LIMITE, SIN_PC = 3.0, 15
MODELO_CHARLA = "qwen2.5:1.5b"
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
num_foto, fps = 0, 0.0
ultimo, objetos, aviso = None, [], "-"
historial, memoria = {}, []
modo_voz = "humana"
hablando = threading.Lock()
if os.path.exists("formas.jsonl"):
    with open("formas.jsonl", encoding="utf-8") as f:
        memoria = [json.loads(x) for x in f]


# ---------- CÁMARA ----------
def capturar():
    global ultimo, activo, num_foto, fps
    cam = None
    cuenta, desde = 0, time.time()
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
            cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cam.set(cv2.CAP_PROP_FPS, 30)
            cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        ok, img = cam.read()
        ultimo = img if ok else None
        if ok:
            num_foto += 1
            cuenta += 1
        if time.time() - desde >= 2:
            fps = round(cuenta / (time.time() - desde), 1)
            cuenta, desde = 0, time.time()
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
    enviada = -1
    while activo:
        if ultimo is None or num_foto == enviada:
            time.sleep(0.01)
            continue
        enviada, img = num_foto, ultimo.copy()
        for o in objetos:
            x1, y1, x2, y2 = o["caja"]
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 165, 255), 2)
            cv2.putText(img, o["nombre"], (x1, y1 + 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
        jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
        yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        time.sleep(0.05)  # unas 20 imágenes por segundo como máximo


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


IDENTIDAD = (
    "Eres BB-8, un robot pequeño y real construido en casa. Tu cerebro es un mini PC Beelink "
    "y funcionas en local, sin internet ni nube. Tienes una cámara, un altavoz y un Arduino "
    "para moverte. No eres un asistente: no ofrezcas ayuda ni preguntes en qué puedes ayudar. "
    "Habla como un compañero simpático, en español, con una sola frase corta. "
    "Si no sabes algo, dilo."
)
EJEMPLOS = [
    ("hola", "¡Hola! Aquí estoy, con la cámara bien abierta."),
    ("qué eres", "Soy BB-8, un robot, y pienso dentro de mi propio mini PC."),
    ("estás en internet", "No, funciono aquí en local, dentro de mi cuerpo."),
]
conversacion = []
arduino = None


def enviar(letra):
    global arduino
    try:
        if arduino is None:
            puertos = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
            if not puertos:
                return False
            arduino = serial.Serial(puertos[0], 9600, timeout=1)
            time.sleep(2)  # el Arduino se reinicia al abrir el puerto
        arduino.write(letra.encode())
        return True
    except (serial.SerialException, OSError) as e:
        print("Arduino:", e)
        arduino = None
        return False


def orden_de_movimiento(frase):
    # Las órdenes las decide este código, no la IA
    t = unicodedata.normalize("NFD", frase.lower())
    t = "".join(c for c in t if c.isalpha() or c == " ").strip()
    t = re.sub(r"^(oye )?(bebe ocho|bb ocho|bb) ", "", t)
    if re.match(r"(para|parate|quieto|stop|alto|detente)( ya| ahora| bb)?$", t):
        return "S", "Me quedo quieto."
    if not re.search(r"\b(muevete|mueve|muevas|avanza|avances|retrocede|gira|gires|camina|anda|ve|ven)\b", t):
        return None
    if t.startswith("no "):
        return "S", "Vale, no me muevo."
    for patron, letra, texto in (
            (r"izquierda", "L", "Giro a la izquierda."),
            (r"derecha", "R", "Giro a la derecha."),
            (r"atras|retrocede", "B", "Voy hacia atrás."),
            (r"delante|avanza|\bven\b", "F", "Voy hacia delante.")):
        if re.search(patron, t):
            return letra, texto
    return None


def responder(frase):
    orden = orden_de_movimiento(frase)
    if orden:
        return orden[1] if enviar(orden[0]) else "No encuentro mi Arduino."
    viendo = ", ".join(o["nombre"] for o in objetos) or "nada claro"
    mensajes = [{"role": "system", "content": IDENTIDAD + f" Ahora mismo ves: {viendo}."}]
    for pregunta, respuesta in EJEMPLOS:
        mensajes += [{"role": "user", "content": pregunta},
                     {"role": "assistant", "content": respuesta}]
    mensajes += conversacion + [{"role": "user", "content": frase}]
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODELO_CHARLA, "stream": False, "keep_alive": -1,
        "options": {"num_predict": 50, "temperature": 0.4},
        "messages": mensajes}, timeout=120)
    r.raise_for_status()
    texto = r.json()["message"]["content"].strip()
    conversacion.extend([{"role": "user", "content": frase},
                         {"role": "assistant", "content": texto}])
    del conversacion[:-6]
    return texto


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
                   temperatura=temps[0].current if temps else None,
                   fps=fps, arduino=bool(glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*')))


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
        return jsonify(texto=f"Tú: {frase}\nBB-8: {texto}")
    except Exception as e:
        return jsonify(texto=f"Error: {e}")
    finally:
        hablando.release()


PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>BB-8 · Control</title>
<style>
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3;padding:20px}
header{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:16px}
h1{margin:0 auto 0 0;font-size:24px}
.pill{padding:6px 14px;border-radius:99px;background:#30363d;font-weight:600}
.pill.on{background:#1a7f37}.pill.off{background:#8e1519}
button,select,input{font:inherit;border-radius:8px;border:1px solid #30363d;background:#21262d;color:inherit;padding:8px 14px}
button{cursor:pointer}button:hover{border-color:#f0883e}
.main{background:#f0883e;border-color:#f0883e;color:#111;font-weight:600}
.grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px}
@media(max-width:850px){.grid{grid-template-columns:1fr}}
.card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:14px;margin-bottom:16px}
h2{margin:0 0 10px;font-size:13px;color:#8b949e;text-transform:uppercase}
#v{width:100%;border-radius:8px;background:#000;min-height:240px;display:block}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.stat small{color:#8b949e;display:block}.stat b{font-size:20px}
.bar{height:5px;background:#30363d;border-radius:3px;margin-top:4px}.bar i{display:block;height:100%;background:#f0883e;border-radius:3px}
.obj{padding:8px 0;border-bottom:1px solid #30363d}
#chat{height:180px;overflow:auto;white-space:pre-wrap;margin-bottom:10px}
.row{display:flex;gap:8px;flex-wrap:wrap}#frase{flex:1;min-width:150px}
</style>
<header><h1>BB-8</h1><span id="estado" class="pill">Conectando...</span>
<button class="main" onclick="orden('activar')">Activar</button>
<button onclick="orden('desactivar')">Desactivar</button></header>
<div class="grid"><div>
<div class="card"><h2>Cámara</h2><img id="v" alt=""></div>
<div class="card"><h2>Conversación</h2><div id="chat"></div>
<div class="row"><select id="modo"><option value="robot">Sonido robot</option><option value="humana">Voz humana</option></select>
<input id="frase" placeholder="Escríbele a BB-8"><button onclick="hablar(false)">Enviar</button>
<button onclick="hablar(true)">Escuchar</button></div></div>
</div><div>
<div class="card"><h2>Sistema</h2><div class="stats" id="stats"></div></div>
<div class="card"><h2>Órdenes</h2><div class="row">
<button onclick="mandar('avanza')">Avanzar</button><button onclick="mandar('retrocede')">Atrás</button>
<button onclick="mandar('gira a la izquierda')">Izquierda</button><button onclick="mandar('gira a la derecha')">Derecha</button>
<button onclick="mandar('para')">Parar</button></div></div>
<div class="card"><h2>Lo que ve</h2><div id="objs"></div></div>
</div></div>
<script>
const $ = id => document.getElementById(id);
async function orden(o){
  await fetch('/control/' + o, {method:'POST'});
  if (o === 'activar') $('v').src = '/video?' + Date.now(); else $('v').removeAttribute('src');
}
function escribir(t){ $('chat').textContent += t + String.fromCharCode(10); $('chat').scrollTop = 1e9; }
async function pedir(cuerpo){
  try {
    const r = await fetch('/voz', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify(Object.assign({modo: $('modo').value}, cuerpo))});
    escribir((await r.json()).texto);
  } catch (e) { escribir('Sin conexión'); }
}
function hablar(micro){ const f = $('frase').value; if (!micro && !f) return; $('frase').value = ''; pedir({micro, frase: f}); }
function mandar(f){ pedir({micro: false, frase: f}); }
$('frase').addEventListener('keydown', e => { if (e.key === 'Enter') hablar(false); });
const codigo = `setInterval(() => fetch('${location.origin}/latido', {method:'POST'}).catch(() => {}), 2000)`;
new Worker(URL.createObjectURL(new Blob([codigo])));
function stat(n, v, pct){
  return `<div class="stat"><small>${n}</small><b>${v}</b>${pct == null ? '' : `<div class="bar"><i style="width:${pct}%"></i></div>`}</div>`;
}
setInterval(async () => {
  const t0 = performance.now();
  try {
    const d = await (await fetch('/estado')).json();
    $('estado').textContent = d.activo ? 'Activo' : 'En reposo';
    $('estado').className = 'pill ' + (d.activo ? 'on' : '');
    if (d.activo && !$('v').getAttribute('src')) $('v').src = '/video?' + Date.now();
    if (!d.activo) $('v').removeAttribute('src');
    $('stats').innerHTML = stat('CPU', d.cpu + ' %', d.cpu) + stat('RAM', d.ram + ' %', d.ram) +
      stat('Temperatura', d.temperatura == null ? '-' : Math.round(d.temperatura) + ' °C') +
      stat('Disco libre', d.disco_libre_gb + ' GB') + stat('Cámara', d.activo ? d.fps + ' fps' : '-') +
      stat('Latencia', Math.round(performance.now() - t0) + ' ms') +
      stat('Arduino', d.arduino ? 'Conectado' : 'No') + stat('Memoria', d.guardados + ' objetos');
    $('objs').replaceChildren(...d.objetos.map(o => {
      const e = document.createElement('div'); e.className = 'obj';
      e.textContent = `${o.nombre} (${o.seguridad}): ${o.color}, ${o.forma}`; return e; }));
    if (!d.objetos.length) $('objs').textContent = 'Nada por ahora';
  } catch (e) { $('estado').textContent = 'Sin conexión'; $('estado').className = 'pill off'; $('v').removeAttribute('src'); }
}, 1000);
</script>"""


@app.route("/")
def inicio():
    return PAGINA


for tarea in (capturar, ciclo):
    threading.Thread(target=tarea, daemon=True).start()
app.run(host="0.0.0.0", port=5000, threaded=True)
