"""Agenda a recolha automática neste computador (Mac ou Windows): ao ligar, ao acordar da suspensão e de hora a hora, ao minuto 8.

Correr uma vez em cada computador: python scripts/agendar.py
O minuto 8 fica longe das recolhas do GitHub (:00, :15, :30, :45). Não recolhe nada por si: o local_run.py decide se é preciso.
"""
import os, plistlib, subprocess, sys, tempfile
from xml.sax.saxutils import escape

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUN = os.path.join(ROOT, "scripts", "local_run.py")
LABEL = "com.barroslab.stats"


def plist(py):
    # StartCalendarInterval e não StartInterval: se o Mac estava suspenso à hora marcada, o launchd corre ao acordar
    return plistlib.dumps({"Label": LABEL, "ProgramArguments": [py, RUN], "RunAtLoad": True, "StartCalendarInterval": {"Minute": 8},
                           "StandardOutPath": "/tmp/barroslab.out", "StandardErrorPath": "/tmp/barroslab.err"})


def mac():
    f = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
    alvo = f"gui/{os.getuid()}"
    st = subprocess.run(["launchctl", "print", f"{alvo}/{LABEL}"], capture_output=True, text=True).stdout
    if "\tstate = running" in st:
        sys.exit("Há uma recolha a correr neste momento. Espere que acabe e volte a correr.")
    py = sys.executable
    if os.path.exists(f):  # mantém o Python que já estava a funcionar
        with open(f, "rb") as h:
            py = plistlib.load(h)["ProgramArguments"][0]
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "wb") as h:
        h.write(plist(py))
    subprocess.run(["launchctl", "bootout", f"{alvo}/{LABEL}"], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", alvo, f], capture_output=True, text=True)
    if r.returncode:
        sys.exit("Não foi possível agendar: " + r.stderr.strip())


def xml(py):
    acordar = ("<QueryList><Query Id=\"0\" Path=\"System\"><Select Path=\"System\">*[System[Provider[@Name='Microsoft-Windows-Power-Troubleshooter']"
               " and EventID=1]]</Select></Query></QueryList>")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <TimeTrigger><Repetition><Interval>PT1H</Interval></Repetition><StartBoundary>2027-01-01T00:08:00</StartBoundary><Enabled>true</Enabled></TimeTrigger>
    <EventTrigger><Enabled>true</Enabled><Subscription>{escape(acordar)}</Subscription></EventTrigger>
  </Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT3H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(py)}</Command><Arguments>{escape(f'"{RUN}"')}</Arguments></Exec></Actions>
</Task>
"""


def windows():
    py = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")  # sem janela
    py = py if os.path.exists(py) else sys.executable
    # ao iniciar sessão: pasta de Arranque (um gatilho de início de sessão na tarefa pediria administrador)
    arranque = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup", "Barros-Lab.bat")
    with open(arranque, "w", encoding="mbcs") as h:
        h.write(f'@start "" "{py}" "{RUN}"\n')
    fd, f = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        with open(f, "w", encoding="utf-16") as h:
            h.write(xml(py))
        r = subprocess.run(["schtasks", "/Create", "/F", "/TN", "Barros-Lab", "/XML", f], capture_output=True, text=True)
    finally:
        os.remove(f)
    if r.returncode:  # a tarefa antiga, se existir, fica como estava
        sys.exit("Não foi possível agendar: " + (r.stderr or r.stdout).strip())


if __name__ == "__main__":
    if sys.platform == "darwin":
        mac()
    elif os.name == "nt":
        windows()
    else:
        sys.exit("Só para Mac e Windows.")
    print("Pronto: este computador recolhe ao ligar, ao acordar e de hora a hora.")
