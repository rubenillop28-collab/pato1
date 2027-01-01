"""Supervisor. Actualización opt-in, solo fast-forward y con app detenida."""
import os, subprocess, sys, time, tempfile, pathlib, signal
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from verificar_version import ARCHIVOS, verificar_archivos
AUTO = os.getenv("BB8_AUTOUPDATE","0") == "1" and os.getenv("BB8_MOTORES","sim") != "banco"
app = None

def git(*args):
    return subprocess.run(["git",*args],capture_output=True,text=True,timeout=60,check=True).stdout.strip()

def candidato():
    if not AUTO: return None
    try:
        if git("status","--porcelain","--untracked-files=no"): return None
        git("fetch","--quiet","origin","v1.1-alphaOP")
        nuevo = git("rev-parse","origin/v1.1-alphaOP")
        if nuevo==git("rev-parse","HEAD"): return None
        git("merge-base","--is-ancestor","HEAD",nuevo)
        for nombre in ARCHIVOS:
            contenido = git("show",nuevo+":"+nombre)
            if not contenido.strip(): return None
            if nombre.endswith(".py"): compile(contenido,nombre,"exec")
        # No se instalan dependencias ni se cambia el entorno a espaldas del operador.
        if git("diff","HEAD",nuevo,"--","requirements.txt","instalar.sh"): return None
        return nuevo
    except (subprocess.SubprocessError,SyntaxError,OSError) as e:
        print("Actualización aplazada:",e,flush=True)
        return None

def detener():
    if app and app.poll() is None:
        app.terminate()
        try: app.wait(timeout=10)
        except subprocess.TimeoutExpired: app.kill(); app.wait()

def salir(*_):
    detener()
    sys.exit(0)

def main():
    global app
    verificar_archivos()
    signal.signal(signal.SIGTERM,salir)
    signal.signal(signal.SIGINT,salir)
    while True:
        app = subprocess.Popen([sys.executable,"-u","app.py"])
        siguiente=time.monotonic()+60
        while app.poll() is None:
            time.sleep(2)
            if time.monotonic()<siguiente: continue
            siguiente=time.monotonic()+60
            nuevo=candidato()
            if nuevo:
                detener()
                try: git("merge","--ff-only",nuevo)
                except subprocess.SubprocessError as e: print("No se actualizó:",e)
                # También recarga el propio supervisor si cambió.
                os.execv(sys.executable,[sys.executable,*sys.argv])
        time.sleep(5)

if __name__=="__main__": main()
