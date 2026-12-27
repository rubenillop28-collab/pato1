import os, subprocess, sys, time

os.chdir(os.path.dirname(os.path.abspath(__file__)))


def git(*orden):
    return subprocess.run(["git", *orden], capture_output=True, text=True, timeout=60)


def actualizar():
    try:
        if git("fetch", "-q", "origin").returncode:
            return False
        nueva = git("rev-parse", "origin/main").stdout.strip()
        if nueva == git("rev-parse", "HEAD").stdout.strip():
            return False
        compile(git("show", nueva + ":app.py").stdout, "app.py", "exec")
        if git("reset", "--hard", "-q", nueva).returncode:
            return False
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"])
        return True
    except (SyntaxError, subprocess.TimeoutExpired) as e:
        print("No actualizo:", e)
        return False


actualizar()
while True:
    app = subprocess.Popen([sys.executable, "-u", "app.py"])
    ultima = time.time()
    while app.poll() is None:
        time.sleep(5)
        if time.time() - ultima > 60:
            ultima = time.time()
            if actualizar():
                app.terminate()
                app.wait()
    time.sleep(10)
    actualizar()
