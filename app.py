from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from flask import Flask, Response, jsonify, request
import base64, glob, json, logging, os, random, re, shutil, subprocess, sys, threading, time, wave
import cv2
import numpy as np
import psutil
import requests
import serial
import unicodedata
from ultralytics import YOLO

LIMITE, SIN_PC = 3.0, 60
AUTONOMO = True  # False: se desactiva si pierde el contacto con tu PC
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

activo, ultimo_latido = True, 0.0  # arranca ya activo
emergencia = False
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
    fallos = 0
    cuenta, desde = 0, time.time()
    while True:
        if activo and not AUTONOMO and time.time() - ultimo_latido > SIN_PC:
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
        if ok:
            ultimo, fallos = img, 0
        else:
            fallos += 1
            time.sleep(0.05)
        if ok:
            num_foto += 1
            cuenta += 1
        if time.time() - desde >= 2:
            fps = round(cuenta / (time.time() - desde), 1)
            cuenta, desde = 0, time.time()
        if fallos >= 20:
            print("La cámara ha dejado de responder: la reabro")
            ultimo, fallos = None, 0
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


# ---------- DISTANCIA CON LA CÁMARA ----------
FOCAL = 550  # calibrar: a 100 cm de verdad, ajusta hasta que marque 100
ALTOS_CM = {"botella": 25, "taza": 10, "reloj": 20, "silla": 85, "gato": 30, "perro": 50,
            "mochila": 40, "planta": 40, "jarrón": 25, "portátil": 23, "libro": 22}
DISTANCIA_MINIMA = 40  # cm


def distancia_cm(nombre, alto_px):
    return round(FOCAL * ALTOS_CM[nombre] / alto_px) if nombre in ALTOS_CM else None


def hay_obstaculo():
    if ultimo is None:  # sin imagen no se avanza
        return True
    for o in objetos:
        x1, y1, x2, y2 = o["caja"]
        grande = y2 - y1 > 280 or (x2 - x1) * (y2 - y1) > 0.3 * 640 * 480
        d = o.get("distancia_cm")
        if grande or (d is not None and d < DISTANCIA_MINIMA):
            return True
    return False


TONOS = [(0, 255, 0), (255, 0, 0), (0, 0, 255), (0, 255, 255), (255, 0, 255), (255, 255, 0)]
personas = []


def huella_ropa(zona):
    alto, ancho = zona.shape[:2]
    torso = zona[alto // 5: alto * 11 // 20, ancho // 4: ancho * 3 // 4]
    h = cv2.calcHist([cv2.cvtColor(torso, cv2.COLOR_BGR2HSV)], [0, 1, 2], None,
                     [12, 4, 4], [0, 180, 0, 256, 0, 256])
    cv2.normalize(h, h, 0, 1, cv2.NORM_MINMAX)
    return h.flatten(), color_de(torso)


def parecidas(a, b):
    return cv2.compareHist(np.float32(a), np.float32(b), cv2.HISTCMP_CORREL)


def quien_es(huella):
    for i, otra in enumerate(personas):
        if parecidas(huella, otra) > 0.6:
            return i
    personas.append(huella)
    del personas[:-12]
    return len(personas) - 1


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
        # Lo que ya conoce no lo vuelve a analizar
        sabido = next((m for m in memoria if m["nombre"] == nombre), None)
        h.append((sabido["forma"] if sabido else forma_de(zona), color_de(dentro)))
        salida.append({"distancia_cm": distancia_cm(nombre, y2 - y1), "nombre": nombre, "seguridad": f"{float(p):.0%}",
                       "forma": Counter(f for f, _ in h).most_common(1)[0][0],
                       "color": Counter(k for _, k in h).most_common(1)[0][0],
                       "caja": (x1, y1, x2, y2), "lecturas": len(h)})
        if nombre == "persona":
            huella, ropa = huella_ropa(zona)
            salida[-1].update(huella=huella, color=ropa, tono=TONOS[quien_es(huella) % len(TONOS)])
    return salida


explorando = False
relaciones, ultima_escena = {}, set()
if os.path.exists("relaciones.json"):
    with open("relaciones.json", encoding="utf-8") as f:
        relaciones = json.load(f)


def relacionar(lista):
    # Apunta qué objetos aparecen juntos, una vez cada vez que cambia la escena
    global ultima_escena
    escena = {o["nombre"] for o in lista if o["nombre"] != "persona"}
    if not escena or escena == ultima_escena:
        return
    ultima_escena = escena
    for a in escena:
        for b in escena - {a}:
            relaciones.setdefault(a, {})
            relaciones[a][b] = relaciones[a].get(b, 0) + 1
    with open("relaciones.json", "w", encoding="utf-8") as f:
        json.dump(relaciones, f, ensure_ascii=False)


def explorar():
    while True:
        time.sleep(3)
        if not (explorando and activo):
            continue
        # Se queda mirando si hay alguien o algo que aún no conoce
        if any(o["nombre"] == "persona" or o.get("memoria") in ("observando", "nuevo, guardado")
               for o in objetos):
            enviar("S")
        else:
            enviar(random.choices("FLR", weights=(6, 2, 2))[0])


def recordar(img, o):
    # Si ya tiene bastante historial de este tipo, no lo vuelve a analizar
    if sum(m["nombre"] == o["nombre"] for m in memoria) >= 3:
        return "conocido"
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
            relacionar(lista)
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
            cv2.rectangle(img, (x1, y1), (x2, y2), o.get("tono", (0, 165, 255)), 2)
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
    global sonando, descartar
    sonando = True
    try:
        if modo_voz == "robot":
            pitidos(texto)
        else:
            subprocess.run([sys.executable, "-m", "piper", "-m", "es_ES-davefx-medium.onnx",
                            "-f", "voz.wav"], input=texto, text=True, check=True)
        subprocess.run(["aplay", "-q", "voz.wav"], check=True)
    except (subprocess.SubprocessError, OSError) as e:
        print("Sonido:", e)
    finally:
        time.sleep(0.3)
        sonando, descartar = False, True


IDENTIDAD = (
    "Eres BB-8, un robot pequeño y real construido en casa. Tu cerebro es un mini PC Beelink "
    "y funcionas en local, sin internet ni nube. Tienes una cámara, un altavoz y un Arduino "
    "para moverte: SÍ puedes avanzar, retroceder y girar cuando te lo piden. Tienes muchas ganas de ver mundo y te entusiasma lo nuevo. No eres un asistente: no ofrezcas ayuda ni preguntes en qué puedes ayudar. "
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


cerrojo_pico = threading.Lock()


paradas = 0


def enviar(letra):
    global paradas
    if letra == "S":
        paradas += 1
    if letra == "F":
        marca, fin = paradas, time.time() + 10
        while hay_obstaculo():  # espera a que se despeje
            if paradas != marca or time.time() > fin:
                return True
            time.sleep(0.2)
    with cerrojo_pico:
        return _enviar(letra)


def _enviar(letra):
    global arduino
    if emergencia and letra in "FBLR":
        return True  # parada de emergencia: no se mueve nada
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
    if re.search(r"\b(puedes|sabes) (moverte|mover|andar|caminar|rodar|avanzar|girar)$", t):
        return "", "Sí, puedo avanzar, retroceder y girar. Dime hacia dónde."
    if re.match(r"(muevete|muevete ya|camina|anda)$", t):
        return "", "¿Hacia dónde? Adelante, atrás, izquierda o derecha."
    if not re.search(r"\b(puedes moverte|puedes ir|puedes avanzar|puedes girar|muevete|mueve|muevas|avanza|avanzar|avances|girar|retroceder|retrocede|gira|gires|camina|anda|ve|ven)\b", t):
        return None
    if t.startswith("no "):
        return "S", "Vale, no me muevo."
    for patron, letra, texto in (
            (r"izquierda", "L", "Giro a la izquierda."),
            (r"derecha", "R", "Giro a la derecha."),
            (r"atras|retrocede|retroceder", "B", "Voy hacia atrás."),
            (r"delante|avanza|avanzar|\bven\b", "F", "Voy hacia delante.")):
        if re.search(patron, t):
            return letra, texto
    return None


def consulta_de_datos(frase):
    # Las preguntas sobre lo que ve y recuerda se contestan con datos reales
    t = unicodedata.normalize("NFD", frase.lower())
    t = "".join(c for c in t if c.isalpha() or c == " ")
    if re.search(r"relacion|junto", t):
        for nombre, otros in relaciones.items():
            plano = unicodedata.normalize("NFD", nombre)
            if "".join(c for c in plano if c.isalpha() or c == " ") in t:
                mas = sorted(otros, key=otros.get, reverse=True)[:3]
                return f"Suelo ver {nombre} junto a: {', '.join(mas)}."
        return "Todavía no tengo esa relación."
    if re.search(r"\bcuantos?\b.*\b(objetos|cosas)\b|\bque (objetos|cosas) (conoces|sabes|recuerdas)", t):
        if not memoria:
            return "Todavía no he guardado ningún objeto."
        tipos = Counter(m["nombre"] for m in memoria)
        lista = ", ".join(f"{n} ({c})" for n, c in tipos.most_common())
        return f"Tengo {len(memoria)} registros guardados, de {len(tipos)} tipos: {lista}."
    return None


def pide_mirar(frase):
    t = unicodedata.normalize("NFD", frase.lower())
    t = "".join(c for c in t if c.isalpha() or c == " ")
    return bool(re.search(
        r"\b(ves|veis|viendo|mirando|describe|describeme)\b|\bpuedes ver(me)?\b|\bmira (esto|eso|aqui)\b"
        r"|\bque (hay|tienes) (delante|enfrente|ahi)\b|\btengo en la mano\b", t))


# Todo en el mini PC
VISION = [("http://localhost:11434", "qwen3-vl:2b-instruct", 320)]


def mirar():
    if ultimo is None:
        return "No veo nada: revisa la cámara."
    foto = ultimo.copy()
    for url, modelo, ancho in VISION:
        img = cv2.resize(foto, (ancho, ancho * 3 // 4))
        jpg = cv2.imencode(".jpg", img)[1].tobytes()
        try:
            r = requests.post(url + "/api/chat", json={
                "model": modelo, "stream": False, "think": False, "keep_alive": -1,
                "options": {"num_predict": 80, "temperature": 0.2},
                "messages": [{"role": "user", "images": [base64.b64encode(jpg).decode()],
                              "content": "Eres un robot y esto es lo que ves. Descríbelo en "
                              "español, en primera persona, en dos frases cortas como máximo. "
                              "Di solo lo que se ve."}]}, timeout=(3, 600))
            r.raise_for_status()
            texto = r.json()["message"]["content"].strip()
            if texto:
                return texto
        except (requests.RequestException, KeyError, ValueError) as e:
            print("Visión:", url, e)
    return "No he podido describir lo que veo."


# ---------- SELECTOR: qué IA usa cada petición (son reglas, tarda menos de 1 ms) ----------
MODELO_LISTO = "qwen2.5:3b"
ultimo_modelo = "-"


def elegir_modelo(frase):
    global ultimo_modelo
    t = unicodedata.normalize("NFD", frase.lower())
    t = "".join(c for c in t if c.isalpha() or c == " ")
    dificil = len(t.split()) > 12 or re.search(
        r"\b(por que|explica|explicame|como (funciona|se|puedo)|diferencia|calcula|cuenta(me)? (un|una)|piensa)\b", t)
    ultimo_modelo, largo = (MODELO_LISTO, 120) if dificil else (MODELO_CHARLA, 50)
    return ultimo_modelo, largo


# ---------- APRENDER EN SEGUNDO PLANO ----------
ultima_peticion = 0.0
descripciones = {}
if os.path.exists("descripciones.json"):
    with open("descripciones.json", encoding="utf-8") as f:
        descripciones = json.load(f)


def estudiar():
    # Cuando nadie le pide nada, describe a fondo un objeto nuevo y lo recuerda
    while True:
        time.sleep(5)
        if not activo or sonando or explorando or time.time() - ultima_peticion < 60 or objetivo is not None:
            continue
        o = next((o for o in objetos if o["nombre"] != "persona"
                  and o["nombre"] not in descripciones and o["lecturas"] >= 3), None)
        if o is None or ultimo is None:
            continue
        x1, y1, x2, y2 = o["caja"]
        zona = ultimo[y1:y2, x1:x2].copy()
        escala = 320 / max(zona.shape[:2])
        jpg = cv2.imencode(".jpg", cv2.resize(zona, None, fx=escala, fy=escala))[1].tobytes()
        try:
            r = requests.post("http://localhost:11434/api/chat", json={
                "model": "qwen3-vl:2b-instruct", "stream": False, "keep_alive": -1,
                "options": {"num_predict": 60, "temperature": 0.2},
                "messages": [{"role": "user", "images": [base64.b64encode(jpg).decode()],
                              "content": f"Esto es un objeto ({o['nombre']}). Descríbelo en una "
                              "sola frase corta en español: color, forma y para qué sirve."}]},
                timeout=900)
            r.raise_for_status()
            texto = r.json()["message"]["content"].strip()
            if texto:
                descripciones[o["nombre"]] = texto
                with open("descripciones.json", "w", encoding="utf-8") as f:
                    json.dump(descripciones, f, ensure_ascii=False)
                print("Aprendido:", o["nombre"])
        except (requests.RequestException, KeyError, ValueError) as e:
            print("No pude estudiar:", e)


def que_veo(frase):
    # Respuesta al momento con lo aprendido; "míralo con detalle" vuelve a mirar
    if re.search(r"detalle|f[ií]jate|m[ií]ralo bien", frase.lower()) or not objetos:
        return mirar()
    partes = []
    for o in objetos:
        sabido = descripciones.get(o["nombre"])
        partes.append(f"Veo {o['nombre']}. {sabido}" if sabido
                      else f"Veo {o['nombre']} de color {o['color']}; todavía lo estoy estudiando.")
    return " ".join(dict.fromkeys(partes))


def responder(frase):
    if pide_mirar(frase):
        return que_veo(frase)
    if re.search(r"\b(camara|c\u00e1mara)\b", frase.lower()):
        return ("S\u00ed, tengo una c\u00e1mara y es mi ojo. Preg\u00fantame qu\u00e9 veo."
                if ultimo is not None else "Tengo c\u00e1mara, pero ahora no me llega imagen.")
    dato = consulta_de_datos(frase)
    if dato:
        return dato
    orden = orden_de_movimiento(frase)
    if orden:
        return orden[1] if not orden[0] or enviar(orden[0]) else "Sé moverme, pero no encuentro mi placa de control."
    viendo = ", ".join(o["nombre"] for o in objetos) or "nada claro"
    mensajes = [{"role": "system", "content": IDENTIDAD + f" Ahora mismo ves: {viendo}."}]
    for pregunta, respuesta in EJEMPLOS:
        mensajes += [{"role": "user", "content": pregunta},
                     {"role": "assistant", "content": respuesta}]
    mensajes += conversacion + [{"role": "user", "content": frase}]
    modelo, largo = elegir_modelo(frase)
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": modelo, "stream": False, "keep_alive": -1,
        "options": {"num_predict": largo, "temperature": 0.4},
        "messages": mensajes}, timeout=300)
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


# ---------- "BB-8": ESCUCHAR, PENSAR Y HACER ----------
MODELO_PLAN = "qwen2.5:3b"
DESPIERTA = re.compile(r"\b(bebe|bb|be be|bibi|vivi|beibi) ?(ocho|8|eit)\b")
sonando, descartar, plan_texto, esperando_orden = False, False, "", 0.0
cancelar_plan = threading.Event()


def plano(frase):
    t = unicodedata.normalize("NFD", frase.lower().replace("-", " "))
    return "".join(c for c in t if c.isalnum() or c == " ").strip()


objetivo = None


def empezar_seguir():
    global objetivo, explorando
    explorando = False
    for _ in range(16):  # por si la cámara acaba de encenderse
        gente = [o for o in objetos if o["nombre"] == "persona"]
        if gente:
            yo = max(gente, key=lambda o: (o["caja"][2] - o["caja"][0]) * (o["caja"][3] - o["caja"][1]))
            objetivo = yo["huella"]
            return f"Te sigo. Llevas ropa de color {yo['color']}."
        time.sleep(0.5)
    return "No veo a nadie a quien seguir."


def seguir():
    global objetivo
    visto, lado = time.time(), "L"
    while True:
        time.sleep(0.6)
        meta = objetivo
        if meta is None or not activo:
            visto = time.time()
            continue
        gente = [(parecidas(o["huella"], meta), o) for o in objetos if o["nombre"] == "persona"]
        nota, o = max(gente, key=lambda g: g[0], default=(0, None))
        if nota > 0.6:
            visto = time.time()
            x1, y1, x2, y2 = o["caja"]
            centro = (x1 + x2) / 2
            if centro < 220:
                lado = "L"
                enviar("L")
            elif centro > 420:
                lado = "R"
                enviar("R")
            else:
                enviar("F" if y2 - y1 < 240 else "S")
        elif time.time() - visto > 20:
            objetivo = None
            enviar("S")
            decir("Te he perdido.")
        elif time.time() - visto > 4:
            enviar(lado)  # te busca hacia el lado por el que saliste
            time.sleep(2)
        else:
            enviar("S")


def vigilar_emergencia():
    # La Pico contesta E (botón pulsado) u O (todo bien)
    global emergencia, arduino
    while True:
        time.sleep(0.3)
        linea = b""
        with cerrojo_pico:
            if _enviar("?"):
                try:
                    linea = arduino.readline().strip()
                except (serial.SerialException, OSError):
                    arduino = None
        if linea == b"E" and not emergencia:
            emergencia = True
            parar_todo()
        elif linea == b"O":
            emergencia = False


def parar_todo():
    global explorando, objetivo
    objetivo = None
    cancelar_plan.set()
    explorando = False
    enviar("S")


def planificar(orden):
    viendo = ", ".join(o["nombre"] for o in objetos) or "nada"
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODELO_PLAN, "stream": False, "format": "json", "keep_alive": -1,
        "options": {"num_predict": 300, "temperature": 0.2},
        "messages": [{"role": "system", "content":
            "Eres el planificador de un robot con ruedas. Convierte la petición en JSON: "
            '{"pasos":[{"accion":"...","valor":"..."}]}. Acciones: avanzar, retroceder, '
            "izquierda, derecha (valor: número de segundos, de 1 a 5); buscar, acercarse "
            "(valor: un objeto de la lista); mirar (describe lo que hay); decir (valor: frase); "
            "esperar (valor: segundos). Objetos que puede reconocer: "
            + ", ".join(NOMBRES.values()) + ". Si no se puede hacer con estas acciones, "
            "usa solo decir para explicarlo. Ahora ve: " + viendo + "."},
            {"role": "user", "content": orden}]}, timeout=600)
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])["pasos"][:8]


def encontrar(nombre):
    return next((o for o in objetos if o["nombre"] == nombre), None)


def hacer(accion, valor, cancel):
    letras = {"avanzar": "F", "retroceder": "B", "izquierda": "L", "derecha": "R"}
    numero = int(valor) if str(valor).isdigit() else 1
    if accion in letras:
        for _ in range(max(1, min(numero, 5))):
            if cancel.is_set():
                return True
            enviar(letras[accion])
            cancel.wait(1.1)
    elif accion == "buscar":
        for _ in range(16):
            if encontrar(valor) or cancel.wait(3):
                return True
            enviar("L")
        decir(f"No encuentro {valor}.")
        return False
    elif accion == "acercarse":
        for _ in range(30):
            o = encontrar(valor)
            if not o:
                decir(f"He perdido de vista {valor}.")
                return False
            x1, y1, x2, y2 = o["caja"]
            if y2 - y1 > 270:
                return True
            centro = (x1 + x2) / 2
            enviar("L" if centro < 220 else "R" if centro > 420 else "F")
            if cancel.wait(2):
                return True
    elif accion == "mirar":
        decir(mirar())
    elif accion == "decir":
        decir(str(valor))
    elif accion == "esperar":
        cancel.wait(min(numero, 30))
    return True


def cumplir(orden, cancel):
    global plan_texto
    try:
        movimiento = orden_de_movimiento(orden)
        if re.search(r"\b(sigueme|siguenos)\b", orden):
            decir(empezar_seguir())
            return
        if re.search(r"\bven\b", orden):
            pasos = [{"accion": "buscar", "valor": "persona"},
                     {"accion": "acercarse", "valor": "persona"}]
        elif movimiento and movimiento[0]:
            enviar(movimiento[0])
            decir(movimiento[1])
            return
        else:
            plan_texto = f"Pensando cómo hacer: {orden}"
            pasos = planificar(orden)
        if cancel.is_set():
            return
        plan_texto = "Plan: " + ", ".join(f"{p.get('accion')} {p.get('valor', '')}" for p in pasos)
        for p in pasos:
            if cancel.is_set() or not activo:
                break
            if not hacer(p.get("accion"), p.get("valor", ""), cancel):
                break
        enviar("S")
    except Exception as e:
        plan_texto = f"No he podido hacerlo: {e}"
        decir("No he podido hacerlo.")


def oido_texto(texto):
    # Devuelve True si la frase era para BB-8
    global esperando_orden, cancelar_plan, plan_texto, activo, ultimo_latido
    t = plano(texto)
    llamada = DESPIERTA.search(t)
    if llamada:
        activo, ultimo_latido = True, time.time()
        parar_todo()
        t = t[llamada.end():].strip()
        if not t:
            esperando_orden = time.time() + 10
            plan_texto = "Te escucho..."
            decir("Sí")
            return True
    elif time.time() > esperando_orden or not t:
        return False
    esperando_orden = 0.0
    cancelar_plan.set()
    cancelar_plan = threading.Event()
    threading.Thread(target=cumplir, args=(t, cancelar_plan), daemon=True).start()
    return True


def oido():
    global descartar
    from vosk import Model, KaldiRecognizer
    modelo = Model("vosk-model-small-es-0.42")
    micro = rec = None
    while True:
        if micro and descartar:
            micro.kill()
            micro = None
        if micro is None:
            descartar = False
            micro = subprocess.Popen(["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000",
                                      "-c", "1"], stdout=subprocess.PIPE)
            rec = KaldiRecognizer(modelo, 16000)
        datos = micro.stdout.read(4000)
        if not datos:
            micro.kill()
            micro = None
            time.sleep(5)
        elif sonando:
            rec.Reset()
        elif rec.AcceptWaveform(datos):
            oido_texto(json.loads(rec.Result())["text"])
        elif DESPIERTA.search(plano(json.loads(rec.PartialResult())["partial"])):
            if activo:
                enviar("S")  # frena en cuanto oye su nombre


# ---------- WEB ----------
app = Flask(__name__)
logging.getLogger("werkzeug").setLevel(logging.ERROR)  # menos ruido en el registro


@app.route("/foto.jpg")
def foto_actual():
    if ultimo is None:
        return "", 503
    img = ultimo.copy()
    for o in objetos:
        x1, y1, x2, y2 = o["caja"]
        cv2.rectangle(img, (x1, y1), (x2, y2), o.get("tono", (0, 165, 255)), 2)
        cv2.putText(img, o["nombre"], (x1, y1 + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
    jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
    return Response(jpg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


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
    global explorando
    activo = orden == "activar"
    if not activo:
        parar_todo()
    return "ok"


@app.route("/explorar/<int:si>", methods=["POST"])
def modo_explorar(si):
    global explorando
    explorando = bool(si)
    if not explorando:
        enviar("S")
    return "ok"


@app.route("/estado")
def estado():
    temps = psutil.sensors_temperatures().get("k10temp")
    visibles = [{k: v for k, v in o.items() if k not in ("caja", "lecturas", "huella", "tono")} for o in objetos]
    return jsonify(activo=activo, limite_3s=aviso, objetos=visibles, guardados=len(memoria),
                   cpu=psutil.cpu_percent(), ram=psutil.virtual_memory().percent,
                   disco_libre_gb=round(shutil.disk_usage("/").free / 1e9, 1),
                   temperatura=temps[0].current if temps else None, plan=plan_texto, emergencia=emergencia, modelo=ultimo_modelo,
                   fps=fps, arduino=bool(glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*')))


@app.route("/voz", methods=["POST"])
def voz():
    global modo_voz
    global ultima_peticion
    ultima_peticion = time.time()
    datos = request.get_json()
    modo_voz = datos.get("modo", "humana")
    if not activo:
        return jsonify(texto="Estoy en reposo: pulsa Activar.")
    global esperando_orden
    if datos.get("micro"):
        esperando_orden = time.time() + 10
        return jsonify(texto="Te escucho...")
    if DESPIERTA.search(plano(datos.get("frase", ""))):
        oido_texto(datos["frase"])
        return jsonify(texto=f"Tú: {datos['frase']}")
    global explorando
    if re.search(r"\b(sigueme|siguenos)\b", plano(datos.get("frase", ""))):
        return jsonify(texto=f"BB-8: {empezar_seguir()}")
    orden = None if datos.get("micro") else orden_de_movimiento(datos.get("frase", ""))
    if orden:
        if orden[0]:
            explorando = False
            parar_todo()
        return jsonify(texto=f"BB-8: {responder(datos['frase'])}")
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
<button onclick="mandar('para')">Parar</button>
<button onclick="mandar('sigueme')">Sígueme</button>
<button onclick="fetch('/explorar/1', {method:'POST'})">Explorar</button>
<button onclick="fetch('/explorar/0', {method:'POST'})">Dejar de explorar</button></div></div>
<div class="card"><h2>Lo que ve</h2><div id="objs"></div></div>
</div></div>
<script>
const $ = id => document.getElementById(id);
let activoAhora = false;
const pausa = ms => new Promise(r => setTimeout(r, ms));
async function camara(){
  for (;;) {
    if (!activoAhora) { await pausa(500); continue; }
    try {
      const r = await fetch('/foto.jpg', {cache: 'no-store', signal: AbortSignal.timeout(4000)});
      if (r.ok) {
        const vieja = $('v').src;
        $('v').src = URL.createObjectURL(await r.blob());
        if (vieja.startsWith('blob:')) URL.revokeObjectURL(vieja);
      } else await pausa(500);
    } catch (e) { await pausa(1000); }
    await pausa(70);
  }
}
camara();
async function orden(o){
  await fetch('/control/' + o, {method:'POST'});
  activoAhora = o === 'activar';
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
let planPrevio = '';
setInterval(async () => {
  const t0 = performance.now();
  try {
    const d = await (await fetch('/estado')).json();
    $('estado').textContent = d.activo ? 'Activo' : 'En reposo';
    $('estado').className = 'pill ' + (d.activo ? 'on' : '');
    activoAhora = d.activo;
    if (d.emergencia) { $('estado').textContent = 'PARADA DE EMERGENCIA'; $('estado').className = 'pill off'; }
    $('stats').innerHTML = stat('CPU', d.cpu + ' %', d.cpu) + stat('RAM', d.ram + ' %', d.ram) +
      stat('Temperatura', d.temperatura == null ? '-' : Math.round(d.temperatura) + ' °C') +
      stat('Disco libre', d.disco_libre_gb + ' GB') + stat('Cámara', d.activo ? d.fps + ' fps' : '-') +
      stat('Latencia', Math.round(performance.now() - t0) + ' ms') +
      stat('Arduino', d.arduino ? 'Conectado' : 'No') + stat('Memoria', d.guardados + ' objetos') + stat('Último modelo', d.modelo);
    $('objs').replaceChildren(...d.objetos.map(o => {
      const e = document.createElement('div'); e.className = 'obj';
      e.textContent = `${o.nombre} (${o.seguridad}): ${o.color}, ${o.forma}${o.distancia_cm ? ', a unos ' + o.distancia_cm + ' cm' : ''}`; return e; }));
    if (!d.objetos.length) $('objs').textContent = 'Nada por ahora';
    if (d.plan && d.plan !== planPrevio) { planPrevio = d.plan; escribir(d.plan); }
  } catch (e) { $('estado').textContent = 'Sin conexión'; $('estado').className = 'pill off'; }
}, 1000);
</script>"""


@app.route("/")
def inicio():
    return PAGINA


for tarea in (capturar, ciclo, explorar, oido, estudiar, seguir, vigilar_emergencia):
    threading.Thread(target=tarea, daemon=True).start()
app.run(host="0.0.0.0", port=5000, threaded=True)
