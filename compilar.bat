@echo off
REM ==========================================================================
REM  Compila ClasificacionGeologica.exe en un entorno virtual LIMPIO.
REM  No usar Anaconda: sus DLL (MKL, libiomp5md, vcomp140...) se mezclan con las
REM  de xgboost/lightgbm dentro del .exe y provocan "access violation".
REM  Requisito: Python 3.12 de 64 bits instalado desde https://www.python.org
REM  Si existe la carpeta 'paquetes' junto a este archivo, instala desde ahi sin internet.
REM  Ejecutar desde una ventana CMD normal (no "Anaconda Prompt"),
REM  en la carpeta donde estan Class_lito-alter_V1.py, inter1.ui y requirements.txt
REM ==========================================================================
setlocal
cd /d "%~dp0"

if defined CONDA_PREFIX (
    echo ERROR: hay un entorno de Anaconda activo ^(%CONDA_PREFIX%^).
    echo Abra una ventana CMD normal ^(no Anaconda Prompt^) y vuelva a ejecutar este archivo.
    exit /b 1
)

set PY=py -3.12
%PY% --version || (echo ERROR: no se encontro Python 3.12 de python.org & exit /b 1)

if exist venv_build rmdir /s /q venv_build
%PY% -m venv venv_build || goto :error
call venv_build\Scripts\activate.bat
if exist paquetes (
    echo Instalando SIN internet desde la carpeta paquetes...
    python -m pip install --no-index --find-links paquetes -r requirements.txt || goto :error
) else (
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt || goto :error
)

if exist build rmdir /s /q build
if exist dist\ClasificacionGeologica rmdir /s /q dist\ClasificacionGeologica

pyinstaller --noconfirm --clean --windowed --name ClasificacionGeologica ^
  --add-data "inter1.ui;." ^
  --collect-all xgboost --collect-all lightgbm --collect-submodules sklearn ^
  Class_lito-alter_V1.py || goto :error

echo.
echo Listo: dist\ClasificacionGeologica\ClasificacionGeologica.exe
echo Copie la carpeta dist\ClasificacionGeologica completa (no solo el .exe).
exit /b 0

:error
echo.
echo ERROR durante la compilacion. Revise los mensajes anteriores.
exit /b 1
