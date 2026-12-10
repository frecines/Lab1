"use strict";
/* Modulo Operacion mina (blastholes). */
const MINA = { est: null, tablas: null };
const MINA_ARCHIVOS = [["BD_Leyes", "BD con Leyes (hoja General)"], ["Reporte_QAQC", "Reporte de Muestras QAQC (hoja LEYES SGS)"]];

async function iniciarMina(info) {
  MINA.info = info; MINA.est = await llamar("estado");
  await montarMina(info);
  try {
    if (!(await api("tour_visto", "mina")) && !MINA.est.listo) guiaMina();
  } catch (err) { /* la guia es opcional */ }
}
function montarMina(info) {
  return montarModulo({
    marca: "Operación mina", sub: "Muestras de blastholes", nombreProyecto: info.nombre,
    accesos: [
      { nombre: "Proyecto", botones: [{ icono: "cambiar", texto: "Cambiar", ayuda: "Cambiar proyecto / módulo", accion: cambiarProyecto },
        { icono: "carpeta", texto: "Carpeta", ayuda: "Abrir la carpeta del proyecto", accion: () => abrirRuta(MINA.info.ruta) }] },
      { nombre: "Ayuda", botones: [{ icono: "guia", texto: "Guía", ayuda: "Recorrido inicial: qué importar y en qué botón", accion: guiaMina }] },
      { nombre: "Datos", botones: [{ icono: "subir", texto: "Importar", ayuda: "Cargar BD de leyes y reporte QAQC", accion: () => irAPagina("Importación") },
        { icono: "jugar", texto: "Procesar", ayuda: "Procesar con el rango actual", accion: minaProcesarRapido }] },
      { nombre: "Parámetros", botones: [{ icono: "tabla", texto: "Límites", ayuda: "Límites de detección, factores y elementos", accion: () => irAPagina("Parámetros") },
        { icono: "escudo", texto: "Estándares", ayuda: "Parámetros de estándares", accion: minaParametrosEstandares }] },
      { nombre: "Resultados", botones: [{ icono: "grafico", texto: "Duplicados", accion: () => irAPagina("Duplicados") },
        { icono: "percent", texto: "Ratio", ayuda: "Ratio de inserción", accion: () => irAPagina("Ratio de inserción") },
        { icono: "excel", texto: "Excel", ayuda: "Exportar reporte Excel", accion: minaExcelRapido },
        { icono: "word", texto: "Informe", ayuda: "Generar informe Word", accion: minaGenerarInforme }] }],
    paginas: [
      { nombre: "Importación", render: minaImportacion }, { nombre: "Blancos", render: minaBlancos },
      { nombre: "Duplicados", render: minaDuplicados }, { nombre: "Estándares", render: minaEstandares },
      { nombre: "Control externo", render: minaExterno }, { nombre: "Ratio de inserción", render: minaRatio },
      { nombre: "Consultas", render: minaConsultas }, { nombre: "Parámetros", render: (c) => minaParametros(c) }, { nombre: "Informe y exportar", render: minaInforme }],
  });
}
async function minaProcesarRapido() {
  const e = await llamar("estado");
  if (!e.listo) return aviso("Cargue primero la BD de leyes y el reporte QAQC (Importación).");
  const r = await hacer("Procesando…", () => llamar("procesar", e.rango[0], e.rango[1], "(Todas)", "(Todos)"));
  if (r) { aviso(`Procesado: ${r.muestras} muestras.`, "ok"); refrescar(); }
}
async function minaExcelRapido() {
  const r = await hacer("Exportando…", () => llamar("exportar_reporte"));
  if (r) aviso("Reporte exportado: " + r.ruta, "ok", 8000);
}
const minaRequiereProcesado = (cont) => {
  if (MINA.est.procesado) return false;
  anadir(cont, h("p", { class: "nota" }, "Primero cargue los archivos y presione «Procesar datos» en Importación."));
  return true;
};

/* ------------------------------------------------------------ graficos */
async function minaGraficos(grupo, clave) {
  const r = await hacer("Dibujando gráficos…", () => llamar("graficos", grupo, clave || null));
  if (!r) return;
  visorGraficos(r.titulo, r.graficos, { avisos: r.avisos, explicacion: r.explicacion, redibujar: (i, vista) => llamar("grafico_vista", grupo, clave || null, i, vista), pie: [{ texto: "Guardar PNG (300 dpi)", accion: async () => {
    const g = await hacer("Guardando…", () => llamar("guardar_graficos", grupo, clave || null));
    if (g) aviso(`${g.cantidad} gráficos guardados en ${g.carpeta}`, "ok", 8000);
  } }] });
}
const botonesGraf = (...defs) => h("div", { class: "fila" }, defs.map(([texto, grupo, clave]) =>
  h("button", { onclick: () => minaGraficos(grupo, clave) }, texto)));

/* ------------------------------------------------------------ importacion */
async function minaImportacion(cont) {
  const e = MINA.est = await llamar("estado");
  const fila = (tipo, titulo) => h("div", { class: "archivo" },
    h("div", { style: { flex: 1 } }, h("div", { class: "nota" }, titulo), h("b", null, e.archivos[tipo] || "— sin archivo —")),
    h("button", { class: e.archivos[tipo] ? "" : "pri", "data-guia": "mina-" + tipo, onclick: async () => {
      const r = await hacer("", () => api("dialogo_archivos", "excel", false));
      if (r && r.length) { await hacer("Leyendo " + nombreArchivo(r[0]) + "…", () => llamar("cargar_archivo", tipo, r[0])); refrescar(); }
    } }, e.archivos[tipo] ? "Reemplazar…" : "Seleccionar…"));
  const vmin = h("input", { value: e.rango[0], inputMode: "numeric", style: { width: "110px" } });
  const vmax = h("input", { value: e.rango[1], inputMode: "numeric", style: { width: "110px" } });
  const malla = selectorDe(["(Todas)", ...e.filtros.mallas], "(Todas)", () => {});
  const rep = selectorDe(["(Todos)", ...e.filtros.reportes], "(Todos)", () => {});
  const proc = h("button", { class: "pri", "data-guia": "mina-procesar", disabled: !e.listo, onclick: async () => {
    const r = await hacer("Procesando…", () => llamar("procesar", vmin.value, vmax.value, malla.value, rep.value));
    if (r) { aviso(`Procesado: ${r.muestras} muestras.`, "ok"); r.avisos.forEach((a) => aviso(a, "error", 9000)); refrescar(); }
  } }, "Procesar datos");
  anadir(cont, h("h1", null, "Importación"),
    h("p", { class: "sub" }, "Los archivos se copian a la carpeta del proyecto y se leen desde ahí. Al reabrir el proyecto se cargan solos."),
    h("div", { class: "cols dos" },
      tarjeta("Archivos del proyecto", MINA_ARCHIVOS.map(([t, ti]) => fila(t, ti))),
      tarjeta("Rango y filtros", h("div", { class: "form" },
        campo("SAMPLE_ID mínimo", vmin), campo("SAMPLE_ID máximo", vmax), campo("Malla", malla), campo("Reporte (Scheme)", rep)),
        h("div", { class: "fila", style: { marginTop: "12px" } }, proc))),
    e.procesado ? tarjeta("Resultado", h("p", null, `${e.muestras} muestras procesadas. Controles: `, Object.entries(e.conteo).map(([k, v]) => h("span", { class: "chip" }, `${k}: ${v}`)),
      e.avisos.map((a) => h("p", { class: "nota" }, "⚠ " + a)))) : null,
    tarjeta("Registro de actividad (auditoría)", h("pre", { class: "log" }, e.actividad.join("\n") || "Sin actividad todavía.")),
    await tarjetaBase(),
    h("div", { class: "fila" }, h("button", { onclick: () => abrirRuta(MINA.info.ruta) }, "Abrir carpeta del proyecto")));
  const log = cont.querySelector("pre.log"); log.scrollTop = log.scrollHeight;
}

/* ------------------------------------------------------------ blancos / duplicados */
async function minaBlancos(cont) {
  anadir(cont, h("h1", null, "Blancos"));
  if (minaRequiereProcesado(cont)) return;
  const t = await llamar("tablas");
  anadir(cont, 
    tarjeta("Blanco fino", tabla(t["Blanco Fino"], { clase: "baja" }), botonesGraf(["Gráficos blanco fino", "blanco", "BF"], ["Muestras precedentes", "precedente", "BF"])),
    tarjeta("Blanco grueso", tabla(t["Blanco Grueso"], { clase: "baja" }), botonesGraf(["Gráficos blanco grueso", "blanco", "BG"], ["Muestras precedentes", "precedente", "BG"])),
    h("div", { class: "cols dos" }, tarjeta("Errores blanco fino", tabla(t.ErrorBlancoFino, { clase: "baja" })), tarjeta("Errores blanco grueso", tabla(t.ErrorBlancoGrueso, { clase: "baja" }))));
}
async function minaDuplicados(cont) {
  anadir(cont, h("h1", null, "Duplicados"));
  if (minaRequiereProcesado(cont)) return;
  const t = await llamar("tablas");
  const grupo = (titulo, clave, tabErr) => tarjeta(titulo, botonesGraf(["Dispersión", "duplicado", clave], ["Q-Q Plot", "qq", clave], ["RD-Plot", "rd", clave], ["★ Error por reporte", "err_lab", clave], ["★ Error relativo", "err_rel", clave]), tabla(tabErr, { clase: "baja" }));
  anadir(cont, h("div", { class: "fila" }, h("button", { title: "Gráfico adicional (solo en la aplicación)", onclick: () => minaGraficos("resumen") }, "★ Resumen del periodo"),
      h("button", { title: "Gráfico adicional (solo en la aplicación)", onclick: () => minaGraficos("matriz") }, "★ Matrices de precisión y contaminación")),
    tarjeta("Resumen de duplicados", tabla(t.Duplicado, { clase: "baja" })),
    grupo("Duplicado de campo — errores", "DC", t.ErrorDuplicadoCampo), grupo("Rechazo grueso — errores", "RG", t.ErrorRechazoGrueso),
    grupo("Duplicado de pulpa — errores", "DP", t.ErrorDuplicadoPulpa));
}

/* ------------------------------------------------------------ estandares */
async function minaEstandares(cont) {
  anadir(cont, h("h1", null, "Estándares"));
  if (minaRequiereProcesado(cont)) return;
  const t = await llamar("tablas");
  let clave = MINA.est.estandares.length ? MINA.est.estandares[0].clave : "";
  const sel = selectorDe(MINA.est.estandares.map((s) => [s.clave, s.texto]), clave, (v) => (clave = v));
  anadir(cont, 
    h("div", { class: "fila" }, sel, h("button", { disabled: !clave, onclick: () => minaGraficos("estandar", clave) }, "Gráficos del estándar"),
      h("button", { onclick: () => minaGraficos("historico") }, "Histórico por mes"), h("button", { title: "Gráfico adicional (solo en la aplicación)", onclick: () => minaGraficos("sesgo_std") }, "★ Sesgo de estándares"),
      h("button", { disabled: !clave, title: "Gráfico adicional (solo en la aplicación)", onclick: () => minaGraficos("cusum", clave) }, "★ CUSUM"),
      h("button", { disabled: !clave, title: "Gráfico adicional (solo en la aplicación)", onclick: () => minaGraficos("lj", clave) }, "★ Levey-Jennings"), h("span", { class: "espacio" }),
      h("button", { onclick: minaParametrosEstandares }, "Parámetros de estándares…")),
    tarjeta("Resumen por estándar", tabla(t.Estandares, { clase: "baja" })),
    tarjeta("Resumen por analito", tabla(t["Estandares por Analito"], { clase: "alta" })),
    tarjeta("Errores de estándares", tabla(t["Errores estandares"], { clase: "baja" })));
}

/* Editor de parametros de estandares (protegido con contrasena) */
async function minaParametrosEstandares() {
  const info = await hacer("", () => llamar("std_leer"));
  if (!info) return;
  let trabajo = JSON.parse(JSON.stringify(info.estandares)), actual = Object.keys(trabajo)[0], clave = null, nuevaClave = null;
  const cuerpo = h("div"), estado = h("p", { class: "nota" });
  const CAMPOS = [["BV", "BV — valor esperado (vacío = no certificado)"], ["CV", "CV del BV (%) (> 5% = referencial)"], ["MH", "MH — media histórica"], ["DE", "DE — desviación estándar"]];
  const editable = () => clave !== null;
  function pintar() {
    vaciar(cuerpo);
    estado.textContent = editable() ? "Edición habilitada. Los cambios se aplican al presionar Guardar." : "Solo lectura. Use «Desbloquear edición» para modificar.";
    estado.style.color = editable() ? "var(--acento)" : "";
    const lista = h("div", { class: "lista", style: { maxHeight: "170px" } }, Object.entries(trabajo).map(([c, v]) =>
      h("div", { class: "it" + (c === actual ? " sel" : ""), onclick: () => { actual = c; pintar(); } }, h("b", null, c), "  ", v.codigo, " — ", v.titulo)));
    const v = trabajo[actual];
    const filas = info.elementos.map((el) => h("tr", null, h("td", null, el.analito),
      CAMPOS.map(([k]) => h("td", null, h("input", { class: "num", disabled: !editable(), value: v && v[k][el.clave] != null ? String(v[k][el.clave]) : "",
        onchange: (ev) => { const x = ev.target.value.trim().replace(",", "."); if (x === "") delete v[k][el.clave]; else if (isNaN(Number(x))) { aviso(`'${x}' no es un número.`, "error"); ev.target.value = ""; } else v[k][el.clave] = Number(x); } })))));
    anadir(cuerpo, h("p", { class: "nota" }, "Archivo: " + info.ruta + " · Última actualización: " + info.actualizado), estado,
      h("div", { class: "fila" },
        h("button", { disabled: editable(), onclick: desbloquear }, "Desbloquear edición…"),
        h("button", { disabled: !editable(), onclick: importar }, "Importar desde Excel…"),
        h("button", { disabled: !editable(), onclick: agregar }, "Agregar estándar…"),
        h("button", { disabled: !editable(), onclick: eliminar }, "Eliminar estándar"),
        h("button", { disabled: !editable(), onclick: cambiarClave }, "Cambiar contraseña…")),
      lista,
      v ? h("div", { style: { marginTop: "10px" } },
        h("div", { class: "form", style: { gridTemplateColumns: "auto 1fr auto 1fr" } },
          campo("Código", h("input", { value: v.codigo, disabled: !editable(), onchange: (ev) => (v.codigo = ev.target.value) })),
          campo("Descripción", h("input", { value: v.titulo, disabled: !editable(), onchange: (ev) => (v.titulo = ev.target.value) }))),
        h("div", { class: "tabla", style: { marginTop: "10px" } }, h("table", null,
          h("thead", null, h("tr", null, h("th", null, "Elemento"), CAMPOS.map(([, t]) => h("th", null, t)))), h("tbody", null, filas)))) : null);
  }
  async function desbloquear() {
    const c = await pedir("Desbloquear edición", "Contraseña:", "", "password");
    if (c == null) return;
    const ok = await hacer("", () => llamar("std_clave", c));
    if (ok) { clave = c; pintar(); } else if (ok === false) aviso("La contraseña no es válida.", "error");
  }
  async function importar() {
    const r = await hacer("", () => api("dialogo_archivos", "excel", false));
    if (!r || !r.length) return;
    const res = await hacer("Leyendo…", () => llamar("std_importar", r[0], trabajo));
    if (!res) return;
    const texto = res.cambios.slice(0, 25).map((c) => `${c[0]} ${c[1]} ${c[2]}: ${c[3] || "(vacío)"} → ${c[4] || "(vacío)"}`).join("\n") + (res.cambios.length > 25 ? `\n… y ${res.cambios.length - 25} más` : "");
    if (await confirmar("Importar estándares", `Se leyeron ${res.leidos.length} estándares (${res.leidos.join(", ")}).\n${res.cambios.length} valores cambian:\n\n${texto || "(ninguno)"}\n\n¿Aplicar? (luego presione Guardar)`, "Aplicar")) { trabajo = res.nuevos; actual = res.leidos[0] || actual; pintar(); }
  }
  async function agregar() {
    const c = ((await pedir("Agregar estándar", "Código tal como aparece en la columna CONTROLES (ej. STD-19):")) || "").trim();
    if (!c) return;
    if (trabajo[c]) return aviso(`${c} ya está en la lista.`, "error");
    trabajo[c] = { codigo: c, titulo: "Estandar " + c, BV: {}, CV: {}, MH: {}, DE: {} }; actual = c; pintar();
    aviso("Complete MH y DE de los 5 elementos (BV y CV son opcionales) y presione Guardar.", "", 8000);
  }
  async function eliminar() {
    if (actual && await confirmar("Eliminar estándar", `¿Eliminar ${actual}? Sus muestras dejarán de evaluarse.`, "Eliminar")) { delete trabajo[actual]; actual = Object.keys(trabajo)[0]; pintar(); }
  }
  async function cambiarClave() {
    const a = await pedir("Cambiar contraseña", "Nueva contraseña:", "", "password"); if (a == null) return;
    const b = await pedir("Cambiar contraseña", "Repita la contraseña:", "", "password"); if (b == null) return;
    if (a.length < 4 || a !== b) return aviso("Las contraseñas no coinciden o tienen menos de 4 caracteres.", "error");
    nuevaClave = a; aviso("La nueva contraseña se aplicará al presionar Guardar.");
  }
  async function guardar(cerrar) {
    if (!editable()) return cerrar(null);
    if (!await confirmar("Guardar", "Se guardarán los cambios y quedarán registrados en el historial. ¿Continuar?", "Guardar")) return;
    const r = await hacer("Guardando…", () => llamar("std_guardar", trabajo, clave, nuevaClave));
    if (r) { aviso(`Estándares guardados (${r.cambios} cambios).`, "ok"); cerrar(true); }
  }
  pintar();
  const m = abrirModal({ titulo: "Parámetros de estándares", cuerpo, clase: "ancho", botones: [
    { texto: "Exportar a Excel…", accion: async () => { const ruta = await hacer("", () => api("dialogo_guardar", "Estandares_vigentes.xlsx", "excel")); if (ruta) { const r = await hacer("", () => llamar("std_exportar", ruta, trabajo)); if (r) aviso("Exportado: " + r.ruta, "ok"); } } },
    { texto: "Ver historial", accion: () => hacer("", () => llamar("std_historial")) },
    { texto: "Cerrar", valor: null }, { texto: "Guardar", primario: true, accion: guardar }] });
  if (await m.promesa) { MINA.est = await llamar("estado"); }
}

/* ------------------------------------------------------------ control externo */
async function minaExterno(cont) {
  const e = MINA.est = await llamar("estado");
  anadir(cont, h("h1", null, "Control externo"), h("p", { class: "sub" }, "Compara las muestras del laboratorio interno (SGS) con el laboratorio externo (Certimin)."));
  const tab = e.externo_procesado ? await llamar("externo") : null;
  anadir(cont, h("div", { class: "fila" },
    h("span", null, "Reporte externo: ", h("b", null, e.archivos.Control_Externo || "— sin archivo —")),
    h("button", { onclick: async () => {
      const r = await hacer("", () => api("dialogo_archivos", "excel", false));
      if (r && r.length) { await hacer("Leyendo…", () => llamar("cargar_archivo", "Control_Externo", r[0])); refrescar(); }
    } }, e.archivos.Control_Externo ? "Reemplazar…" : "Seleccionar…"),
    h("button", { class: "pri", disabled: !e.externo_cargado || !e.procesado, onclick: async () => {
      if (await hacer("Procesando…", () => llamar("procesar_externo"))) refrescar();
    } }, "Procesar control externo")),
    !e.procesado ? h("p", { class: "nota" }, "Procese primero los datos en Importación.") : null);
  if (tab) anadir(cont, 
    tarjeta("Resumen SGS vs Certimin", tabla(tab, { clase: "alta" })),
    botonesGraf(["Gráficos RMA", "rma"], ["Q-Q Plot", "qq_rma"], ["RD-Plot", "rd_rma"], ["CuSS / CuCi", "cuss"], ["★ Bland-Altman", "ba_rma"]),
    h("div", { class: "fila" }, h("button", { onclick: async () => { const r = await hacer("Exportando…", () => llamar("exportar_externo")); if (r) aviso("Exportado: " + r.ruta, "ok", 8000); } }, "Exportar Excel de control externo")));
}

/* ------------------------------------------------------------ ratio de insercion */
async function minaRatio(cont) {
  anadir(cont, h("h1", null, "Ratio de inserción"));
  if (minaRequiereProcesado(cont)) return;
  const hoy = new Date();
  const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Setiembre", "Octubre", "Noviembre", "Diciembre"];
  const anio = h("input", { value: String(hoy.getFullYear()), style: { width: "90px" } });
  const mes = selectorDe(MESES, MESES[hoy.getMonth()], () => {});
  const sal = h("div");
  async function calcular() {
    const r = await hacer("Calculando…", () => llamar("ratio", anio.value, mes.value));
    if (!r) return;
    anadir(vaciar(sal), r.aviso ? h("p", { class: "nota" }, r.aviso) : null, tabla(r, { negrita: r.negrita_filas, clase: "alta" }));
  }
  anadir(cont, h("div", { class: "fila" }, "Año", anio, "Mes", mes, h("button", { class: "pri", onclick: calcular }, "Calcular")), sal);
}

/* ------------------------------------------------------------ informe */
async function minaInforme(cont) {
  const e = MINA.est = await llamar("estado");
  anadir(cont, h("h1", null, "Informe y exportar"));
  if (minaRequiereProcesado(cont)) return;
  anadir(cont, 
    tarjeta("Reporte Excel", h("p", { class: "nota" }, "Genera Reporte_QAQC.xlsx con todas las tablas en la carpeta Resultados del proyecto."),
      h("button", { onclick: async () => { const r = await hacer("Exportando…", () => llamar("exportar_reporte")); if (r) aviso("Reporte exportado: " + r.ruta, "ok", 8000); } }, "Exportar reporte Excel")),
    tarjeta("Informe de Control de Calidad (Word)", h("p", { class: "nota" }, "Genera el memo con tablas y, opcionalmente, el anexo con los gráficos. Puede tardar un minuto."),
      h("button", { class: "pri", onclick: minaGenerarInforme }, "Generar informe Word…")),
    h("div", { class: "fila" }, h("button", { onclick: () => hacer("", () => llamar("abrir_resultados")) }, "Abrir carpeta de resultados")));
}
async function minaGenerarInforme() {
  const d = await hacer("", () => llamar("informe_datos"));
  if (!d) return;
  const f = {};
  const txt = (clave, etiqueta) => campo(etiqueta, (f[clave] = h("input", { value: d[clave], style: { width: "100%" } })));
  const anexo = h("input", { type: "checkbox", checked: d.anexo }), acumulado = h("input", { type: "checkbox", checked: d.acumulado }), clasico = h("input", { type: "checkbox", checked: !!d.grafico_clasico });
  const cuerpo = h("div", null, h("div", { class: "form" },
    txt("para", "A:"), txt("de", "De:"), txt("fecha", "Fecha del memo:"), txt("mes", "Mes del informe:"), txt("anio", "Año:"),
    txt("periodo_desde", "Datos desde:"), txt("periodo_hasta", "Datos hasta:")),
    h("p", null, h("label", null, anexo, " Incluir Anexo A con los gráficos")), h("p", null, h("label", null, acumulado, " Incluir gráficos históricos de estándares (Análisis del acumulado)")),
    h("p", null, h("label", null, clasico, " Usar los gráficos clásicos (estilo anterior) en lugar del estilo nuevo")), h("p", { class: "nota" }, "El texto en amarillo [entre corchetes] es lo que debe completar o revisar el geólogo QAQC."),
    d.externo ? null : h("p", { class: "nota" }, "El control externo no está procesado: esa sección quedará pendiente."));
  const r = await abrirModal({ titulo: "Informe de Control de Calidad", cuerpo, botones: [{ texto: "Cancelar", valor: null }, { texto: "Generar", primario: true, accion: (c) => c(true) }] }).promesa;
  if (!r) return;
  const datos = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.value.trim()]));
  datos.anexo = anexo.checked; datos.acumulado = acumulado.checked; datos.grafico_clasico = clasico.checked;
  const res = await hacer("Generando informe Word (puede tardar un minuto)…", () => llamar("informe", datos));
  if (!res) return;
  res.avisos.forEach((a) => aviso(a, "", 9000));
  if (await confirmar("Informe generado", `Se generó el informe:\n${res.ruta}\n\n¿Abrirlo ahora?`, "Abrir")) abrirRuta(res.ruta);
}

/* ------------------------------------------------------------ parametros del proyecto (limites, factores, elementos) */
async function minaParametros(cont, datos) {
  datos = datos || await llamar("parametros");
  vaciar(cont);
  const { p } = datos, E = datos.elementos, ET = datos.etiquetas;
  const inp = (v) => h("input", { value: String(v ?? "") });
  const f = { LD_BF: {}, LD_BG: {}, LD_LAB: {}, LD_DUP: {}, FACTOR_BLANCO: {}, FACTOR_DUP: {}, PENDIENTE: {} };
  const rejilla = (cols, filas, celda) => h("div", { class: "grid-p", style: { gridTemplateColumns: `auto repeat(${cols.length}, minmax(70px, 1fr))` } },
    h("span"), cols.map((c) => h("span", { class: "cab" }, c)), filas.map(([clave, texto]) => [h("span", { class: "eti" }, texto), cols.map((c, j) => celda(clave, j))]).flat());
  const CLAVES = ["LD_BF", "LD_BG", "LD_LAB", "LD_DUP"];
  const g_ld = rejilla(["Blanco fino", "Blanco grueso", "Laboratorio", "Duplicados"], E.map((e) => [e, ET[e] || e]), (e, j) => (f[CLAVES[j]][e] = inp(p[CLAVES[j]][e])));
  const g_bl = h("div", { class: "form" }, Object.entries(datos.blancos).map(([k, n]) => campo(`Factor ${n} (× LD)`, (f.FACTOR_BLANCO[k] = inp(p.FACTOR_BLANCO[k])))),
    campo("% de fallos del blanco (inaceptable)", (f.UMBRAL_FALLOS_BLANCO = inp(p.UMBRAL_FALLOS_BLANCO))));
  const g_du = rejilla(["Factor (× LD)", "Pendiente m"], Object.entries(datos.duplicados), (k, j) => (j === 0 ? (f.FACTOR_DUP[k] = inp(p.FACTOR_DUP[k])) : (f.PENDIENTE[k] = inp(p.PENDIENTE[k]))));
  const g_otros = h("div", { class: "form" }, campo("% de fallos del duplicado", (f.UMBRAL_FALLOS_DUPLICADO = inp(p.UMBRAL_FALLOS_DUPLICADO))),
    campo("Ventana de la media móvil del RD-Plot", (f.VENTANA_RD = inp(p.VENTANA_RD))));
  f.EXTRAS = (p.ELEMENTOS || []).map((x) => ({ clave: x.clave, columna: inp(x.columna), etiqueta: inp(x.etiqueta), analito: inp(x.analito) }));
  const err = h("p", { class: "err" });
  const leer = () => {
    const v = (x) => x.value, o = { FACTOR_BLANCO: {}, FACTOR_DUP: {}, PENDIENTE: {} };
    for (const k of CLAVES) { o[k] = {}; for (const e of E) o[k][e] = v(f[k][e]); }
    for (const k of Object.keys(datos.blancos)) o.FACTOR_BLANCO[k] = v(f.FACTOR_BLANCO[k]);
    for (const k of Object.keys(datos.duplicados)) { o.FACTOR_DUP[k] = v(f.FACTOR_DUP[k]); o.PENDIENTE[k] = v(f.PENDIENTE[k]); }
    for (const k of ["UMBRAL_FALLOS_BLANCO", "UMBRAL_FALLOS_DUPLICADO", "VENTANA_RD"]) o[k] = v(f[k]);
    o.ELEMENTOS = f.EXTRAS.map((x) => ({ clave: x.clave, columna: v(x.columna), etiqueta: v(x.etiqueta), analito: v(x.analito) }));
    return o;
  };
  const conservar = () => Object.assign({}, p, leer());
  const repintar = (o) => minaParametros(cont, { ...datos, p: o, elementos: [...datos.fabrica, ...o.ELEMENTOS.map((x) => x.clave)],
    etiquetas: { ...ET, ...Object.fromEntries(o.ELEMENTOS.map((x) => [x.clave, x.etiqueta || x.clave])) } });
  const g_elem = h("div", null,
    h("p", { class: "nota" }, "Elementos de fábrica (no se pueden quitar): " + datos.fabrica.map((e) => ET[e] || e).join(", ") + ". Puede agregar otros (por ejemplo Au): indique la columna de la BD de leyes y complete sus límites en la tabla de abajo. Los adicionales se evalúan en blancos y duplicados."),
    f.EXTRAS.length ? h("div", { class: "grid-p", style: { gridTemplateColumns: "auto repeat(3, minmax(90px, 1fr)) auto" } },
      h("span"), ["Columna en la BD", "Etiqueta", "Texto del informe"].map((c) => h("span", { class: "cab" }, c)), h("span"),
      f.EXTRAS.map((x) => [h("span", { class: "eti" }, x.clave), x.columna, x.etiqueta, x.analito,
        h("button", { class: "chico", title: "Quitar este elemento", onclick: () => { const o = conservar(); o.ELEMENTOS = o.ELEMENTOS.filter((y) => y.clave !== x.clave); repintar(o); } }, "✕")]).flat()) : null,
    h("div", { class: "fila" }, h("button", { onclick: async () => {
      const clave = await pedir("Agregar elemento", "Nombre del elemento (letras y números, por ejemplo AU):");
      if (!clave) return;
      const k = clave.trim().toUpperCase(), o = conservar();
      o.ELEMENTOS = [...o.ELEMENTOS, { clave: k, columna: k, etiqueta: k.charAt(0) + k.slice(1).toLowerCase(), analito: k.charAt(0) + k.slice(1).toLowerCase() + " %" }];
      repintar(o);
    } }, "Agregar elemento…")));
  async function guardar() {
    err.textContent = "";
    const r = await hacer("Guardando…", () => llamar("parametros_guardar", leer()).catch((e) => { err.textContent = "⚠ " + e.message; return null; }));
    if (!r) return;
    MINA.est = r.estado;
    aviso(r.cambios ? "Parámetros guardados. Vuelva a procesar los datos en Importación." : "No hay cambios en los parámetros.", r.cambios ? "ok" : "", 7000);
    if (r.cambios) minaParametros(cont);
  }
  anadir(cont, h("h1", null, "Parámetros"),
    h("p", { class: "sub" }, "Límites de detección, factores, pendientes y elementos del proyecto. Se guardan dentro del proyecto; al cambiarlos hay que volver a procesar los datos."),
    h("div", { class: "fila" }, h("button", { class: "pri", onclick: guardar }, "Guardar"),
      h("button", { onclick: async () => { const d = await hacer("", () => llamar("parametros_defecto")); if (d) { minaParametros(cont, d); document.querySelector(".pagina .err").textContent = "Valores de fábrica cargados en el formulario; presione Guardar para aplicarlos."; } } }, "Restablecer valores de fábrica"),
      h("button", { title: "Un solo Excel con parámetros y estándares", onclick: async () => {
        const r = await hacer("", () => api("dialogo_guardar", "Configuracion_QAQC_mina.xlsx", "excel"));
        if (r) { await hacer("Creando el libro…", () => llamar("config_exportar", r)); aviso("Libro de configuración creado: " + r, "ok", 8000); }
      } }, "Descargar libro de configuración…"),
      h("button", { class: "pri", onclick: async () => {
        const r = await hacer("", () => api("dialogo_archivos", "excel", false));
        if (!r || !r.length) return;
        const v = await hacer("Leyendo el libro…", () => llamar("config_vista", r[0]));
        if (!v) return;
        const txt = v.cambios.length ? v.cambios.slice(0, 25).map((c) => `• ${c[0]}: ${c[1]} → ${c[2]}`).join("\n") + (v.cambios.length > 25 ? `\n… y ${v.cambios.length - 25} más` : "") : "(sin cambios respecto a lo guardado)";
        if (!await confirmar("Importar libro de configuración", `Hojas leídas: ${v.hojas.join(", ")}.\nSe aplicarán ${v.cambios.length} cambios:\n\n${txt}\n\nDeberá volver a procesar los datos. ¿Continuar?`, "Aplicar")) return;
        const clave = v.requiere_clave ? await pedir("Contraseña de estándares", "El libro cambia estándares: escriba la contraseña.", "", "password") : "";
        if (v.requiere_clave && clave === null) return;
        const x = await hacer("Aplicando…", () => llamar("config_aplicar", r[0], clave || ""));
        if (x) { MINA.est = x.estado; aviso(`Configuración aplicada (${x.hojas.join(", ")}). Vuelva a procesar los datos.`, "ok", 8000); minaParametros(cont); }
      } }, "Importar libro de configuración…")),
    err, tarjeta("Elementos", g_elem),
    h("div", { class: "cols dos" }, tarjeta("Límites de detección (% — Ag en g/t)", g_ld), h("div", null, tarjeta("Blancos", g_bl), tarjeta("Duplicados (hipérbola)", g_du, g_otros))),
    h("p", { class: "nota" }, "Los estándares (media histórica, desviación y valor certificado) se editan en el botón «Parámetros» de la sección Estándares o en el libro de configuración."));
}

/* ------------------------------------------------------------ consultas hechas */
async function minaConsultas(cont) {
  const lista = await llamar("consultas");
  const q = MINA.cons = MINA.cons || { clave: lista[0].clave, elem: "Todos" };
  const info = lista.find((c) => c.clave === q.clave) || lista[0];
  const elems = (await llamar("elementos")).map((e) => e.etiqueta);
  const salida = h("div");
  const ejecutar = async () => {
    const r = await hacer("Consultando…", () => llamar("consulta", q.clave, q.elem));
    if (!r) return;
    vaciar(salida);
    anadir(salida, h("p", { class: "sub" }, `${r.titulo}: ${r.filas.toLocaleString("es-PE")} filas` + (r.filas > 500 ? " (se muestran las primeras 500; exporte a Excel para verlas todas)" : "")),
      r.filas ? tabla(r.tabla, { clase: "alta" }) : h("p", { class: "nota" }, "Ninguna fila cumple esta consulta."));
  };
  anadir(cont, h("h1", null, "Consultas"), h("p", { class: "sub" }, "Listas hechas sobre los datos procesados: elija una, ajuste el elemento y expórtela a Excel."));
  if (minaRequiereProcesado(cont)) return;
  anadir(cont, h("div", { class: "fila" }, "Consulta", selectorDe(lista.map((c) => [c.clave, c.titulo]), q.clave, (v) => { q.clave = v; refrescar(); }),
    "Elemento", selectorDe(["Todos", ...elems], q.elem, (v) => { q.elem = v; }, { disabled: !info.elemento }),
    h("button", { class: "pri", onclick: ejecutar }, "Consultar"),
    h("button", { onclick: async () => {
      const ruta = await hacer("", () => api("dialogo_guardar", `Consulta_${q.clave}.xlsx`, "excel"));
      if (!ruta) return;
      const r = await hacer("Exportando…", () => llamar("consulta_exportar", q.clave, ruta, q.elem));
      if (r) aviso(`Exportado (${r.filas} filas): ${r.ruta}`, "ok", 8000);
    } }, "Exportar a Excel…")), h("p", { class: "nota" }, info.descripcion),
    manualConsultas(lista, [
      { clave: "blancos_fallidos", uso: "Blancos fino y grueso que superan el máximo aceptado.", ejemplo: "Un blanco con Cu muy alto: revisar el arrastre de la muestra precedente." },
      { clave: "duplicados_error", uso: "Pares fuera de la hipérbola con su error relativo.", ejemplo: "Enviar al laboratorio los duplicados de pulpa con error para reanálisis." },
      { clave: "duplicados_mayor", uso: "Los 30 duplicados más dispares aunque estén dentro del límite.", ejemplo: "Anticipar duplicados que están cerca del límite." },
      { clave: "estandares_fuera", uso: "Estándares fuera de ±3DE o sospechosos (±2DE).", ejemplo: "Ver qué estándares fallaron en un elemento." },
      { clave: "conteo_controles", uso: "Cuántas muestras de cada control hay en el rango.", ejemplo: "Confirmar que se insertó la cantidad de controles prevista." },
      { clave: "error_mes", uso: "Tasa de error de cada control por mes.", ejemplo: "Ver en qué mes empeoró la precisión del Cu." },
      { clave: "leyes_altas", uso: "Las 30 muestras con mayor ley.", ejemplo: "Revisar leyes anómalas antes de reportarlas." }],
      (clave) => { q.clave = clave; refrescar(); }),
    barraSQL([
      ["Archivos importados", "SELECT tipo, nombre, filas, importado_en FROM archivos WHERE activo = 1 ORDER BY id DESC"],
      ["Leyes más altas de Cu", "SELECT SAMPLE_ID, LAB_REPORT, CU FROM datos_bd_leyes ORDER BY CU DESC LIMIT 20"],
      ["Controles por mes", "SELECT MES, CONTROLES, COUNT(*) AS n FROM datos_reporte_qaqc GROUP BY MES, CONTROLES ORDER BY MES"],
      ["Muestras de un reporte de laboratorio", "SELECT SAMPLE_ID, CU, AG, MO, ZN FROM datos_bd_leyes WHERE LAB_REPORT = 'PELIM2601049'"]]),
    salida);
  ejecutar();
}
