"""Política de texto. Sin acceso a actuadores ni a la red."""
import os
import re
from contexto import normalizar, respuesta_directa, IDENTIDAD_COMPACTA
from inferencia import seleccionar

BREVE = ("Eres BB-8, robot casero con cámara, altavoz y Pico 2 W. Piensas en local en un Beelink. "
         "Responde en español, breve y amable. Admite dudas. Nunca inventes observaciones ni acciones.")

def perfil():
    valor = os.getenv("BB8_DIALOGO", "natural")
    if valor not in ("natural", "adaptativo", "v08"):
        raise ValueError("BB8_DIALOGO debe ser natural, adaptativo o v08")
    return valor

def directa(frase, modo):
    if modo=="natural" and os.getenv("BB8_PIPER_RAPIDO","1")=="1":
        t=normalizar(frase)
        if t in ("hola que tal","hola como estas hoy","como estas hoy","hola como te va"):
            return "¡Hola! Aquí estoy, con ganas de conversar."
        if t in ("gracias","muchas gracias","gracias amigo"):
            return "¡De nada!"
        if t in ("adios","hasta luego","hasta pronto","nos vemos"):
            return "¡Hasta luego!"
        if t in ("me escuchas","estas ahi","me oyes"):
            return "¡Aquí estoy!"
    anterior = respuesta_directa(frase)
    if anterior or modo == "v08":
        return anterior
    if normalizar(frase) in ("hola como estas", "como estas", "que tal"):
        return "¡Hola! Aquí estoy, con ganas de conversar."
    # Conservar signos, decimales y separadores al validar, sin ejecutar expresiones.
    t = frase.lower().strip()
    m = re.fullmatch(r"¿?\s*(?:(?:cu[aá]nto es|calcula|cu[aá]nto son)\s+)?([0-9]{1,6})\s*(más|mas|menos|por|[+*×-])\s*([0-9]{1,6})\s*[?!.]?", t)
    if m:
        a, op, b = int(m[1]), m[2], int(m[3])
        if op in ("+", "más", "mas"):
            return str(a+b)
        if op in ("-", "menos"):
            return str(a-b)
        return str(a*b)

def ruta(frase, modo):
    if modo == "v08":
        return (*seleccionar(frase), "v08")
    t = normalizar(frase)
    profundo = re.search(r"\b(paso a paso|en profundidad|en detalle|detalladamente|razona|demuestra|justifica|resuelve|ventajas y desventajas|pros y contras|analiza|que pasaria si)\b", t)
    breve = re.search(r"\b(en una frase|brevemente|en pocas palabras|en una palabra)\b", t)
    if profundo or (len(t.split()) >= 28 and not breve):
        return "qwen2.5:3b", 120, "razonamiento"
    if re.search(r"\b(compara|diferencias?|calcula|explica|explicame|por que|como funciona|cuentame)\b", t):
        return "qwen2.5:1.5b", 72 if not breve else 48, "explicacion"
    return "qwen2.5:1.5b", 50, "general"

def preparar(ctx, frase, modo, escena="", fresca=False, relevante=False):
    modelo, limite, motivo = ruta(frase, modo)
    mensajes, meta = ctx.construir(frase, modelo, escena, fresca, relevante,
                                   optimizar=modo!="v08")
    if modo == "adaptativo" and mensajes[0]["content"] == IDENTIDAD_COMPACTA:
        mensajes[0]["content"] = BREVE
    if modo=="natural" and mensajes[0]["content"]==IDENTIDAD_COMPACTA:
        mensajes[0]["content"]=("Eres BB-8, un robot casero con cámara, altavoz, Beelink local y Pico 2 W. "
            "Habla en español como un amigo curioso. Empieza por la respuesta, en frases cortas. "
            "Sin listas ni fórmulas largas. Admite dudas. Nunca inventes acciones ni observaciones.")
        pedido=re.search(r"\b(dos|tres|cuatro|2|3|4) (?:frases|oraciones)\b", normalizar(frase))
        if pedido:
            limite=max(limite,112 if pedido[1] not in ("4","cuatro") else 140)
            mensajes[0]["content"]+=f" Usa exactamente {pedido[1]} frases breves."
        elif motivo=="explicacion" and limite==72:
            limite=88
        elif motivo=="razonamiento":
            limite=144
    meta.update(perfil=modo, motivo=motivo, limite=limite,
                caracteres=sum(len(m["content"]) for m in mensajes))
    return modelo, {"options":{"num_predict":limite,"temperature":.4},"messages":mensajes}, meta
