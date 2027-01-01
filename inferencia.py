"""Transporte Ollama local y perfiles, sin dependencias externas."""
import http.client
import json
import socket
import threading
import os
import re
import unicodedata

class TiempoSinDatos(TimeoutError): pass
class PlazoAgotado(TimeoutError): pass
class PeticionInterrumpida(RuntimeError): pass

def transporte_chat(payload,cancelado,host="127.0.0.1",port=11434,espera=None):
    """Cierra únicamente el socket de esta petición al cancelarla.
    El servidor puede tardar en detener su propio cómputo; no se mata Ollama.
    Timeout de conexión corto; timeout de lectura distinto del plazo absoluto.
    """
    espera=float(os.getenv("BB8_OLLAMA_ESPERA","90")) if espera is None else espera
    if not 1 <= espera <= 300: raise ValueError("Espera Ollama inválida")
    conexion=http.client.HTTPConnection(host,port,timeout=3)
    fin=threading.Event()
    vigilancia=None
    respuesta=None
    def vigilar(sock):
        while not fin.wait(.05):
            if cancelado():
                try: sock.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                return
    try:
        if cancelado(): raise PeticionInterrumpida("Petición cancelada")
        conexion.connect()
        sock=conexion.sock
        sock.settimeout(espera)
        vigilancia=threading.Thread(target=vigilar,args=(sock,),daemon=True)
        vigilancia.start()
        conexion.request("POST","/api/chat",body=json.dumps(payload).encode(),
                        headers={"Content-Type":"application/json","Connection":"close"})
        respuesta=conexion.getresponse()
        if respuesta.status != 200: raise RuntimeError(f"Ollama HTTP {respuesta.status}")
        for linea in respuesta:
            if cancelado(): raise PeticionInterrumpida("Petición cancelada")
            if linea.strip(): yield json.loads(linea)
        if cancelado(): raise PeticionInterrumpida("Petición cancelada")
    except (OSError,http.client.HTTPException) as e:
        if cancelado(): raise PeticionInterrumpida("Petición cancelada") from e
        if isinstance(e,TimeoutError): raise TiempoSinDatos("Ollama no envió datos a tiempo") from e
        raise
    finally:
        fin.set()
        if vigilancia: vigilancia.join(timeout=.2)
        if respuesta: respuesta.close()
        conexion.close()

def seleccionar(frase):
    """Selección por reglas, sin inferencia extra. Conserva el español con tildes."""
    t=unicodedata.normalize("NFD",frase.lower())
    t="".join(c for c in t if not unicodedata.combining(c))
    t=re.sub(r"[^a-z0-9ñ]+"," ",t).strip()
    dificil=(len(t.split())>12 or re.search(
        r"\b(por que|explica|explicame|como (funciona|se|puedo|harias)|diferencia|calcula|resuelve|compara|razona|cuenta(me)? (un|una)|piensa|que pasaria|que significa|cuales son)\b",t))
    return ("qwen2.5:3b",120) if dificil else ("qwen2.5:1.5b",50)
