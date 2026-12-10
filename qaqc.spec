# -*- mode: python ; coding: utf-8 -*-
# Compilacion:  pyinstaller qaqc.spec --noconfirm   (o ejecutar build_exe.bat)
#
# UN_SOLO_ARCHIVO = True  -> dist/Modulo QAQC.exe (un solo archivo, como antes).
# UN_SOLO_ARCHIVO = False -> dist/Modulo QAQC/Modulo QAQC.exe (carpeta; abre mas
#                            rapido porque no descomprime todo en cada inicio).
UN_SOLO_ARCHIVO = True
NOMBRE = "Modulo QAQC"
ICONO = "Grid.ico"  # si el archivo no existe se usa el icono por defecto

import os

from PyInstaller.utils.hooks import collect_data_files

# Librerias que el entorno suele tener instaladas pero el modulo no usa:
# excluirlas reduce el tamano y el tiempo de inicio.
EXCLUIR = [
    "tkinter", "_tkinter", "IPython", "jupyter", "notebook", "nbformat",
    "scipy", "statsmodels", "sklearn", "numba", "sympy", "pytest",
    # la interfaz es web (pywebview): no se usa ninguna libreria Qt ni GTK
    "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi",
    "matplotlib.backends.backend_qt5agg", "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_tkagg", "matplotlib.backends.backend_webagg",
    "matplotlib.backends.backend_gtk3agg", "matplotlib.backends.backend_wxagg",
    "pandas.io.formats.style", "jinja2", "pyarrow", "tables", "sqlalchemy",
]

a = Analysis(
    ["qaqc.py"],
    pathex=[],
    binaries=[],
    # web/ = interfaz (HTML/CSS/JS). python-docx necesita sus plantillas para el
    # informe Word; include_py_files crea la carpeta docx/parts que usa la ruta
    # "parts/../templates".
    datas=[("web", "web"), ("plantillas", "plantillas"), ("Grid.ico", ".")] + collect_data_files("docx", include_py_files=True)
    + collect_data_files("webview"),
    # pandas carga los motores de Excel de forma dinamica; pywebview elige la
    # plataforma (WebView2 en Windows) tambien de forma dinamica.
    hiddenimports=["python_calamine", "pypdf", "dd_labsec", "dd_labsec_plots", "openpyxl", "xlsxwriter", "matplotlib.backends.backend_agg",
                   "webview", "webview.platforms.edgechromium", "webview.platforms.winforms",
                   "clr_loader", "pythonnet", "proxy_tools", "bottle",
                   "qaqc_plots", "qaqc_informe", "docx",
                   # API de la interfaz, sesiones de cada modulo y motor de perforacion diamantina
                   "app_api", "web_util", "qaqc_licencia", "qaqc_db", "sqlite3", "mina_sesion", "dd_sesion", "qaqc_proyecto",
                   "dd_estado", "dd_calc", "dd_leyes", "dd_params", "dd_densidad", "dd_roundrobin",
                   "dd_plots", "dd_export", "dd_informe", "dd_leyendas",
                   "estilo_graficos", "nuevos_graficos", "dd_configuracion", "dd_consultas", "mina_parametros", "mina_configuracion", "mina_consultas", "dd_plots_clasico", "qaqc_plots_clasico"],
    excludes=EXCLUIR,
    noarchive=False,
)

pyz = PYZ(a.pure)
icono = ICONO if os.path.exists(ICONO) else None

# UPX desactivado: comprimir DLL con UPX suele dañarlas y genera falsos positivos
# de antivirus.
if UN_SOLO_ARCHIVO:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=NOMBRE,
              console=False, upx=False, icon=icono)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NOMBRE,
              console=False, upx=False, icon=icono)
    coll = COLLECT(exe, a.binaries, a.datas, name=NOMBRE, upx=False)
