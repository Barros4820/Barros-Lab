@echo off
chcp 65001 >nul
setlocal
title Barros-Lab - instalacao
echo.
echo  === Barros-Lab: recolha automatica das estatisticas NBA ===
echo.

where git >nul 2>&1 || (echo  [X] Falta o Git. Instale em https://git-scm.com/download/win e volte a correr este ficheiro. & pause & exit /b 1)
where python >nul 2>&1 || (echo  [X] Falta o Python. Instale em https://www.python.org/downloads/ ^(marque "Add python.exe to PATH"^) e volte a correr. & pause & exit /b 1)

set "DEST=%USERPROFILE%\Barros-Lab"
if not exist "%DEST%\.git" (
  echo  A copiar o repositorio para %DEST% ...
  git clone https://github.com/Barros4820/Barros-Lab.git "%DEST%" || (pause & exit /b 1)
) else (
  echo  Repositorio ja existe em %DEST% - a atualizar...
  git -C "%DEST%" pull --rebase --autostash -q
)

git -C "%DEST%" config user.name "Barros4820"
git -C "%DEST%" config user.email "Barros4820@users.noreply.github.com"

echo  A instalar bibliotecas Python...
python -m pip install --user -q -r "%DEST%\requirements.txt" || (pause & exit /b 1)

echo  A criar as tarefas automaticas (ao ligar, ao acordar e de hora a hora)...
python "%DEST%\scripts\agendar.py" || (pause & exit /b 1)

echo.
echo  Primeira recolha agora (2 a 5 minutos). Se abrir o navegador para entrar no GitHub, aceite.
echo.
python "%DEST%\scripts\local_run.py" --force
echo.
echo  Pronto. Este computador passa a recolher sozinho. Registo: %DEST%\local.log
pause
