@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalando canvasconnector
echo.
echo  ===============================================
echo    Instalando canvasconnector
echo  ===============================================
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopython
%PY% --version >nul 2>nul || goto nopython

if not exist ".venv\Scripts\python.exe" (
  echo  [1/4] Preparando el entorno...
  %PY% -m venv .venv || goto error
) else (
  echo  [1/4] El entorno ya existe.
)

echo  [2/4] Instalando lo necesario. Puede tardar un par de minutos...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto error

if not exist ".env" copy ".env.example" ".env" >nul

echo  [3/4] Conectando con Claude Code...
".venv\Scripts\python.exe" instalar.py || goto error

echo.
echo  [4/4] Ultimo paso: pega tu token de Canvas.
echo        Se abrira el Bloc de notas. Rellena las dos lineas,
echo        guarda con Ctrl+G (o Ctrl+S) y cierra la ventana.
echo.
pause
notepad ".env"

echo.
echo  ===============================================
echo    Listo. Reinicia Claude Code y escribele:
echo    /canvas-entregas que tengo pendiente?
echo  ===============================================
echo.
pause
exit /b 0

:nopython
echo  No encuentro Python en este ordenador.
echo  Descargalo de https://www.python.org/downloads/
echo  y, al instalarlo, marca la casilla "Add python.exe to PATH".
echo  Despues vuelve a hacer doble clic en instalar.bat.
echo.
pause
exit /b 1

:error
echo.
echo  Algo ha fallado. Copia el mensaje de arriba y pegaselo a Claude
echo  para que te ayude, o abre un "issue" en GitHub.
echo.
pause
exit /b 1
