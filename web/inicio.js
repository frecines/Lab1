"use strict";
/* Pantalla de inicio: dos botones (Mina / Perforacion diamantina) y seleccion de proyecto. */
let _inicio = null;

async function mostrarInicio() {
  if (!_inicio) { _inicio = await api("inicio"); aplicarTemaColor(_inicio.tema_color); }
  const raiz = vaciar($("#raiz"));
  raiz.append(h("div", { class: "inicio" }, h("div", { class: "arriba" }, botonAcerca()), h("div", { class: "centro" },
      h("img", { src: "icono.png", alt: "", width: 92, height: 92, style: { display: "block", margin: "0 auto 4px" } }),
      h("h1", null, "Módulo QAQC"),
      h("p", { class: "sub" }, "Elija el tipo de muestras que va a controlar"),
      h("div", { class: "fila", style: { justifyContent: "center", marginTop: "-8px" } }, h("button", { onclick: abrirDesdeBase, title: "Abrir un proyecto con solo su archivo qaqc.db" }, "Abrir un proyecto desde su base de datos (.db)…")),
      h("div", { class: "modos" }, _inicio.modos.map((m) =>
        h("button", { class: "modo", onclick: () => elegirProyecto(m) }, h("b", null, m.titulo), h("small", null, m.subtitulo)))))));
}
window.mostrarInicio = mostrarInicio;

async function abrirDesdeBase() {
  const r = await hacer("", () => api("dialogo_archivos", "db", false));
  if (!r || !r.length) return;
  const info = await hacer("Abriendo la base de datos…", () => api("abrir_base_datos", r[0]));
  if (info) entrarModulo(info);
}

async function elegirProyecto(modo) {
  let proyectos = [], seleccion = -1;
  const txtRaiz = h("input", { value: _inicio.raices[modo.clave], style: { flex: 1 } });
  const lista = h("div", { class: "lista" });
  const detalle = h("div", { class: "nota", style: { minHeight: "38px", margin: "8px 0" } });
  const txtNuevo = h("input", { placeholder: "Nombre del proyecto nuevo (ej. MREDP Setiembre 2026)", style: { flex: 1 } });
  const error = h("div", { class: "err" });
  const btnAbrir = h("button", { class: "pri", disabled: true, onclick: () => abrir(proyectos[seleccion].ruta) }, "Abrir proyecto");

  const btnEliminar = h("button", { disabled: true, title: "Quitar el proyecto seleccionado de la lista (se mueve a _Papelera)", onclick: () => eliminar() }, "Eliminar proyecto…");
  async function listar() {
    const r = await hacer("", () => api("listar_proyectos", modo.clave, txtRaiz.value));
    if (!r) return;
    _inicio.raices[modo.clave] = txtRaiz.value;
    proyectos = r; seleccion = -1; btnAbrir.disabled = true; btnEliminar.disabled = true; vaciar(detalle);
    vaciar(lista);
    if (!r.length) lista.append(h("div", { class: "it nota" }, "No hay proyectos en esta carpeta: escriba un nombre y cree uno."));
    r.forEach((p, i) => lista.append(h("div", { class: "it", onclick: () => elegir(i), ondblclick: () => abrir(p.ruta) },
      h("b", null, p.nombre), h("div", { class: "nota" }, `${p.archivos} archivos · ${p.fecha}`))));
    if (r.length) elegir(0);
  }
  function elegir(i) {
    seleccion = i; btnAbrir.disabled = false; btnEliminar.disabled = false;
    [...lista.children].forEach((c, j) => c.classList.toggle("sel", i === j));
    const p = proyectos[i];
    anadir(vaciar(detalle), p.ruta, h("br"), p.detalle.map(([n, c]) => h("span", { class: "chip" }, `${n}: ${c}`)));
  }
  async function eliminar() {
    const p = proyectos[seleccion];
    if (!p) return;
    if (!await confirmar("Eliminar proyecto", `¿Eliminar el proyecto «${p.nombre}» (${p.archivos} archivos)?\n\nSe quita de la lista y su carpeta se mueve a «_Papelera» dentro de ${txtRaiz.value}; no se borra nada y puede recuperarlo moviendo la carpeta de vuelta.`, "Eliminar")) return;
    const r = await hacer("Moviendo a la papelera…", () => api("eliminar_proyecto", p.ruta));
    if (r) { aviso("Proyecto eliminado. Carpeta en: " + r.destino, "ok", 9000); listar(); }
  }
  async function abrir(ruta) {
    const info = await hacer("Abriendo el proyecto…", () => api("abrir_proyecto", ruta));
    if (info) entrarModulo(info);
  }
  async function crear() {
    error.textContent = "";
    const fin = esperar("Creando el proyecto…");
    try { entrarModulo(await api("crear_proyecto", modo.clave, txtRaiz.value, txtNuevo.value)); }
    catch (e) { error.textContent = e.message; }
    finally { fin(); }
  }
  txtRaiz.addEventListener("change", listar);
  txtNuevo.addEventListener("keydown", (ev) => { if (ev.key === "Enter") crear(); });

  vaciar($("#raiz")).append(h("div", { class: "inicio" }, h("div", { class: "arriba" }, botonAcerca()),
    h("div", { class: "centro" }, h("div", { class: "proy" },
      h("div", { class: "fila" }, h("button", { onclick: mostrarInicio }, "← Volver"), h("h1", { style: { margin: 0 } }, modo.titulo + " — proyectos")),
      h("p", { class: "sub" }, "Todos los archivos del proyecto se copian a su carpeta y la aplicación importa desde ahí; los originales no se modifican."),
      h("div", { class: "fila" }, h("span", null, "Carpeta de proyectos:"), txtRaiz,
        h("button", { onclick: async () => { const c = await hacer("", () => api("dialogo_carpeta")); if (c) { txtRaiz.value = c; listar(); } } }, "Examinar…")),
      lista, detalle,
      h("div", { class: "fila" }, txtNuevo, h("button", { onclick: crear }, "Crear proyecto"), btnAbrir, btnEliminar),
      h("div", { class: "fila" }, h("button", { onclick: abrirDesdeBase, title: "Abrir un proyecto con solo su archivo qaqc.db (por ejemplo en otra PC)" }, "Abrir base de datos (.db)…")), error))));
  listar();
}

function entrarModulo(info) {
  if (info.modo === "mina") return iniciarMina(info);
  return iniciarDiamantina(info);
}

window.addEventListener("DOMContentLoaded", mostrarInicio);
