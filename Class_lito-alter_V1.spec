# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all, copy_metadata

if not os.path.isfile(os.path.join(SPECPATH, 'inter1.ui')):
    raise SystemExit('Falta inter1.ui: copiarlo en la misma carpeta que este .spec')

datas = [('inter1.ui', '.')]
binaries = []
# Los modelos .joblib importan estas librerias al cargarse; PyInstaller no lo detecta solo
hiddenimports = ['openpyxl', 'xlrd']

for pkg in ('xgboost', 'lightgbm', 'sklearn'):
    # Se excluyen los modulos de prueba: 'xgboost.testing' importa pytest/hypothesis y rompe la compilacion
    d, b, h = collect_all(pkg, filter_submodules=lambda name: '.tests' not in name and '.testing' not in name)
    datas += d
    binaries += b
    hiddenimports += h

for dist in ('scikit-learn', 'xgboost', 'lightgbm', 'joblib'):
    datas += copy_metadata(dist)

a = Analysis(
    ['Class_lito-alter_V1.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={'matplotlib': {'backends': ['Qt5Agg']}},
    runtime_hooks=[],
    excludes=['tkinter', 'PyQt6', 'PySide2', 'PySide6', 'IPython', 'pytest', 'hypothesis'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Class_lito-alter_V1',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX puede corromper las DLL de Qt / xgboost
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,      # cambiar a True para ver errores al depurar
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
