#!/bin/bash
# Barros-Lab: recolha automática das estatísticas NBA (Mac). Duplo clique para instalar.
set -e
echo; echo " === Barros-Lab: recolha automática das estatísticas NBA ==="; echo

if ! git --version >/dev/null 2>&1; then
  echo " [X] Falta o Git. Vai abrir a instalação das ferramentas da Apple: aceite e volte a correr este ficheiro."
  xcode-select --install || true; read -n1 -p " Enter para sair"; exit 1
fi
PY=""
for c in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  echo " [X] Falta o Python 3.10 ou mais recente. Instale em https://www.python.org/downloads/ e volte a correr."; open https://www.python.org/downloads/; read -n1 -p " Enter para sair"; exit 1
fi

DEST="$HOME/Barros-Lab"
if [ ! -d "$DEST/.git" ]; then
  echo " A copiar o repositório para $DEST ..."; git clone https://github.com/Barros4820/Barros-Lab.git "$DEST"
else
  echo " Repositório já existe — a atualizar..."; git -C "$DEST" pull --rebase --autostash -q
fi
git -C "$DEST" config user.name "Barros4820"
git -C "$DEST" config user.email "Barros4820@users.noreply.github.com"

echo " A instalar bibliotecas Python..."
"$PY" -m pip install --user -q -r "$DEST/requirements.txt" 2>/dev/null || "$PY" -m pip install --user -q --break-system-packages -r "$DEST/requirements.txt"

# Login no GitHub (uma vez): token guardado no Porta-chaves do Mac.
git config --global credential.helper osxkeychain
if ! printf "protocol=https\nhost=github.com\n\n" | git credential-osxkeychain get 2>/dev/null | grep -q password; then
  echo
  echo " Falta o acesso ao GitHub. Crie um token em:"
  echo "   https://github.com/settings/personal-access-tokens/new"
  echo "   Repository access: Only select repositories → Barros-Lab"
  echo "   Permissions → Contents: Read and write → Generate token"
  open "https://github.com/settings/personal-access-tokens/new" || true
  read -s -p " Cole aqui o token (não aparece no ecrã) e Enter: " TOKEN; echo
  printf "protocol=https\nhost=github.com\nusername=Barros4820\npassword=%s\n\n" "$TOKEN" | git credential-osxkeychain store
fi

PLIST="$HOME/Library/LaunchAgents/com.barroslab.stats.plist"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.barroslab.stats</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$DEST/scripts/local_run.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>3600</integer>
  <key>StandardOutPath</key><string>/tmp/barroslab.out</string>
  <key>StandardErrorPath</key><string>/tmp/barroslab.err</string>
</dict></plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"

echo; echo " Primeira recolha agora (2 a 5 minutos)..."; echo
"$PY" "$DEST/scripts/local_run.py" --force || true
echo; echo " Pronto. Este Mac passa a recolher sozinho (ao iniciar sessão e de hora a hora)."
echo " Registo: $DEST/local.log"; read -n1 -p " Enter para fechar"
