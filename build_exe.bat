@echo off
REM Genera dist\DrillTracking.exe, un solo archivo  (requiere Python 3.10+ instalado y en el PATH)
setlocal
cd /d "%~dp0"

if not exist .venv_build (
    echo Creando entorno virtual de compilacion...
    python -m venv .venv_build || goto :error
)
call .venv_build\Scripts\activate.bat || goto :error

python -m pip install --upgrade pip || goto :error
pip install -r requirements.txt pyinstaller || goto :error

echo Compilando...
pyinstaller --noconfirm --clean DrillTracking.spec || goto :error

echo Verificando el paquete (diagnostico)...
pushd dist
start /wait "" DrillTracking.exe --diagnostico
if exist diagnostico.txt type diagnostico.txt
popd

echo.
echo Listo: dist\DrillTracking.exe  (un solo archivo; basta copiar ese .exe)
echo Requiere Microsoft Edge WebView2 Runtime (viene con Windows 10/11 actualizado).
goto :fin

:error
echo.
echo *** La compilacion fallo. Revise los mensajes de arriba. ***
exit /b 1

:fin
endlocal
