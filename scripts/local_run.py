"""Recolha automática no computador (Windows ou Mac).

Corre ao iniciar sessão, ao acordar da suspensão e de hora a hora (scripts/agendar.py). Decide sozinho se deve recolher:
  - recolhe se ainda não houve recolha hoje (hora de Lisboa);
  - recolhe outra vez depois das 7h (jogos da noite acabados), das 11h e das 14h, se a última foi antes dessa hora
    (o tracking do NBA.com costuma ficar completo entre o fim da manhã e a tarde);
  - caso contrário, não faz nada.
Use --force para recolher sempre.
"""
import json, os, platform, socket, subprocess, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATS = os.path.join(ROOT, "data", "stats.json")
LOG = os.path.join(ROOT, "local.log")
LIS = ZoneInfo("Europe/Lisbon")
CUTOFFS = (7, 11, 14)  # horas de Lisboa: volta a recolher depois de cada uma, se ainda não o fez


def log(msg):
    line = f"{datetime.now(LIS):%Y-%m-%d %H:%M} {msg}"
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# no Windows a tarefa corre com pythonw (sem consola), por isso cada git/python filho abria uma janela de cmd.
# CREATE_NO_WINDOW (0x08000000) faz os subprocessos correrem escondidos.
NOWIN = {"creationflags": 0x08000000} if os.name == "nt" else {}


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, **NOWIN)


def last_update():
    try:
        with open(STATS, encoding="utf-8") as f:
            return datetime.fromisoformat(json.load(f)["updated"]).astimezone(LIS)
    except Exception:  # noqa: BLE001
        return None


def lines_backup():
    """Reserva: se houver chave da SharpAPI neste PC (.sharpapi_key) e as linhas tiverem mais de 40 min, recolhe-as."""
    kf = os.path.join(ROOT, ".sharpapi_key")
    if not os.path.exists(kf):
        return
    try:
        with open(os.path.join(ROOT, "data", "lines.json"), encoding="utf-8") as f:
            up = datetime.fromisoformat(json.load(f)["updated"])
        if (datetime.now(up.tzinfo) - up).total_seconds() < 40 * 60:
            return
    except Exception:  # noqa: BLE001
        pass
    with open(kf, encoding="utf-8") as f:
        key = f.read().strip()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fetch_lines.py")], capture_output=True, text=True,
                       env={**os.environ, "SHARPAPI_KEY": key}, **NOWIN)
    log("Linhas: " + (r.stdout or r.stderr).strip()[-200:])


def needed(now):
    u = last_update()
    if u is None or u.date() < now.date():
        return True
    return any(u.hour < c <= now.hour for c in CUTOFFS)


def rede(limite=180):
    """Ao acordar, a internet demora a voltar: espera até 3 min."""
    fim = time.time() + limite
    while True:
        try:
            socket.create_connection(("github.com", 443), timeout=5).close()
            return True
        except OSError:
            if time.time() >= fim:
                return False
            time.sleep(5)


def locked():
    """Evita duas recolhas ao mesmo tempo no mesmo computador."""
    lock = os.path.join(ROOT, ".git", "barroslab.lock")
    try:
        if time.time() - os.path.getmtime(lock) < 20 * 60:
            return True
    except OSError:
        pass
    open(lock, "w").close()
    return False


def main():
    if locked():
        return
    try:
        run()
    finally:
        try:
            os.remove(os.path.join(ROOT, ".git", "barroslab.lock"))
        except OSError:
            pass


def run():
    force = "--force" in sys.argv
    if not rede():
        log("Sem internet: fica para a próxima hora.")
        return
    now = datetime.now(LIS)
    r = git("pull", "--rebase", "--autostash", "-q")
    if r.returncode:
        log("git pull falhou: " + r.stderr.strip()[:300])
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fetch_injuries.py")], capture_output=True, text=True, **NOWIN)
    lines_backup()
    try:  # cincos iniciais: só se o GitHub não os tiver conseguido recolher
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fetch_cincos.py"), "--reserva"], capture_output=True, text=True, timeout=60, **NOWIN)
    except subprocess.TimeoutExpired:
        pass
    cincos = ["data/cincos"] if os.path.isdir(os.path.join(ROOT, "data", "cincos")) else []
    if not force and not needed(now):
        git("add", "data/injuries.json", "data/lines.json", "data/history.json", *cincos)
        if git("diff", "--cached", "--quiet").returncode:
            git("commit", "-q", "-m", f"lesoes {now:%H:%M}")
            for _ in range(3):
                if git("push", "-q").returncode == 0:
                    break
                git("pull", "--rebase", "-q")
        return
    log("A recolher estatísticas…")
    try:  # limite de 45 min: se o computador adormecer a meio, a recolha não fica presa para sempre
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fetch_stats.py")], capture_output=True, text=True,
                           timeout=45 * 60, **NOWIN)
    except subprocess.TimeoutExpired:
        log("Recolha interrompida (passou de 45 min, provavelmente o computador adormeceu). Repete na próxima hora.")
        return
    if r.returncode:
        log("Recolha falhou: " + (r.stderr or r.stdout).strip()[-400:])
        return
    for line in r.stderr.splitlines():
        if "Aviso" in line:
            log(line.strip()[:300])
    rt = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "titulares.py")], capture_output=True, text=True, **NOWIN)
    if rt.returncode:  # não é crítico: fica a lista anterior
        log("Titulares falharam (continuo): " + (rt.stderr or rt.stdout).strip()[-300:])
    log("A recolher rotações…")
    try:  # não é crítico: se falhar, segue na mesma
        rr = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fetch_rotations.py")], capture_output=True, text=True,
                            timeout=30 * 60, **NOWIN)
        if rr.returncode:
            log("Rotações falharam (continuo): " + (rr.stderr or rr.stdout).strip()[-300:])
    except subprocess.TimeoutExpired:
        log("Rotações interrompidas (passou de 30 min).")
    git("add", *[f for f in ("data/stats.json", "data/league.json", "data/pbp_assists.json", "data/zones_all.json", "data/shots_raw.json", "data/pbp_stints.json", "data/titulares.json", "data/onoff", "data/pbp_diag.json", "data/potast.json", "data/tipos.json", "data/rebch.json", "data/rotations.json", "data/injuries.json", "data/lines.json", "data/history.json")
                 if os.path.exists(os.path.join(ROOT, f))], *cincos)
    if git("diff", "--cached", "--quiet").returncode == 0:
        log("Sem alterações.")
        return
    git("commit", "-q", "-m", f"estatisticas {now:%Y-%m-%d %H:%M} ({'mac' if sys.platform == 'darwin' else 'pc' if os.name == 'nt' else 'linux'})")
    for _ in range(3):
        if git("push", "-q").returncode == 0:
            log("OK: estatísticas enviadas para o GitHub.")
            return
        if git("pull", "--rebase", "-q", "-X", "theirs").returncode:
            git("rebase", "--abort")
        time.sleep(5)
    log("git push falhou — verifique o login do GitHub neste computador.")


if __name__ == "__main__":
    main()
