"""Prueba de preguntas nuevas y repetidas con la app activa; sin altavoces ni movimiento."""
import csv
import time
from datetime import datetime
from medir_500ms import pedir

CASOS=[("lluvia","¿Por qué llueve? Responde en una frase."),
       ("motor","¿Para qué sirve un motor eléctrico? Responde en una frase."),
       ("bateria","¿Cómo funciona una batería? Responde en una frase."),
       ("luz","¿Por qué vemos un arcoíris? Responde en una frase.")]

def validar(d):
    if d.get("simulacion") is not True:
        raise SystemExit("Prueba detenida. El servicio no confirma simulación.")
    if d.get("emergencia"):
        raise SystemExit("Prueba detenida por emergencia. Revisa el motivo antes de rearmar.")
    if d.get("activo") is not True:
        raise SystemExit("BB-8 está inactivo. Pulsa Activar en el panel y repite la prueba.")
    return d

def fila_ia(antes,despues):
    ids={i["id"] for i in antes["ia"]["inferencias"]}
    nuevos=[i for i in despues["ia"]["inferencias"] if i["id"] not in ids and i.get("prioridad")==10]
    return nuevos[0] if len(nuevos)==1 and nuevos[0].get("estado")=="ok" else {}

def main():
    archivo=datetime.now().strftime("comparacion_integrada_%Y%m%d_%H%M%S_%f.csv")
    print("Ejecuta sin otras consultas, con cámara activa. CSV:",archivo,flush=True)
    campos="version ronda caso estado http_ms respuesta_ms wav_ms voz_motor ia_id hilos carga_ms prompt_ms prompt_tokens primer_texto_ms generacion_ms tokens tokens_s turnos_base turnos ahorro_caracteres espera_ms sintesis_ms fin ttl".split()
    with open(archivo,"x",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=campos)
        w.writeheader()
        for ronda in (1,2):
            for caso,pregunta in CASOS:
                a=validar(pedir("estado"))
                inicio=time.monotonic()
                r=pedir("voz",dict(frase=pregunta,modo="humana",destino="navegador",anticipar=False))
                elapsed=round((time.monotonic()-inicio)*1000,2)
                # El gestor publica el evento al cerrar el flujo. Puede retrasarse brevemente.
                for _ in range(10):
                    b=validar(pedir("estado"))
                    ia=fila_ia(a,b)
                    if ia: break
                    time.sleep(.1)
                voz=b.get("voz_turno") or {}
                ok=bool(r.get("audio") and ia and voz.get("estado")=="ok" and voz.get("id")!=(a.get("voz_turno") or {}).get("id"))
                row=dict(version=b["version"],ronda=ronda,caso=caso,estado="ok" if ok else "no valido",http_ms=elapsed)
                if ok:
                    row.update({k:ia.get(k) for k in campos if k in ia})
                    row.update(ia_id=ia["id"],respuesta_ms=voz.get("respuesta_ms"),wav_ms=voz.get("wav_ms"),voz_motor=voz.get("motor"))
                    meta=ia.get("contexto") or {}
                    row.update({k:meta.get(k) for k in ("turnos_base","turnos","ahorro_caracteres")})
                    row.update({k:voz.get(k) for k in ("espera_ms","sintesis_ms")})
                    row["caso"]=caso
                    row["estado"]="recortada" if ia.get("fin")=="length" else "ok"
                w.writerow(row);f.flush()
                print(row,flush=True)
                time.sleep(2)
    return archivo

if __name__=="__main__":
    main()
