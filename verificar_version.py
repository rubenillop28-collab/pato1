"""Verificación local de una entrega completa, sin cámara, voz ni motores."""
from pathlib import Path
import sys
import unittest

VERSION = "2.6"
BASE = Path(__file__).resolve().parent
ARCHIVOS = (
    "vision26.py","laboratorio.py","ensayo_ab.sh","test_v26.py","medir_v26.py","ESTUDIO.md",
    "control25.py","medir_v25.py","test_v25.py",
    "medir_v24.py","test_v24.py",
    "margen23.py","medir_v23.py","test_v23.py",
    "medir_v22.py","test_v22.py",
    "residencia21.py","medir_v21.py","comparar_v21.py","test_v21.py",
    "panel.html","memoria_v2.py","oido_v2.py","medir_v20.py","test_v20.py",
    "flujo_web.py", "medir_v13.py", "test_v13.py",
    "medir_v12.py", "test_v12.py", "seleccion.py",
    "rendimiento.py","test_v11.py","medir_v11.py",
    "cerebro.py","percepcion.py","test_alpha.py","desplegar_alpha.sh","evaluar_alpha.py",
    "app.py", "arranque.py", "nucleo.py", "seguridad.py", "adaptativo.py",
    "contexto.py", "inferencia.py", "telemetria.py", "monitor.py", "medir.py",
    "comparar_motores.py", "preparar_motor.sh", "activar_servicio.sh",
    "instalar.sh", "requirements.txt", "config.env.example", "README.md",
    "ESTADO_PROYECTO.md", "dialogo.py", "test_v09.py", "evaluar_dialogo.py", "verificar_version.py",
    "test_nucleo.py", "test_adaptativo.py", "test_monitor.py", "test_v04.py",
    "test_v05.py", "test_v06.py", "test_v07.py", "test_v08.py", "PRUEBAS.txt", "gitignore.example", "voz_progresiva.py", "test_v010.py","audio_panel.py","test_v011.py","piper_rapido.py","test_rapido.py","medir_500ms.py",
)
PRUEBAS_MINIMAS = 321

def problemas(base=BASE):
    base = Path(base)
    errores = []
    for nombre in ARCHIVOS:
        ruta = base / nombre
        try:
            if not ruta.is_file():
                errores.append(f"Falta {nombre}")
                continue
            contenido = ruta.read_bytes()
            if not contenido.strip():
                errores.append(f"Archivo vacío: {nombre}")
                continue
            if nombre.endswith(".py"):
                compile(contenido, str(ruta), "exec")
        except (OSError, SyntaxError, ValueError) as exc:
            errores.append(f"{nombre}: {exc}")
    return errores

def verificar_archivos(base=BASE):
    errores = problemas(base)
    if errores:
        raise SystemExit("BB-8: entrega incompleta o inválida. No iniciar.\n"
                         + "\n".join(errores) + "\nSube el ZIP completo a la raíz del repositorio.")

def ejecutar_pruebas(base=BASE, minimo=PRUEBAS_MINIMAS):
    verificar_archivos(base)
    suite = unittest.TestLoader().discover(str(base))
    cantidad = suite.countTestCases()
    if cantidad < minimo:
        print(f"Entrega incompleta: descubrí {cantidad} pruebas; mínimo {minimo}.", file=sys.stderr)
        return 1
    resultado = unittest.TextTestRunner(verbosity=2).run(suite)
    if not resultado.wasSuccessful() or resultado.skipped:
        print("No iniciar: hay pruebas fallidas u omitidas.", file=sys.stderr)
        return 1
    print(f"BB-8 v{VERSION}: archivos completos y {resultado.testsRun} pruebas correctas.")
    return 0

if __name__ == "__main__":
    sys.exit(ejecutar_pruebas())
