"""Memoria conversacional acotada y selección determinista, sin otra IA."""
import os
from memoria_v2 import inmediato
from seleccion import seleccionar as filtrar
import re
import threading
import unicodedata
from collections import deque, Counter

IDENTIDAD_COMPACTA=(
    "Eres BB-8, un robot casero que piensa en su mini PC Beelink, en local sin nube. "
    "Tienes cámara, altavoz y control de cuerpo Pico 2 W. Eres un compañero curioso y simpático, "
    "no un asistente: no ofrezcas ayuda. Responde en español, breve; si no sabes algo, dilo. "
    "No digas que has visto algo o realizado acciones sin datos que lo confirmen."
)
IDENTIDAD_ANTERIOR=(
    "Eres BB-8, un robot pequeño y real construido en casa. Tu cerebro es un mini PC Beelink "
    "y funcionas en local, sin internet ni nube. Tienes una cámara, un altavoz y una Raspberry Pi Pico 2 W "
    "para moverte: SÍ puedes avanzar, retroceder y girar cuando te lo piden. Tienes muchas ganas de ver mundo y te entusiasma lo nuevo. No eres un asistente: no ofrezcas ayuda ni preguntes en qué puedes ayudar. "
    "Habla como un compañero simpático, en español, con una sola frase corta. "
    "Si no sabes algo, dilo."
)
EJEMPLOS_ANTERIORES=[
    ("hola","¡Hola! Aquí estoy, con la cámara bien abierta."),
    ("qué eres","Soy BB-8, un robot, y pienso dentro de mi propio mini PC."),
    ("estás en internet","No, funciono aquí en local, dentro de mi cuerpo."),
]
PALABRAS_VACIAS=set("que de la el los las un una unos unas y o con en para por a se me te lo es son del al como cual cuales cuanto cuando donde explica dime sabes".split())
def normalizar(s):
    t=unicodedata.normalize("NFD",s.lower())
    return " ".join(re.findall(r"[a-z0-9ñ]+","".join(c for c in t if not unicodedata.combining(c))))
def palabras(s): return set(normalizar(s).split())-PALABRAS_VACIAS
def respuesta_directa(frase):
    """Solo coincidencia exacta: no captura consultas complejas ni movimiento."""
    t=normalizar(frase)
    if t in ("hola","buenos dias","buenas tardes","buenas noches","hey"):
        return "¡Hola! Qué bien tenerte por aquí."
    if t in ("quien eres","que eres","como te llamas","cual es tu nombre"):
        return "Soy BB-8, un robot casero que piensa dentro de su mini PC."
    if t in ("estas en internet","funcionas en la nube","funcionas sin internet","funcionas en local"):
        return "Mi inteligencia funciona en local, dentro de mi ordenador."
    return None

def es_seguimiento(frase):
    t=normalizar(frase)
    # Cuando hay ambigüedad, conservar historial en lugar de ahorrar a ciegas.
    return (len(t.split())<=3 or bool(re.search(r"^(y|entonces|tambien|pero|continua|sigue|repite|ahora)\b|\b(eso|esto|aquello|anterior|antes|recuerdas|recuerda|dijiste|dije|hablamos|otra vez|lo mismo|mi nombre|me llamo|lo que|el mismo|la misma|que te dije)\b",t)))

class Contexto:
    def __init__(self,habilitado=None):
        self.habilitado=os.getenv("BB8_CONTEXTO","1")=="1" if habilitado is None else habilitado
        self.lock=threading.RLock()
        self.historial=deque(maxlen=32)
        self.totales=Counter()
        self.ultimo={}
    def guardar(self,pregunta,respuesta,local=False,directa=False):
        if not respuesta:return
        with self.lock:
            self.historial.append((pregunta,respuesta,local))
            if directa:self.totales["directas"]+=1
    def construir(self,frase,modelo,escena="",fresca=False,escena_relevante=False,optimizar=False):
        with self.lock:
            # La referencia V0.5 usa exclusivamente respuestas generadas y 3 turnos.
            h=list(self.historial)
            ahorro=0
            originales=None
            filtro=False
            autonoma=False
            corto=None
            if not self.habilitado:
                viejo=[(p,r) for p,r,local in h if not local][-3:]
                ms=[{"role":"system","content":IDENTIDAD_ANTERIOR+" Ahora mismo ves: "+(escena or "nada claro")+"."}]
                for p,r in EJEMPLOS_ANTERIORES+viejo:ms.extend([{"role":"user","content":p},{"role":"assistant","content":r}])
                modo="referencia"
                n=len(viejo)
            else:
                ms=[{"role":"system","content":IDENTIDAD_COMPACTA}]
                seg=es_seguimiento(frase)
                # Seleccionar por coincidencias léxicas, sin borrar los turnos.
                # Los seguimientos reciben al menos tres turnos recientes.
                q=palabras(frase)
                recientes=3 if seg or modelo.endswith(":3b") else 1
                if optimizar:
                    t=normalizar(frase)
                    seg=seg or bool(re.search(r"\b(mi|mis|nuestro|nuestra|ella|ellos|ellas|su|sus|anteriormente|hablamos|eso|recordar|favorito|favorita|primero|segundo|ultimo|ultima|dime mas|explicalo|resumelo|otra|otro)\b",t))
                    # Omitir el turno anterior solo para preguntas autónomas reconocibles.
                    independiente=re.match(r"^(cual es la capital de|por que|cuanto es|que es un|que es una|como funciona un|como funciona una) ",t)
                    recientes=3 if seg else (0 if independiente else 1)
                ids=set(range(max(0,len(h)-recientes),len(h)))
                # La misma pregunta autónoma no necesita su propia respuesta anterior.
                # No se borra el historial ni se reutiliza ninguna respuesta.
                deduplicar=(optimizar and not seg and independiente and not escena_relevante
                            and os.getenv("BB8_DEDUP_CONTEXTO","1")=="1")
                candidatos=[(len(q&palabras(p+" "+r)),i) for i,(p,r,_) in enumerate(h) if i not in ids and not (deduplicar and p.strip().casefold()==frase.strip().casefold())]
                # Priorizar coincidencias claras y el turno más reciente en empates.
                for puntuacion,i in sorted(candidatos,reverse=True)[:2]:
                    if puntuacion>=2 or (seg and puntuacion>=1):ids.add(i)
                filtro=optimizar and os.getenv("BB8_FILTRO_TEMA","1")=="1"
                if filtro:
                    originales=ids.copy()
                    seg_original=seg
                    ids,seg,autonoma=filtrar(h,t,normalizar,PALABRAS_VACIAS,seg,independiente,
                                              escena_relevante,os.getenv("BB8_DEDUP_CONTEXTO","1")=="1")
                # Un seguimiento de recuerdo explícito recibe hasta otros 3 turnos recientes.
                if re.search(r"\b(recuerdas|recuerda|dije|dijiste|nombre|antes)\b",normalizar(frase)):
                    ids.update(range(max(0,len(h)-6),len(h)))
                    if filtro: originales.update(range(max(0,len(h)-6),len(h)))
                if optimizar and re.search(r"\b(primero|primera)\b",normalizar(frase)) and h:
                    ids.add(0)
                    if filtro: originales.add(0)
                if filtro and not escena_relevante and os.getenv("BB8_MEMORIA_V2","1")=="1":
                    corto=inmediato(h,t,normalizar)
                    if corto:
                        ids=corto
                        seg=True
                        autonoma=False
                # Presupuesto por caracteres, no se confunde con tokens.
                # No truncamos preguntas ni respuestas a mitad; los turnos excluidos siguen en memoria.
                limite=3000 if seg or modelo.endswith(":3b") else 1600
                def acotar(indices,tope):
                    usados=0
                    seleccion=[]
                    for i in sorted(indices,reverse=True):
                        p,r,_=h[i]
                        coste=len(p)+len(r)
                        if usados+coste>tope and seleccion: continue
                        seleccion.append(i)
                        usados+=coste
                    return seleccion,usados
                elegidos,usados=acotar(ids,limite)
                if filtro:
                    anteriores,previos=acotar(originales,3000 if seg_original or modelo.endswith(":3b") else 1600)
                    ahorro=previos-usados
                for i in sorted(elegidos):
                    p,r,_=h[i];ms.extend([{"role":"user","content":p},{"role":"assistant","content":r}])
                n=len(elegidos);modo="seguimiento" if seg else "selectivo"
                if escena_relevante:
                    dato=escena if fresca and escena else "No hay observación reciente confirmada."
                    ms.append({"role":"system","content":"Datos actuales de cámara: "+dato})
            ms.append({"role":"user","content":frase})
            meta={"inmediato":bool(corto),"filtro_tema":filtro,"autonoma":autonoma,"ahorro_caracteres":ahorro,"turnos_base":len(anteriores) if filtro else n,"modo":modo,"turnos":n,"memoria_turnos":len(h),
                  "caracteres":sum(len(m["content"]) for m in ms),"escena":bool(escena_relevante and fresca)}
            self.ultimo=meta.copy();self.totales[modo]+=1
            return ms,meta
    def estado(self):
        with self.lock: return {"habilitado":self.habilitado,"memoria_turnos":len(self.historial),
            "totales":dict(self.totales),"ultimo":dict(self.ultimo)}
