"use strict";
/* Nucleo de la interfaz: DOM, llamadas al backend, dialogos, tablas, graficos y estructura de modulo. */
const $ = (s, e = document) => e.querySelector(s);

function h(tag, props, ...hijos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el) { try { el[k] = v; } catch (e) { el.setAttribute(k, v); } }
    else el.setAttribute(k, v);
  }
  for (const c of hijos.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  return el;
}
/* append que ignora null/false (Node.append escribiria el texto 'null') */
const anadir = (el, ...hijos) => { for (const c of hijos.flat(Infinity)) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c))); return el; };
const vaciar = (el) => { while (el.firstChild) el.removeChild(el.firstChild); return el; };

/* ------------------------------------------------------------ backend */
let _api;
function apiLista() {
  if (!_api) _api = new Promise((res) => {
    if (window.pywebview && window.pywebview.api) res(window.pywebview.api);
    else window.addEventListener("pywebviewready", () => res(window.pywebview.api));
  });
  return _api;
}
async function api(nombre, ...args) {
  const a = await apiLista();
  const r = await a[nombre](...args);
  if (!r.ok) { const e = new Error(r.error); e.detalle = r.detalle; throw e; }
  return r.datos;
}
const llamar = (metodo, ...args) => api("llamar", metodo, args);

/* ------------------------------------------------------------ avisos y espera */
function aviso(texto, tipo = "", ms = 5500) {
  const el = h("div", { class: "aviso " + tipo }, texto);
  $("#avisos").append(el);
  if (ms) setTimeout(() => el.remove(), tipo === "error" ? Math.max(ms, 9000) : ms);
  el.onclick = () => el.remove();
}
let _esperas = 0, _capa = null, _temporizador = null;
function esperar(texto) {
  _esperas++;
  if (_esperas === 1) {
    _temporizador = setTimeout(() => {
      _capa = h("div", { class: "ocupado" }, h("div", { class: "caja" }, h("div", { class: "rueda" }), h("div", { id: "txt-espera" }, texto || "Trabajando…")));
      document.body.append(_capa);
    }, 200);
  }
  return () => {
    _esperas--;
    if (_esperas <= 0) { _esperas = 0; clearTimeout(_temporizador); if (_capa) { _capa.remove(); _capa = null; } }
  };
}
/* Ejecuta fn con indicador de espera; los errores se muestran y devuelve undefined. */
async function hacer(texto, fn) {
  const fin = esperar(texto);
  try { return await fn(); }
  catch (e) { aviso(e.message || String(e), "error"); return undefined; }
  finally { fin(); }
}

/* ------------------------------------------------------------ modales */
function abrirModal({ titulo, cuerpo, botones, clase = "medio", cerrable = true }) {
  let resolver;
  const promesa = new Promise((r) => { resolver = r; });
  const fondo = h("div", { class: "fondo" });
  const cerrar = (v) => { fondo.remove(); document.removeEventListener("keydown", tecla); resolver(v); };
  const tecla = (ev) => { if (ev.key === "Escape" && cerrable) cerrar(null); };
  const pie = h("div", { class: "pie" }, (botones || []).map((b) =>
    h("button", { class: b.primario ? "pri" : "", onclick: () => (b.accion ? b.accion(cerrar) : cerrar(b.valor)) }, b.texto)));
  const m = h("div", { class: "modal " + clase },
    h("div", { class: "cab" }, h("h2", null, titulo), cerrable ? h("button", { class: "chico", onclick: () => cerrar(null) }, "✕") : null),
    h("div", { class: "cuerpo" }, cuerpo), botones && botones.length ? pie : null);
  fondo.append(m);
  document.body.append(fondo);
  document.addEventListener("keydown", tecla);
  return { cerrar, promesa, el: m };
}
const confirmar = (titulo, texto, si = "Continuar") =>
  abrirModal({ titulo, cuerpo: h("div", { style: { whiteSpace: "pre-wrap" } }, texto),
    botones: [{ texto: "Cancelar", valor: false }, { texto: si, valor: true, primario: true }] }).promesa.then((v) => !!v);
const informar = (titulo, texto) =>
  abrirModal({ titulo, cuerpo: h("div", { style: { whiteSpace: "pre-wrap" } }, texto), botones: [{ texto: "Aceptar", valor: true, primario: true }] }).promesa;
function pedir(titulo, etiqueta, valor = "", tipo = "text", opciones = null) {
  const campo = opciones
    ? h("select", null, opciones.map((o) => h("option", { value: o, selected: o === valor }, o)))
    : h("input", { type: tipo, value: valor, style: { width: "100%" } });
  const m = abrirModal({ titulo, cuerpo: h("div", null, h("p", null, etiqueta), campo),
    botones: [{ texto: "Cancelar", valor: null }, { texto: "Aceptar", primario: true, accion: (c) => c(campo.value) }] });
  setTimeout(() => campo.focus(), 30);
  campo.addEventListener("keydown", (ev) => { if (ev.key === "Enter") m.cerrar(campo.value); });
  return m.promesa;
}

/* ------------------------------------------------------------ tablas */
/* t: {cols, filas, est, num}. opciones: clase, tenue [filas], onfila(i), menu(i, ev), extra [{titulo, celda(i)}], negrita [filas] */
function tabla(t, o = {}) {
  const extra = o.extra || [];
  const cab = h("tr", null, t.cols.map((c) => h("th", null, c)), extra.map((x) => h("th", null, x.titulo)));
  const cuerpo = (t.filas || []).map((f, i) => {
    const tr = h("tr", { class: (o.tenue && o.tenue.includes(i)) ? "tenue" : "" },
      f.map((x, j) => {
        const e = t.est ? t.est[i][j] : "";
        const td = h("td", { class: ((t.num && t.num[j]) ? "n " : "") + ((e && e[0] !== "#") ? e : "") }, x);
        if (e && e[0] === "#") { td.style.background = e; td.style.color = "#111"; }
        if (o.negrita && (o.negrita.includes(i) || (o.negritaCol0 && j === 0))) td.style.fontWeight = "700";
        return td;
      }),
      extra.map((x) => h("td", null, x.celda(i))));
    if (o.onfila) tr.addEventListener("click", () => { tr.parentNode.querySelectorAll("tr.sel").forEach((r) => r.classList.remove("sel")); tr.classList.add("sel"); o.onfila(i); });
    if (o.menu) tr.addEventListener("contextmenu", (ev) => { ev.preventDefault(); o.menu(i, ev); });
    return tr;
  });
  return h("div", { class: "tabla " + (o.clase || "") }, h("table", null, h("thead", null, cab), h("tbody", null, cuerpo)));
}
const tablaVacia = (texto) => h("p", { class: "nota" }, texto);

function menuContextual(ev, items) {
  document.querySelectorAll(".menu-ctx").forEach((m) => m.remove());
  const m = h("div", { class: "menu-ctx", style: { left: Math.min(ev.clientX, innerWidth - 250) + "px", top: Math.min(ev.clientY, innerHeight - 40 * items.length) + "px" } },
    items.map((it) => it === "-" ? h("hr") : h("a", { onclick: () => { m.remove(); it.accion(); } }, it.texto)));
  document.body.append(m);
  const quitar = () => { m.remove(); document.removeEventListener("click", quitar); };
  setTimeout(() => document.addEventListener("click", quitar), 0);
}

/* ------------------------------------------------------------ graficos */
let _tip;
function imagenInteractiva(f) {
  const img = h("img", { src: f.png, draggable: false });
  const pto = h("div", { class: "pto" });
  const cont = h("div", { class: "visor" }, img, pto);
  const P = f.puntos || { x: [], y: [], t: [] };
  img.addEventListener("mousemove", (ev) => {
    const r = img.getBoundingClientRect(), k = f.w / r.width;
    const x = (ev.clientX - r.left) * k, y = (ev.clientY - r.top) * k;
    let mejor = -1, dm = (13 * k) ** 2;
    for (let i = 0; i < P.x.length; i++) {
      const dx = P.x[i] - x, dy = P.y[i] - y, d = dx * dx + dy * dy;
      if (d < dm) { dm = d; mejor = i; }
    }
    if (mejor < 0) return ocultar();
    pto.style.display = "block"; pto.style.left = P.x[mejor] / k + "px"; pto.style.top = P.y[mejor] / k + "px";
    if (!_tip) { _tip = h("div", { class: "tip" }); document.body.append(_tip); }
    _tip.textContent = P.t[mejor]; _tip.style.display = "block";
    _tip.style.left = Math.min(ev.clientX + 14, innerWidth - 260) + "px"; _tip.style.top = Math.min(ev.clientY + 14, innerHeight - 90) + "px";
  });
  const ocultar = () => { pto.style.display = "none"; if (_tip) _tip.style.display = "none"; };
  img.addEventListener("mouseleave", ocultar);
  return cont;
}

/* Visor con una pestaña por grafico. graficos: [{nombre, png, w, h, puntos}] */
function visorGraficos(titulo, graficos, { avisos = [], pie = [] } = {}) {
  const area = h("div", { class: "imagen-cont" });
  const tabs = h("div", { class: "tabs" });
  const mostrar = (i) => {
    [...tabs.children].forEach((b, j) => b.classList.toggle("sel", i === j));
    vaciar(area).append(imagenInteractiva(graficos[i]));
  };
  graficos.forEach((g, i) => tabs.append(h("button", { onclick: () => mostrar(i) }, g.nombre)));
  const cuerpo = h("div", { style: { display: "flex", flexDirection: "column", height: "78vh" } },
    avisos.map((a) => h("p", { class: "nota" }, "ℹ " + a)), tabs, area);
  const m = abrirModal({ titulo, cuerpo, clase: "ancho", botones: [...pie, { texto: "Cerrar", valor: null, primario: true }] });
  mostrar(0);
  return m;
}

/* ------------------------------------------------------------ tema */
function aplicarTema(tema) { document.documentElement.dataset.tema = tema; }
async function alternarTema() {
  const nuevo = document.documentElement.dataset.tema === "claro" ? "oscuro" : "claro";
  aplicarTema(nuevo);
  try { await api("set_tema", nuevo); } catch (e) { /* preferencia no esencial */ }
  document.querySelectorAll(".btn-tema").forEach((b) => (b.textContent = nuevo === "claro" ? "Tema oscuro" : "Tema claro"));
}
const botonTema = () => h("button", { class: "btn-tema", onclick: alternarTema }, document.documentElement.dataset.tema === "claro" ? "Tema oscuro" : "Tema claro");

/* ------------------------------------------------------------ estructura de modulo */
/* paginas: [{id, nombre, render(cont)}]. Cada visita vuelve a pintar la pagina. */
const Modulo = { paginas: [], actual: 0, cont: null, lateral: null };
function montarModulo({ marca, sub, nombreProyecto, paginas, inicio = 0 }) {
  Modulo.paginas = paginas; Modulo.actual = inicio;
  const lateral = h("div", { class: "lateral" }, h("div", { class: "marca" }, marca, h("small", null, sub)),
    paginas.map((p, i) => h("a", { onclick: () => irA(i) }, p.nombre)));
  const cont = h("div", { class: "pagina" });
  const cab = h("div", { class: "cabecera" },
    h("div", { class: "espacio", html: `<b>${marca}</b> · ` }, nombreProyecto), botonTema(),
    h("button", { onclick: () => window.mostrarInicio() }, "Cambiar proyecto / módulo"));
  vaciar($("#raiz")).append(h("div", { class: "app" }, lateral, h("div", { class: "principal" }, cab, cont)));
  Modulo.cont = cont; Modulo.lateral = lateral;
  return irA(inicio);
}
async function irA(i) {
  Modulo.actual = i;
  [...Modulo.lateral.querySelectorAll("a")].forEach((a, j) => a.classList.toggle("sel", i === j));
  const cont = vaciar(Modulo.cont);
  cont.className = "pagina";
  const fin = esperar("Cargando…");
  try { await Modulo.paginas[i].render(cont); }
  catch (e) { cont.append(h("p", { class: "err" }, "Error: " + e.message)); aviso(e.message, "error"); }
  finally { fin(); }
}
const refrescar = () => irA(Modulo.actual);

/* ------------------------------------------------------------ utilidades */
const selectorDe = (opciones, valor, alCambiar, atributos = {}) =>
  h("select", { ...atributos, onchange: (ev) => alCambiar(ev.target.value) },
    opciones.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return h("option", { value: v, selected: String(v) === String(valor) }, t); }));
const campo = (etiqueta, el) => [h("label", null, etiqueta), el];
const tarjeta = (titulo, ...cont) => h("div", { class: "tarjeta" }, titulo ? h("h2", null, titulo) : null, ...cont);
const nombreArchivo = (r) => (r || "").split(/[\\/]/).pop();
async function abrirRuta(r) { await hacer("", () => api("abrir_ruta", r)); }
