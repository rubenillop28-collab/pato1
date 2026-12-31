import base64, os, subprocess, sys, time
import cv2
import requests
from ultralytics import YOLO

os.chdir(os.path.dirname(os.path.abspath(__file__)))

cam = cv2.VideoCapture(0)
for _ in range(15):  # deja que la cámara ajuste la luz
    ok, foto = cam.read()
cam.release()
if not ok:
    sys.exit("No hay imagen de la cámara. ¿Has parado el servicio pato?")


def ia(modelo, pregunta, imagen=None, largo=60):
    mensaje = {"role": "user", "content": pregunta}
    if imagen is not None:
        jpg = cv2.imencode(".jpg", cv2.resize(imagen, (320, 240)))[1].tobytes()
        mensaje["images"] = [base64.b64encode(jpg).decode()]
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": modelo, "messages": [mensaje], "stream": False, "keep_alive": "90s",
        "options": {"num_predict": largo}}, timeout=900)
    r.raise_for_status()
    d=r.json()
    n=d.get("eval_count",0); ns=d.get("eval_duration",0)
    print(f"  carga={d.get('load_duration',0)/1e6:.1f} ms; tokens={n}; tokens/s={n*1e9/ns if ns else 0:.2f}",flush=True)


def voz():
    subprocess.run([sys.executable, "-m", "piper", "-m", "es_ES-davefx-medium.onnx", "-f", "voz.wav"],
                   input="Hola, soy un robot y estoy probando mi voz.", text=True, check=True,
                   capture_output=True)


yolo = YOLO(os.getenv("BB8_YOLO","yolo11s.pt"))
pruebas = [
    ("Detectar objetos (YOLO)", lambda: yolo(foto, imgsz=416, verbose=False)),
    ("Charla corta (qwen2.5:1.5b)", lambda: ia("qwen2.5:1.5b", "Hola, ¿qué tal?", largo=50)),
    ("Pregunta difícil (qwen2.5:3b)", lambda: ia("qwen2.5:3b", "¿Por qué el cielo es azul?", largo=120)),
    ("Describir imagen (qwen3-vl:2b)", lambda: ia("qwen3-vl:2b-instruct",
        "Describe en dos frases lo que ves.", foto, 80)),
    ("Generar voz (Piper)", voz),
]

print(f"{'TAREA':34}{'1ª vez':>10}{'2ª vez':>10}")
for nombre, prueba in pruebas:
    tiempos = []
    try:
        for _ in range(2):
            t = time.perf_counter()
            prueba()
            tiempos.append(time.perf_counter() - t)
        print(f"{nombre:34}{tiempos[0]:8.1f} s{tiempos[1]:8.1f} s", flush=True)
    except Exception as e:
        print(f"{nombre:34}ERROR: {e}", flush=True)
