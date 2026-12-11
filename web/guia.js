"use strict";
/* Recorrido inicial guiado: resalta el boton que corresponde a cada paso y explica que importar.
   Se puede saltar en cualquier momento y volver a abrir desde el boton «Guía» de la cinta. */
const Guia = { pasos: [], i: 0, modo: "", activa: false, temp: null, burbuja: null, resalte: null, estados: {} };

const porTexto = (selector, texto) => () => [...document.querySelectorAll(selector)].find((e) => e.textContent.trim().startsWith(texto));
const porGuia = (clave) => () => document.querySelector(`[data-guia="${clave}"]`);

function cerrarGuia(marcarVisto = false) {
  Guia.activa = false; clearInterval(Guia.temp);
  if (Guia.burbuja) Guia.burbuja.remove(); if (Guia.resalte) Guia.resalte.remove();
  Guia.burbuja = Guia.resalte = null;
  if (marcarVisto) api("tour_marcar", Guia.modo, true).catch(() => {});
}

/* Pantalla de bienvenida con las opciones «Empezar recorrido» y «Saltar» */
async function bienvenidaGuia(modo, texto, pasos) {
  const no = h("input", { type: "checkbox" });
  const r = await abrirModal({ titulo: "Bienvenido", clase: "medio", cerrable: true,
    cuerpo: h("div", null, h("p", { style: { fontSize: "15px" } }, texto),
      h("p", { class: "nota" }, "Te mostraremos paso a paso qué importar y en qué botón. Puedes saltar el recorrido ahora y volver a abrirlo cuando quieras desde el botón «Guía» de la cinta."),
      h("p", null, h("label", null, no, " No volver a mostrar al abrir proyectos"))),
    botones: [{ texto: "Saltar", valor: "saltar" }, { texto: "Empezar recorrido", valor: "empezar", primario: true }] }).promesa;
  if (no.checked || r === "empezar") { try { await api("tour_marcar", modo, true); } catch (e) { /* preferencia */ } }
  if (r === "empezar") iniciarGuia(modo, pasos);
}

function iniciarGuia(modo, pasos) {
  cerrarGuia();
  Object.assign(Guia, { modo, pasos, i: 0, activa: true, estados: {} });
  Guia.resalte = h("div", { class: "guia-resalte" }); Guia.burbuja = h("div", { class: "guia-burbuja" });
  document.body.append(Guia.resalte, Guia.burbuja);
  Guia.temp = setInterval(refrescarGuia, 600);
  window.addEventListener("resize", refrescarGuia);
  mostrarPaso(0);
}

async function mostrarPaso(i) {
  const p = Guia.pasos[i]; Guia.i = i;
  if (p.pagina && Modulo.paginas[Modulo.actual].nombre !== p.pagina) await irAPagina(p.pagina);
  if (!Guia.activa) return;
  dibujarBurbuja();
  const el = p.objetivo ? p.objetivo() : null;
  if (el) el.scrollIntoView({ block: "center", behavior: "smooth" });
  setTimeout(refrescarGuia, 350);
}

function dibujarBurbuja() {
  const p = Guia.pasos[Guia.i], ultimo = Guia.i === Guia.pasos.length - 1, hecho = Guia.estados[Guia.i];
  anadir(vaciar(Guia.burbuja),
    h("div", { class: "nota" }, `Paso ${Guia.i + 1} de ${Guia.pasos.length}` + (p.opcional ? " · opcional" : "")),
    h("h2", { style: { margin: "2px 0 6px", fontSize: "16px", color: "var(--texto)", textTransform: "none", letterSpacing: 0 } }, p.titulo),
    h("div", { style: { whiteSpace: "pre-wrap" } }, p.texto),
    hecho ? h("div", { class: "okc", style: { marginTop: "6px", fontWeight: 600 } }, "✓ Listo: ya hay archivos cargados en este paso") : null,
    h("div", { class: "fila", style: { marginTop: "12px", marginBottom: 0 } },
      h("button", { class: "chico", onclick: () => cerrarGuia(true) }, "Saltar recorrido"), h("span", { class: "espacio" }),
      Guia.i > 0 ? h("button", { class: "chico", onclick: () => mostrarPaso(Guia.i - 1) }, "Anterior") : null,
      h("button", { class: "pri chico", onclick: () => (ultimo ? cerrarGuia(true) : mostrarPaso(Guia.i + 1)) }, ultimo ? "Terminar" : (p.opcional && !hecho ? "Omitir este paso" : "Siguiente"))));
}

async function refrescarGuia() {
  if (!Guia.activa) return;
  const p = Guia.pasos[Guia.i];
  if (p.listo) {                      // marca el paso como hecho cuando ya se importaron archivos
    try { const ok = await p.listo(); if (!!ok !== !!Guia.estados[Guia.i]) { Guia.estados[Guia.i] = !!ok; dibujarBurbuja(); } } catch (e) { /* no critico */ }
  }
  const el = p.objetivo ? p.objetivo() : null, R = Guia.resalte, Bu = Guia.burbuja;
  if (!el) { R.style.display = "none"; Bu.style.left = "50%"; Bu.style.top = "30%"; Bu.style.transform = "translateX(-50%)"; return; }
  const r = el.getBoundingClientRect();
  R.style.display = "block"; Bu.style.transform = "";
  Object.assign(R.style, { left: r.left - 6 + "px", top: r.top - 6 + "px", width: r.width + 12 + "px", height: r.height + 12 + "px" });
  const ancho = 340, alto = Bu.offsetHeight || 170;
  let x = Math.min(Math.max(12, r.left), innerWidth - ancho - 12), y = r.bottom + 16;
  if (y + alto > innerHeight - 10) y = Math.max(10, r.top - alto - 16);
  if (y < 10 || (r.top - alto - 16 < 10 && y + alto > innerHeight - 10)) { x = Math.max(12, r.left - ancho - 16); y = Math.min(Math.max(10, r.top), innerHeight - alto - 10); }
  Object.assign(Bu.style, { left: x + "px", top: y + "px" });
}

/* ------------------------------------------------------------ recorridos de cada modulo */
const conteoDD = async () => llamar("conteo_entradas");
const PASOS_DIAMANTINA = [
  { pagina: "Entradas", objetivo: porGuia("add-Batch"), titulo: "Importa el batch de muestreo",
    texto: "Para iniciar necesitamos tus archivos: el batch, las leyes del laboratorio y, si los tienes, densidad y Round Robin.\n\nPrimero importa el batch en este botón: es la tabla del muestreo que dice qué es cada muestra (normal, duplicado, estándar o blanco).",
    listo: async () => (await conteoDD()).Batch > 0 },
  { pagina: "Entradas", objetivo: porGuia("add-Leyes"), titulo: "Importa las leyes del laboratorio",
    texto: "Ahora los resultados del laboratorio. Con este botón eliges todos los archivos de una vez (puedes seleccionar varios); con «Agregar carpeta…» importas una carpeta completa.",
    listo: async () => (await conteoDD()).Leyes > 0 },
  { pagina: "Entradas", objetivo: porGuia("add-DensMatriz"), titulo: "Densidad: matriz de muestras", opcional: true,
    texto: "Si hará el reporte de densidad, importe primero la matriz: el Excel con cada muestra de densidad, su sondaje, tramo, litología y alteración. Es la base; luego se le unen los resultados del laboratorio.",
    listo: async () => (await conteoDD()).DensMatriz > 0 },
  { pagina: "Entradas", objetivo: porGuia("add-DensResultados"), titulo: "Densidad: resultados del laboratorio", opcional: true,
    texto: "Ahora los CSV del laboratorio (tipo PELIM…) con el peso específico. Puede elegir varios a la vez; se unen a la matriz por el código de muestra. En la página Densidad verá las iteraciones a ±3SD, los excluidos y los gráficos.",
    listo: async () => (await conteoDD()).DensResultados > 0 },
  { pagina: "Entradas", objetivo: porGuia("add-RoundRobin"), titulo: "Round Robin", opcional: true,
    texto: "Si tienes la comparación interlaboratorio de los estándares, impórtala aquí.",
    listo: async () => (await conteoDD()).RoundRobin > 0 },
  { pagina: "Entradas", objetivo: porGuia("add-LabSec_Batch"), titulo: "Laboratorio secundario", opcional: true,
    texto: "Si re-ensayaste muestras en un laboratorio secundario, importa aquí el Excel BATCH_LAB_SEC (une los códigos de ambos laboratorios). Más abajo van los Excel de resultados del secundario y su informe de ensayo en PDF. Los resultados se ven en la página «Lab. secundario».",
    listo: async () => (await conteoDD()).LabSec_Batch > 0 },
  { pagina: "Parámetros", objetivo: porGuia("param-importar"), titulo: "Revisa los parámetros",
    texto: "Aquí están los límites de detección, el LPD, los factores y el alcance del informe (batches desde / hasta). Si ya tienes un archivo de parámetros de otro proyecto, impórtalo con este botón; luego revisa y presiona «Guardar y recalcular»." },
  { pagina: "Ajustes", objetivo: porGuia("bitacora-importar"), titulo: "Ajustes de la bitácora", opcional: true,
    texto: "Si ya tienes una bitácora de ajustes (omitir, intercambiar o cambiar control de muestras), impórtala aquí y presiona «Guardar y recalcular». Si no, puedes crear los ajustes más tarde desde la página Datos (clic derecho sobre una muestra)." },
  { objetivo: porTexto(".lateral a", "Resultados"), titulo: "¡Listo para ver resultados!",
    texto: "Entra a Resultados para ver las tablas de precisión, exactitud y contaminación. Después revisa LPD, Gráficos, Densidad, Round Robin y genera el informe Word desde Exportar.\n\nPuedes repetir este recorrido cuando quieras con el botón «Guía» de la cinta." },
];
const PASOS_MINA = [
  { pagina: "Importación", objetivo: porGuia("mina-BD_Leyes"), titulo: "Importa la BD de leyes",
    texto: "Para iniciar necesitamos tus archivos con la BD de leyes y el reporte de muestras QAQC.\n\nPrimero importa la BD de leyes en este botón.",
    listo: async () => !!(await llamar("estado")).archivos.BD_Leyes },
  { pagina: "Importación", objetivo: porGuia("mina-Reporte_QAQC"), titulo: "Importa el reporte de muestras QAQC",
    texto: "Ahora el reporte de muestras QAQC, el que indica qué control es cada muestra. La lectura puede tardar unos segundos.",
    listo: async () => !!(await llamar("estado")).archivos.Reporte_QAQC },
  { pagina: "Importación", objetivo: porGuia("mina-procesar"), titulo: "Procesa los datos",
    texto: "Revisa el rango de SAMPLE_ID y los filtros de malla y reporte, y presiona «Procesar datos». Con eso se llenan las tablas de Blancos, Duplicados y Estándares.",
    listo: async () => !!(await llamar("estado")).procesado },
  { objetivo: porTexto(".lateral a", "Blancos"), titulo: "Revisa los resultados",
    texto: "Recorre Blancos, Duplicados y Estándares; el control externo es opcional. Al final, en «Informe y exportar», generas el Excel y el informe Word.\n\nPuedes repetir este recorrido con el botón «Guía» de la cinta." },
];
const guiaDiamantina = () => bienvenidaGuia("diamantina", "Para iniciar necesitamos tus archivos con el batch, las leyes del laboratorio y, si los tienes, densidad y Round Robin.", PASOS_DIAMANTINA);
const guiaMina = () => bienvenidaGuia("mina", "Para iniciar necesitamos tus archivos con la BD de leyes y el reporte de muestras QAQC.", PASOS_MINA);
