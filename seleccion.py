"""Filtro de memoria léxica, sin tocar el mensaje que recibe Qwen."""
import re

FORMATO=re.compile(
    r"\b(?:(?:responde|responde con|contesta|resumelo|explica|explicalo|responde solo|contesta solo) )?"
    r"(?:en (?:una sola|una|dos|tres|cuatro|[1-9]|pocas) (?:frases?|palabras?|oraciones?|lineas?)|"
    r"de forma (?:breve|concisa)|brevemente|sin listas)\b")
REFERENCIA=re.compile(r"\b(?:este|esta|estas|estos|ese|esa|esos|esas|aquel|aquella|dicho|ambos|anterior|"
                      r"lo hace|se llama|lo usas|lo sabes|lo recuerdas|se usa eso|lo hiciste|lo hicimos|sirve para eso|de ellos|de ellas|el que|la que|"
                      r"mencionaste|mencione|contaste|hablabamos|habias|acabamos|hemos|nuestros|nuestras)\b")
AUTONOMA=re.compile(r"^(?:para que (?:sirve|sirven|se usa|se usan)|que significa|como funciona|"
                    r"que son|que es|cual es la capital de|por que|cuanto es) .+")
def terminos(t,vacias):
    return set(FORMATO.sub(" ",t).split())-vacias

def seleccionar(h,t,normalizar,vacias,seg,independiente,escena,dedup):
    tema=FORMATO.sub(" ",t).strip()
    if REFERENCIA.search(tema) or re.match(r"^(?:y|pero|entonces|ahora)\b",tema):
        seg=True
    if tema in ("por que","como funciona","para que sirve","para que sirven","que es","que significa","como","cuando","donde","quien"):
        seg=True
    explicacion=re.match(r"^explica (?:en detalle |paso a paso )?(?:como funciona|que es|para que sirve) (?:un|una) [a-z]+",tema)
    if re.search(r"\b(?:mismo|misma|antes|anterior|similar|dijiste|como el|como la|como yo|segun|recordamos|relacionado|parecido)\b",tema):
        explicacion=False
    autonoma=not seg and not escena and bool(independiente or AUTONOMA.match(tema) or explicacion)
    n=3 if seg else 0 if autonoma else 1
    ids=set(range(max(0,len(h)-n),len(h)))
    q=terminos(t,vacias)
    candidatos=[]
    for i,(p,r,_) in enumerate(h):
        if i in ids: continue
        if autonoma and normalizar(p)==t:
            if not dedup: candidatos.append((len(q)+1,i))
            continue
        comunes=q & terminos(normalizar(p+" "+r),vacias)
        if len(comunes)>=(1 if seg else 2):
            candidatos.append((len(comunes),i))
    ids.update(i for _,i in sorted(candidatos,reverse=True)[:2])
    return ids,seg,autonoma
