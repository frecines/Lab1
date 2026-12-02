# -*- coding: utf-8 -*-
"""
Servidor de desarrollo: sirve la carpeta web/ y expone la misma API que pywebview por HTTP,
para probar la interfaz con un navegador (Playwright) sin ventana nativa. Los dialogos de
archivo leen sus respuestas de una cola (POST /_cola).
"""
import json
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from app_api import Api, Ajustes  # noqa: E402

SHIM = """
window.pywebview = {api: new Proxy({}, {get: (_, nombre) => nombre === 'then' ? undefined : async (...args) => {
  const r = await fetch('/api/' + nombre, {method: 'POST', body: JSON.stringify(args)});
  return await r.json();
}})};
window.dispatchEvent(new Event('pywebviewready'));
"""


class DialogosPrueba:
    def __init__(self):
        self.cola = []

    def _sacar(self):
        return self.cola.pop(0) if self.cola else None

    def archivos(self, filtro, multiple):
        r = self._sacar()
        return [r] if isinstance(r, str) else (r or [])

    def carpeta(self):
        return self._sacar() or ""

    def guardar(self, nombre, filtro):
        return self._sacar() or ""


def crear(carpeta_ajustes, puerto=0):
    dialogos = DialogosPrueba()
    api = Api(dialogos, Ajustes(os.path.join(carpeta_ajustes, "ajustes.json")))
    web = os.path.join(RAIZ, "web")

    class Manejador(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=web, **k)

        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                html = open(os.path.join(web, "index.html"), encoding="utf-8").read()
                html = html.replace('<script src="nucleo.js">', f"<script>{SHIM}</script>\n<script src=\"nucleo.js\">")
                datos = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)
            else:
                super().do_GET()

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            cuerpo = json.loads(self.rfile.read(n) or b"[]")
            if self.path == "/_cola":
                dialogos.cola.extend(cuerpo)
                salida = {"ok": True}
            else:
                nombre = self.path.rsplit("/", 1)[-1]
                salida = getattr(api, nombre)(*cuerpo)
            datos = json.dumps(salida).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, api


if __name__ == "__main__":
    import tempfile
    s, _ = crear(tempfile.mkdtemp(), int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
    print("http://127.0.0.1:%d/" % s.server_address[1])
    threading.Event().wait()
