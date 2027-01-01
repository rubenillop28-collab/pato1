from verificar_version import verificar_archivos
if __name__ == "__main__":
    verificar_archivos()

from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from flask import Flask, Response, jsonify, request, send_file
import base64, glob, io, json, logging, os, random, re, shutil, subprocess, sys, threading, time, wave
import cv2
import numpy as np
import psutil
import requests
import serial
import unicodedata
# Limitar pools nativos antes de cargar el modelo (independiente de x86/ARM).
os.environ["YOLO_AUTOINSTALL"]="False"
import torch
from rendimiento import reducir_carga, tamano_yolo, Costes, foco_texto, margen_precarga
from cerebro import Agenda, Cerebro, Ruta, respuesta_estado
from percepcion import Rastreador, Profundidad
from ultralytics import YOLO
from telemetria import Procesos, RegistroContinuo, sesiones, csv_bytes
from flujo_web import transmitir
from audio_panel import AudioPanel, permitir_anticipo, pausa_estudio
from inferencia import TiempoSinDatos, PlazoAgotado
from piper_rapido import motor as motor_voz
from voz_progresiva import Turno, emitir
from dialogo import perfil, directa as directa_base, preparar
PERFIL_DIALOGO = perfil()
from contexto import Contexto
torch.set_num_threads(int(os.getenv("BB8_TORCH_HILOS","2")))
torch.set_num_interop_threads(1)
cv2.setNumThreads(int(os.getenv("BB8_CV_HILOS","1")))
from nucleo import Gestor, detectar, Cancelado, Saturado
from seguridad import Seguridad
from adaptativo import PoliticaVision, CacheJPEG
import signal, hmac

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
yolo = YOLO(os.getenv("BB8_YOLO", "yolo11s.pt"))
yolo(np.zeros((480, 640, 3), np.uint8), imgsz=416, verbose=False, device=os.getenv("BB8_YOLO_DEVICE","cpu"))

gestor = Gestor()
politica = PoliticaVision(habilitada=os.getenv("BB8_ADAPTATIVO","1")=="1")
cache_jpeg = CacheJPEG()
procesos = Procesos()
SIMULACION = True  # Alpha: el puerto serie queda deshabilitado.
cerebro=Cerebro()
costes=Costes()
REPARTO=os.getenv('BB8_REPARTO','1')=='1'
agenda=Agenda()
rastreo=Rastreador(yolo,os.getenv("BB8_BYTETRACK")=="1")
profundidad=Profundidad(os.getenv("BB8_DEPTH_ONNX"),lambda: cerebro.fondo and not gestor.actual and not emergencia and activo and not seguridad.moviendo)
frame_t = 0.0
frame_lock = threading.Lock()
vision_ms, vision_fps, vision_t = 0.0, 0.0, 0.0
vision_hz = 0.0
selector_us = 0.0
cpu_pico_1s = None
escena_analizada = (None, [])
ultimo_comando = "-"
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
    global ultimo, activo, num_foto, fps, frame_t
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
            with frame_lock:
                ultimo, fallos = img, 0
                frame_t = time.monotonic()
                num_foto += 1
        else:
            fallos += 1
            time.sleep(0.05)
        if ok:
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
    if ultimo is None or time.monotonic() - frame_t > .8 or time.monotonic() - vision_t > .8:
        return True
    return obstaculo_lista(objetos)

def obstaculo_lista(lista):
    for o in lista:
        x1,y1,x2,y2 = o["caja"]
        d = o.get("distancia_cm")
        if y2-y1 > 280 or (x2-x1)*(y2-y1) > .3*640*480 or (d is not None and d < DISTANCIA_MINIMA):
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


def analizar(img,tamano=416):
    r = costes.medir("yolo",rastreo.ejecutar,img, imgsz=tamano, conf=0.55, verbose=False, device=os.getenv("BB8_YOLO_DEVICE","cpu"))
    ids=getattr(r.boxes,"id",None)
    ids=iter(ids.tolist()) if ids is not None else iter(())
    salida = []
    for c, caja, p in zip(r.boxes.cls, r.boxes.xyxy, r.boxes.conf):
        pista=next(ids,None)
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
        salida.append({"pista":int(pista) if pista is not None else None,"distancia_cm": distancia_cm(nombre, y2 - y1), "nombre": nombre, "seguridad": f"{float(p):.0%}",
                       "forma": Counter(f for f, _ in h).most_common(1)[0][0],
                       "color": Counter(k for _, k in h).most_common(1)[0][0],
                       "caja": (x1, y1, x2, y2), "lecturas": len(h)})
        if nombre == "persona":
            huella, ropa = huella_ropa(zona)
            salida[-1].update(huella=huella, color=ropa, tono=TONOS[quien_es(huella) % len(TONOS)])
    return salida


explorando = False
modo_cancel = threading.Event()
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
        token = modo_cancel
        if not (explorando and activo) or token.is_set():
            continue
        # Se queda mirando si hay alguien o algo que aún no conoce
        if any(o["nombre"] == "persona" or o.get("memoria") in ("observando", "nuevo, guardado")
               for o in objetos):
            enviar("S")
        else:
            enviar(random.choices("FLR", weights=(6, 2, 2))[0], token)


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
    global objetos, aviso, vision_ms, vision_fps, vision_t, escena_analizada, vision_hz
    anterior = None
    referencia = None
    completadas = deque(maxlen=30)
    while True:
        if not activo or ultimo is None:
            vision_t = 0
            vision_hz = 0
            objetos = []
            historial.clear()
            seguridad.actualizar_vision(None, True)
            costes.foco=False
            politica.reset()
            referencia, anterior = None, None
            completadas.clear()
            time.sleep(.15)
            continue
        with frame_lock:
            instante = frame_t
            img = ultimo # OpenCV entrega un array nuevo, no se modifica en este hilo
        if img is None or instante == anterior:
            time.sleep(.01)
            continue
        anterior = instante
        # Solo 80x60 píxeles para detectar cambios respecto a la última imagen analizada.
        try:
            mini = cv2.cvtColor(cv2.resize(img,(80,60),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            cambio = None if referencia is None else float(cv2.mean(cv2.absdiff(mini,referencia))[0])
        except Exception:
            mini, cambio = None, None
        # En banco físico nunca reducimos el ritmo. También protegemos peticiones,
        # seguimiento, exploración y planificación emitiendo visión a máxima frecuencia.
        prioridad = (not SIMULACION or seguridad.moviendo or explorando or objetivo is not None
                     or gestor.s.modo == "desplazamiento")
        foco=foco_texto(gestor.actual,SIMULACION,prioridad,emergencia,
                       bool(vision_t and 0<=time.monotonic()-vision_t<.8),REPARTO)
        costes.foco=foco and cambio is not None and cambio<4 and politica.habilitada
        decision = politica.decidir(cambio, foco=costes.foco, prioridad=prioridad, emergencia=emergencia,
                                    conversacion=gestor.s.modo=="conversacion" or time.time()-ultima_peticion<15)
        if not decision.ejecutar:
            politica.omitir()
            time.sleep(min(.03, max(.005,decision.demora)))
            continue
        inicio = time.monotonic()
        politica.iniciar()
        valido=False
        try:
            costes.tamano=tamano_yolo(costes.foco,SIMULACION,prioridad,emergencia,
                                       reducir_carga(os.getenv("BB8_YOLO_LIGERO","auto"),gestor.s.cpu,gestor.cpu_media))
            lista = costes.medir("vision",analizar,img,costes.tamano)
            fin = time.monotonic()
            completadas.append(fin)
            vision_hz = round((len(completadas)-1)/max(completadas[-1]-completadas[0],.001),2) if len(completadas)>1 else 0
            vision_ms = round((fin-inicio)*1000,1)
            vision_fps = round(1/max(fin-inicio,.001),2)
            if fin-instante > .8:
                vision_t = 0
                objetos, aviso = [], "Visión antigua: movimiento bloqueado"
                seguridad.actualizar_vision(None, True)
                referencia = None
                continue
            objetos, vision_t = lista, instante
            escena_analizada = (img, lista)
            referencia = mini
            # Una inferencia experimental de resolución menor nunca autoriza movimiento.
            seguridad.actualizar_vision(instante, costes.tamano!=416 or obstaculo_lista(lista))
            aviso = "a tiempo"
            if not any(o["nombre"]=="persona" for o in lista) and time.time()-ultima_peticion>15:
                profundidad.ofrecer(img)
            if foco_texto(gestor.actual,SIMULACION,prioridad,emergencia,True,REPARTO):
                # Dejar las escrituras y el aprendizaje visual para próximas capturas,
                # sin retener imágenes ni reducir la cobertura de obstáculos.
                costes.aplazadas+=1
                for o in lista: o["memoria"]="estudio aplazado"
            else:
                for o in lista:
                    o["memoria"] = costes.medir("memoria",recordar,img,o)
                costes.medir("memoria",relacionar,lista)
            if len(historial)>2048: historial.clear()
            valido=True
        except Exception as e:
            vision_t = 0
            objetos, aviso = [], f"error: {e}"
            referencia = None
            seguridad.actualizar_vision(None, True)
        finally:
            politica.terminar(instante,valido)
        time.sleep(.005)


def jpeg_actual():
    with frame_lock:
        instante, foto = frame_t, ultimo
    if not activo or foto is None or time.monotonic()-instante > .8:
        cache_jpeg.invalidar()
        return None,None
    def codificar():
        img = foto.copy()
        # Las cajas antiguas no se dibujan como si fueran detecciones nuevas.
        lista = objetos if vision_t and time.monotonic()-vision_t < .8 else []
        for o in lista:
            x1,y1,x2,y2 = o["caja"]
            cv2.rectangle(img,(x1,y1),(x2,y2),o.get("tono",(0,165,255)),2)
            cv2.putText(img,o["nombre"],(x1,y1+22),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,165,255),2)
        ok,jpg = cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,70])
        return jpg.tobytes() if ok else None
    return cache_jpeg.obtener(instante, min(politica.jpeg_hz,3) if SIMULACION and REPARTO and gestor.s.cpu>=85 else politica.jpeg_hz, lambda: costes.medir("jpeg",codificar))


def video():
    enviada = None
    while activo:
        clave,jpg = jpeg_actual()
        if jpg is not None and clave != enviada:
            enviada = clave
            yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        time.sleep(.04)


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


voz_lock = threading.Lock()

voz_corte = threading.Event()
voz_datos = {}
voz_secuencia = 0

def hablar_respuesta(frase=None,cancel=None,anuncio=None,anticipar=True,panel=None):
    global sonando, descartar, voz_datos, voz_secuencia
    interrupcion=voz_corte
    modo=modo_voz
    def parado():
        return interrupcion.is_set() or emergencia or not activo or (cancel is not None and cancel.is_set())
    def salida(bloque, detener, inicio):
        global sonando
        sonando=panel is None or panel.destino!="navegador"
        if panel is not None:
            return emitir(bloque,detener,inicio,pitidos if modo=="robot" else None,panel)
        return emitir(bloque,detener,inicio,pitidos if modo=="robot" else None)
    with voz_lock:
        if parado(): return ""
        progresiva=(anticipar and modo=="humana" and anuncio is None and SIMULACION and
                    os.getenv("BB8_VOZ_PROGRESIVA","1")=="1" and not seguridad.moviendo)
        destino=panel.destino if panel is not None else "beelink"
        causa="habilitada" if progresiva else "desactivada"
        if destino=="navegador" and not getattr(panel,"flujo",False):
            progresiva=False
            causa="entrega_web"
        if progresiva and os.getenv("BB8_ANTICIPO_ADAPTATIVO","1")=="1":
            edad=(time.monotonic()-vision_t)*1000 if vision_t else None
            if not permitir_anticipo(gestor.s.cpu,edad,seguridad.moviendo):
                progresiva=False
                causa="carga_o_vision"
        turno=Turno(salida,parado,progresiva)
        turno.datos.update(destino=destino,criterio=causa)
        voz_secuencia+=1
        turno.datos.update(id=voz_secuencia,modo="robot" if modo=="robot" else "humana")
        voz_datos=turno.datos
        try:
            try:
                texto=anuncio if anuncio is not None else responder(frase,cancel,turno.fragmento)
            except BaseException:
                turno.cerrar(fallo=True)
                raise
            turno.datos["respuesta_ms"]=turno.ms()
            turno.cerrar(texto or "")
            if panel is not None and turno.datos["estado"]=="error_audio" and not panel.aviso:
                panel.aviso="Fallo de síntesis o reproducción local. Revisa el registro de pato."
            return "Cancelado." if parado() else texto
        finally:
            if sonando:
                interrupcion.wait(.25)
                sonando,descartar=False,True

def decir(texto):
    hablar_respuesta(anuncio=texto)


contexto_dialogo=Contexto()
arduino = None


cerrojo_pico = threading.RLock()


paradas = 0


def enviar(letra, cancel=None):
    if letra == "S":
        return seguridad.parar()
    if not activo or emergencia: return False
    if not SIMULACION and (explorando or objetivo is not None): return False
    return seguridad.orden(letra, cancel)


def _enviar(letra):
    global arduino, ultimo_comando
    ultimo_comando = letra
    if SIMULACION:
        return True
    with cerrojo_pico:
        try:
            if arduino is None:
                puerto = os.getenv("BB8_PUERTO")
                if not puerto: return False
                arduino = serial.Serial(puerto, 9600, timeout=.08, write_timeout=.08)
            arduino.write(letra.encode())
            return True
        except (serial.SerialException, OSError):
            if arduino:
                try: arduino.close()
                except OSError: pass
            arduino = None
            return False

seguridad = Seguridad(_enviar, simulacion=SIMULACION)
pico_libre = False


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


def mirar(cancel=None):
    with frame_lock:
        if frame_t <= 0 or time.monotonic()-frame_t>.8:
            return "No tengo una imagen reciente: revisa la cámara."
        foto=ultimo.copy()
    img = cv2.resize(foto, (320,240))
    jpg = cv2.imencode(".jpg", img)[1].tobytes()
    return gestor.chat("qwen3-vl:2b-instruct", {
        "think": False, "options":{"num_predict":80,"temperature":.2},
        "messages":[{"role":"user","images":[base64.b64encode(jpg).decode()],
        "content":"Describe en español, en primera persona y dos frases cortas, solo lo que ves."}]},
        prioridad=10, externo=cancel, timeout=180)


# ---------- SELECTOR: qué IA usa cada petición (son reglas, tarda menos de 1 ms) ----------
MODELO_LISTO = "qwen2.5:3b"
ultimo_modelo = "-"


# ---------- APRENDER EN SEGUNDO PLANO ----------
ultima_peticion = 0.0
descripciones = {}
if os.path.exists("descripciones.json"):
    with open("descripciones.json", encoding="utf-8") as f:
        descripciones = json.load(f)


def estudiar():
    reintentos={}
    fallos=0
    aplazar=0
    while True:
        time.sleep(5)
        if not cerebro.fondo or profundidad.estado=="calculando" or time.monotonic()<aplazar or gestor.s.cpu>=65 or hablando.locked(): continue
        if not activo or sonando or explorando or time.monotonic()-vision_t>.8 or time.time()-ultima_peticion<60 or objetivo is not None:
            continue
        foto, lista = escena_analizada
        o = next((o for o in lista if o["nombre"]!="persona" and o["nombre"] not in descripciones and o["lecturas"]>=3 and time.monotonic()>=reintentos.get(o["nombre"],0)),None)
        if o is None or foto is None: continue
        x1,y1,x2,y2 = o["caja"]
        zona = foto[y1:y2,x1:x2].copy()
        if not zona.size: continue
        try:
            escala = 320/max(zona.shape[:2])
            jpg = cv2.imencode(".jpg",cv2.resize(zona,None,fx=escala,fy=escala))[1].tobytes()
            texto = gestor.chat("qwen3-vl:2b-instruct", {
                "think": False, "options":{"num_predict":60,"temperature":.2},
                "messages":[{"role":"user","images":[base64.b64encode(jpg).decode()],
                "content":f"Describe este objeto ({o['nombre']}): color, forma y utilidad en una frase."}]},
                prioridad=30, timeout=int(os.getenv("BB8_ESTUDIO_PLAZO","60")))
            fallos=0
            if texto:
                descripciones[o["nombre"]] = texto
                with open("descripciones.json","w",encoding="utf-8") as f: json.dump(descripciones,f,ensure_ascii=False)
        except Exception as e:
            if isinstance(e,(TiempoSinDatos,PlazoAgotado)):
                fallos+=1
                aplazar=time.monotonic()+pausa_estudio(fallos)
                print("Estudio visual en pausa",pausa_estudio(fallos),"s",flush=True)
            reintentos[o["nombre"]]=time.monotonic()+60
            print("Estudio aplazado:",type(e).__name__,flush=True)


def que_veo(frase, cancel=None):
    # Respuesta al momento con lo aprendido; "míralo con detalle" vuelve a mirar
    if not vision_t or time.monotonic()-vision_t>.8:
        return mirar(cancel)
    if re.search(r"detalle|f[ií]jate|m[ií]ralo bien", frase.lower()) or not objetos:
        return mirar(cancel)
    partes = []
    for o in objetos:
        sabido = descripciones.get(o["nombre"])
        partes.append(f"Veo {o['nombre']}. {sabido}" if sabido
                      else f"Veo {o['nombre']} de color {o['color']}; todavía lo estoy estudiando.")
    return " ".join(dict.fromkeys(partes))


def contestar_local(frase,perfil):
    return respuesta_estado(frase,cerebro.estado()) or directa_base(frase,perfil)

def responder(frase, cancel=None, al_texto=None):
    if cancel is not None and cancel.is_set(): raise Cancelado("Petición cancelada")
    if contexto_dialogo.habilitado:
        directa=contestar_local(frase,PERFIL_DIALOGO)
        if directa is not None:
            contexto_dialogo.guardar(frase,directa,local=True,directa=True)
            return directa
    return responder_interno(frase,cancel,al_texto)

def responder_interno(frase, cancel=None, al_texto=None):
    if pide_mirar(frase):
        texto=que_veo(frase,cancel)
        if contexto_dialogo.habilitado and not (cancel and cancel.is_set()): contexto_dialogo.guardar(frase,texto,local=True)
        return texto
    if re.search(r"\b(camara|c\u00e1mara)\b", frase.lower()):
        return ("S\u00ed, tengo una c\u00e1mara y es mi ojo. Preg\u00fantame qu\u00e9 veo."
                if ultimo is not None else "Tengo c\u00e1mara, pero ahora no me llega imagen.")
    dato = consulta_de_datos(frase)
    if dato:
        if contexto_dialogo.habilitado: contexto_dialogo.guardar(frase,dato,local=True,directa=True)
        return dato
    orden = orden_de_movimiento(frase)
    if orden:
        return orden[1] if not orden[0] or enviar(orden[0],cancel) else "Movimiento bloqueado: " + seguridad.razon
    viendo=", ".join(dict.fromkeys(o["nombre"] for o in objetos)) or "nada claro"
    global ultimo_modelo
    fresca=bool(vision_t and time.monotonic()-vision_t<=.8)
    # Las preguntas visuales directas ya se resuelven antes. Sólo adjuntar escena
    # a una referencia física no cubierta por esas reglas.
    relevancia=bool(re.search(r"\b(delante|enfrente|aqui|aquí|al lado|a tu alrededor|en la mano)\b",frase.lower()))
    modelo,payload,meta=preparar(contexto_dialogo,frase,PERFIL_DIALOGO,viendo,fresca,relevancia)
    ultimo_modelo=modelo
    texto=gestor.chat(modelo,payload,
                      prioridad=10,externo=cancel,timeout=180,contexto=meta,al_texto=al_texto)
    if not (cancel and cancel.is_set()): contexto_dialogo.guardar(frase,texto)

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


def empezar_seguir(cancel=None):
    global objetivo, explorando, modo_cancel
    explorando = False
    modo_cancel = threading.Event()
    token = modo_cancel
    for _ in range(16):  # por si la cámara acaba de encenderse
        if cancel is not None and cancel.is_set(): return "Cancelado."
        gente = [o for o in objetos if o["nombre"] == "persona"]
        if gente:
            yo = max(gente, key=lambda o: (o["caja"][2] - o["caja"][0]) * (o["caja"][3] - o["caja"][1]))
            if cancel is not None and cancel.is_set(): return "Cancelado."
            if token.is_set() or modo_cancel is not token: return "Cancelado."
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
        token = modo_cancel
        if token.is_set() or meta is None or not activo:
            visto = time.time()
            continue
        gente = [(parecidas(o["huella"], meta), o) for o in objetos if o["nombre"] == "persona"]
        nota, o = max(gente, key=lambda g: g[0], default=(0, None))
        if objetivo is not meta or token.is_set(): continue
        if nota > 0.6:
            visto = time.time()
            x1, y1, x2, y2 = o["caja"]
            centro = (x1 + x2) / 2
            if centro < 220:
                lado = "L"
                enviar("L", token)
            elif centro > 420:
                lado = "R"
                enviar("R", token)
            else:
                enviar("F" if y2 - y1 < 240 else "S", token)
        elif time.time() - visto > 20:
            objetivo = None
            enviar("S")
            decir("Te he perdido.")
        elif time.time() - visto > 4:
            enviar(lado, token)  # te busca hacia el lado por el que saliste
            time.sleep(2)
        else:
            enviar("S")


def vigilar_emergencia():
    global emergencia, arduino, pico_libre
    ultimo = 0
    while True:
        time.sleep(.05)
        seguridad.activo = activo
        if frame_t <= 0 or time.monotonic()-frame_t>.8:
            seguridad.actualizar_vision(None,True)
        seguridad.tick()
        if SIMULACION or time.monotonic()-ultimo < .2: continue
        ultimo = time.monotonic()
        linea = b""
        with cerrojo_pico:
            if _enviar("?"):
                try: linea = arduino.readline().strip()
                except (serial.SerialException,OSError): arduino = None
        ok, parada, pico_libre = Ruta.pico(linea)
        seguridad.actualizar_pico(ok,parada)
        if linea == b"E" and not emergencia:
            emergencia = True
            parar_todo()
        if linea not in (b"E",b"O"):
            seguridad.parar("Pico sin respuesta")


def parar_todo():
    global explorando, objetivo, voz_corte
    voz_corte.set()
    voz_corte=threading.Event()
    objetivo = None
    cancelar_plan.set()
    explorando = False
    modo_cancel.set()
    enviar("S")
    gestor.cancelar()


def planificar(orden, cancel=None):
    viendo = ", ".join(o["nombre"] for o in objetos) or "nada"
    texto = gestor.chat(MODELO_PLAN, {
        "format": "json",
        "options": {"num_predict": 300, "temperature": 0.2},
        "messages": [{"role": "system", "content":
            "Eres el planificador de un robot con ruedas. Convierte la petición en JSON: "
            '{"pasos":[{"accion":"...","valor":"..."}]}. Acciones: avanzar, retroceder, '
            "izquierda, derecha (valor: número de segundos, de 1 a 5); buscar, acercarse "
            "(valor: un objeto de la lista); mirar (describe lo que hay); decir (valor: frase); "
            "esperar (valor: segundos). Objetos que puede reconocer: "
            + ", ".join(NOMBRES.values()) + ". Si no se puede hacer con estas acciones, "
            "usa solo decir para explicarlo. Ahora ve: " + viendo + "."},
            {"role": "user", "content": orden}]}, prioridad=5, externo=cancel, timeout=180)
    pasos = json.loads(texto)["pasos"]
    if not isinstance(pasos,list): raise ValueError("Plan incorrecto")
    permitidas = {"avanzar","retroceder","izquierda","derecha","buscar","acercarse","mirar","decir","esperar"}
    if any(not isinstance(p,dict) or p.get("accion") not in permitidas for p in pasos): raise ValueError("Acción no permitida")
    return pasos[:8]


def encontrar(nombre):
    return next((o for o in objetos if o["nombre"] == nombre), None)


def hacer(accion, valor, cancel):
    letras = {"avanzar": "F", "retroceder": "B", "izquierda": "L", "derecha": "R"}
    numero = int(valor) if str(valor).isdigit() else 1
    if accion in letras:
        for _ in range(max(1, min(numero, 5))):
            if cancel.is_set():
                return True
            if not enviar(letras[accion], cancel): return False
            cancel.wait(1.1)
    elif accion == "buscar":
        for _ in range(16):
            if encontrar(valor) or cancel.wait(3):
                return True
            if not enviar("L", cancel): return False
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
            if not enviar("L" if centro < 220 else "R" if centro > 420 else "F", cancel): return False
            if cancel.wait(2):
                return True
    elif accion == "mirar":
        texto = mirar(cancel)
        if not cancel.is_set(): decir(texto)
    elif accion == "decir":
        decir(str(valor))
    elif accion == "esperar":
        cancel.wait(min(numero, 30))
    return True


def cumplir(orden, cancel):
    global plan_texto
    if not SIMULACION:
        decir("En banco solo admito control manual desde el panel.")
        return
    try:
        movimiento = orden_de_movimiento(orden)
        if movimiento and movimiento[0]=="S":
            parar_todo()
            return
        if re.search(r"\b(sigueme|siguenos)\b", orden):
            texto = empezar_seguir(cancel)
            if not cancel.is_set(): decir(texto)
            return
        if re.search(r"\bven\b", orden):
            pasos = [{"accion": "buscar", "valor": "persona"},
                     {"accion": "acercarse", "valor": "persona"}]
        elif movimiento and movimiento[0]:
            ok = enviar(movimiento[0], cancel)
            if not cancel.is_set(): decir(movimiento[1] if ok else "Movimiento bloqueado.")
            return
        elif not re.search(r"\b(busca|encuentra|acercate|explora|avanza|gira|retrocede|mira|ve|espera|desplazate)\b", orden):
            hablar_respuesta(orden,cancel)
            return
        else:
            plan_texto = f"Pensando cómo hacer: {orden}"
            pasos = planificar(orden, cancel)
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
        if not cancel.is_set(): decir("No he podido hacerlo.")
    finally:
        if not cancel.is_set() and objetivo is None: enviar("S")


def oido_texto(texto):
    # Devuelve True si la frase era para BB-8
    global esperando_orden, cancelar_plan, plan_texto, activo, ultimo_latido, ultima_peticion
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
    ultima_peticion = time.time()
    gestor.cancelar()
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
        if datos and len(datos)%2==0 and not sonando:
            muestras=np.frombuffer(datos,dtype="<i2").astype(np.float32)
            costes.medir("audio",cerebro.audio,float(np.sqrt(np.mean(muestras*muestras))))
        if not datos:
            micro.kill()
            micro = None
            time.sleep(5)
        elif sonando:
            rec.Reset()
        elif costes.medir("vosk",rec.AcceptWaveform,datos):
            oido_texto(json.loads(rec.Result())["text"])
        elif DESPIERTA.search(plano(json.loads(rec.PartialResult())["partial"])):
            if activo:
                enviar("S")  # frena en cuanto oye su nombre


# ---------- WEB ----------
app = Flask(__name__)
@app.before_request
def acceso():
    if request.method == "POST" and request.headers.get("Sec-Fetch-Site") == "cross-site":
        return Response("Origen no permitido",403)
    clave = os.getenv("BB8_WEB_PASSWORD")
    if os.getenv("BB8_WEB_HOST","127.0.0.1") != "127.0.0.1" or clave:
        auth = request.authorization
        if not clave or auth is None or not hmac.compare_digest(auth.password or "",clave):
            return Response("Acceso restringido",401,{"WWW-Authenticate":'Basic realm="BB8"'})

logging.getLogger("werkzeug").setLevel(logging.ERROR)  # menos ruido en el registro


@app.route("/foto.jpg")
def foto_actual():
    clave,jpg = jpeg_actual()
    if jpg is None: return "",503
    return Response(jpg,mimetype="image/jpeg",headers={"Cache-Control":"no-store"})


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
    seguridad.activo = activo
    if not activo:
        parar_todo()
    return "ok"


@app.route("/explorar/<int:si>", methods=["POST"])
def modo_explorar(si):
    global explorando, modo_cancel
    parar_todo()
    modo_cancel = threading.Event()
    explorando = bool(si) and activo and not emergencia
    if not explorando:
        enviar("S")
    return "ok"


def datos_estado(incluir_objetos=True):
    temps = psutil.sensors_temperatures().get("k10temp") or psutil.sensors_temperatures().get("cpu_thermal")
    visibles = [{k: v for k, v in o.items() if k not in ("caja", "lecturas", "huella", "tono")} for o in objetos] if incluir_objetos else []
    return dict(activo=activo, limite_3s=aviso, objetos=visibles, guardados=len(memoria),
                   cpu=gestor.s.cpu, ram=gestor.s.ram, cpu_pico_1s=cpu_pico_1s,
                   disco_libre_gb=round(shutil.disk_usage("/").free / 1e9, 1),
                   temperatura=temps[0].current if temps else None, plan=plan_texto, emergencia=emergencia, modelo=ultimo_modelo,
                   fps=fps, arduino=not SIMULACION and arduino is not None,
                    simulacion=SIMULACION, seguridad=seguridad.razon, comando=ultimo_comando,
                    vision_ms=vision_ms, inferencia_fps=vision_fps, inferencias_sostenidas_hz=vision_hz, selector_us=selector_us,
                    vision_edad_ms=round((time.monotonic()-vision_t)*1000) if vision_t else None,
                    ia=gestor.estado(), adaptativo=politica.estado(), jpeg=cache_jpeg.estado(), procesos=procesos.estado(), contexto=contexto_dialogo.estado(), version="1.3-alphaOP", rendimiento=dict(costes.estado(len(motor_voz.cache)),**motor_voz.estadisticas()), cerebro=dict(cerebro.estado(),rastreo=rastreo.estado,profundidad=profundidad.estado,indice_central=profundidad.lectura()), voz_turno=voz_datos.copy(), voz_permitida=os.getenv("BB8_VOZ_PROGRESIVA","1")=="1", perfil_dialogo=PERFIL_DIALOGO)

@app.route("/alpha/<accion>",methods=["POST"])
def opciones_alpha(accion):
    if not request.is_json or request.headers.get("X-BB8")!="panel":
        return jsonify(error="Usa el panel local"),403
    d=request.get_json(silent=True)
    if not isinstance(d,dict):
        return jsonify(error="Datos inválidos"),400
    try:
        if accion=="iniciativa" and type(d.get("activo")) is bool:
            cerebro.configurar(d["activo"])
        elif accion=="audio":
            cerebro.reproduccion(d.get("ms"))
        elif accion in ("guardar","leer","borrar"):
            if accion=="borrar" and d.get("confirmar") is not True:
                return jsonify(error="Confirma el borrado"),400
            r=jsonify(notas=agenda.operar(accion,d.get("texto","")))
            r.headers["Cache-Control"]="no-store"
            return r
        else:
            return jsonify(error="Acción inválida"),400
    except ValueError as exc:
        return jsonify(error=str(exc)),400
    except Exception:
        return jsonify(error="Memoria local no disponible"),503
    return jsonify(ok=True)

@app.route("/estado")
def estado():
    return jsonify(datos_estado())


@app.route("/metricas/sesiones")
def metricas_sesiones():
    if request.headers.get("Sec-Fetch-Site")=="cross-site": return Response("Origen no permitido",403)
    try: return jsonify(sesiones(os.getenv("BB8_TELEMETRIA_DIR","telemetria")))
    except OSError: return jsonify(error="No se pudieron leer las métricas"),503

@app.route("/metricas.csv")
def metricas_csv():
    if request.headers.get("Sec-Fetch-Site")=="cross-site": return Response("Origen no permitido",403)
    sel=request.args.get("sesion")
    if sel and not re.fullmatch(r"[a-f0-9]{32}",sel): return Response("Sesión no válida",400)
    try: datos,id=csv_bytes(os.getenv("BB8_TELEMETRIA_DIR","telemetria"),sel)
    except ValueError: return Response("Todavía no hay métricas de esa sesión.",404)
    except OSError: return Response("No se pudieron leer las métricas.",503)
    nombre="bb8_metricas_"+id[:8]+"_"+time.strftime("%Y%m%d_%H%M%S")+".csv"
    r=send_file(io.BytesIO(datos),mimetype="text/csv",as_attachment=True,download_name=nombre)
    r.headers["Cache-Control"]="no-store"
    return r

@app.route("/voz", methods=["POST"])
def voz():
    global modo_voz
    global ultima_peticion
    ultima_peticion = time.time()
    datos = request.get_json(silent=True) or {}
    if not isinstance(datos,dict) or not isinstance(datos.get("frase",""),str): return jsonify(texto="Petición inválida"),400
    destino=datos.get("destino","beelink")
    if destino not in ("beelink","navegador","ambos"):
        return jsonify(texto="Salida de audio desconocida"),400
    modo_voz = "robot" if datos.get("modo")=="robot" else "humana"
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
        parar_todo()
        return jsonify(texto=f"BB-8: {empezar_seguir()}")
    orden = None if datos.get("micro") else orden_de_movimiento(datos.get("frase", ""))
    if orden:
        if orden[0]:
            explorando = False
            parar_todo()
        return jsonify(texto=f"BB-8: {responder(datos['frase'])}")
    if (SIMULACION and destino=="navegador" and modo_voz=="humana" and datos.get("flujo") is True
            and datos.get("anticipar") is True and datos.get("frase") and not datos.get("prueba")):
        return Response(transmitir(datos["frase"],voz_corte,hablando,hablar_respuesta,
                                    lambda:activo and not emergencia),
                        mimetype="application/x-ndjson",headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
    if not hablando.acquire(blocking=False):
        return jsonify(texto="Espera, todavía estoy contestando.")
    try:
        frase = escuchar() if datos.get("micro") else datos.get("frase", "")
        if not frase:
            return jsonify(texto="No te he entendido.")
        panel=AudioPanel(destino)
        token=voz_corte
        if datos.get("prueba") is True:
            texto=hablar_respuesta(cancel=token,anuncio="Hola, ¿me oyes bien?",panel=panel)
        else:
            texto=hablar_respuesta(frase,token,anticipar=datos.get("anticipar",True) is True,panel=panel)
        r=jsonify(texto=f"Tú: {frase}\nBB-8: {texto}",**panel.respuesta(token.is_set() or emergencia or not activo))
        r.headers["Cache-Control"]="no-store"
        return r
    except Cancelado:
        return jsonify(texto="Cancelado.")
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
<header><h1>BB-8 v1.3-alphaOP · Simulación</h1><span id="estado" class="pill">Conectando...</span>
<button class="main" onclick="orden('activar')">Activar</button>
<button onclick="orden('desactivar')">Desactivar</button></header>
<div class="grid"><div>
<div class="card"><h2>Atención</h2>
<p id="atencion"></p><small id="sensores"></small>
<p><label><input type="checkbox" id="iniciativa" style="width:auto"> Saludar en el panel cuando llegue alguien</label></p>
<strong id="saludo" aria-live="polite"></strong>
<details><summary>Notas locales · hasta 20</summary>
<div class="row"><input id="nota" maxlength="200" placeholder="¿Qué quieres recordar?">
<button onclick="notas('guardar')">Guardar</button><button onclick="notas('leer')">Ver</button>
<button onclick="notas('borrar')">Borrar todas</button></div>
<ol id="listaNotas"></ol></details><small id="errorAlpha"></small></div>
<div class="card"><h2>Cámara</h2><img id="v" alt=""></div>
<div class="card"><h2>Conversación</h2><div id="chat"></div>
<div class="row"><select id="modo"><option value="humana">Voz humana</option><option value="robot">Sonido robot</option></select>
<input id="frase" placeholder="Escríbele a BB-8"><button onclick="hablar(false)">Enviar</button>
<button onclick="hablar(true)">Escuchar</button></div>
<div class="row"><label for="destino">Salida</label><select id="destino">
<option value="beelink">Beelink</option><option value="navegador">Este navegador</option><option value="ambos">Ambos</option></select>
<button onclick="pedir({frase:'Prueba de sonido',prueba:true})">Probar sonido</button></div>
<small id="audioInfo" aria-live="polite"></small>
<audio id="reproductor" controls hidden style="width:100%"></audio>
<label><input type="checkbox" id="anticipar" checked style="width:auto;flex:none"> Empezar a hablar por frases</label>
<small id="vozEstado" aria-live="polite"></small></div>
</div><div>
<div class="card"><h2>Sistema</h2><div class="stats" id="stats"></div></div>
<div class="card"><h2>Telemetría</h2><div class="row"><button onclick="cargarSesiones()">Ver sesiones</button>
<select id="sesiones"><option value="">Última sesión</option></select><button onclick="descargarMetricas()">Descargar CSV</button></div><small id="metricasEstado"></small></div>
<div class="card"><h2>Modelos Ollama</h2><div id="modelos"></div><small id="residencia"></small></div>
<div class="card"><h2>Órdenes</h2><div class="row">
<button onclick="mandar('avanza')">Avanzar</button><button onclick="mandar('retrocede')">Atrás</button>
<button onclick="mandar('gira a la izquierda')">Izquierda</button><button onclick="mandar('gira a la derecha')">Derecha</button>
<button onclick="silenciar();fetch('/parar',{method:'POST'})">Parar / cancelar</button>
<button onclick="fetch('/rearmar',{method:'POST'})">Rearmar</button>
<button onclick="mandar('sigueme')">Sígueme</button>
<button onclick="fetch('/explorar/1', {method:'POST'})">Explorar</button>
<button onclick="fetch('/explorar/0', {method:'POST'})">Dejar de explorar</button></div></div>
<div class="card"><h2>Lo que ve</h2><div id="objs"></div></div>
</div></div>
<script>
const $ = id => document.getElementById(id);
async function cargarSesiones(){
  try{
    const r=await fetch('/metricas/sesiones');if(!r.ok)throw Error();
    const datos=await r.json(); $('sesiones').replaceChildren(new Option('Última sesión',''));
    for(const s of datos){const hora=s.inicio?new Date(s.inicio*1000).toLocaleString():'Fecha no disponible';$('sesiones').add(new Option(hora+' · v'+s.version+' · '+s.muestras+' muestras',s.id));}
    $('metricasEstado').textContent=datos.length?'Elige una sesión.':'Todavía no hay métricas.';
  }catch(e){$('metricasEstado').textContent='No se pudieron consultar las sesiones.';}
}
function descargarMetricas(){
  const id=$('sesiones').value;
  window.location.href='/metricas.csv'+(id?'?sesion='+encodeURIComponent(id):'');
}
let activoAhora = false;
let pausaVideo = 100;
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
    await pausa(pausaVideo);
  }
}
camara();
async function orden(o){
  if(o!=='activar') silenciar();
  await fetch('/control/' + o, {method:'POST'});
  activoAhora = o === 'activar';
}
function escribir(t){ $('chat').textContent += t + String.fromCharCode(10); $('chat').scrollTop = 1e9; }
async function alpha(accion,d){
  const r=await fetch('/alpha/'+accion,{method:'POST',headers:{'Content-Type':'application/json','X-BB8':'panel'},body:JSON.stringify(d)});
  const data=await r.json();
  if(!r.ok)throw Error(data.error||'Fallo de conexión');
  return data;
}
async function notas(accion){
  if(accion==='borrar'&&!confirm('¿Borrar todas las notas locales?'))return;
  try{
    const d=await alpha(accion,{texto:$('nota').value,confirmar:accion==='borrar'});
    $('listaNotas').replaceChildren(...d.notas.map(textContent=>Object.assign(document.createElement('li'),{textContent})));
    if(accion==='guardar')$('nota').value='';
    $('errorAlpha').textContent='';
  }catch(e){$('errorAlpha').textContent=e.message}
}
$('iniciativa').onchange=()=>alpha('iniciativa',{activo:$('iniciativa').checked}).catch(e=>$('errorAlpha').textContent=e.message);
let flujoActual=null;
let audioSerie=0, inicioPeticion=0, medido=false;
const tiempoWeb=document.createElement('small');
$('audioInfo').after(tiempoWeb);
$('reproductor').addEventListener('playing',()=>{
  if(!medido && inicioPeticion){
    medido=true;
    alpha('audio',{ms:Math.round(performance.now()-inicioPeticion)}).catch(()=>{});
    tiempoWeb.textContent='Inicio en navegador: '+Math.round(performance.now()-inicioPeticion)+' ms';
  }
});
const reproductor=$('reproductor');
function silenciar(){
  audioSerie++;
  if(flujoActual) flujoActual.abort();
  flujoActual=null;
  reproductor.onended=null;
  reproductor.pause();
  reproductor.removeAttribute('src');
  reproductor.load();
  reproductor.hidden=true;
  $('audioInfo').textContent='';
}
function reproducir(bloques,serie){
  if(serie!==audioSerie || !bloques.length)return;
  reproductor.hidden=false;
  reproductor.src='data:audio/wav;base64,'+bloques.shift();
  reproductor.onended=()=>reproducir(bloques,serie);
  reproductor.play().catch(()=>{
    if(serie===audioSerie) $('audioInfo').textContent='Pulsa el botón de reproducción para escuchar.';
  });
}
$('destino').onchange=()=>{
  silenciar();
  $('audioInfo').textContent=$('destino').value==='beelink'?'':'Con anticipo, el navegador puede reproducir cada frase al recibirla.';
};
async function pedir(cuerpo){
  silenciar();
  const serie=audioSerie;
  inicioPeticion=performance.now(); medido=false; tiempoWeb.textContent="";
  try {
    const control=new AbortController();
    flujoActual=control;
    const r = await fetch('/voz', {signal:control.signal,method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify(Object.assign({flujo:true,destino:$('destino').value,modo: $('modo').value,anticipar:$('anticipar').checked}, cuerpo))});
    if((r.headers.get('content-type')||'').includes('application/x-ndjson')){
      const lector=r.body.pipeThrough(new TextDecoderStream()).getReader();
      let resto='', sonando=false;
      const cola=[];
      function siguiente(){
        if(serie!==audioSerie || !cola.length){sonando=false;return;}
        sonando=true;
        reproductor.hidden=false;
        reproductor.src='data:audio/wav;base64,'+cola.shift();
        reproductor.onended=siguiente;
        reproductor.play().catch(()=>{if(serie===audioSerie) $('audioInfo').textContent='Pulsa reproducir para escuchar.';});
      }
      while(serie===audioSerie){
        const {value,done}=await lector.read();
        if(serie!==audioSerie)return;
        if(done)throw Error('Flujo incompleto');
        resto+=value;
        const lineas=resto.split('\\n');
        resto=lineas.pop();
        for(const linea of lineas){
          if(!linea.trim())continue;
          const evento=JSON.parse(linea);
          if(evento.wav){cola.push(evento.wav);if(!sonando)siguiente();}
          if(evento.fin){
            flujoActual=null;
            if(evento.error)silenciar();
            escribir(evento.texto);
            $('audioInfo').textContent=evento.aviso_audio||'';
            return;
          }
        }
      }
      return;
    }
    const datos=await r.json();
    if(serie!==audioSerie)return;
    flujoActual=null;
    escribir(datos.texto);
    if(serie===audioSerie){
      $('audioInfo').textContent=datos.aviso_audio||'';
      if(datos.audio) reproducir(datos.audio,serie);
    }
  } catch (e) { if(serie===audioSerie){silenciar();escribir('Sin conexión');} }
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
    const c=d.cerebro;
    $('iniciativa').checked=c.iniciativa;
    $('saludo').textContent=c.saludo;
    $('atencion').textContent=[c.atencion,c.ahorro?'ahorro':'normal','personas '+(c.personas??'—'),'llegadas '+c.llegadas,c.fondo?'estudio permitido':'estudio en pausa',d.rendimiento.foco?'CPU prioriza texto':'CPU normal','caché voz '+d.rendimiento.cache_voz,'WAV numéricos '+d.rendimiento.wav_numeros+' · aciertos '+d.rendimiento.wav_aciertos,'Qwen '+d.rendimiento.precarga].join(' · ');
    $('sensores').textContent=[c.rastreo,'profundidad '+c.profundidad+(c.indice_central==null?'':' ('+c.indice_central+')'),c.sonido,c.rms_dbfs==null?'':c.rms_dbfs+' dBFS'].join(' · ');
    if (d.emergencia || !d.activo) { if(!reproductor.hidden) silenciar(); }
    if (d.emergencia) { $('estado').textContent = 'PARADA DE EMERGENCIA'; $('estado').className = 'pill off'; }
    $('stats').innerHTML = stat('CPU', d.cpu + ' %', d.cpu) + stat('RAM', d.ram + ' %', d.ram) +
      stat('Temperatura', d.temperatura == null ? '-' : Math.round(d.temperatura) + ' °C') +
      stat('Disco libre', d.disco_libre_gb + ' GB') + stat('Cámara', d.activo ? d.fps + ' fps' : '-') +
      stat('Latencia', Math.round(performance.now() - t0) + ' ms') +
      stat('Arduino', d.arduino ? 'Conectado' : 'No') + stat('Memoria', d.guardados + ' objetos') + stat('Último modelo', String(d.modelo).replace(/[^a-zA-Z0-9_.:-]/g,'')) + stat('Visión', d.vision_ms + ' ms') + stat('Inferencias/s', d.inferencias_sostenidas_hz) + stat('Selector', d.selector_us + ' µs') + stat('IA', d.ia.situacion) + stat('Cola IA', d.ia.cola) + stat('Control', d.simulacion ? 'SIMULACIÓN' : 'BANCO');
    const voz=d.voz_turno;
    $('anticipar').disabled=$('modo').value!=='humana'||!d.simulacion||!d.voz_permitida;
    $('vozEstado').textContent=voz.id ? ({pensando:'Pensando…',sintetizando:'Preparando la voz…',reproduciendo:'Hablando…',esperando:'Preparando la siguiente frase…',error_audio:'Error de sonido. Comprueba Piper y aplay.',cancelado:'Interrumpido.',ok:'',sin_texto:'Sin respuesta.'}[voz.estado]||'') : '';
    if(voz.id) $('stats').insertAdjacentHTML('beforeend',stat('Voz',voz.estado)+stat('Síntesis',voz.motor||'—')+stat('Primer WAV',voz.wav_ms==null?'—':voz.wav_ms+' ms')+stat('Inicio de aplay',voz.aplay_ms==null?'—':voz.aplay_ms+' ms'));
    pausaVideo = Math.ceil(1000/d.adaptativo.jpeg_hz_objetivo);
    $('stats').insertAdjacentHTML('beforeend',stat('Pico CPU 1 s',d.cpu_pico_1s == null ? '-' : d.cpu_pico_1s+' %') + stat('CPU media',d.adaptativo.cpu_media == null ? '-' : d.adaptativo.cpu_media+' %') + stat('Vídeo objetivo',d.adaptativo.jpeg_hz_objetivo+' fps') + stat('Omitidas',d.adaptativo.fotogramas_omitidos) + stat('JPEG reutilizados',d.jpeg.reusos) + stat('Visión edad',d.vision_edad_ms == null ? '-' : d.vision_edad_ms+' ms') + stat('Hilos Ollama',d.ia.hilos_activos ?? '-') + stat('Contexto (caracteres)',d.contexto.ultimo.caracteres ?? '-') + stat('Ahorro de historial (car.)',d.contexto.ultimo.ahorro_caracteres??0) + stat('YOLO',d.rendimiento.tamano+' px') + stat('Respuestas directas',d.contexto.totales.directas ?? 0) + stat('CPU robot', d.procesos.cpu_robot == null ? '-' : d.procesos.cpu_robot+' %') + stat('CPU Ollama', d.procesos.cpu_ollama == null ? '-' : d.procesos.cpu_ollama+' %'));
    $('stats').append(Object.assign(document.createElement('small'),{textContent:'Visión: '+d.adaptativo.perfil+' | Cambio: '+(d.adaptativo.cambio ?? '-')}));
    $('modelos').replaceChildren(...d.ia.modelos.map(m=>{
       const e=document.createElement('div');e.className='obj';
       e.textContent=m.modelo+' · '+m.estado+(m.bytes==null?'':' · '+(m.bytes/1e9).toFixed(2)+' GB');return e;
    }));
    $('residencia').textContent=d.ia.error_residencia?'Residencia no disponible':'Residencia consultada cada 5 s; no residente ≠ desinstalado.';
    $('stats').append(Object.assign(document.createElement('small'),{textContent:d.seguridad + (d.ia.inferencias.length ? ' | Última IA: ' + JSON.stringify(d.ia.inferencias.at(-1)) : '')}));
    $('objs').replaceChildren(...d.objetos.map(o => {
      const e = document.createElement('div'); e.className = 'obj';
      e.textContent = `${o.nombre}${o.pista==null?"":" #"+o.pista} (${o.seguridad}): ${o.color}, ${o.forma}${o.distancia_cm ? ', a unos ' + o.distancia_cm + ' cm' : ''}`; return e; }));
    if (!d.objetos.length) $('objs').textContent = 'Nada por ahora';
    if (d.plan && d.plan !== planPrevio) { planPrevio = d.plan; escribir(d.plan); }
  } catch (e) { $('estado').textContent = 'Sin conexión'; $('estado').className = 'pill off'; }
}, 1000);
</script>"""


@app.route("/")
def inicio():
    return PAGINA


def telemetria_continua():
    # Una sola lectura de procesos/s; no se añade ninguna inferencia.
    registro=None
    if os.getenv("BB8_TELEMETRIA","1")=="1":
        try: registro=RegistroContinuo(os.getenv("BB8_TELEMETRIA_DIR","telemetria"))
        except OSError as e: print("No se pudo iniciar registro:",type(e).__name__,flush=True)
    origen=time.monotonic()
    while True:
        t=time.monotonic()
        try:
            procesos.muestrear()
            if registro: registro.escribir(datos_estado(incluir_objetos=False),t-origen)
        except Exception as e:
            print("Telemetría:",type(e).__name__,flush=True)
        time.sleep(max(.1,1-(time.monotonic()-t)))

def precargar_qwen():
    # Una sola precarga por arranque, sin conversaciones ni acciones.
    if os.getenv("BB8_PRECARGA_QWEN","1")!="1":
        costes.precarga="desactivada"
        return
    costes.precarga="esperando margen"
    estable=0
    for _ in range(120):
        time.sleep(1)
        if not activo or emergencia: 
            costes.precarga="cancelada"
            return
        if not gestor.ps_error and any(m["modelo"]==MODELO_CHARLA for m in gestor.residentes):
            costes.precarga="ya residente"
            return
        if (margen_precarga(gestor.s,gestor.cpu_media) and (cerebro.fondo or (gestor.presencia and os.getenv("BB8_PRECARGA_PRESENCIA","1")=="1"))
            and gestor.permitido(30,os.getenv("BB8_PRECARGA_PRESENCIA","1")=="1") and not gestor.actual and gestor.cola.empty()
            and not gestor.ps_error and not motor_voz.precargando
            and not hablando.locked() and not sonando and not seguridad.moviendo
            and not explorando and objetivo is None and not profundidad.estado=="calculando"):
            if gestor.residentes:
                costes.precarga="ya residente" if any(m["modelo"]==MODELO_CHARLA for m in gestor.residentes) else "otro modelo residente"
                return
            estable+=1
        else: estable=0
        if estable>=3: break
    else:
        costes.precarga="sin margen"
        return
    modelo,payload,meta=preparar(Contexto(True),"Hola.", "natural")
    payload["options"]["num_predict"]=1
    meta["precarga"]=True
    costes.precarga="ejecutando"
    try:
        # Cancelable y de baja prioridad. No se guarda texto en la memoria.
        gestor.chat(modelo,payload,prioridad=30,timeout=25,contexto=meta)
        costes.precarga="solicitada"
    except Exception as exc:
        costes.precarga=type(exc).__name__

def residencia():
    while True:
        gestor.residentes_poll()
        time.sleep(5)

def situaciones():
    global selector_us, cpu_pico_1s
    recientes=deque()
    psutil.cpu_percent()
    while True:
        time.sleep(.2)
        temps = psutil.sensors_temperatures().get("k10temp", []) or psutil.sensors_temperatures().get("cpu_thermal", [])
        cpu, ram = psutil.cpu_percent(), psutil.virtual_memory().percent
        motor_voz.presion(ram)
        politica.recursos(cpu)
        ahora=time.monotonic()
        recientes.append((ahora,cpu))
        while recientes and ahora-recientes[0][0]>1: recientes.popleft()
        cpu_pico_1s=max(v for _,v in recientes)
        t0=time.perf_counter_ns()
        situacion=detectar(cpu=cpu, ram=ram,
            temperatura=temps[0].current if temps else None, emergencia=emergencia,
            activo=activo, movimiento=seguridad.moviendo or explorando or objetivo is not None,
            hablando=sonando, peticion=hablando.locked() or time.time()-ultima_peticion<15,
            vision_fresca=ultimo is not None and time.monotonic()-vision_t<.8)
        selector_us=round((time.perf_counter_ns()-t0)/1000,2)
        cerebro.actualizar(situacion,vision_t,sum(o["nombre"]=="persona" for o in objetos),bool(gestor.actual))
        gestor.ahorro=cerebro.ahorro
        gestor.presencia=bool(cerebro.datos.get("personas"))
        gestor.actualizar(situacion)

@app.route("/parar",methods=["POST"])
def parar_web():
    parar_todo()
    return jsonify(ok=True)

@app.route("/rearmar",methods=["POST"])
def rearmar():
    global emergencia
    # Nunca rearme automático; requiere confirmación reciente O desde la Pico.
    ok = SIMULACION or (seguridad.latido is not None and time.monotonic()-seguridad.latido<.5 and pico_libre)
    if seguridad.rearmar(ok):
        emergencia=False
        return jsonify(ok=True)
    return jsonify(ok=False),409

def cerrar(*_):
    parar_todo()
    sys.exit(0)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM,cerrar)
    signal.signal(signal.SIGINT,cerrar)
    for tarea in (capturar,ciclo,explorar,oido,estudiar,seguir,vigilar_emergencia,situaciones,residencia,telemetria_continua,precargar_qwen):
        threading.Thread(target=tarea,daemon=True).start()
    if SIMULACION:
        def disponible():
            return (activo and not emergencia and not sonando and not hablando.locked()
                    and not seguridad.moviendo and not explorando and objetivo is None
                    and gestor.s.cpu<65 and gestor.s.ram<75 and not gestor.actual
                    and (gestor.s.temperatura is None or gestor.s.temperatura<gestor.temp_max)
                    and 0<=time.monotonic()-vision_t<.65)
        def interrumpir_precarga():
            return (not activo or emergencia or hablando.locked() or sonando or seguridad.moviendo
                    or explorando or objetivo is not None or gestor.actual is not None
                    or gestor.s.ram>=75 or (gestor.s.temperatura is not None and gestor.s.temperatura>=gestor.temp_max))
        threading.Thread(target=motor_voz.precargar,args=(disponible,interrumpir_precarga),daemon=True).start()
    app.run(host=os.getenv("BB8_WEB_HOST","127.0.0.1"),port=5000,threaded=True)

