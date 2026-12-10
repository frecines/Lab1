# -*- mode: python ; coding: utf-8 -*-
# Compilar (en Windows):   pyinstaller --noconfirm DrillTracking.spec     (o ejecutar build_exe.bat)
# Resultado (ONEFILE = True):   dist\DrillTracking.exe   (un solo archivo)
# Si prefiere carpeta (_internal), ponga ONEFILE = False: arranca más rápido y los antivirus lo marcan menos.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ONEFILE = True     # True = un solo DrillTracking.exe · False = carpeta con _internal (arranque más rápido)

datos = [('interfaz_web', 'interfaz_web')]                 # index.html, logo.png, ico.ico
datos += collect_data_files('matplotlib')                  # incluye backends/web_backend (gráficos WebAgg)
datos += collect_data_files('docx')                        # plantilla por defecto de python-docx
datos += collect_data_files('webview')                     # js y recursos de pywebview

ocultos = [
    'matplotlib.backends.backend_webagg', 'matplotlib.backends.backend_webagg_core', 'matplotlib.backends.backend_agg',
    'tornado.websocket', 'tornado.platform.asyncio', 'tornado.web', 'tornado.ioloop',
    'webview.platforms.edgechromium', 'webview.platforms.winforms', 'clr_loader', 'pythonnet',
    'scipy.interpolate',
]
ocultos += collect_submodules('ezdxf')
ocultos += collect_submodules('mplcursors')

# La interfaz ya no usa Qt/Tk: se excluyen para no inflar el paquete si están instalados en el entorno.
excluidos = ['PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'qtpy', 'gi', 'tkinter', 'IPython', 'pytest']

a = Analysis(
    ['DrillTracking.py'],
    pathex=[],
    binaries=[],
    datas=datos,
    hiddenimports=ocultos,
    hookspath=[],
    runtime_hooks=[],
    excludes=excluidos,
    noarchive=False,
)
pyz = PYZ(a.pure)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='DrillTracking', debug=False, strip=False, upx=False,
              console=False, icon='interfaz_web/ico.ico', runtime_tmpdir=None)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='DrillTracking', debug=False, strip=False, upx=False,
              console=False, icon='interfaz_web/ico.ico')
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='DrillTracking')
