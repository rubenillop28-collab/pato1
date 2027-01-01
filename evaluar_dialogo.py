"""Comparación aislada con historial sintético fijo, sin cargar app.py."""
import argparse
import csv
from datetime import datetime
import socket
import time
from contexto import Contexto
from dialogo import directa, preparar
from nucleo import Gestor

MEMORIA = (("Mi perro se llama Nilo.", "Entendido, Nilo."),
           ("¿Cuántos lados tiene un cuadrado?", "Cuatro."),
           ("¿Qué día sigue al martes?", "El miércoles."))
CASOS = [
    ("saludo", "Hola, ¿cómo estás?", ()),
    ("suma", "¿Cuánto es 17 más 25?", ()),
    ("general", "¿Cuál es la capital de Francia?", MEMORIA),
    ("breve", "¿Por qué un robot necesita sensores? Responde en una frase.", MEMORIA),
    ("recuerdo", "¿Cómo se llama mi perro?", MEMORIA),
    ("seguimiento", "¿Y después de ese día?", MEMORIA),
    ("comparacion", "Explica la diferencia entre inteligencia artificial y robótica en tres frases.", ()),
    ("profunda", "Razona paso a paso cuánto dura una batería de 60 Wh con un consumo constante de 20 W.", ()),
]

def evaluar(modo, caso, gestor=None):
    nombre, frase, historial = caso
    inicio = time.monotonic()
    ctx = Contexto(True)
    for p,r in historial:
        ctx.guardar(p,r)
    fila = dict(perfil=modo, caso=nombre)
    texto = directa(frase, modo)
    if texto is not None:
        fila.update(modelo="local", estado="local", respuesta=texto, caracteres=0)
    else:
        modelo, cuerpo, meta = preparar(ctx, frase, modo)
        fila.update(modelo=modelo, caracteres=meta["caracteres"], estado="sin ejecutar")
        if gestor is not None:
            cuerpo["options"].update(temperature=0,seed=42)
            trabajo = gestor.submit(modelo,cuerpo,timeout=180,contexto=meta)
            gestor.paso()
            evento = gestor.historial[-1]
            for k in ("estado","primer_texto_ms","total_ms","carga_ms","prompt_tokens",
                      "prompt_ms","tokens","tokens_s","fin","error_tipo","hilos"):
                fila[k] = evento.get(k)
            if evento["estado"]=="ok":
                fila["respuesta"]=trabajo.futuro.result()
    if gestor is not None:
        fila["pared_ms"]=round(1000*(time.monotonic()-inicio),2)
    return fila

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real", action="store_true", help="Usar Ollama local y guardar CSV")
    parser.add_argument("--invertir", action="store_true")
    parser.add_argument("--historico",action="store_true",help="Repetir v0.8 frente a v0.9")
    args=parser.parse_args()
    modos=["v08","adaptativo"] if args.historico else ["adaptativo","natural"]
    if args.invertir:
        modos.reverse()
    if not args.real:
        for modo in modos:
            for caso in CASOS:
                f=evaluar(modo,caso)
                print(modo, f["caso"],f["modelo"],f["caracteres"],"caracteres")
        return
    with socket.socket() as cliente:
        cliente.settimeout(1)
        if cliente.connect_ex(("127.0.0.1",5000))==0:
            raise SystemExit("Detén pato antes de comparar. Puerto 5000 ocupado.")
    g=Gestor(iniciar=False)
    ruta=datetime.now().strftime("dialogo_%Y%m%d_%H%M%S_%f.csv")
    campos="perfil caso modelo estado caracteres pared_ms primer_texto_ms total_ms carga_ms prompt_tokens prompt_ms tokens tokens_s fin error_tipo hilos respuesta".split()
    with open(ruta,"x",encoding="utf-8",newline="") as salida:
        w=csv.DictWriter(salida,fieldnames=campos)
        w.writeheader()
        for modo in modos:
            for caso in CASOS:
                f=evaluar(modo,caso,g)
                print(modo,f["caso"],f["estado"],f["pared_ms"],"ms",flush=True)
                if f.get("respuesta","").lstrip().startswith(("=","+","-","@")):
                    f["respuesta"]="'"+f["respuesta"]
                w.writerow(f)
                salida.flush()
    print(ruta)

if __name__=="__main__":
    main()
