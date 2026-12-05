# -*- coding: utf-8 -*-
"""
Modulo QAQC: control de calidad de muestras para operacion mina (blastholes) y
perforacion diamantina. Interfaz web (HTML/CSS/JS) dentro de una ventana nativa con
pywebview; los calculos y graficos los hace Python (pandas + matplotlib).

Uso:  python qaqc.py          (QAQC_DEBUG=1 habilita las herramientas del navegador)

@author: Felix Recines Trinidad
"""
import os
import pathlib
import sys

# En el .exe sin consola (--windowed) sys.stdout/stderr son None y cualquier
# print o traceback haria fallar la aplicacion.
for _flujo in ("stdout", "stderr"):
    if getattr(sys, _flujo) is None:
        setattr(sys, _flujo, open(os.devnull, "w"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")  # los graficos se generan como imagen; no hay ventanas de matplotlib

import qaqc_licencia  # noqa: E402


def ruta_recurso(nombre):
    """Ruta junto a este archivo (funciona aunque se ejecute desde otra carpeta
    o empaquetado con PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nombre)


def _mensaje(titulo, texto):
    """Mensaje simple sin depender de la interfaz web (licencia, WebView2 ausente)."""
    try:
        if sys.platform.startswith("win"):
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, texto, titulo, 0x10)
            return
    except Exception:  # noqa: BLE001
        pass
    print(f"{titulo}: {texto}", file=sys.stderr)


def main():
    if qaqc_licencia.vencida():
        _mensaje("Error", "Falta algunos componentes")
        return 1
    import webview
    from app_api import Api, DialogosNativos
    import web_util

    dialogos = DialogosNativos()
    api = Api(dialogos)
    # La pagina se abre como archivo (file://) y no por el servidor interno de pywebview: ese servidor usa un
    # puerto fijo y conserva su carpeta raiz mientras viva el proceso (p. ej. al ejecutar de nuevo desde Spyder),
    # lo que producia "404 Not Found" en /web/index.html.
    pagina = pathlib.Path(ruta_recurso(os.path.join("web", "index.html"))).resolve()
    if not pagina.exists():
        _mensaje("Error", f"No se encontró la interfaz ({pagina}). Verifique que la carpeta «web» esté junto a qaqc.py.")
        return 1
    ventana = webview.create_window(
        "Módulo QAQC", url=pagina.as_uri(), js_api=api,
        width=1360, height=860, min_size=(1100, 700), text_select=True, background_color="#F3F4F6")
    dialogos.ventana = ventana
    icono = ruta_recurso("Grid.ico")
    try:
        webview.start(debug=bool(os.environ.get("QAQC_DEBUG")), private_mode=False, http_server=False,
                      storage_path=os.path.join(web_util.carpeta_usuario(), "webview"),
                      icon=icono if os.path.exists(icono) else None)
    except Exception as e:  # noqa: BLE001 - normalmente falta WebView2 en Windows
        _mensaje("No se pudo abrir la interfaz",
                 f"{e}\n\nEn Windows se necesita Microsoft Edge WebView2 Runtime "
                 "(https://developer.microsoft.com/microsoft-edge/webview2/).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
