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
function imagenInteractiva(f, alCelda, alZoom) {
  const img = h("img", { src: f.png, draggable: false });
  const pto = h("div", { class: "pto" });
  const cont = h("div", { class: "visor" }, img, pto);
  const celdaEn = (ev) => {            // zonas con clic (matrices): coordenadas de la imagen
    if (!f.celdas || !alCelda) return null;
    const r = img.getBoundingClientRect(), k = f.w / r.width, x = (ev.clientX - r.left) * k, y = (ev.clientY - r.top) * k;
    return f.celdas.find((c) => x >= c.x0 && x <= c.x1 && y >= c.y0 && y <= c.y1) || null;
  };
  if (f.celdas && alCelda) {
    img.addEventListener("click", (ev) => { const c = celdaEn(ev); if (c) alCelda(c.d); });
    img.addEventListener("mousemove", (ev) => { img.style.cursor = celdaEn(ev) ? "pointer" : ""; });
  }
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
  /* Zoom: arrastre un rectangulo sobre el grafico (convierte pixeles a datos con los limites del eje) */
  if (f.ejes && alZoom && !f.celdas) {
    const caja = h("div", { class: "zoombox" });
    cont.append(caja);
    img.style.cursor = "crosshair";
    let ini = null;
    const pos = (ev) => { const r = img.getBoundingClientRect(); return { x: Math.min(Math.max(ev.clientX - r.left, 0), r.width), y: Math.min(Math.max(ev.clientY - r.top, 0), r.height), r }; };
    const aDato = (px, py) => {
      const e = f.ejes, fx = (px - e.x0) / (e.x1 - e.x0), fy = (e.y1 - py) / (e.y1 - e.y0);
      const lerp = (a, b, t, lg) => (lg ? Math.pow(10, Math.log10(a) + (Math.log10(b) - Math.log10(a)) * t) : a + (b - a) * t);
      return [lerp(e.xlim[0], e.xlim[1], fx, e.xlog), lerp(e.ylim[0], e.ylim[1], fy, e.ylog)];
    };
    img.addEventListener("mousedown", (ev) => { if (ev.button !== 0) return; ev.preventDefault(); ini = pos(ev); });
    document.addEventListener("mousemove", (ev) => {
      if (!ini) return;
      const p = pos(ev), x = Math.min(ini.x, p.x), y = Math.min(ini.y, p.y);
      const off = img.offsetLeft, offT = img.offsetTop;
      Object.assign(caja.style, { display: "block", left: off + x + "px", top: offT + y + "px", width: Math.abs(p.x - ini.x) + "px", height: Math.abs(p.y - ini.y) + "px" });
    });
    document.addEventListener("mouseup", (ev) => {
      if (!ini) return;
      const a = ini, b = pos(ev); ini = null; caja.style.display = "none";
      if (Math.abs(b.x - a.x) < 10 || Math.abs(b.y - a.y) < 10) return;
      const k = f.w / a.r.width;
      const p1 = aDato(a.x * k, a.y * k), p2 = aDato(b.x * k, b.y * k);
      alZoom({ xlim: [Math.min(p1[0], p2[0]), Math.max(p1[0], p2[0])], ylim: [Math.min(p1[1], p2[1]), Math.max(p1[1], p2[1])] });
    });
  }
  return cont;
}

/* Cuadro «Qué muestra / cómo se genera» bajo un grafico (e = {muestra, genera} o null) */
function explicacionGrafico(e) {
  if (!e) return h("div");
  return h("details", { class: "explica", open: true }, h("summary", null, "ℹ Qué muestra este gráfico y cómo se genera"),
    h("p", null, h("b", null, "Qué muestra: "), e.muestra), h("p", null, h("b", null, "Cómo se genera: "), e.genera));
}

/* Visor con una pestaña por grafico. graficos: [{nombre, png, w, h, puntos}] */
function visorGraficos(titulo, graficos, { avisos = [], pie = [], explicacion = null, redibujar = null } = {}) {
  const area = h("div", { class: "imagen-cont" });
  const tabs = h("div", { class: "tabs" });
  const vista = { xlim: null, ylim: null, batch: !!window._vistaBatch };
  let actual = 0;
  const mostrar = async (i, reiniciar = true) => {
    actual = i;
    if (reiniciar) vista.xlim = vista.ylim = null;
    [...tabs.children].forEach((b, j) => b.classList.toggle("sel", i === j));
    if (!redibujar) return vaciar(area).append(imagenInteractiva(graficos[i]));
    let g = graficos[i];
    if (vista.xlim || vista.ylim || vista.batch) { g = await hacer("Dibujando…", () => redibujar(i, vista)); if (!g) return; }
    window._vistaBatch = vista.batch;
    vaciar(area).append(visorAvanzado(g, vista, () => mostrar(actual, false), null, "reporte de laboratorio"));
  };
  graficos.forEach((g, i) => tabs.append(h("button", { onclick: () => mostrar(i) }, g.nombre)));
  const cuerpo = h("div", { style: { display: "flex", flexDirection: "column", height: "78vh" } },
    avisos.map((a) => h("p", { class: "nota" }, "ℹ " + a)), tabs, area, explicacionGrafico(explicacion));
  const m = abrirModal({ titulo, cuerpo, clase: "ancho", botones: [...pie, { texto: "Cerrar", valor: null, primario: true }] });
  mostrar(0);
  return m;
}

/* ------------------------------------------------------------ acerca de */
function acercaDe() {
  abrirModal({ titulo: "Acerca de", clase: "medio",
    cuerpo: h("div", { style: { textAlign: "center", lineHeight: "1.7" } },
      h("img", { src: "icono.png", alt: "Módulo QAQC", width: 104, height: 104, style: { display: "block", margin: "0 auto" } }),
      h("h1", { style: { margin: "6px 0 2px" } }, "Módulo QAQC"),
      h("p", { class: "sub", style: { margin: 0 } }, "Control de calidad de muestras: operación mina y perforación diamantina"),
      h("p", { style: { marginTop: "18px", fontSize: "16px" } }, "Desarrollado por ", h("b", null, "Felix Recines Trinidad"))),
    botones: [{ texto: "Cerrar", valor: null, primario: true }] });
}
const botonAcerca = (conAcerca = true) => h("div", { class: "botones-cab" },
  h("button", { onclick: abrirEstilo, title: "Tamaño de puntos y textos, sombreado y códigos de los gráficos" }, "Estilo de gráficos"),
  conAcerca ? h("button", { onclick: acercaDe, title: "Acerca de" }, "Acerca de") : null);       // dentro de un modulo, el logo abre «Acerca de»

/* ------------------------------------------------------------ colores de la interfaz (temas del kit) */
const TEMAS_COLOR = [["base", "Azul (predeterminado)"], ["esmeralda", "Esmeralda"], ["grafito", "Grafito"], ["burdeos", "Burdeos"]];
function aplicarTemaColor(nombre) {
  const enlace = document.getElementById("tema-kit");
  if (enlace) enlace.href = `temas/tema-${TEMAS_COLOR.some(([k]) => k === nombre) ? nombre : "base"}.css`;
}

/* ------------------------------------------------------------ estilo de gráficos */
const AJUSTES_ESTILO = [
  { k: "escala_puntos", t: "Tamaño de los puntos", paso: 0.1, u: "×" },
  { k: "escala_texto", t: "Tamaño de los textos", paso: 0.05, u: "×" },
  { k: "escala_lineas", t: "Grosor de las líneas", paso: 0.1, u: "×" },
  { k: "intensidad_sombreado", t: "Intensidad del sombreado", paso: 5, u: "%", pasoEntero: true }];
async function abrirEstilo() {
  const info = await hacer("", () => api("estilo_leer"));
  if (!info) return;
  const cfg = { ...info.actual };
  const vista = h("div", { class: "vista-estilo" }, h("p", { class: "nota" }, "Generando vista previa…"));
  let cuenta = 0, temporizador = null;
  const pintar = () => {
    clearTimeout(temporizador);
    temporizador = setTimeout(async () => {
      const mi = ++cuenta;
      try {
        const gs = await api("estilo_demo", cfg);
        if (mi !== cuenta) return;
        anadir(vaciar(vista), gs.map((g) => h("img", { src: g.png, alt: "vista previa" })));
      } catch (e) { anadir(vaciar(vista), h("p", { class: "err" }, e.message)); }
    }, 180);
  };
  const controles = [];
  const enlazar = () => {
    for (const a of AJUSTES_ESTILO) {
      const [lo, hi] = info.limites[a.k];
      const lectura = h("span", { class: "valor-est" }, "");
      const mostrar = () => { lectura.textContent = a.pasoEntero ? `${cfg[a.k]} ${a.u}` : `${Number(cfg[a.k]).toFixed(2)} ${a.u}`; };
      const rango = h("input", { type: "range", min: lo, max: hi, step: a.paso, value: cfg[a.k],
        oninput: () => { cfg[a.k] = Number(rango.value); mostrar(); pintar(); } });
      controles.push({ k: a.k, rango, mostrar });
      mostrar();
      a.fila = h("div", { class: "ajuste-est" }, h("label", null, a.t), rango, lectura);
    }
  };
  enlazar();
  const casilla = (k, texto) => {
    const c = h("input", { type: "checkbox", checked: !!cfg[k], onchange: () => { cfg[k] = c.checked; pintar(); } });
    controles.push({ k, caja: c });
    return h("label", { class: "casilla-est" }, c, " " + texto);
  };
  const cuerpo = h("div", { class: "estilo-cuerpo" },
    h("div", { class: "ajustes-est" },
      AJUSTES_ESTILO.map((a) => a.fila),
      casilla("sombreado", "Mostrar el sombreado de las bandas (±2SD / ±3SD, zona aceptable)"),
      casilla("mostrar_codigos", "Mostrar el código de las muestras erróneas o fuera de límite"),
      h("p", { class: "nota" }, "Se aplica a los gráficos en pantalla, a los PNG guardados y a los informes Word. ",
        "Los valores se guardan en este equipo."),
      h("h2", { style: { marginTop: "16px" } }, "Colores de la interfaz"),
      selectorDe(TEMAS_COLOR, (document.getElementById("tema-kit").getAttribute("href").match(/tema-(\w+)\.css/) || [0, "base"])[1], async (v) => {
        aplicarTemaColor(v); try { await api("set_tema_color", v); } catch (e) { aviso(e.message, "error"); } })),
    vista);
  const restablecer = () => {
    Object.assign(cfg, info.defecto);
    for (const c of controles) {
      if (c.rango) { c.rango.value = cfg[c.k]; c.mostrar(); } else c.caja.checked = !!cfg[c.k];
    }
    pintar();
  };
  const m = abrirModal({ titulo: "Estilo de gráficos", clase: "ancho", cuerpo,
    botones: [{ texto: "Restablecer predeterminado", accion: () => restablecer() },
      { texto: "Cancelar", valor: null },
      { texto: "Guardar", primario: true, accion: async (cerrar) => {
        const ok = await hacer("Guardando…", () => api("estilo_guardar", cfg));
        if (!ok) return;
        cerrar(true);
        aviso("Estilo guardado. Se usará en los gráficos y en los informes.", "ok");
        if (typeof refrescar === "function" && Modulo.lateral) refrescar();
      } }] });
  pintar();
  return m.promesa;
}

/* ------------------------------------------------------------ iconos y cinta de accesos directos */
const ICONOS = {
  cambiar: "M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7", carpeta: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  subir: "M12 15V3M7 8l5-5 5 5M4 20h16", recalcular: "M21 12a9 9 0 1 1-3-6.7M21 4v5h-5", jugar: "M7 4l13 8-13 8z",
  ajustes: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M14 4v4M8 10v4M16 16v4", tabla: "M3 5h18v14H3zM3 10h18M9 5v14",
  grafico: "M5 20V10M12 20V4M19 20v-7", word: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h6",
  excel: "M4 4h16v16H4zM4 9h16M4 14h16M10 4v16", bajar: "M12 3v12M7 10l5 5 5-5M4 20h16", diana: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0M12 2v4M12 18v4M2 12h4M18 12h4",
  libro: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11", frasco: "M9 3h6M10 3v6L4 19a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1l-6-10V3",
  buscar: "M11 11m-7 0a7 7 0 1 0 14 0a7 7 0 1 0-14 0M21 21l-4.3-4.3",
  guia: "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0-18 0M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h0", percent: "M19 5L5 19M7 7m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0M17 17m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0", escudo: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
};
function icono(nombre, px = 28) {
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", px); s.setAttribute("height", px);
  s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "1.7");
  s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round");
  const p = document.createElementNS(ns, "path"); p.setAttribute("d", ICONOS[nombre] || ICONOS.tabla); s.append(p);
  return s;
}
/* grupos: [{nombre, botones: [{icono, texto, accion}]}] */
function cinta(grupos) {
  return h("div", { class: "cinta" }, grupos.map((g) => h("div", { class: "grupo" },
    h("div", { class: "botones" }, g.botones.map((b) => h("button", { class: "bcinta", title: b.ayuda || b.texto, onclick: () => b.accion() }, icono(b.icono), h("span", null, b.texto)))),
    h("div", { class: "gnombre" }, g.nombre))));
}

/* ------------------------------------------------------------ estructura de modulo */
/* paginas: [{nombre, render(cont)}]. Cada visita vuelve a pintar la pagina.
   La barra de opciones va a la derecha y los accesos directos (cinta) arriba. */
const Modulo = { paginas: [], actual: 0, cont: null, lateral: null, titulo: null, marca: "", proyecto: "" };
/* Icono de cada pagina en la barra lateral (nombres de ICONOS) */
const ICONO_PAGINA = { "Resumen": "libro", "Proyecto": "carpeta", "Entradas": "subir", "Importación": "subir", "Parámetros": "ajustes", "Datos": "tabla", "Ajustes": "libro",
  "Resultados": "tabla", "Consultas": "buscar", "LPD": "diana", "Gráficos": "grafico", "Densidad": "frasco", "Round Robin": "recalcular", "Exportar": "excel",
  "Blancos": "frasco", "Duplicados": "grafico", "Estándares": "escudo", "Control externo": "cambiar", "Lab. secundario": "cambiar",
  "Ratio de inserción": "percent", "Informe y exportar": "word" };
function montarModulo({ marca, sub, nombreProyecto, paginas, inicio = 0, accesos = [] }) {
  Modulo.paginas = paginas; Modulo.actual = inicio; Modulo.marca = marca; Modulo.proyecto = nombreProyecto;
  const nav = h("nav", null, paginas.map((p, i) => h("a", { class: "nav-item", title: p.nombre, onclick: () => irA(i) }, icono(ICONO_PAGINA[p.nombre] || "tabla", 22), h("span", { class: "et" }, p.nombre))));
  const lateral = h("aside", { class: "lateral side" },
    h("div", { class: "logo", title: "Acerca de", onclick: acercaDe }, h("img", { src: "icono.png", alt: "Módulo QAQC" })), nav,
    h("div", { class: "abajo" }, h("button", { class: "nav-item", style: { background: "none" }, title: "Cambiar de proyecto o de módulo", onclick: cambiarProyecto }, icono("cambiar", 22), h("span", { class: "et" }, "Cambiar"))));
  const cont = h("div", { class: "pagina" });
  const titulo = h("h1", null, paginas[inicio].nombre);
  const top = h("div", { class: "top" }, h("div", { class: "titulos" }, titulo, h("p", { class: "sub" }, `${marca} · ${nombreProyecto}`)), h("div", { class: "espacio" }), botonAcerca(false));
  vaciar($("#raiz")).append(h("div", { class: "app" }, lateral, h("div", { class: "contenido principal" }, top, cinta(accesos), cont)));
  Modulo.cont = cont; Modulo.lateral = lateral; Modulo.titulo = titulo;
  return irA(inicio);
}
const irAPagina = (nombre) => irA(Modulo.paginas.findIndex((p) => p.nombre === nombre));
const cambiarProyecto = () => window.mostrarInicio();
async function irA(i) {
  Modulo.actual = i;
  [...Modulo.lateral.querySelectorAll("nav a")].forEach((a, j) => a.classList.toggle("sel", i === j));
  if (Modulo.titulo) Modulo.titulo.textContent = Modulo.paginas[i].nombre;
  const cont = vaciar(Modulo.cont);
  cont.className = "pagina";
  const fin = esperar("Cargando…");
  try { await Modulo.paginas[i].render(cont); }
  catch (e) { cont.append(h("p", { class: "err" }, "Error: " + e.message)); aviso(e.message, "error"); }
  finally { fin(); }
}
const refrescar = () => irA(Modulo.actual);

/* ------------------------------------------------------------ base de datos del proyecto */
async function tarjetaBase() {
  const b = await llamar("info_base");
  return tarjeta("Base de datos del proyecto",
    h("p", { class: "nota" }, "Los archivos que se importan se guardan en esta base. Con solo este archivo se puede abrir el proyecto en otra PC («Abrir base de datos…» en la pantalla de proyectos). Varias personas pueden trabajar a la vez si la carpeta del proyecto está en una unidad compartida de red (evite carpetas sincronizadas como OneDrive)."),
    h("div", { style: { userSelect: "text", wordBreak: "break-all" } }, h("b", null, "Archivo: "), b.ruta),
    h("div", { class: "fila", style: { margin: "8px 0" } }, h("span", null, `Tamaño: ${b.mb} MB`), h("span", null, `Importaciones: ${b.importaciones}`),
      b.tablas.map(([t, n]) => h("span", { class: "chip" }, `${t.replace("datos_", "")}: ${n.toLocaleString("es-PE")} filas`))),
    h("h2", { style: { marginTop: "10px" } }, "Historial de importaciones"), tabla(b.historial, { clase: "baja" }));
}

/* ------------------------------------------------------------ utilidades */
const selectorDe = (opciones, valor, alCambiar, atributos = {}) =>
  h("select", { ...atributos, onchange: (ev) => alCambiar(ev.target.value) },
    opciones.map((o) => { const [v, t] = Array.isArray(o) ? o : [o, o]; return h("option", { value: v, selected: String(v) === String(valor) }, t); }));
const campo = (etiqueta, el) => [h("label", null, etiqueta), el];
const tarjeta = (titulo, ...cont) => h("div", { class: "tarjeta" }, titulo ? h("h2", null, titulo) : null, ...cont);
const nombreArchivo = (r) => (r || "").split(/[\\/]/).pop();
async function abrirRuta(r) { await hacer("", () => api("abrir_ruta", r)); }


/* Manual de las consultas: introduccion y ejemplos. ejemplos: [{clave, uso, ejemplo}]; alProbar(clave) abre esa consulta. */
function manualConsultas(lista, ejemplos, alProbar) {
  const filas = ejemplos.map((e) => {
    const c = lista.find((x) => x.clave === e.clave);
    if (!c) return null;
    return h("tr", null, h("td", null, h("b", null, c.titulo)), h("td", null, e.uso), h("td", null, h("i", null, e.ejemplo)),
      h("td", null, h("button", { class: "chico", onclick: () => alProbar(e.clave) }, "Probar")));
  }).filter(Boolean);
  return h("details", { class: "explica", open: !localStorage.getItem("qaqc_manual_consultas") },
    h("summary", { onclick: () => { try { localStorage.setItem("qaqc_manual_consultas", "1"); } catch (e) { /* sin almacenamiento */ } } }, "ℹ Cómo usar las consultas (introducción y ejemplos)"),
    h("p", null, "Una consulta es una lista ya preparada sobre sus resultados: responde una pregunta concreta de control de calidad (por ejemplo, «¿qué blancos fallaron?») en una tabla que puede ordenar, revisar y exportar a Excel para enviarla al laboratorio o adjuntarla a un informe."),
    h("ol", null, h("li", null, "Elija la consulta en la lista."), h("li", null, "Ajuste el elemento (si la consulta lo permite) y, si corresponde, la versión (con cambios u original) o los batches."),
      h("li", null, "Presione «Consultar» para verla en pantalla (se muestran hasta 500 filas) y «Exportar a Excel…» para guardar todas las filas.")),
    h("div", { class: "tabla" }, h("table", null, h("thead", null, h("tr", null, ["Consulta", "Para qué sirve", "Ejemplo de uso", ""].map((c) => h("th", null, c)))), h("tbody", null, filas))));
}


/* Consulta SQL libre sobre la base de datos del proyecto (solo lectura). ejemplos: [[titulo, sql]] */
function barraSQL(ejemplos) {
  const caja = h("textarea", { rows: 3, spellcheck: false, placeholder: "Escriba su consulta, por ejemplo:  SELECT * FROM archivos ORDER BY id DESC LIMIT 20   (Ctrl+Intro para ejecutar)", onkeydown: (ev) => { if (ev.key === "Enter" && ev.ctrlKey) { ev.preventDefault(); ejecutar(); } }, style: { flex: 1, fontFamily: "monospace", minHeight: "64px" } });
  const salida = h("div");
  let ultima = "";
  const ejecutar = async () => {
    const t = caja.value.trim();
    if (!t) return aviso("Escriba una consulta SQL.", "error");
    let r;
    try { r = await api("llamar", "sql_ejecutar", [t]); } catch (e) { vaciar(salida).append(h("p", { class: "err" }, "⚠ " + e.message)); return; }
    ultima = t;
    vaciar(salida);
    anadir(salida, h("p", { class: "sub" }, `${r.n.toLocaleString("es-PE")} filas` + (r.truncado ? " (se muestran las primeras; agregue LIMIT o filtre con WHERE)" : "")),
      r.n ? h("div", { class: "tabla", style: { maxHeight: "420px" } }, h("table", null, h("thead", null, h("tr", null, r.columnas.map((c) => h("th", null, c)))),
        h("tbody", null, r.filas.slice(0, 500).map((f) => h("tr", null, f.map((v) => h("td", { class: typeof v === "number" ? "n" : "" }, v === null ? "" : String(v)))))))) : h("p", { class: "nota" }, "La consulta no devolvió filas."));
  };
  const ayuda = async () => {
    let esq = {};
    try { esq = await api("llamar", "sql_esquema", []); } catch (e) { esq = {}; }
    const poner = (t) => { caja.value = t; caja.focus(); cerrar(); };
    const clausulas = [["SELECT col1, col2 …", "Qué columnas quiere ver (* = todas)."], ["FROM tabla", "De qué tabla se leen los datos."], ["WHERE condición", "Filtra filas: WHERE BATCH = 7 AND QC LIKE 'Blanco%'."],
      ["GROUP BY col", "Agrupa filas para contar o sumar: SELECT QC, COUNT(*) FROM … GROUP BY QC."], ["ORDER BY col [DESC]", "Ordena el resultado (DESC = de mayor a menor)."], ["LIMIT n", "Muestra solo las primeras n filas."],
      ["JOIN tabla ON a = b", "Une dos tablas por una columna en común."], ["COUNT(*), SUM(), AVG(), MIN(), MAX()", "Funciones para contar, sumar, promediar y hallar extremos."],
      ["LIKE 'texto%' · IN (…) · BETWEEN a AND b", "Comparaciones de texto, listas y rangos."], ["DISTINCT", "Quita valores repetidos: SELECT DISTINCT QC FROM …"]];
    const ej = (ejemplos || []).map(([t, q]) => h("div", { class: "it", style: { cursor: "pointer" }, onclick: () => poner(q) }, h("b", null, t), h("div", { class: "nota", style: { fontFamily: "monospace" } }, q)));
    const tablas = Object.entries(esq).map(([t, cols]) => h("details", null, h("summary", null, h("b", { style: { cursor: "pointer" }, onclick: (ev) => { ev.preventDefault(); poner(`SELECT * FROM ${t} LIMIT 50`); } }, t), ` (${cols.length} columnas)`),
      h("div", { class: "nota", style: { fontFamily: "monospace" } }, cols.map(([c, ty]) => `${c} ${ty}`).join(" · "))));
    const cuerpo = h("div", { style: { maxHeight: "68vh", overflow: "auto" } },
      h("p", { class: "nota" }, "Escriba una sentencia SELECT sobre la base de datos del proyecto (solo lectura: no puede modificar nada). Haga clic en un ejemplo o en el nombre de una tabla para copiarlo a la barra."),
      h("h3", null, "Cláusulas más usadas"),
      h("div", { class: "tabla" }, h("table", null, h("thead", null, h("tr", null, h("th", null, "Cláusula"), h("th", null, "Para qué sirve"))), h("tbody", null, clausulas.map(([a, b]) => h("tr", null, h("td", { style: { fontFamily: "monospace", whiteSpace: "nowrap" } }, a), h("td", { style: { whiteSpace: "normal" } }, b)))))),
      h("h3", null, "Ejemplos (clic para usar)"), h("div", { class: "lista" }, ej),
      h("h3", null, "Tablas y columnas disponibles"), h("div", null, tablas));
    const m = abrirModal({ titulo: "Ayuda de consultas SQL", cuerpo, clase: "ancho", botones: [{ texto: "Cerrar", valor: null, primario: true }] });
    var cerrar = () => m.cerrar(null);
  };
  return h("details", { class: "explica", open: true },
    h("summary", null, "⌕ Consulta SQL libre (avanzado)"),
    h("div", { class: "fila", style: { alignItems: "flex-start", margin: "8px 0" } }, caja,
      h("button", { class: "pri", onclick: ejecutar, title: "Ejecutar la consulta (Ctrl+Intro)" }, "Ejecutar"),
      h("button", { onclick: async () => {
        const t = caja.value.trim(); if (!t) return aviso("Escriba una consulta SQL.", "error");
        const ruta = await hacer("", () => api("dialogo_guardar", "Consulta_SQL.xlsx", "excel")); if (!ruta) return;
        const r = await hacer("Exportando…", () => llamar("sql_exportar", t, ruta)); if (r) aviso(`Exportado (${r.filas} filas): ${r.ruta}`, "ok", 8000);
      } }, "Exportar a Excel…"),
      h("button", { class: "chico", onclick: ayuda, title: "Ayuda: cláusulas, ejemplos y tablas disponibles", style: { borderRadius: "50%", width: "34px", height: "34px", fontWeight: "700", border: "1px solid var(--borde)", background: "var(--card)" } }, "?")),
    salida);
}


/* Grafico con herramientas de analisis solo en pantalla (no cambian lo que se exporta):
   zoom con rectangulo, limites de ejes y color por batch. vista = {xlim, ylim, batch}; redibujar() vuelve a pedir el grafico. */
function visorAvanzado(f, vista, redibujar, alCelda, etiquetaBatch = "batch") {
  const num = (v) => (v === null || v === undefined ? "" : String(+(+v).toPrecision(6)));
  const ejes = async () => {
    const e = f.ejes || { xlim: [0, 1], ylim: [0, 1] };
    const campo = (v) => h("input", { value: num(v), style: { width: "110px" }, inputMode: "decimal", placeholder: "auto" });
    const xa = campo((vista.xlim || e.xlim)[0]), xb = campo((vista.xlim || e.xlim)[1]), ya = campo((vista.ylim || e.ylim)[0]), yb = campo((vista.ylim || e.ylim)[1]);
    const cuerpo = h("div", null, h("p", { class: "nota" }, "Escriba los límites de cada eje (déjelos vacíos para que se ajusten solos). Solo cambia la vista en pantalla; los gráficos exportados y los del informe no se modifican."),
      h("div", { class: "fila" }, "Eje X, mínimo", xa, "máximo", xb), h("div", { class: "fila" }, "Eje Y, mínimo", ya, "máximo", yb));
    const r = await abrirModal({ titulo: "Límites de los ejes", cuerpo, botones: [{ texto: "Cancelar", valor: null }, { texto: "Aplicar", valor: true, primario: true }] }).promesa;
    if (!r) return;
    const par = (a, b) => { const p = parseFloat(a.value.replace(",", ".")), q = parseFloat(b.value.replace(",", ".")); return Number.isFinite(p) && Number.isFinite(q) && p < q ? [p, q] : null; };
    vista.xlim = par(xa, xb); vista.ylim = par(ya, yb);
    redibujar();
  };
  const chkBatch = h("input", { type: "checkbox", checked: !!vista.batch, onchange: () => { vista.batch = chkBatch.checked; redibujar(); } });
  const barra = h("div", { class: "fila barra-vista" },
    h("label", { title: "Pinta cada observación según su " + etiquetaBatch + " para ver si un " + etiquetaBatch + " concentra los errores o son aleatorios" }, chkBatch, ` Colorear por ${etiquetaBatch}`),
    h("button", { class: "chico", onclick: ejes, title: "Fijar los límites de los ejes X e Y" }, "Ejes…"),
    h("button", { class: "chico", disabled: !(vista.xlim || vista.ylim), onclick: () => { vista.xlim = vista.ylim = null; redibujar(); }, title: "Volver a la vista completa" }, "Restablecer zoom"),
    h("span", { class: "nota" }, f.ejes && !f.celdas ? "Zoom: arrastre un rectángulo sobre el gráfico." : ""));
  const leyenda = f.leyenda_batch && f.leyenda_batch.length ? h("div", { class: "leyenda-batch" }, h("b", null, `Colores por ${etiquetaBatch}: `),
    f.leyenda_batch.map(([b, c]) => h("span", { class: "chip", style: { background: "transparent", border: "1px solid var(--borde)" } }, h("i", { style: { display: "inline-block", width: "10px", height: "10px", borderRadius: "50%", background: c, marginRight: "4px" } }), b))) : null;
  return h("div", null, barra, imagenInteractiva(f, alCelda, (z) => { vista.xlim = z.xlim; vista.ylim = z.ylim; redibujar(); }), leyenda);
}
