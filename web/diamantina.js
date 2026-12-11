"use strict";
/* Modulo Perforacion diamantina. */
const DD = { vista: { xlim: null, ylim: null, batch: false }, info: null, graf: { cat: "Duplicados", tipo: 0, elem: "Cu", ver: true }, lpd: { elem: "Cu", tipo: "Duplicado Pulpa", filtro: "ninguno", desde: "", hasta: "", tabla: false }, dens: { grupo: "Alteración", it: 2 }, rr: { std: null, elem: "Cu" }, datos: { batch: "Todos", tipo: "Todos", buscar: "", solo: false } };
const DD_CATS = { Duplicados: ["Duplicado de Campo", "Duplicado Grueso (Rechazo)", "Duplicado de Pulpa"], Blancos: ["Blanco Fino", "Blanco Grueso"], Estándares: ["STD Bajo", "STD Medio", "STD Alto"], LPD: [],
  "★ Resumen del periodo": [], "★ Sesgo de estándares": [], "★ Matriz de precisión": [], "★ Matriz de contaminación": [],
  "★ Error por batch": ["Duplicado de Campo", "Duplicado Grueso (Rechazo)", "Duplicado de Pulpa"],
  "★ CUSUM del estándar": ["STD Bajo", "STD Medio", "STD Alto"], "★ Levey-Jennings (z)": ["STD Bajo", "STD Medio", "STD Alto"],
  "★ Q-Q de duplicados": ["Duplicado de Campo", "Duplicado Grueso (Rechazo)", "Duplicado de Pulpa"], "★ RD-Plot de duplicados": ["Duplicado de Campo", "Duplicado Grueso (Rechazo)", "Duplicado de Pulpa"],
  "★ Precedente vs blanco": ["Blanco Fino", "Blanco Grueso"], "★ Histórico de estándares": [] };
let DD_ELEM = ["Cu", "Ag", "Mo", "As", "Zn"];       // elementos del proyecto abierto (base + adicionales)
async function ddActualizarElementos() { try { DD_ELEM = (await llamar("elementos")).map((x) => x.nombre); } catch (e) { /* sin proyecto */ } }

async function iniciarDiamantina(info) {
  DD.info = info;
  await ddActualizarElementos();
  await montarDiamantina(info);
  try {                                   // recorrido inicial: solo si el proyecto aun no tiene datos
    const visto = await api("tour_visto", "diamantina"), e = await llamar("estado");
    if (!visto && !e.con_datos) guiaDiamantina();
  } catch (err) { /* la guia es opcional */ }
}
function montarDiamantina(info) {
  return montarModulo({
    marca: "Perforación diamantina", sub: "Campañas de sondajes", nombreProyecto: info.nombre,
    accesos: [
      { nombre: "Proyecto", botones: [{ icono: "cambiar", texto: "Cambiar", ayuda: "Cambiar proyecto / módulo", accion: cambiarProyecto },
        { icono: "carpeta", texto: "Carpeta", ayuda: "Abrir la carpeta del proyecto", accion: () => hacer("", () => llamar("abrir_ruta_proyecto")) }] },
      { nombre: "Datos", botones: [{ icono: "subir", texto: "Entradas", ayuda: "Agregar archivos al proyecto", accion: () => irAPagina("Entradas") },
        { icono: "ajustes", texto: "Parámetros", accion: () => irAPagina("Parámetros") },
        { icono: "libro", texto: "Bitácora", ayuda: "Ajustes de la bitácora", accion: () => irAPagina("Ajustes") }] },
      { nombre: "Ayuda", botones: [{ icono: "guia", texto: "Guía", ayuda: "Recorrido inicial: qué importar y en qué botón", accion: guiaDiamantina }] },
      { nombre: "Calcular", botones: [{ icono: "buscar", texto: "Selección", ayuda: "Elegir qué muestras entran al QAQC: por batch o por código", accion: ddSeleccion },
        { icono: "recalcular", texto: "Recalcular", ayuda: "Leer de nuevo el proyecto y recalcular", accion: async () => { if (await ddRecargar()) refrescar(); } },
        { icono: "diana", texto: "LPD", accion: () => irAPagina("LPD") }] },
      { nombre: "Resultados", botones: [{ icono: "tabla", texto: "Tablas", ayuda: "Resultados (T1 a T6)", accion: () => irAPagina("Resultados") },
        { icono: "grafico", texto: "Gráficos", accion: () => irAPagina("Gráficos") },
        { icono: "frasco", texto: "Densidad", accion: () => irAPagina("Densidad") },
        { icono: "excel", texto: "Exportar", ayuda: "Exportar Excel y PNG", accion: () => irAPagina("Exportar") },
        { icono: "word", texto: "Informe", ayuda: "Generar informe Word", accion: ddInforme }] }],
    paginas: [
      { nombre: "Proyecto", render: ddProyecto }, { nombre: "Entradas", render: ddEntradas },
      { nombre: "Parámetros", render: ddParametros }, { nombre: "Datos", render: ddDatos },
      { nombre: "Ajustes", render: ddAjustes }, { nombre: "Resumen", render: ddResumenQAQC }, { nombre: "Resultados", render: ddResultados }, { nombre: "Consultas", render: ddConsultas },
      { nombre: "LPD", render: ddLPD }, { nombre: "Gráficos", render: ddGraficos }, { nombre: "Densidad", render: ddDensidad },
      { nombre: "Round Robin", render: ddRoundRobin }, { nombre: "Lab. secundario", render: ddLabSec }, { nombre: "Exportar", render: ddExportar }],
  });
}
/* Seleccion de muestras del QAQC: alcance de Parametros, todo, por batches o por rango de codigos */
async function ddSeleccion() {
  const E = await hacer("", () => llamar("seleccion_estado"));
  if (!E) return;
  if (!E.batches.length) return aviso("Cargue el batch y las leyes primero.");
  const validos = E.batches.filter((x) => x.con_resultados > 0);
  const marcados = new Set(E.seleccion.modo === "batch" && E.seleccion.batches.length ? E.seleccion.batches : validos.filter((x) => x.en_alcance).map((x) => x.batch));
  const checks = {}, radios = {};
  let ultimo = null;
  const desde = h("input", { value: E.seleccion.desde || "", placeholder: "código inicial", style: { width: "150px" }, oninput: () => (radios.codigo.checked = true) });
  const hasta = h("input", { value: E.seleccion.hasta || "", placeholder: "código final", style: { width: "150px" }, oninput: () => (radios.codigo.checked = true) });
  const cuenta = h("span", { class: "nota" });
  const pintarCuenta = () => (cuenta.textContent = `${marcados.size} batches marcados · ${validos.filter((x) => marcados.has(x.batch)).reduce((a, x) => a + x.con_resultados, 0).toLocaleString("es-PE")} muestras`);
  const poner = (fn) => { validos.forEach((x) => { fn(x) ? marcados.add(x.batch) : marcados.delete(x.batch); checks[x.batch].checked = marcados.has(x.batch); }); radios.batch.checked = true; pintarCuenta(); };
  const tablaB = h("div", { class: "tabla", style: { maxHeight: "250px" } }, h("table", null,
    h("thead", null, h("tr", null, ["", "Batch", "Muestras", "Con resultados", "Códigos"].map((c) => h("th", null, c)))),
    h("tbody", null, E.batches.map((x) => h("tr", { style: { opacity: x.con_resultados ? 1 : 0.5 } },
      h("td", null, (checks[x.batch] = h("input", { type: "checkbox", checked: marcados.has(x.batch), disabled: !x.con_resultados,
        onclick: (ev) => {                       // Mayús + clic marca todo el tramo desde el último clic
          const marca = ev.target.checked;
          if (ev.shiftKey && ultimo !== null) {
            const a = Math.min(ultimo, x.batch), z = Math.max(ultimo, x.batch);
            validos.filter((y) => y.batch >= a && y.batch <= z).forEach((y) => { marca ? marcados.add(y.batch) : marcados.delete(y.batch); checks[y.batch].checked = marca; });
          } else marca ? marcados.add(x.batch) : marcados.delete(x.batch);
          ultimo = x.batch; radios.batch.checked = true; pintarCuenta();
        } }))),
      h("td", null, x.batch), h("td", { class: "n" }, x.muestras), h("td", { class: "n" }, x.con_resultados), h("td", null, `${x.desde} – ${x.hasta}`))))));
  const fila = (k, t, extra) => h("div", { class: "fila", style: { margin: "4px 0" } },
    h("label", null, (radios[k] = h("input", { type: "radio", name: "selmodo", checked: E.seleccion.modo === k })), " " + t), extra || null);
  const dB1 = h("input", { style: { width: "70px" }, placeholder: "desde", inputMode: "numeric" }), dB2 = h("input", { style: { width: "70px" }, placeholder: "hasta", inputMode: "numeric" });
  const herramientas = h("div", { class: "fila", style: { margin: "4px 0" } },
    h("button", { class: "chico", onclick: () => poner(() => true) }, "Marcar todos"), h("button", { class: "chico", onclick: () => poner(() => false) }, "Quitar todos"),
    h("button", { class: "chico", onclick: () => poner((x) => !marcados.has(x.batch)) }, "Invertir"),
    h("button", { class: "chico", onclick: () => poner((x) => x.en_alcance) }, "Alcance de Parámetros"), h("span", { class: "espacio" }),
    "Rango de batches:", dB1, "al", dB2,
    h("button", { class: "chico", title: "Marca solo ese rango", onclick: () => { const a = +dB1.value, z = +dB2.value; if (a && z) poner((x) => x.batch >= a && x.batch <= z); } }, "Marcar rango"),
    h("button", { class: "chico", title: "Agrega ese rango a lo ya marcado", onclick: () => { const a = +dB1.value, z = +dB2.value; if (a && z) poner((x) => marcados.has(x.batch) || (x.batch >= a && x.batch <= z)); } }, "Agregar rango"));
  const cuerpo = h("div", null,
    h("p", { class: "nota" }, "Elija qué muestras entran al QAQC: todo o por partes. Las tablas, gráficos, consultas y el Excel usan esta selección; el informe Word propone los mismos batches (allí puede cambiarlos). Consejo: en la lista, Mayús + clic marca o desmarca un tramo completo."),
    fila("alcance", "Alcance de Parámetros (lo habitual)"), fila("todo", "Todos los batches"), fila("batch", "Solo los batches marcados", cuenta),
    herramientas, tablaB, h("div", { style: { height: "8px" } }),
    fila("codigo", "Un rango de códigos de muestra", h("span", null, "de ", desde, " a ", hasta)));
  pintarCuenta();
  const r = await abrirModal({ titulo: "Selección de muestras para el QAQC", cuerpo, clase: "ancho", botones: [{ texto: "Cancelar", valor: null }, { texto: "Aplicar", valor: true, primario: true }] }).promesa;
  if (!r) return;
  const modo = Object.keys(radios).find((k) => radios[k].checked) || "alcance";
  const x = await hacer("Recalculando…", () => llamar("seleccion_aplicar", modo, [...marcados], desde.value, hasta.value));
  if (x) { aviso("Selección aplicada: " + x.texto, "ok"); refrescar(); }
}

async function ddRecargar(mensaje) {
  const r = await hacer("Leyendo el proyecto…", () => llamar("recargar"));
  if (r) aviso(mensaje || (r.con_datos ? `Proyecto cargado: ${r.muestras} muestras evaluadas.` : "Faltan entradas: " + r.faltantes.join(", ") + "."), r.con_datos ? "ok" : "");
  return r;
}

/* ------------------------------------------------------------ proyecto */
async function ddProyecto(cont) {
  const e = await llamar("estado");
  const ent = (await llamar("entradas")).tipos;
  const lista_pasos = Object.entries(ent).map(([t, x]) => h("div", { class: "archivo" },
    h("span", { class: "paso-n", style: { background: x.archivos.length ? "var(--ok)" : "var(--acento)" } }, x.archivos.length ? "✓" : x.paso),
    h("b", null, x.titulo), h("span", { class: "badge " + (x.obligatorio ? "obl" : "") }, x.obligatorio ? "Obligatorio" : "Opcional"),
    h("span", { class: "nota" }, x.archivos.length ? `${x.archivos.length} archivo(s) cargado(s)` : "pendiente")));
  anadir(cont, h("h1", null, "Proyecto"), h("p", { class: "sub" }, `${e.nombre} · ${e.creado} · ${e.ruta}`),
    h("div", { class: "fila" }, h("button", { onclick: () => hacer("", () => llamar("abrir_ruta_proyecto")) }, "Abrir carpeta del proyecto"),
      h("button", { class: "pri", onclick: async () => { if (await ddRecargar()) refrescar(); } }, "Recalcular todo")),
    tarjeta("Primeros pasos: qué importar", h("p", { class: "nota" }, "Para iniciar necesitamos tus archivos con el batch, las leyes del laboratorio y, si los tienes, densidad y Round Robin. Empieza por el batch."),
      lista_pasos, h("div", { class: "fila", style: { marginTop: "10px", marginBottom: 0 } }, h("button", { class: "pri", onclick: () => irAPagina("Entradas") }, "Ir a Entradas"), h("button", { onclick: guiaDiamantina }, "Iniciar recorrido guiado"))),
    tarjeta("Entradas del proyecto", tabla(e.resumen, { clase: "baja" })),
    await tarjetaBase(),
    tarjeta("Avisos", h("div", null, e.avisos.length ? e.avisos.map((a) => h("p", { style: { margin: "2px 0" } }, "• " + a)) : "Sin avisos.")),
    tarjeta("Registro de actividad (auditoría)", h("pre", { class: "log" }, e.actividad.join("\n"))));
  const log = cont.querySelector("pre.log"); log.scrollTop = log.scrollHeight;
}

/* ------------------------------------------------------------ entradas */
async function ddEntradas(cont) {
  const r = await llamar("entradas");
  anadir(cont, h("h1", null, "Entradas"), h("p", { class: "sub" }, "Sigue los pasos en orden: primero el batch, luego las leyes del laboratorio y, si los tienes, densidad y Round Robin. Los archivos se copian a la carpeta del proyecto (el original no se modifica) y sus datos se guardan en la base de datos del proyecto. Al agregar archivos se recalcula todo."));
  for (const [tipo, d] of Object.entries(r.tipos)) {
    let sel = null;
    const lista = h("div", { class: "lista", style: { maxHeight: "120px" } }, d.archivos.length ? d.archivos.map((n) =>
      h("div", { class: "it", onclick: (ev) => { sel = n; [...ev.currentTarget.parentNode.children].forEach((c) => c.classList.toggle("sel", c === ev.currentTarget)); } }, n)) : h("div", { class: "it nota" }, "— vacío —"));
    const agregar = async (rutas) => {
      if (!rutas || !rutas.length) return;
      const x = await hacer("Copiando…", () => llamar("agregar", tipo, rutas));
      if (!x) return;
      aviso(x.mensaje, "ok");
      if (x.errores.length) await informar("Algunos archivos no se copiaron", x.errores.slice(0, 12).join("\n"));
      refrescar();
    };
    const titulo = h("div", { style: { display: "flex", alignItems: "center" } }, h("span", { class: "paso-n" }, d.paso), d.titulo,
      h("span", { class: "badge " + (d.obligatorio ? "obl" : "") }, d.obligatorio ? "Obligatorio" : "Opcional"),
      d.archivos.length ? h("span", { class: "badge hecho" }, `✓ ${d.archivos.length} archivo${d.archivos.length > 1 ? "s" : ""}`) : null);
    anadir(cont, tarjeta(null, h("h2", null, titulo), h("p", { class: "nota" }, d.ayuda), lista,
      (d.problemas || []).map((m) => h("p", { class: "err", style: { margin: "6px 0 0" } }, "⚠ No se pudo leer " + m)), h("div", { class: "fila", style: { marginTop: "8px" } },
      h("button", { class: d.archivos.length ? "" : "pri", "data-guia": "add-" + tipo, onclick: async () => {
        const rutas = await hacer("", () => api("dialogo_archivos", d.ext, d.varios));
        if (!rutas || !rutas.length) return;
        if (tipo !== "Densidad") return agregar(rutas);
        const x = await hacer("Actualizando la densidad…", () => llamar("densidad_actualizar", rutas[0]));
        if (x) { aviso(x.mensaje, "ok", 9000); refrescar(); }
      } }, tipo === "Densidad" ? (d.archivos.length ? "Actualizar densidad…" : "Importar densidad…") : d.varios ? "Agregar archivos…" : "Agregar archivo…"),
      tipo === "Leyes" ? h("button", { onclick: async () => {
        const c = await hacer("", () => api("dialogo_carpeta")); if (!c) return;
        const x = await hacer("Copiando…", () => llamar("agregar_carpeta_leyes", c)); if (x) { aviso(x.mensaje, "ok"); refrescar(); }
      } }, "Agregar carpeta…") : null,
      h("button", { onclick: async () => {
        if (!sel) return aviso("Seleccione un archivo de la lista.");
        if (await confirmar("Quitar archivo", `¿Quitar ${sel} del proyecto?\n(Se mueve a la subcarpeta _quitados; no se borra.)`, "Quitar")) { await hacer("Recalculando…", () => llamar("quitar", tipo, sel)); refrescar(); }
      } }, "Quitar seleccionado"),
      h("button", { onclick: () => hacer("", () => llamar("abrir_entradas", tipo)) }, "Abrir carpeta"))));
  }
  if (r.leyes) anadir(cont, tarjeta("Resumen de archivos de leyes", tabla(r.leyes, { clase: "alta" })));
}

/* ------------------------------------------------------------ parametros */
async function ddParametros(cont) { return ddParametrosForm(cont, await llamar("parametros")); }
function ddParametrosForm(cont, datos) {
  vaciar(cont);
  const { p, meta } = datos, E = meta.elem, ref = {};
  const inp = (valor, clase = "") => h("input", { class: clase, value: String(valor ?? "") });
  const guardar = (obj, k, el) => { obj[k] = el; return el; };
  const f = { LD: {}, MAX: {}, LPD: {}, DUP: {}, BV: {}, FC_BLANCO: {}, COLUMNAS_BATCH: {}, TIPOS: {} };
  const rejilla = (cols, filas, celda) => h("div", { class: "grid-p", style: { gridTemplateColumns: `auto repeat(${cols.length}, minmax(70px, 1fr))` } },
    h("span"), cols.map((c) => h("span", { class: "cab" }, c)), filas.map(([clave, texto]) => [h("span", { class: "eti" }, texto), cols.map((c, j) => celda(clave, j, c))]).flat());
  const g_lim = rejilla(["LD", "Máximo", "LPD"], E.map((e) => [e, e]), (e, j) => guardar((f[["LD", "MAX", "LPD"][j]]), e, inp(p[["LD", "MAX", "LPD"][j]][e])));
  const g_dup = rejilla(["Error e (%)", "Factor F"], meta.dup, (t, j) => { f.DUP[t] = f.DUP[t] || []; return (f.DUP[t][j] = inp(p.DUP[t][j])); });
  const g_bv = rejilla(E, meta.std, (t, j, e) => { f.BV[t] = f.BV[t] || {}; return (f.BV[t][e] = inp(p.BV[t][e])); });
  f.BV2SD = {};
  const g_2sd = rejilla(meta.base, meta.std, (t, j, e) => { f.BV2SD[t] = f.BV2SD[t] || {}; return (f.BV2SD[t][e] = inp(p.BV2SD[t][e])); });
  const g_bl = h("div", { class: "form" }, meta.blanco.map(([t, n]) => campo(`Factor ${n} (× LPD)`, (f.FC_BLANCO[t] = inp(p.FC_BLANCO[t])))),
    campo("'<x' → factor × LD", (f.FACTOR_MIN = inp(p.FACTOR_MIN))), campo("'>x' → factor × máximo", (f.FACTOR_MAX = inp(p.FACTOR_MAX))));
  f.DENS = { proyecto: inp(p.DENS.proyecto), corte: h("input", { type: "date", value: p.DENS.corte }) };
  const SEPS = [["auto", "Automático (detectar)"], [",", "Coma ( , )"], [";", "Punto y coma ( ; )"], ["\t", "Tabulación"], ["|", "Barra vertical ( | )"], ["otro", "Otro carácter…"]];
  const sepActual = p.SEPARADOR || "auto", sepConocido = SEPS.some(([v]) => v === sepActual);
  f.SEP_SEL = selectorDe(SEPS, sepConocido ? sepActual : "otro", (v) => { f.SEP_OTRO.style.display = v === "otro" ? "" : "none"; });
  f.SEP_OTRO = h("input", { value: sepConocido ? "" : sepActual, maxLength: 1, placeholder: "carácter", style: { width: "90px", display: sepConocido ? "none" : "" } });
  const g_alc = h("div", { class: "form" }, campo("Batch desde", (f.batch_desde = inp(p.batch_desde))), campo("Batch hasta", (f.batch_hasta = inp(p.batch_hasta))),
    campo("Control externo (dato manual)", (f.control_externo = inp(p.control_externo))), campo("Proyecto de densidad (PROJECT)", f.DENS.proyecto),
    campo("Densidad: labjobs finalizados hasta", f.DENS.corte), campo("Método de análisis (CSV)", (f.METODO = inp(p.METODO))),
    campo("Método de sobrelímite (CSV)", (f.METODO_SOBRELIMITE = inp(p.METODO_SOBRELIMITE))),
    campo("Separador de archivos de texto (CSV/TXT)", h("div", { class: "fila", style: { margin: 0 } }, f.SEP_SEL, f.SEP_OTRO)));
  const g_cols = h("div", { class: "form" }, meta.columnas.map(([k, n]) => campo(n, (f.COLUMNAS_BATCH[k] = inp(p.COLUMNAS_BATCH[k])))));
  const g_tipos = h("div", { class: "form" }, meta.tipos.map(([k, n]) => campo(n, (f.TIPOS[k] = inp(p.TIPOS[k])))));
  const err = h("p", { class: "err" });
  /* Laboratorio secundario: codigos de servicio validados (tabla editable) */
  const lsec = p.LAB_SEC || { nombre: "", codigos: {} };
  f.LS_NOMBRE = inp(lsec.nombre);
  f.LS_FILAS = Object.entries(lsec.codigos).map(([c, v]) => ({ codigo: c, analito: v.analito, nivel: v.nivel, metodo: v.metodo || "" }));
  const lsCuerpo = h("div");
  const lsPintar = () => {
    vaciar(lsCuerpo);
    anadir(lsCuerpo, h("div", { class: "tabla", style: { maxHeight: "320px" } }, h("table", null,
      h("thead", null, h("tr", null, ["Código de servicio", "Analito", "Nivel", "Método de ensayo", ""].map((c) => h("th", null, c)))),
      h("tbody", null, f.LS_FILAS.map((r, k) => h("tr", null,
        h("td", null, h("input", { value: r.codigo, style: { width: "130px", fontFamily: "monospace" }, onchange: (ev) => (r.codigo = ev.target.value.trim().toUpperCase()) })),
        h("td", null, h("input", { value: r.analito, style: { width: "120px" }, onchange: (ev) => (r.analito = ev.target.value.trim()) })),
        h("td", null, selectorDe([["traza", "Traza"], ["mena", "Mena (sobre el límite)"], ["control", "Control (no es ley)"]], r.nivel, (v) => (r.nivel = v))),
        h("td", null, h("input", { value: r.metodo, style: { width: "140px" }, onchange: (ev) => (r.metodo = ev.target.value.trim()) })),
        h("td", null, h("button", { class: "chico", title: "Quitar este código", onclick: () => { f.LS_FILAS.splice(k, 1); lsPintar(); } }, "✕"))))))));
  };
  const g_lsec = h("div", null,
    h("p", { class: "nota" }, "Códigos de servicio del laboratorio secundario ya validados. Si el Excel de resultados o el informe PDF trae un código que no está aquí, o con otro método de ensayo, la aplicación muestra una advertencia para validar el método o agregar el código. Nivel: «Traza» es el análisis normal; «Mena» se usa cuando el valor de traza excede su límite (>); «Control» son datos que no son ley (malla, digestión)."),
    h("div", { class: "form" }, campo("Laboratorio secundario", f.LS_NOMBRE)), lsCuerpo,
    h("div", { class: "fila", style: { marginTop: "8px" } },
      h("button", { onclick: () => { f.LS_FILAS.push({ codigo: "", analito: "", nivel: "traza", metodo: "" }); lsPintar(); } }, "Agregar código"),
      h("button", { title: "Lee la tabla «Métodos de ensayo y códigos de servicio» de un informe en PDF y agrega los códigos que faltan", onclick: async () => {
        const r = await hacer("", () => api("dialogo_archivos", "pdf", false)); if (!r || !r.length) return;
        const nuevos = await hacer("Leyendo el informe…", () => llamar("labsec_codigos_pdf", r[0])); if (!nuevos) return;
        if (!nuevos.length) return aviso("Todos los códigos del informe ya están en la lista.", "ok");
        nuevos.forEach((c) => f.LS_FILAS.push({ codigo: c.codigo, analito: c.analito, nivel: c.nivel, metodo: c.metodo })); lsPintar();
        aviso(`${nuevos.length} código(s) agregados a la tabla: revise el nivel y presione «Guardar y recalcular».`, "ok", 8000);
      } }, "Agregar desde un informe PDF…")));
  lsPintar();
  /* Elementos adicionales: cada fila lleva sus campos editables; agregar/quitar vuelve a pintar el formulario conservando lo escrito */
  f.EXTRAS = (p.ELEMENTOS || []).map((x) => ({ nombre: x.nombre, unidad: inp(x.unidad), divisor: inp(x.divisor), metodo: inp(x.metodo), metodo_sobre: inp(x.metodo_sobre) }));
  const conservar = () => Object.assign({}, p, leer());
  const g_elem = h("div", null,
    h("p", { class: "nota" }, "Elementos base (no se pueden quitar): " + meta.base.join(", ") + ". Puede agregar otros (por ejemplo Au, Fe, S): luego complete sus LD, máximo, LPD y mejor valor (BV) en las tablas de abajo. Los datos del laboratorio deben traer la columna «Símbolo|método»."),
    f.EXTRAS.length ? h("div", { class: "grid-p", style: { gridTemplateColumns: "auto repeat(4, minmax(80px, 1fr)) auto" } },
      h("span"), ["Unidad (% o g/t)", "Divisor Round Robin", "Método propio", "Sobrelímite propio"].map((c) => h("span", { class: "cab" }, c)), h("span"),
      f.EXTRAS.map((x) => [h("span", { class: "eti" }, x.nombre), x.unidad, x.divisor, x.metodo, x.metodo_sobre,
        h("button", { class: "chico", title: "Quitar este elemento", onclick: () => {
          const o = conservar(); o.ELEMENTOS = o.ELEMENTOS.filter((y) => y.nombre !== x.nombre);
          ddParametrosForm(cont, { p: o, meta: { ...meta, elem: [...meta.base, ...o.ELEMENTOS.map((y) => y.nombre)] } }); } }, "✕")]).flat()) : null,
    h("div", { class: "fila" }, h("button", { onclick: async () => {
      const nombre = await pedir("Agregar elemento", "Símbolo del elemento (letras y números, por ejemplo Au):");
      if (!nombre) return;
      const unidad = await pedir("Agregar elemento", `Unidad de ${nombre}:`, "%", "text", ["%", "g/t"]);
      if (!unidad) return;
      const o = conservar();
      o.ELEMENTOS = [...o.ELEMENTOS, { nombre: nombre.trim(), unidad, divisor: unidad === "%" ? "10000" : "1", metodo: "", metodo_sobre: "" }];
      ddParametrosForm(cont, { p: o, meta: { ...meta, elem: [...meta.base, ...o.ELEMENTOS.map((y) => y.nombre)] } });
    } }, "Agregar elemento…"), h("span", { class: "nota" }, "Se aplica al guardar; el cálculo, los gráficos, las consultas y el Excel usan todos los elementos. El informe Word mantiene el cuerpo del modelo y agrega un Anexo 2 con los elementos adicionales.")));
  const leer = () => {
    const v = (x) => x.value;
    const o = { LD: {}, MAX: {}, LPD: {}, BV: {}, DUP: {}, FC_BLANCO: {}, COLUMNAS_BATCH: {}, TIPOS: {} };
    o.ELEMENTOS = f.EXTRAS.map((x) => ({ nombre: x.nombre, unidad: v(x.unidad), divisor: v(x.divisor), metodo: v(x.metodo), metodo_sobre: v(x.metodo_sobre) }));
    for (const k of ["LD", "MAX", "LPD"]) for (const e of E) o[k][e] = v(f[k][e]);
    for (const [t] of meta.dup) o.DUP[t] = f.DUP[t].map(v);
    for (const [t] of meta.std) { o.BV[t] = {}; for (const e of E) o.BV[t][e] = v(f.BV[t][e]); }
    for (const [t] of meta.blanco) o.FC_BLANCO[t] = v(f.FC_BLANCO[t]);
    o.BV2SD = {}; for (const [t] of meta.std) { o.BV2SD[t] = {}; for (const e of meta.base) o.BV2SD[t][e] = v(f.BV2SD[t][e]); }
    for (const k of ["FACTOR_MIN", "FACTOR_MAX", "batch_desde", "batch_hasta", "control_externo", "METODO", "METODO_SOBRELIMITE"]) o[k] = v(f[k]);
    o.SEPARADOR = f.SEP_SEL.value === "otro" ? (f.SEP_OTRO.value || "") : f.SEP_SEL.value;
    o.DENS = { proyecto: v(f.DENS.proyecto), corte: v(f.DENS.corte) };
    const cods = {};
    f.LS_FILAS.forEach((r) => { if (r.codigo && r.analito) cods[r.codigo] = { analito: r.analito, nivel: r.nivel, metodo: r.metodo }; });
    o.LAB_SEC = { nombre: v(f.LS_NOMBRE), texto: f.LS_FILAS.filter((r) => r.codigo && r.analito).map((r) => `${r.codigo};${r.analito};${r.nivel};${r.metodo}`).join("\n"), codigos: cods };
    for (const [k] of meta.columnas) o.COLUMNAS_BATCH[k] = v(f.COLUMNAS_BATCH[k]);
    for (const [k] of meta.tipos) o.TIPOS[k] = v(f.TIPOS[k]);
    return o;
  };
  async function guardarTodo() {
    err.textContent = "";
    let cambios;
    try { cambios = await api("llamar", "parametros_cambios", [leer()]).catch((e) => { throw e; }); } catch (e) { err.textContent = "⚠ " + e.message; return; }
    if (!cambios.length) return aviso("No hay cambios en los parámetros.");
    const txt = cambios.slice(0, 20).map(([k, a, b]) => `${k}: ${a} → ${b}`).join("\n") + (cambios.length > 20 ? `\n… y ${cambios.length - 20} más` : "");
    if (!await confirmar("Guardar parámetros", `Se guardarán ${cambios.length} cambios:\n\n${txt}\n\nSe recalculará todo. ¿Continuar?`, "Guardar")) return;
    const r = await hacer("Guardando y recalculando…", () => llamar("parametros_guardar", leer()));
    if (r) { await ddActualizarElementos(); aviso("Parámetros guardados y recalculado.", "ok"); refrescar(); }
  }
  anadir(cont, h("h1", null, "Parámetros"),
    h("p", { class: "sub" }, "Valores iniciales del informe de setiembre 2026. Se guardan en el proyecto (Parametros/parametros.json) y cada cambio queda en el registro de actividad. Nota: el LPD de Cu y Mo del informe (0.003 y 0.001) difiere del guardado en Qorec (0.03 y 0.0025); confirme cuál corresponde."),
    h("div", { class: "fila" }, h("button", { class: "pri", onclick: guardarTodo }, "Guardar y recalcular"),
      h("button", { onclick: async () => { const d = await hacer("", () => llamar("parametros_defecto")); if (d) { ddParametrosForm(cont, d); err.textContent = ""; document.querySelector(".pagina .err").textContent = "Valores del informe cargados en el formulario; presione Guardar para aplicarlos."; } } }, "Restablecer valores del informe"),
      h("button", { "data-guia": "param-importar", onclick: async () => { const r = await hacer("", () => api("dialogo_archivos", "json", false)); if (r && r.length) { const d = await hacer("", () => llamar("parametros_importar", r[0])); if (d) { ddParametrosForm(cont, d); document.querySelector(".pagina .err").textContent = "Parámetros cargados en el formulario; presione Guardar para aplicarlos."; } } } }, "Importar parámetros…"),
      h("button", { title: "Un solo Excel con parámetros, estándares y leyendas: descárguelo, edítelo e impórtelo", onclick: async () => {
        const r = await hacer("", () => api("dialogo_guardar", "Configuracion_QAQC.xlsx", "excel"));
        if (r) { await hacer("Creando el libro…", () => llamar("config_exportar", r)); aviso("Libro de configuración creado: " + r, "ok", 8000); }
      } }, "Descargar libro de configuración…"),
      h("button", { class: "pri", onclick: async () => {
        const r = await hacer("", () => api("dialogo_archivos", "excel", false));
        if (!r || !r.length) return;
        const v = await hacer("Leyendo el libro…", () => llamar("config_vista", r[0]));
        if (!v) return;
        const txt = v.cambios.length ? v.cambios.slice(0, 25).map((c) => `• ${c[0]}: ${c[1]} → ${c[2]}`).join("\n") + (v.cambios.length > 25 ? `\n… y ${v.cambios.length - 25} más` : "") : "(sin cambios respecto a lo guardado)";
        if (!await confirmar("Importar libro de configuración", `Hojas leídas: ${v.hojas.join(", ")}.\nSe aplicarán ${v.cambios.length} cambios:\n\n${txt}\n\nSe recalculará todo. ¿Continuar?`, "Aplicar")) return;
        const x = await hacer("Aplicando y recalculando…", () => llamar("config_aplicar", r[0]));
        if (x) { await ddActualizarElementos(); aviso(`Configuración aplicada (${x.hojas.join(", ")}).`, "ok", 8000); refrescar(); }
      } }, "Importar libro de configuración…")),
    err, tarjeta("Elementos", g_elem),
    h("div", { class: "cols dos" }, tarjeta("Límites de detección (%, Ag en g/t)", g_lim), tarjeta("Duplicados (método hiperbólico)", g_dup, h("p", { class: "nota" }, "m = (2+e)/(2−e);  b = LPD × F;  f(x) = √(m²x² + b²)"))),
    h("div", { class: "cols dos" }, tarjeta("Estándares: mejor valor (BV)", g_bv), tarjeta("Blancos y valores fuera de rango", g_bl)),
    tarjeta("Certificado de los estándares: 2SD del mejor valor (ppm; Ag en g/t) — solo para la Tabla 7 del informe", g_2sd),
    tarjeta("Alcance del informe y datos manuales", g_alc),
    tarjeta("Laboratorio secundario: códigos de servicio validados", g_lsec),
    h("div", { class: "cols dos" }, tarjeta("Avanzado: columnas del batch", g_cols), tarjeta("Avanzado: texto de cada tipo (columna QC)", g_tipos)));
}

/* ------------------------------------------------------------ datos */
async function ddDatos(cont) {
  const q = DD.datos;
  cont.className = "pagina fija";
  const d = await llamar("datos", q.batch, q.tipo, q.buscar, q.solo);
  anadir(cont, h("h1", null, "Datos"), h("p", { class: "sub" }, "Tabla maestra con cambios aplicados (una fila por muestra). Clic derecho sobre una fila para omitirla, cambiar su control o intercambiar códigos: se registra en la bitácora con su justificación; el dato crudo no se toca."));
  if (d.vacio) return anadir(cont, tablaVacia("Cargue el batch y las leyes para ver los datos."));
  const buscar = h("input", { value: q.buscar, placeholder: "Código de laboratorio o sondaje…", style: { flex: 1, minWidth: "200px" } });
  let tmp; buscar.addEventListener("input", () => { clearTimeout(tmp); tmp = setTimeout(() => { q.buscar = buscar.value; refrescarSinPerderFoco(); }, 350); });
  const refrescarSinPerderFoco = async () => { await irA(Modulo.actual); const b = document.querySelector(".pagina input[placeholder^='Código']"); if (b) { b.focus(); b.setSelectionRange(b.value.length, b.value.length); } };
  const solo = h("input", { type: "checkbox", checked: q.solo, onchange: (ev) => { q.solo = ev.target.checked; refrescar(); } });
  anadir(cont, h("div", { class: "fila" }, "Batch", selectorDe(["Todos", ...d.batches], q.batch, (v) => { q.batch = v; refrescar(); }),
    "Tipo", selectorDe(["Todos", ...d.tipos], q.tipo, (v) => { q.tipo = v; refrescar(); }), buscar, h("label", null, solo, " Solo muestras con ajuste")),
    h("p", { class: "nota" }, `Mostrando ${Math.min(d.total, d.tope)} de ${d.total} muestras` + (d.total > d.tope ? " (use los filtros para acotar)." : ".")),
    h("div", { class: "crece", style: { minHeight: 0, display: "flex" } }, tabla(d, { tenue: d.omitidas, menu: (i, ev) => ddMenuDato(d.filas[i][4], d.filas[i][5], ev) })));
}
function ddMenuDato(cod, tipoActual, ev) {
  menuContextual(ev, [
    { texto: `Omitir ${cod}`, accion: () => ddAjuste(cod, "Omitir") },
    { texto: "Cambiar control…", accion: () => ddAjuste(cod, "Cambiar Control", tipoActual) },
    { texto: "Intercambiar con otro código…", accion: () => ddAjuste(cod, "Intercambiar") }, "-",
    { texto: "Quitar los ajustes de esta muestra", accion: async () => { await hacer("Recalculando…", () => llamar("quitar_ajustes", cod)); refrescar(); } }]);
}
async function ddAjuste(cod, accion, tipoActual = "") {
  let nuevo = "", padre = "";
  if (accion === "Cambiar Control") {
    const b = await llamar("bitacora");
    nuevo = await pedir("Cambiar control", `Nuevo control de ${cod}:`, b.tipos.includes(tipoActual) ? tipoActual : b.tipos[0], "text", b.tipos); if (nuevo == null) return;
    padre = await pedir("Muestra padre (opcional)", "Código de la muestra padre (vacío = la anterior):"); if (padre == null) return;
  } else if (accion === "Intercambiar") {
    nuevo = ((await pedir("Intercambiar", `Intercambiar el control de ${cod} con el código:`)) || "").trim(); if (!nuevo) return;
  }
  const obs = ((await pedir("Justificación", "Observaciones (obligatorio, queda en la bitácora):")) || "").trim();
  if (!obs) return informar("Justificación requerida", "No se registró el ajuste: la bitácora necesita una justificación.");
  const r = await hacer("Recalculando…", () => llamar("ajuste_rapido", cod, accion, nuevo, padre, obs));
  if (r) { aviso(`${accion} ${cod}: recalculado.`, "ok"); refrescar(); }
}

/* ------------------------------------------------------------ ajustes (bitacora) */
async function ddAjustes(cont) {
  cont.className = "pagina fija";
  const b = await llamar("bitacora");
  let filas = b.filas.map((f) => [...f]);
  const cuerpo = h("div", { class: "tabla crece" }), error = h("div", { class: "err", style: { whiteSpace: "pre-wrap" } }, b.problemas.length ? "⚠ " + b.problemas.join("\n⚠ ") : "");
  const quitar = new Set();
  function pintar() {
    const cab = ["", "Código de lab", "Acción", "Nuevo código / control", "Muestra padre", "Observaciones (justificación)"];
    const tr = filas.map((f, i) => h("tr", null,
      h("td", null, h("input", { type: "checkbox", onchange: (ev) => (ev.target.checked ? quitar.add(i) : quitar.delete(i)) })),
      h("td", null, h("input", { value: f[0], onchange: (ev) => (f[0] = ev.target.value.trim()) })),
      h("td", null, selectorDe(b.acciones, f[1], (v) => (f[1] = v))),
      h("td", null, h("input", { value: f[2], onchange: (ev) => (f[2] = ev.target.value) })),
      h("td", null, h("input", { value: f[3], onchange: (ev) => (f[3] = ev.target.value) })),
      h("td", null, h("input", { value: f[4], style: { minWidth: "380px" }, onchange: (ev) => (f[4] = ev.target.value) }))));
    vaciar(cuerpo).append(h("table", null, h("thead", null, h("tr", null, cab.map((c) => h("th", null, c)))), h("tbody", null, tr)));
  }
  async function guardar(forzar = false) {
    const r = await hacer("Guardando y recalculando…", () => llamar("bitacora_guardar", filas.filter((f) => f[0].trim()), forzar));
    if (!r) return;
    if (!r.guardado) {
      if (await confirmar("La bitácora tiene advertencias", r.advertencias.join("\n") + "\n\n¿Guardar de todos modos? (los ajustes inválidos se ignoran)", "Guardar igual")) return guardar(true);
      error.textContent = "⚠ " + r.advertencias.join("\n⚠ "); return;
    }
    aviso("Bitácora guardada y recalculada.", "ok"); refrescar();
  }
  pintar();
  anadir(cont, h("h1", null, "Ajustes (bitácora)"),
    h("p", { class: "sub" }, "Omitir excluye la muestra y su par; Intercambiar permuta la etiqueta de control entre dos códigos (no los valores); Cambiar Control cambia el control y/o fija la muestra padre. El dato crudo no se modifica: los resultados se calculan «Original» (sin cambios) y «Con cambios»."),
    h("div", { class: "fila" }, h("button", { onclick: () => { filas.push(["", "Omitir", "", "", ""]); pintar(); } }, "Agregar fila"),
      h("button", { onclick: () => { filas = filas.filter((_, i) => !quitar.has(i)); quitar.clear(); pintar(); } }, "Quitar filas marcadas"),
      h("button", { "data-guia": "bitacora-importar", onclick: async () => { const r = await hacer("", () => api("dialogo_archivos", "csv", false)); if (r && r.length) { const x = await hacer("", () => llamar("bitacora_importar", r[0])); if (x) { filas = x.filas; pintar(); aviso(`${filas.length} ajustes leídos; presione «Guardar y recalcular» para aplicarlos.`); } } } }, "Importar CSV…"),
      h("button", { onclick: async () => { const r = await hacer("", () => api("dialogo_guardar", "ajustes_bitacora.csv", "csv")); if (r) { await hacer("", () => llamar("bitacora_exportar", r, filas)); aviso("Bitácora exportada.", "ok"); } } }, "Exportar CSV…"),
      h("span", { class: "espacio" }), h("button", { onclick: refrescar }, "Descartar cambios"), h("button", { class: "pri", onclick: () => guardar(false) }, "Guardar y recalcular")),
    cuerpo, error);
}

/* ------------------------------------------------------------ resultados */
async function ddResultados(cont) {
  cont.className = "pagina fija";
  const con = DD.verResultados !== false;
  const r = await llamar("resultados", con);
  anadir(cont, h("h1", null, "Resultados"));
  if (r.vacio) return anadir(cont, h("p", { class: "nota" }, r.nota));
  const ext = h("input", { type: "number", min: 0, value: r.control_externo, style: { width: "100px" }, onchange: async (ev) => { await hacer("Recalculando…", () => llamar("set_control_externo", ev.target.value)); refrescar(); } });
  anadir(cont, h("div", { class: "fila" }, "Versión:", selectorDe([[1, "Con cambios (bitácora aplicada)"], [0, "Original (sin cambios)"]], con ? 1 : 0, (v) => { DD.verResultados = v === "1"; refrescar(); }),
    h("span", { style: { width: "16px" } }), "Control externo (dato manual):", ext), h("p", { class: "nota" }, r.nota));
  DD.tabRes = DD.tabRes || r.orden[0];
  const area = h("div", { class: "crece", style: { display: "flex", minHeight: 0 } }), tabs = h("div", { class: "tabs" });
  function mostrar(clave) {
    DD.tabRes = clave;
    [...tabs.children].forEach((b, i) => b.classList.toggle("sel", r.orden[i] === clave));
    const t = r.tablas[clave], opc = { clase: "alta" };
    if (clave === "T4_Exactitud" && con) opc.extra = [
      { titulo: "Round Robin", celda: (i) => selectorDe(["", "Consistente", "Inconsistente"], r.manual[i].rr, (v) => llamar("set_manual", "rr", r.manual[i].clave, v)) },
      { titulo: "Estado certificado", celda: (i) => selectorDe(["", "Certificado", "Provisional"], r.manual[i].certificado, (v) => llamar("set_manual", "certificado", r.manual[i].clave, v)) }];
    vaciar(area).append(tabla(t, opc));
  }
  r.orden.forEach((k) => tabs.append(h("button", { onclick: () => mostrar(k) }, r.tablas[k].titulo)));
  anadir(cont, tabs, area); mostrar(r.orden.includes(DD.tabRes) ? DD.tabRes : r.orden[0]);
}

/* ------------------------------------------------------------ graficos */
async function ddGraficos(cont) {
  cont.className = "pagina fija";
  const g = DD.graf;
  const area = h("div", { class: "imagen-cont crece" }), nota = h("p", { class: "nota" }), expl = h("div");
  const tipos = DD_CATS[g.cat];
  const sel = (opc, val, f) => selectorDe(opc, val, f);
  const mover = (d) => { g.elem = DD_ELEM[(DD_ELEM.indexOf(g.elem) + d + DD_ELEM.length) % DD_ELEM.length]; refrescar(); };
  anadir(cont, h("h1", null, "Gráficos"),
    h("div", { class: "fila" }, "Gráfico", sel(Object.keys(DD_CATS), g.cat, (v) => { g.cat = v; g.tipo = 0; refrescar(); }),
      "Control", sel(tipos.length ? tipos.map((t, i) => [i, t]) : [[0, "—"]], g.tipo, (v) => { g.tipo = +v; pintar(); }, { disabled: !tipos.length }),
      "Elemento", sel(DD_ELEM, g.elem, (v) => { g.elem = v; pintar(); }), "Versión", sel([[1, "Con cambios"], [0, "Original"]], g.ver ? 1 : 0, (v) => { g.ver = v === "1"; pintar(); }),
      h("button", { onclick: () => mover(-1) }, "◀"), h("button", { onclick: () => mover(1) }, "▶")), area, nota, expl);
  async function pintar(reiniciar = true) {
    if (reiniciar) { DD.vista.xlim = DD.vista.ylim = null; }
    const r = await hacer("Dibujando…", () => llamar("grafico", g.cat, g.tipo, g.elem, g.ver, DD.vista));
    if (!r) return;
    vaciar(area); vaciar(expl); nota.textContent = "";
    if (r.vacio) return (nota.textContent = "Cargue el batch y las leyes para ver los gráficos.");
    area.append(visorAvanzado(r, DD.vista, () => pintar(false), (d) => { g.cat = d.cat; g.tipo = d.tipo; g.elem = d.elem; refrescar(); })); nota.textContent = r.nota;
    expl.append(explicacionGrafico(r.explicacion));
  }
  pintar();
}

/* ------------------------------------------------------------ resumen QAQC (vista previa y exportacion) */
async function ddResumenQAQC(cont) {
  const q = DD.resumen = DD.resumen || { ver: true };
  const R = await hacer("Calculando el resumen…", () => llamar("resumen_qaqc", q.ver ? "Con cambios" : "Original"));
  anadir(cont, h("h1", null, "Resumen QAQC"), h("p", { class: "sub" }, "Vista previa del resumen que se exporta a Excel: ratio de inserción, precisión, exactitud, contaminación y límites. Haga clic en una fila para ir al gráfico de ese control y elemento."));
  if (!R) return;
  anadir(cont, h("div", { class: "fila" }, "Versión", selectorDe([[1, "Con cambios (bitácora aplicada)"], [0, "Original (sin cambios)"]], q.ver ? 1 : 0, (v) => { q.ver = v === "1"; refrescar(); }),
    h("span", { class: "espacio" }),
    h("button", { class: "pri", onclick: async () => {
      const ruta = await hacer("", () => api("dialogo_guardar", q.ver ? "Resumen_QAQC.xlsx" : "Resumen_QAQC_original.xlsx", "excel")); if (!ruta) return;
      const r = await hacer("Creando el resumen…", () => llamar("exportar_resumen_qaqc", ruta, q.ver ? "Con cambios" : "Original", null)); if (r) aviso("Resumen creado: " + r.ruta, "ok", 9000);
    } }, "Exportar a Excel…")), h("p", { class: "nota" }, `${R.titulo} · ${R.alcance}`));
  const irAlGrafico = (d) => { Object.assign(DD.graf, { cat: d.cat, tipo: d.tipo, elem: d.elem }); irAPagina("Gráficos"); };
  const claseDe = (v) => ({ Excelente: "baja", Aceptable: "baja", Marginal: "media", Cuestionable: "media", Pobre: "alta", Inaceptable: "alta" })[v] || "";
  R.bloques.forEach((b) => {
    const filas = b.filas.map((f, i) => {
      const d = b.destinos ? b.destinos[i] : null;
      return h("tr", { class: d ? "fila-link" : "", title: d ? "Clic: ver el gráfico" : "", onclick: d ? () => irAlGrafico(d) : null },
        f.map((v, j) => h("td", { class: (typeof v === "number" ? "n " : "") + (b.cabecera[j] && /Clase|Precisión/.test(b.cabecera[j]) ? "c-" + claseDe(v) : "") }, v === null || v === undefined ? "" : (typeof v === "number" && !Number.isInteger(v) ? String(+v.toPrecision(5)) : String(v)))));
    });
    anadir(cont, tarjeta(b.titulo, h("div", null,
      (b.previas || []).map((p) => h("p", { class: "nota", style: { margin: "0 0 4px" } }, p.join(" "))),
      h("div", { class: "tabla" }, h("table", null, h("thead", null, h("tr", null, b.cabecera.map((c) => h("th", null, c)))), h("tbody", null, filas))))));
  });
}

/* ------------------------------------------------------------ laboratorio secundario */
async function ddLabSec(cont) {
  cont.className = "pagina";
  const E = await llamar("labsec_estado");
  anadir(cont, h("h1", null, "Laboratorio secundario"),
    h("p", { class: "sub" }, "Nivel de precisión laboratorio primario – laboratorio secundario: las muestras ASSAY re-ensayadas se comparan con el método hiperbólico (duplicado de pulpa) y con la regresión RMA."));
  if (!E.presente) {
    anadir(cont, tarjeta("Sin datos del laboratorio secundario", h("div", null,
      h("p", null, "En «Entradas» cargue el batch del laboratorio secundario (BATCH_LAB_SEC), los Excel de resultados y, opcionalmente, el informe de ensayo en PDF."),
      h("button", { class: "pri", onclick: () => irAPagina("Entradas") }, "Ir a Entradas"))));
    return;
  }
  if (E.avisos.length || E.codigos_nuevos.length) anadir(cont, tarjeta("Advertencias", h("div", null, E.avisos.map((a) => h("p", { class: "err", style: { margin: "0 0 6px" } }, "⚠ " + a)),
    E.codigos_nuevos.length ? h("div", { class: "fila" }, h("button", { class: "pri", onclick: async () => {
      const txt = E.codigos_nuevos.map((c) => `${c.codigo}  ${c.analito}  (${c.nivel}${c.metodo ? ", " + c.metodo : ""})`).join("\n");
      if (!await confirmar("Agregar códigos validados", `Se agregarán a la lista validada del laboratorio secundario (puede ajustar el nivel o el método luego en Parámetros):\n\n${txt}\n\nAgréguelos solo si verificó el método de ensayo.`, "Agregar")) return;
      const r = await hacer("Guardando y recalculando…", () => llamar("labsec_agregar_codigos", E.codigos_nuevos));
      if (r) { aviso(`${r.agregados} códigos agregados a la lista validada.`, "ok"); refrescar(); }
    } }, `Validar y agregar ${E.codigos_nuevos.length} código(s) nuevo(s)`)) : null)));
  anadir(cont, h("p", { class: "nota" }, `Resultados: ${E.entregas.join(", ") || "—"}.  Informe de ensayo: ${E.informes.join(" · ") || "sin PDF"}.`));
  if (E.fuera) anadir(cont, tarjeta("Batches fuera del análisis", h("p", { class: "err", style: { margin: 0 } }, "⚠ " + E.fuera)));
  if (!E.resumen) { anadir(cont, h("p", { class: "nota" }, "Aún no hay pares primario–secundario (revise que el batch, las leyes del primario y los resultados del secundario compartan códigos).")); return; }
  const g = DD.labsec = DD.labsec || { tipo: 0, elem: E.elementos[0] };
  if (!E.elementos.includes(g.elem)) g.elem = E.elementos[0];
  const area = h("div", { class: "imagen-cont" }), nota = h("p", { class: "nota" }), expl = h("div");
  async function pintar(reiniciar = true) {
    if (reiniciar) { DD.vista.xlim = DD.vista.ylim = null; }
    const r = await hacer("Dibujando…", () => llamar("labsec_grafico", g.tipo, g.elem, null, DD.vista));
    if (!r) return;
    vaciar(area); vaciar(expl); nota.textContent = "";
    if (r.vacio) return (nota.textContent = "Sin pares para este gráfico.");
    area.append(visorAvanzado(r, DD.vista, () => pintar(false))); nota.textContent = r.nota; expl.append(explicacionGrafico(r.explicacion));
  }
  anadir(cont, tarjeta("Resumen por elemento", tabla(E.resumen, { clase: "alta" })),
    E.sondajes ? tarjeta("Muestras re-ensayadas por sondaje", tabla(E.sondajes, { clase: "alta" })) : null,
    h("div", { class: "fila" }, "Gráfico", selectorDe(E.tipos.map((t, i) => [i, t]), g.tipo, (v) => { g.tipo = +v; pintar(); }),
      "Elemento", selectorDe(E.elementos, g.elem, (v) => { g.elem = v; pintar(); }),
      h("span", { class: "espacio" }), h("button", { onclick: async () => {
        const r = await hacer("", () => api("dialogo_guardar", "Laboratorio_secundario.xlsx", "excel"));
        if (r) { await hacer("Creando el Excel…", () => llamar("labsec_exportar", r)); aviso("Excel creado: " + r, "ok", 8000); }
      } }, "Exportar Excel…")),
    area, nota, expl);
  pintar();
}

/* ------------------------------------------------------------ densidad */
async function ddDensidad(cont) {
  const q = DD.dens;
  const r = await llamar("densidad", q.grupo, q.it);
  anadir(cont, h("h1", null, "Densidad (SG)"), h("p", { class: "sub" }, r.info),
    h("div", { class: "fila" }, "Agrupar por", selectorDe(["Alteración", "Litología"], q.grupo, (v) => { q.grupo = v; refrescar(); }),
      "Depuración", selectorDe([[0, "Original"], [1, "1.ª iteración"], [2, "2.ª iteración (informe)"]], q.it, (v) => { q.it = +v; refrescar(); })));
  if (!r.vacio) anadir(cont, h("div", { style: { textAlign: "center", marginBottom: "14px" } }, imagenInteractiva(r)), tabla(r.tabla, { clase: "alta" }));
  if (!r.vacio) await ddDensidadDetalle(cont, q);
  await ddLeyendas(cont);
}

/* Densidad: iteraciones a ±3SD, muestras excluidas, grafico por alteracion y exportacion al formato de referencia */
async function ddDensidadDetalle(cont, q) {
  let D;
  try { D = await llamar("densidad_detalle", q.grupo); } catch (e) { return; }
  const g = DD.densg = DD.densg || { codigo: null, it: 1 };
  if (!D.grupos.some(([c]) => c === g.codigo)) g.codigo = D.grupos[0][0];
  const area = h("div", { class: "imagen-cont" });
  async function pintar() {
    const r = await hacer("Dibujando…", () => llamar("densidad_grafico_grupo", q.grupo, g.codigo, g.it, DD.vista));
    if (!r) return;
    vaciar(area).append(visorAvanzado(r, DD.vista, pintar));
  }
  const modos = [[0, "Resumen — datos originales"], [1, "Resumen — 1.ª iteración"], [2, "Resumen — 2.ª iteración"]];
  let itTabla = 2;
  const cajaTabla = h("div");
  const pintarTabla = () => vaciar(cajaTabla).append(tabla(D.resumen[itTabla], { clase: "alta" }));
  pintarTabla();
  anadir(cont,
    tarjeta("Iteraciones a ±3SD", h("div", null,
      h("p", { class: "nota" }, "1.ª iteración: se excluyen las muestras fuera de media ± 3SD de los datos originales de cada grupo. 2.ª iteración: se recalculan la media y la SD con las que quedaron y se vuelven a excluir las que exceden ± 3SD. «Descartados» es acumulado."),
      h("div", { class: "fila" }, "Ver", selectorDe(modos, itTabla, (v) => { itTabla = +v; pintarTabla(); }),
        h("span", { class: "espacio" }), h("button", { class: "pri", title: "Excel con el formato Resumen Estadístico + Datos Detalle", onclick: async () => {
          const ruta = await hacer("", () => api("dialogo_guardar", `Densidad_SG_${q.grupo === "Alteración" ? "alter" : "lito"}.xlsx`, "excel")); if (!ruta) return;
          const x = await hacer("Exportando…", () => llamar("densidad_exportar", ruta, q.grupo)); if (x) aviso(`Excel creado (${x.muestras} muestras): ${x.ruta}`, "ok", 9000);
        } }, "Exportar Excel de densidad…")), cajaTabla)),
    tarjeta(`Muestras excluidas (${D.n_excluidas})`, D.excluidas ? tabla(D.excluidas, { clase: "alta" }) : h("p", { class: "nota" }, "Ninguna muestra excede ± 3SD en estas iteraciones.")),
    tarjeta(`Gráfico por ${q.grupo === "Alteración" ? "alteración" : "litología"}`, h("div", null,
      h("div", { class: "fila" }, q.grupo, selectorDe(D.grupos.map(([c, n]) => [c, `${c} — ${n}`]), g.codigo, (v) => { g.codigo = +v; DD.vista.xlim = DD.vista.ylim = null; pintar(); }),
        "Iteración", selectorDe([[0, "Original"], [1, "1.ª iteración"], [2, "2.ª iteración"]], g.it, (v) => { g.it = +v; pintar(); })),
      area)));
  pintar();
}

/* Leyendas de alteracion y litologia: internas, editables y con importacion por plantilla */
async function ddLeyendas(cont) {
  const L = await llamar("leyendas");
  let datos = JSON.parse(JSON.stringify(L.leyendas)), tipo = "alter";
  const caja = h("div"), aviso_sin = h("div");
  const pintar = () => {
    vaciar(caja); vaciar(aviso_sin);
    const filas = datos[tipo];
    const sin = L.sin_leyenda[tipo];
    if (sin.length) anadir(aviso_sin, h("p", { class: "err", style: { margin: "0 0 8px" } }, `⚠ Códigos de la densidad sin descripción: ${sin.join(", ")}. Agrégalos abajo (Agregar fila) y guarda.`));
    const tr = filas.map((f, i) => h("tr", null,
      h("td", null, h("input", { class: "num", value: f[0], style: { width: "80px" }, onchange: (ev) => (f[0] = ev.target.value.trim()) })),
      h("td", null, h("input", { value: f[1], style: { minWidth: "320px" }, onchange: (ev) => (f[1] = ev.target.value) })),
      h("td", null, h("input", { value: f[2], style: { width: "110px" }, onchange: (ev) => (f[2] = ev.target.value) })),
      h("td", null, h("button", { class: "chico", title: "Quitar esta fila", onclick: () => { filas.splice(i, 1); pintar(); } }, "✕"))));
    anadir(caja, h("div", { class: "tabla", style: { maxHeight: "340px" } }, h("table", null,
      h("thead", null, h("tr", null, ["Código", "Descripción", "Abreviatura", ""].map((c) => h("th", null, c)))), h("tbody", null, tr))));
  };
  const pestanas = h("div", { class: "tabs" }, Object.entries(L.titulos).map(([k, t]) => h("button", { class: k === tipo ? "sel" : "", onclick: (ev) => {
    tipo = k; [...ev.target.parentNode.children].forEach((b) => b.classList.toggle("sel", b === ev.target)); pintar(); } }, t)));
  const guardar = async () => {
    const r = await hacer("Guardando…", () => llamar("leyendas_guardar", datos));
    if (r) { aviso("Leyendas guardadas.", "ok"); refrescar(); }
  };
  const importar = async () => {
    const rutas = await hacer("", () => api("dialogo_archivos", "tabla", false));
    if (!rutas || !rutas.length) return;
    const r = await hacer("Leyendo…", () => llamar("leyendas_importar", rutas[0], datos));
    if (r) { datos = r.leyendas; pintar(); aviso(`Leídos: ${r.leidos.alter ?? 0} alteraciones y ${r.leidos.lito ?? 0} litologías (combinados con la lista). Revisa y presiona «Guardar leyendas».`, "", 9000); }
  };
  const plantilla = async () => {
    const ruta = await hacer("", () => api("dialogo_guardar", "Plantilla_leyendas.xlsx", "excel"));
    if (ruta) { const r = await hacer("", () => llamar("leyendas_plantilla", ruta)); if (r) { aviso("Plantilla guardada: " + r.ruta, "ok", 8000); abrirRuta(r.ruta); } }
  };
  const restablecer = async () => {
    if (!await confirmar("Restablecer leyendas", "Se descartan las leyendas editadas de este proyecto y se vuelve a los valores internos. ¿Continuar?", "Restablecer")) return;
    if (await hacer("", () => llamar("leyendas_restablecer"))) refrescar();
  };
  anadir(cont, tarjeta("Leyendas de alteración y litología",
    h("p", { class: "nota" }, "Ya vienen incluidas en la aplicación (" + (L.propias ? "este proyecto tiene leyendas propias" : "valores internos") + "). Para agregar códigos nuevos, usa «Agregar fila» o importa un Excel/CSV con la plantilla; los códigos que ya existen se actualizan y los nuevos se agregan."),
    aviso_sin, pestanas, caja,
    h("div", { class: "fila", style: { marginTop: "10px", marginBottom: 0 } },
      h("button", { onclick: () => { datos[tipo].push(["", "", ""]); pintar(); } }, "Agregar fila"),
      h("button", { onclick: importar }, "Importar Excel / CSV…"),
      h("button", { onclick: plantilla }, "Descargar plantilla…"),
      h("button", { onclick: restablecer }, "Restablecer a los valores internos"),
      h("span", { class: "espacio" }), h("button", { class: "pri", onclick: guardar }, "Guardar leyendas"))));
  pintar();
}

/* ------------------------------------------------------------ round robin */
async function ddRoundRobin(cont) {
  const q = DD.rr;
  const r = await llamar("rr", q.std, q.elem);
  anadir(cont, h("h1", null, "Round Robin"), h("p", { class: "sub" }, "Comparación interlaboratorio de los estándares. Mean y ±2SD/±3SD son los valores de consenso del archivo (no se recalculan). Cu, Mo, As y Zn en %, Ag en g/t."));
  if (r.vacio) return anadir(cont, h("p", { class: "nota" }, "Agregue el Excel de Round Robin en Entradas para ver este módulo."));
  q.std = r.estandar;
  anadir(cont, h("div", { class: "fila" }, "Estándar", selectorDe(r.estandares, r.estandar, (v) => { q.std = v; refrescar(); }),
    "Elemento", selectorDe(DD_ELEM, q.elem, (v) => { q.elem = v; refrescar(); }), h("span", { class: "espacio" }),
    h("button", { onclick: async () => { const x = await hacer("", () => llamar("rr_aplicar")); if (x) aviso(x.mensaje, "ok", 8000); } }, "Aplicar sugerencias a la tabla de exactitud")),
    h("div", { style: { textAlign: "center", marginBottom: "14px" } }, imagenInteractiva(r)),
    r.sugerencia ? tarjeta("Sugerencia Consistente / Inconsistente", tabla(r.sugerencia, { clase: "baja" })) : null,
    tarjeta("Resumen por laboratorio", tabla(r.laboratorios, { clase: "alta" })));
}

/* ------------------------------------------------------------ consultas hechas */
async function ddConsultas(cont) {
  const lista = await llamar("consultas");
  const q = DD.cons = DD.cons || { clave: lista[0].clave, elem: "Todos", ver: true, limitar: false };
  const info = lista.find((c) => c.clave === q.clave) || lista[0];
  let B = null;
  try { B = await llamar("informe_batches"); } catch (e) { B = null; }
  const selB = B && B.batches.length ? ddSelectorBatches(B, "Marque los batches de la consulta (solo se usan si activa «Limitar a los batches marcados»).") : null;
  const limitar = h("input", { type: "checkbox", checked: q.limitar, onchange: () => { q.limitar = limitar.checked; } });
  const salida = h("div");
  const lotes = () => (q.limitar && selB ? [...selB.elegidos].sort((a, b) => a - b) : null);
  const args = () => [q.clave, q.elem, lotes(), q.ver];
  const ejecutar = async () => {
    if (q.limitar && selB && !selB.elegidos.size) return aviso("Marque al menos un batch o desactive el límite.", "error");
    const r = await hacer("Consultando…", () => llamar("consulta", ...args()));
    if (!r) return;
    vaciar(salida);
    anadir(salida, h("p", { class: "sub" }, `${r.titulo}: ${r.filas.toLocaleString("es-PE")} filas` + (r.filas > 500 ? " (se muestran las primeras 500; exporte a Excel para verlas todas)" : "")),
      r.filas ? tabla(r.tabla, { clase: "alta" }) : h("p", { class: "nota" }, "Ninguna fila cumple esta consulta con la selección actual."));
  };
  anadir(cont, h("h1", null, "Consultas"), h("p", { class: "sub" }, "Listas hechas sobre los resultados del proyecto: elija una, ajuste el elemento o los batches y expórtela a Excel."),
    h("div", { class: "fila" }, "Consulta", selectorDe(lista.map((c) => [c.clave, c.titulo]), q.clave, (v) => { q.clave = v; refrescar(); }),
      "Elemento", selectorDe(["Todos", ...DD_ELEM], q.elem, (v) => { q.elem = v; }, { disabled: !info.elemento }),
      "Versión", selectorDe([[1, "Con cambios"], [0, "Original"]], q.ver ? 1 : 0, (v) => { q.ver = v === "1"; }),
      h("button", { class: "pri", onclick: ejecutar }, "Consultar"),
      h("button", { onclick: async () => {
        const ruta = await hacer("", () => api("dialogo_guardar", `Consulta_${q.clave}.xlsx`, "excel"));
        if (!ruta) return;
        const [c, e, b, v] = args();
        const r = await hacer("Exportando…", () => llamar("consulta_exportar", c, ruta, e, b, v));
        if (r) aviso(`Exportado (${r.filas} filas): ${r.ruta}`, "ok", 8000);
      } }, "Exportar a Excel…")),
    h("p", { class: "nota" }, info.descripcion),
    manualConsultas(lista, [
      { clave: "blancos_fallidos", uso: "Lista los blancos cuya ley supera el límite seguro, de mayor a menor.", ejemplo: "Un blanco grueso con Cu 127 veces el límite: revisar si hubo arrastre de la muestra anterior o un error de rotulado." },
      { clave: "duplicados_error", uso: "Pares de duplicados fuera de la hipérbola con su error relativo.", ejemplo: "Enviar al laboratorio los duplicados de pulpa con error para que los reanalice." },
      { clave: "duplicados_mayor", uso: "Los 30 pares más dispares aunque estén dentro del límite.", ejemplo: "Detectar duplicados que pasan, pero cerca del límite, antes de que sean un problema." },
      { clave: "estandares_fuera", uso: "Estándares fuera de ±3SD o sospechosos (±2SD, rachas).", ejemplo: "Ver qué estándares salieron mal en un elemento para pedir su reanálisis o revisar si están mal rotulados." },
      { clave: "resumen_batch", uso: "Muestras ordinarias, controles y ratio de inserción por batch.", ejemplo: "Comprobar que cada batch trae el 10 % de controles que exige el programa." },
      { clave: "error_batch", uso: "Tasa de error de cada control en cada batch.", ejemplo: "Ubicar el batch que empeoró la precisión del Cu." },
      { clave: "controles_sondaje", uso: "Cuántas muestras de cada tipo hay por sondaje.", ejemplo: "Verificar que un sondaje corto tiene su estándar, blanco y duplicado." },
      { clave: "leyes_altas", uso: "Las 30 muestras ordinarias con mayor ley.", ejemplo: "Revisar que las leyes más altas no sean errores de digitación o contaminación." }],
      (clave) => { q.clave = clave; refrescar(); }),
    tarjeta("Exportar la base de datos unida y el resumen", h("div", null,
      h("p", { class: "nota" }, "La base unida junta, en una sola tabla, el batch (sondaje, tramo, tipo de control) con las leyes del laboratorio. Se exporta todo el proyecto o solo los batches marcados abajo (active «Limitar a los batches marcados»). La densidad unida trae la matriz con el resultado del laboratorio y el estado en cada iteración."),
      h("div", { class: "fila" }, "Versión", selectorDe([[1, "Con cambios"], [0, "Original (sin cambios)"]], q.ver ? 1 : 0, (v) => { q.ver = v === "1"; }),
        h("button", { onclick: async () => {
          const ruta = await hacer("", () => api("dialogo_guardar", "Base_unida_QAQC.xlsx", "excel")); if (!ruta) return;
          const r = await hacer("Exportando la base (puede tardar)…", () => llamar("exportar_base_unida", ruta, lotes(), q.ver ? "Con cambios" : "Original")); if (r) aviso(`Base exportada (${r.filas.toLocaleString("es-PE")} filas): ${r.ruta}`, "ok", 9000);
        } }, "Base de datos unida…"),
        h("button", { onclick: async () => {
          const ruta = await hacer("", () => api("dialogo_guardar", "Densidad_unida.xlsx", "excel")); if (!ruta) return;
          const r = await hacer("Exportando la densidad…", () => llamar("exportar_densidad_unida", ruta, lotes())); if (r) aviso(`Densidad exportada (${r.filas} filas): ${r.ruta}`, "ok", 9000);
        } }, "Densidad unida…"),
        h("button", { class: "pri", onclick: async () => {
          const ruta = await hacer("", () => api("dialogo_guardar", q.ver ? "Resumen_QAQC.xlsx" : "Resumen_QAQC_original.xlsx", "excel")); if (!ruta) return;
          const r = await hacer("Creando el resumen…", () => llamar("exportar_resumen_qaqc", ruta, q.ver ? "Con cambios" : "Original", lotes())); if (r) aviso("Resumen creado: " + r.ruta, "ok", 9000);
        } }, "Resumen QAQC…")))),
    barraSQL([
      ["Archivos importados", "SELECT tipo, nombre, filas, importado_en FROM archivos WHERE activo = 1 ORDER BY id DESC"],
      ["Muestras del batch por tipo de control", "SELECT QC, COUNT(*) AS n FROM datos_batch GROUP BY QC ORDER BY n DESC"],
      ["Muestras de un sondaje", "SELECT BATCH, HOLE_NUMBER, Depth_From, Depth_To, QC, \"MUESTRA LAB2\" FROM datos_batch WHERE HOLE_NUMBER = 'MR25007-11'"],
      ["Resultados de laboratorio de una muestra", "SELECT cod_lab, variable, metodo, valor FROM lab_valores WHERE cod_lab = '26200821'"],
      ["Muestras con Cu mayor a 1 % (nivel traza)", "SELECT cod_lab, CAST(valor AS REAL) AS cu FROM lab_valores WHERE variable = 'Cu' AND metodo LIKE 'G0125%' AND CAST(valor AS REAL) > 1 ORDER BY cu DESC"],
      ["Muestras enviadas al laboratorio secundario por tipo", "SELECT QAQC, COUNT(*) AS n FROM datos_labsec_batch GROUP BY QAQC"]]),
    selB ? h("details", { style: { margin: "6px 0 10px" } }, h("summary", null, h("label", null, limitar, " Limitar a los batches marcados")), selB.el) : null,
    salida);
  if (selB) ejecutar();
}

/* ------------------------------------------------------------ exportar */
async function ddExportar(cont) {
  const cats = ["Duplicados", "Blancos", "Estándares", "LPD", "Round Robin", "Densidad", "Lab. secundario"], marcas = {};
  const excel = h("input", { type: "checkbox", checked: true });
  const ver = selectorDe(["Con cambios", "Original (sin cambios)", "Ambas versiones"], "Con cambios", () => {});
  const lista = h("div", { class: "lista", style: { maxHeight: "260px" } });
  let B = null;
  try { B = await llamar("informe_batches"); } catch (e) { B = null; }
  const selB = B && B.batches.length ? ddSelectorBatches(B, "Marque los batches que van en la exportación (Excel y PNG): tablas, gráficos y datos se calculan solo con ellos. Es la misma selección del informe Word; los parámetros guardados no cambian.") : null;
  anadir(cont, h("h1", null, "Exportar"), h("p", { class: "sub" }, "Destino: " + DD.info.resultados),
    selB ? tarjeta("Batches a exportar", selB.el) : null,
    tarjeta("Qué exportar", h("p", null, h("label", null, excel, " Libro de Excel con todas las tablas (T1–T7, sin ajustes, ajustes, parámetros, Round Robin, datos)")),
      cats.map((c) => h("p", { style: { margin: "4px 0" } }, h("label", null, (marcas[c] = h("input", { type: "checkbox", checked: ["Duplicados", "Blancos", "Estándares", "Lab. secundario"].includes(c) })), " Gráficos PNG: " + c + (c === "Lab. secundario" ? " (hipérbola, RMA, Q-Q, RD y Bland-Altman; si no hay datos no se genera nada)" : "")))),
      h("div", { class: "fila", style: { marginTop: "10px" } }, "Versión de los gráficos", ver)),
    tarjeta("Informe Word (REPORTE QA/QC)", h("p", { class: "nota" }, "Genera el informe con el formato del modelo: resumen, tablas 1 a 7, textos con las cifras calculadas, gráficos, densidad, conclusiones y Anexo 1. Los comentarios que no se pueden deducir de los datos se escriben en el formulario."),
      h("button", { class: "pri", onclick: ddInforme }, "Generar informe Word…")),
    h("div", { class: "fila" }, h("button", { class: "pri", onclick: async () => {
      if (selB && !selB.elegidos.size) return aviso("Seleccione al menos un batch para exportar.", "error");
      const r = await hacer("Exportando (puede tardar unos minutos con muchos gráficos)…", () => llamar("exportar", excel.checked, cats.filter((c) => marcas[c].checked), ver.value, selB ? [...selB.elegidos].sort((p, q) => p - q) : null));
      if (!r) return;
      anadir(vaciar(lista), r.archivos.map((a) => h("div", { class: "it" }, a)));
      aviso(`Exportado: ${r.archivos.length} archivos en ${r.carpeta}`, "ok", 9000);
    } }, "Exportar"), h("button", { onclick: () => abrirRuta(DD.info.resultados) }, "Abrir carpeta de resultados")), lista);
}

/* ------------------------------------------------------------ LPD */
async function ddLPD(cont) {
  cont.className = "pagina fija";
  const q = DD.lpd;
  anadir(cont, h("h1", null, "LPD — Límite práctico de detección"),
    h("p", { class: "sub" }, "Se grafica la ley original de cada duplicado contra su error relativo (ER = |orig − dup| / promedio × 100). A partir del gráfico se busca a mano el LPD (donde el error se estabiliza) y se guarda como parámetro del proyecto."));
  const sal = h("div", { class: "crece", style: { display: "flex", flexDirection: "column", minHeight: 0 } });
  const filtros = h("div", { class: "fila" });
  const desde = h("input", { value: q.desde, style: { width: "130px" }, inputMode: "numeric" }), hasta = h("input", { value: q.hasta, style: { width: "130px" }, inputMode: "numeric" });
  const elementos = h("div", { class: "tabs", style: { marginBottom: 0 } }, DD_ELEM.map((e) => h("button", { class: e === q.elem ? "sel" : "", onclick: () => { q.elem = e; refrescar(); } }, e)));
  const TIPOS = [["Duplicado Pulpa", "Duplicado de pulpa"], ["Duplicado Grueso (Rechazo)", "Duplicado grueso (rechazo)"], ["Duplicado Campo (ddh)", "Duplicado de campo"], ["Todos", "Todos los duplicados"]];
  anadir(filtros, "Tipo", selectorDe(TIPOS, q.tipo, (v) => { q.tipo = v; }),
    "Filtrar por", selectorDe([["ninguno", "Sin filtro"], ["cod", "Rango de COD_LAB"], ["batch", "Rango de batch"]], q.filtro, (v) => { q.filtro = v; }),
    "Desde", desde, "Hasta", hasta,
    h("button", { class: "pri", onclick: calcular }, "Calcular LPD"),
    h("button", { onclick: () => { q.tabla = !q.tabla; calcular(); } }, q.tabla ? "Ver gráfico" : "Tabla"));
  anadir(cont, elementos, filtros, sal);
  async function calcular() {
    q.desde = desde.value.trim(); q.hasta = hasta.value.trim();
    const r = await hacer("Calculando…", () => llamar("lpd_datos", q.elem, q.tipo, q.filtro, q.desde, q.hasta));
    if (!r) return;
    vaciar(sal);
    if (r.vacio) return anadir(sal, h("p", { class: "nota" }, "Cargue el batch y las leyes para calcular el LPD."));
    if (!desde.value && q.filtro !== "ninguno") { const [a, b] = r.rango[q.filtro]; desde.placeholder = a ?? ""; hasta.placeholder = b ?? ""; }
    let grafico = null;
    const inpLpd = h("input", { value: String(r.lpd), style: { width: "130px" }, oninput: () => grafico && grafico.poner(inpLpd.value) });
    const guardar = async () => {
      const x = await hacer("Guardando…", () => llamar("lpd_guardar", q.elem, inpLpd.value));
      if (x) { aviso(x.mensaje, "ok", 8000); calcular(); }
    };
    const cab = h("div", { class: "fila" }, h("b", null, `LPD — ${q.elem}`), h("span", { class: "nota" }, `LD = ${r.ld} ${r.unidad}`), h("span", { class: "espacio" }), h("span", { class: "nota" }, `N = ${r.n}`));
    const edit = h("div", { class: "fila" }, "LPD:", inpLpd, h("button", { class: "pri", onclick: guardar }, `Setear LPD para ${q.elem}`),
      h("span", { class: "nota" }, "Arrastre la línea roja (o escriba el valor) para mover el LPD; el valor se guarda recién al presionar «Setear LPD». Rueda = zoom · arrastrar el fondo = mover · doble clic = poner la línea en ese punto"));
    anadir(sal, cab, edit);
    if (q.tabla) {
      const t = { cols: ["DDH", "Tipo", "Cód. original", "Cód. duplicado", "Ley orig", "Ley dup", "Ley (prom)", "ER (%)"],
        filas: r.puntos.map((p) => [p.ddh, p.tipo, p.orig_cod, p.dup_cod, p.ley_o, p.ley_d, +p.ley.toPrecision(5), +p.er.toFixed(2)].map(String)),
        num: [false, false, false, false, true, true, true, true] };
      return anadir(sal, h("div", { class: "crece", style: { display: "flex", minHeight: 0 } }, tabla(t)));
    }
    const caja = h("div", { class: "crece", style: { position: "relative", minHeight: "240px", flex: "1 1 0" } });
    anadir(sal, caja);
    grafico = graficoLPD(caja, r, (v) => { inpLpd.value = String(v); });
  }
  calcular();
}

/* Grafico de dispersion con zoom, desplazamiento, linea del LPD y tooltip (canvas) */
function graficoLPD(caja, r, alElegir) {
  const cv = h("canvas", { style: { width: "100%", height: "100%", display: "block", background: "var(--panel)", border: "1px solid var(--borde)", borderRadius: "8px", cursor: "crosshair" } });
  const reset = h("button", { class: "chico", style: { position: "absolute", right: "10px", top: "10px" }, onclick: () => { vista = inicial(); dibujar(); } }, "Restablecer vista");
  anadir(caja, cv, reset);
  const P = r.puntos;
  const maxX = Math.max(r.lpd * 1.5, ...P.map((p) => p.ley), 1e-9), maxY = Math.max(...P.map((p) => p.er), 5);
  const inicial = () => ({ x0: -maxX * 0.02, x1: maxX * 1.05, y0: -maxY * 0.03, y1: maxY * 1.1 });
  let vista = inicial(), tip = null, hover = -1, arrastre = null, W = 0, Hh = 0, moviendo = false, enLinea = false;
  const cerca = (mx) => Math.abs(mx - sx(parseFloat(String(r.lpd)))) <= 8;
  const ponerLpd = (v) => { if (!(v > 0)) return; r.lpd = +v.toPrecision(3); alElegir(r.lpd); dibujar(); };
  const M = { l: 62, r: 18, t: 14, b: 46 };
  const sx = (x) => M.l + ((x - vista.x0) / (vista.x1 - vista.x0)) * (W - M.l - M.r);
  const sy = (y) => Hh - M.b - ((y - vista.y0) / (vista.y1 - vista.y0)) * (Hh - M.t - M.b);
  const ix = (px) => vista.x0 + ((px - M.l) / (W - M.l - M.r)) * (vista.x1 - vista.x0);
  const iy = (py) => vista.y0 + ((Hh - M.b - py) / (Hh - M.t - M.b)) * (vista.y1 - vista.y0);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  function pasos(a, b) { const n = 8, bruto = (b - a) / n, mag = Math.pow(10, Math.floor(Math.log10(bruto))), f = bruto / mag; const paso = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag; const t = []; for (let v = Math.ceil(a / paso) * paso; v <= b; v += paso) t.push(+v.toPrecision(10)); return t; }
  function dibujar() {
    const dpr = window.devicePixelRatio || 1, rect = cv.getBoundingClientRect();
    W = rect.width; Hh = rect.height; cv.width = W * dpr; cv.height = Hh * dpr;
    const c = cv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, Hh);
    c.font = "12px Segoe UI, Arial"; c.fillStyle = css("--suave"); c.strokeStyle = css("--borde"); c.lineWidth = 1;
    for (const v of pasos(vista.x0, vista.x1)) { const x = sx(v); c.beginPath(); c.moveTo(x, M.t); c.lineTo(x, Hh - M.b); c.stroke(); c.textAlign = "center"; c.fillText(String(v), x, Hh - M.b + 16); }
    for (const v of pasos(vista.y0, vista.y1)) { const y = sy(v); c.beginPath(); c.moveTo(M.l, y); c.lineTo(W - M.r, y); c.stroke(); c.textAlign = "right"; c.fillText(String(v), M.l - 6, y + 4); }
    c.fillStyle = css("--texto"); c.textAlign = "center"; c.fillText(`Ley original ${DD.lpd.elem} (${r.unidad})`, (M.l + W - M.r) / 2, Hh - 8);
    c.save(); c.translate(15, (M.t + Hh - M.b) / 2); c.rotate(-Math.PI / 2); c.fillText("Error relativo (%)", 0, 0); c.restore();
    c.save(); c.beginPath(); c.rect(M.l, M.t, W - M.l - M.r, Hh - M.t - M.b); c.clip();
    const xl = sx(r.ld); c.strokeStyle = "#888"; c.setLineDash([4, 4]); c.beginPath(); c.moveTo(xl, M.t); c.lineTo(xl, Hh - M.b); c.stroke(); c.setLineDash([]);
    const xp = sx(parseFloat(String(r.lpd))); c.strokeStyle = "#E03131"; c.lineWidth = enLinea || moviendo ? 4 : 2.5; c.beginPath(); c.moveTo(xp, M.t); c.lineTo(xp, Hh - M.b); c.stroke(); c.lineWidth = 1;
    c.fillStyle = "#E03131"; c.fillRect(xp - 5, M.t, 10, 22);                    // asa para arrastrar la linea
    c.fillStyle = "#fff"; for (const dy of [6, 11, 16]) c.fillRect(xp - 3, M.t + dy, 6, 1.5);
    P.forEach((p, i) => { c.beginPath(); c.arc(sx(p.ley_o), sy(p.er), i === hover ? 6.5 : 4.5, 0, 7); c.fillStyle = i === hover ? "#FFD43B" : "#2F6FB0"; c.fill(); if (i === hover) { c.strokeStyle = "#111"; c.stroke(); } });
    c.restore();
    c.strokeStyle = css("--borde"); c.strokeRect(M.l, M.t, W - M.l - M.r, Hh - M.t - M.b);
    { const xl2 = sx(parseFloat(String(r.lpd))), txt = `LPD ${r.lpd}`, ancho = c.measureText(txt).width + 14, bx = Math.min(Math.max(xl2 + 8, M.l), W - M.r - ancho);
      c.fillStyle = "#E03131"; c.fillRect(bx, M.t + 26, ancho, 20); c.fillStyle = "#fff"; c.textAlign = "left"; c.fillText(txt, bx + 7, M.t + 40); }
    if (hover >= 0) {
      const p = P[hover], lin = [`DDH: ${p.ddh}`, `Orig: ${p.orig_cod}`, `Dup: ${p.dup_cod}`, `Ley orig: ${p.ley_o}`, `Ley dup: ${p.ley_d}`, `Ley: ${+p.ley.toPrecision(5)}`, `ER%: ${p.er.toFixed(2)}`];
      const ancho = 150, alto = lin.length * 17 + 12; let tx = sx(p.ley_o) + 12, ty = sy(p.er) - alto / 2;
      if (tx + ancho > W) tx = sx(p.ley_o) - ancho - 12; ty = Math.max(4, Math.min(ty, Hh - alto - 4));
      c.fillStyle = "#fffbe6"; c.strokeStyle = "#333"; c.fillRect(tx, ty, ancho, alto); c.strokeRect(tx, ty, ancho, alto);
      c.fillStyle = "#111"; c.textAlign = "left"; lin.forEach((t, k) => c.fillText(t, tx + 8, ty + 18 + k * 17));
    }
  }
  const pos = (ev) => { const b = cv.getBoundingClientRect(); return [ev.clientX - b.left, ev.clientY - b.top]; };
  cv.addEventListener("mousemove", (ev) => {
    const [mx, my] = pos(ev);
    if (moviendo) { ponerLpd(ix(Math.min(Math.max(mx, M.l), W - M.r))); return; }
    const cercaAhora = cerca(mx);
    if (cercaAhora !== enLinea) { enLinea = cercaAhora; cv.style.cursor = enLinea ? "ew-resize" : "crosshair"; dibujar(); }
    if (arrastre) { const dx = ix(mx) - ix(arrastre[0]), dy = iy(my) - iy(arrastre[1]); vista = { x0: arrastre[2].x0 - dx, x1: arrastre[2].x1 - dx, y0: arrastre[2].y0 - dy, y1: arrastre[2].y1 - dy }; arrastre = [arrastre[0], arrastre[1], arrastre[2]]; return dibujar(); }
    let mejor = -1, dm = 144; P.forEach((p, i) => { const d = (sx(p.ley_o) - mx) ** 2 + (sy(p.er) - my) ** 2; if (d < dm) { dm = d; mejor = i; } });
    if (mejor !== hover) { hover = mejor; dibujar(); }
  });
  cv.addEventListener("mousedown", (ev) => { const [mx, my] = pos(ev); if (cerca(mx)) { moviendo = true; return; } arrastre = [mx, my, { ...vista }]; });
  window.addEventListener("mouseup", () => { arrastre = null; if (moviendo) { moviendo = false; dibujar(); } });
  cv.addEventListener("wheel", (ev) => {
    ev.preventDefault(); const [mx, my] = pos(ev), k = ev.deltaY < 0 ? 0.85 : 1 / 0.85, cx = ix(mx), cy = iy(my);
    vista = { x0: cx - (cx - vista.x0) * k, x1: cx + (vista.x1 - cx) * k, y0: cy - (cy - vista.y0) * k, y1: cy + (vista.y1 - cy) * k }; dibujar();
  }, { passive: false });
  cv.addEventListener("dblclick", (ev) => { const [mx] = pos(ev); ponerLpd(ix(mx)); });
  new ResizeObserver(dibujar).observe(caja);
  setTimeout(dibujar, 0);
  return { poner: (v) => { const x = parseFloat(String(v).replace(",", ".")); if (x > 0) { r.lpd = x; dibujar(); } } };
}

/* ------------------------------------------------------------ informe Word */
/* Selector de batches (informe, Excel y PNG usan la misma seleccion). B = respuesta de informe_batches. */
function ddSelectorBatches(B, ayuda) {
  const elegidos = new Set(B.batches.filter((x) => x.en_alcance && x.con_resultados > 0).map((x) => x.batch));
  const resumenSel = h("div", { class: "nota", style: { margin: "6px 0" } });
  const checks = {};
  const actualizarSel = () => {
    const sel = B.batches.filter((x) => elegidos.has(x.batch));
    resumenSel.textContent = sel.length ? `Seleccionados: ${sel.length} batches · ${sel.reduce((s, x) => s + x.con_resultados, 0).toLocaleString("es-PE")} muestras con resultados (batches ${sel.map((x) => x.batch).join(", ")}).` : "Ningún batch seleccionado.";
  };
  const poner = (fn) => { B.batches.forEach((x) => { fn(x) ? elegidos.add(x.batch) : elegidos.delete(x.batch); checks[x.batch].checked = elegidos.has(x.batch); }); actualizarSel(); };
  const desde = h("input", { style: { width: "70px" }, placeholder: "desde", inputMode: "numeric" }), hasta = h("input", { style: { width: "70px" }, placeholder: "hasta", inputMode: "numeric" });
  const tablaB = h("div", { class: "tabla", style: { maxHeight: "230px" } }, h("table", null,
    h("thead", null, h("tr", null, ["", "Batch", "Sondaje", "Muestras", "Con resultados"].map((c) => h("th", null, c)))),
    h("tbody", null, B.batches.map((x) => h("tr", { style: { opacity: x.con_resultados ? 1 : 0.5 } },
      h("td", null, (checks[x.batch] = h("input", { type: "checkbox", checked: elegidos.has(x.batch), disabled: !x.con_resultados, onchange: (ev) => { ev.target.checked ? elegidos.add(x.batch) : elegidos.delete(x.batch); actualizarSel(); } }))),
      h("td", null, x.batch), h("td", null, x.sondaje), h("td", { class: "n" }, x.muestras), h("td", { class: "n" }, x.con_resultados))))));
  actualizarSel();
  const el = h("div", null, ayuda ? h("p", { class: "nota" }, ayuda) : null,
    h("div", { class: "fila" }, h("button", { class: "chico", onclick: () => poner((x) => x.con_resultados > 0) }, "Todos"), h("button", { class: "chico", onclick: () => poner(() => false) }, "Ninguno"),
      h("button", { class: "chico", onclick: () => poner((x) => x.en_alcance && x.con_resultados > 0) }, "Alcance de Parámetros"), h("span", { class: "espacio" }), "Rango:", desde, "al", hasta,
      h("button", { class: "chico", onclick: () => { const a = +desde.value, z = +hasta.value; if (a && z) poner((x) => x.con_resultados > 0 && x.batch >= a && x.batch <= z); } }, "Aplicar")),
    tablaB, resumenSel);
  return { el, elegidos };
}

async function ddInforme() {
  const d = await hacer("", () => llamar("informe_datos"));
  if (!d) return;
  const B = await hacer("", () => llamar("informe_batches"));
  if (!B) return;
  const selB = ddSelectorBatches(B), elegidos = selB.elegidos;
  const f = {};
  const txt = (k, etiqueta, ayuda) => [h("label", null, etiqueta), h("div", null, (f[k] = h("input", { value: d[k] ?? "", style: { width: "100%" } })), ayuda ? h("div", { class: "nota" }, ayuda) : null)];
  const area = (k, etiqueta, ayuda) => [h("label", { style: { alignSelf: "start", paddingTop: "6px" } }, etiqueta), h("div", null, (f[k] = h("textarea", { rows: 3, style: { width: "100%" } }, d[k] ?? "")), ayuda ? h("div", { class: "nota" }, ayuda) : null)];
  const graficos = h("input", { type: "checkbox", checked: d.graficos }), anexo = h("input", { type: "checkbox", checked: d.anexo }), clasico = h("input", { type: "checkbox", checked: !!d.grafico_clasico });
  const cuerpo = h("div", null,
    h("p", { class: "nota" }, "Evaluación: " + d.resumen + ". Lo que deje vacío aparecerá en el Word como texto amarillo entre corchetes [ ] (lo que debe completar o revisar el geólogo QAQC: comentarios y conclusiones). Las fechas pueden escribirse como 02/10/2026."),
    h("h2", null, "Batches del informe"),
    h("p", { class: "nota" }, "El informe se hace por cantidad de batches: marque los que van en este informe (por defecto, los del alcance de Parámetros). Las tablas, textos y gráficos se calculan solo con ellos; los parámetros guardados no cambian."),
    selB.el,
    h("h2", { style: { marginTop: "14px" } }, "Memo"), h("div", { class: "form" }, txt("para", "Para:"), txt("de", "De:"), txt("fecha", "Fecha del memo:"), txt("asunto", "Asunto:"), txt("mes", "Mes del informe:"), txt("anio", "Año:")),
    h("h2", { style: { marginTop: "14px" } }, "Resumen (envíos y recepción)"), h("div", { class: "form" },
      txt("laboratorio", "Laboratorio:"), txt("fecha_inicio_envios", "Envíos desde:"), txt("fecha_cierre", "Fecha de cierre:"), txt("muestras_enviadas", "Muestras enviadas:"),
      txt("batches_enviados", "Batches enviados:"), txt("muestras_con_controles_lab", "Muestras incl. controles del laboratorio:"),
      txt("batches_recibidos", "Batches con resultados:"), txt("muestras_recibidas", "Muestras con resultados (total):"),
      txt("informe_ordinal", "Este informe es el:", "ej. segundo (déjelo vacío si es el primero)"), txt("batches_previos", "Batches del informe anterior:", "ej. 01 al 18"), txt("fecha_previa", "Recibidos hasta:")),
    h("h2", { style: { marginTop: "14px" } }, "Comentarios (se insertan tal cual)"), h("div", { class: "form" },
      area("obs_precision", "Precisión:", "causas, anomalías observadas…"), area("obs_exactitud", "Exactitud:"), area("obs_contaminacion", "Contaminación:"),
      txt("metodo_densidad", "Método de densidad:"), area("recomendaciones", "Recomendaciones:", "una por línea; se agregan como viñetas al final de las conclusiones")),
    h("p", { style: { marginTop: "12px" } }, h("label", null, graficos, " Incluir los gráficos (duplicados, estándares, blancos y densidad)")),
    h("p", null, h("label", null, anexo, " Incluir el Anexo 1 (densidad por alteración)")),
    h("p", null, h("label", null, clasico, " Usar los gráficos clásicos (estilo anterior) en lugar del estilo nuevo")));
  const m = abrirModal({ titulo: "Informe Word — perforación diamantina", cuerpo, clase: "ancho", botones: [{ texto: "Cancelar", valor: null }, { texto: "Generar", primario: true, accion: (c) => c(true) }] });
  if (!await m.promesa) return;
  const datos = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.value]));
  datos.graficos = graficos.checked; datos.anexo = anexo.checked; datos.grafico_clasico = clasico.checked;
  datos.batches = [...elegidos].sort((p, q) => p - q);
  if (!datos.batches.length) return aviso("Seleccione al menos un batch para el informe.", "error");
  const r = await hacer("Generando el informe Word (puede tardar un minuto)…", () => llamar("informe", datos));
  if (r && await confirmar("Informe generado", `Se generó el informe:\n${r.ruta}\n\n¿Abrirlo ahora?`, "Abrir")) abrirRuta(r.ruta);
}
