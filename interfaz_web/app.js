"use strict";
/* ===== utilidades ===== */
const $ = (s, r=document) => r.querySelector(s), $$ = (s, r=document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, d=2) => (v === null || v === undefined || v === "") ? "—" : (typeof v === "number" ? v.toLocaleString("es-PE", {minimumFractionDigits: 0, maximumFractionDigits: d}) : esc(v));
const ic = n => `<svg class="ic"><use href="#i-${n}"/></svg>`;
const api = () => (window.pywebview && window.pywebview.api) ? window.pywebview.api : null;
function toast(txt){ const t = $("#toast"); t.textContent = txt; t.classList.add("on"); clearTimeout(toast._h); toast._h = setTimeout(() => t.classList.remove("on"), 3200); }
const accionEl = nombre => $(`.accion[data-accion="${nombre}"]`) || $(`[data-accion="${nombre}"]`);
const tituloAccion = nombre => { const el = accionEl(nombre); return el ? ($("b", el) ? $("b", el).textContent : el.textContent.trim()) : nombre; };

const estado = {conteo: null, info: null};
let vistaActual = "operacion", obsSucia = false, datosObs = null, datosPanel = null, cacheGraf = {}, grafActual = "curva_s", estiloWord = "clasico";
try { estiloWord = localStorage.getItem("dt-estilo-word") || "clasico"; } catch(e){}

const DT = {
  /* --- llamados desde Python --- */
  mensaje(id, tipo, titulo, texto, botones){ colaModal.push({id, tipo, titulo, texto, botones}); mostrarModal(); },
  setEnabled(nombre, v){ $$(`[data-accion="${nombre}"]`).forEach(b => b.disabled = !v); },
  setText(nombre, t){ if (nombre === "Mensajes") { $("#mensajes").textContent = t; $("#mensajes").title = t; const e = $(".estado"); e.classList.remove("oculto"); clearTimeout(DT._tMsg); if (t) DT._tMsg = setTimeout(() => { if (!document.body.classList.contains("ocupado")) e.classList.add("oculto"); }, 7000); } },
  setVisible(nombre, v){},
  progreso(f, texto){
    clearTimeout(DT._tFin); document.body.classList.add("ocupado"); $(".estado").classList.remove("oculto");
    const ind = (f === null || f === undefined), pct = ind ? 0 : Math.max(0, Math.min(100, Math.round(f * 100)));
    $$(".prog i, #barra-top i").forEach(i => { i.classList.toggle("indet", ind); i.style.width = ind ? "" : pct + "%"; });
    $("#prog-pct").textContent = ind ? "" : pct + "%"; if (texto) $("#prog-texto").textContent = texto;
    $$(".accion.cargando").forEach(c => { c.classList.toggle("indet", ind); if (!ind) c.style.setProperty("--p", pct + "%"); });
  },
  progresoFin(){ clearTimeout(DT._tFin); document.body.classList.remove("ocupado"); $$(".accion.cargando").forEach(x => { x.classList.remove("cargando", "indet"); x.style.removeProperty("--p"); }); },
  ocupado(nombre, v){
    if (v){
      $$(`.accion[data-accion="${nombre}"]`).forEach(x => x.classList.add("cargando", "indet"));
      DT.progreso(null, "Procesando: " + tituloAccion(nombre) + "…");
    } else { DT.progreso(1, "Listo"); DT._tFin = setTimeout(DT.progresoFin, 450); }
  },
  obsActualizadas(c){ estado.conteo = c; pintarBadge(); cacheGraf = {}; if (vistaActual === "obs") cargarObs(); else obsSucia = true; cargarPanel(); if (vistaActual === "graficos") cargarGrafico(grafActual); },
  estadoInicial(e){ aplicarEstado(e); cargarObs(); cargarPanel(); }
};
window.DT = DT;
function aplicarEstado(e){
  if (!e) return;
  for (const [n, v] of Object.entries(e.botones || {})) DT.setEnabled(n, v);
  if (e.mensaje !== undefined) DT.setText("Mensajes", e.mensaje);
  estado.info = {licencia: e.licencia, version: e.version};
}


/* ===== modales (QMessageBox) ===== */
const colaModal = []; let modalActivo = null;
function mostrarModal(){
  if (modalActivo || !colaModal.length) return;
  modalActivo = colaModal.shift();
  const m = $("#modal"); m.className = "modal " + modalActivo.tipo;
  $("#m-titulo").textContent = modalActivo.titulo; $("#m-titulo").style.display = modalActivo.titulo ? "" : "none";
  if (modalActivo.html) $("#m-texto").innerHTML = modalActivo.html; else $("#m-texto").textContent = modalActivo.texto;
  const pie = $("#m-botones"); pie.innerHTML = "";
  const defs = {ok: ["Aceptar", 1], yes: ["Sí", 2], no: ["No", 4]};
  modalActivo.botones.forEach((b, i) => {
    const el = document.createElement("button"); el.className = "negro"; el.style.opacity = i === 0 ? 1 : .7; el.textContent = defs[b][0];
    el.onclick = () => cerrarModal(defs[b][1]); pie.appendChild(el);
  });
  $("#capa").classList.add("visible"); pie.firstChild && pie.firstChild.focus();
}
function cerrarModal(valor){
  const m = modalActivo; modalActivo = null; $("#capa").classList.remove("visible");
  if (m && m.local) m.local(valor); else if (m && api()) api().responder(m.id, valor);
  mostrarModal();
}
function confirmarLocal(titulo, texto, alAceptar){
  colaModal.push({id: "local", tipo: "question", titulo, texto, botones: ["yes", "no"], local: v => { if (v === 2) alAceptar(); }}); mostrarModal();
}

/* ===== navegación ===== */
const TITULOS = {operacion: "Inicio", panel: "Panel visual", graficos: "Gráficos", calendario: "Calendario de reportes", obs: "Revisión de reportes"};
const sinMovimiento = matchMedia("(prefers-reduced-motion: reduce)").matches;
function irA(v){
  vistaActual = v;
  $$("#nav .nav-item").forEach(b => b.classList.toggle("activa", b.dataset.vista === v));
  $("#titulo-vista").textContent = TITULOS[v] || "";
  const mostrar = () => $$(".vista").forEach(s => { s.classList.remove("saliendo"); s.classList.toggle("activa", s.id === "vista-" + vistaActual); });
  const actual = $(".vista.activa"); clearTimeout(irA._t);
  if (actual && actual.id !== "vista-" + v && !sinMovimiento){ actual.classList.add("saliendo"); irA._t = setTimeout(mostrar, 120); } else mostrar();
  if (v === "obs" && (obsSucia || !datosObs)) cargarObs();
  if ((v === "panel" || v === "calendario") && !datosPanel) cargarPanel();
  if (v === "graficos") cargarGrafico(grafActual);
}
$("#nav").addEventListener("click", e => { const b = e.target.closest("button[data-vista]"); if (b) irA(b.dataset.vista); });
document.addEventListener("click", e => { const x = e.target.closest("[data-ir]"); if (x) irA(x.dataset.ir); });
function pintarBadge(){
  const c = estado.conteo || {total: 0}; const b = $("#badge-obs"); b.textContent = c.total; b.classList.toggle("cero", !c.total);
  b.title = `${c.alta || 0} alta · ${c.media || 0} media · ${c.baja || 0} baja`;
  const n = $("#campana-n"); n.textContent = c.alta || ""; n.style.display = c.alta ? "grid" : "none";
}

/* ===== botones de operación ===== */
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-accion]"); if (!b || b.disabled) return;
  if (!api()) return toast("La interfaz no está conectada con la aplicación.");
  const nombre = b.dataset.accion;
  const r = await api().ejecutar(nombre, nombre === "WordReport" ? {estilo: estiloWord} : undefined);
  if (r && r.ocupado) toast("Hay otra operación en curso; espere a que termine.");
  $$(".accion.ultimo").forEach(x => x.classList.remove("ultimo"));
  $$(`.accion[data-accion="${nombre}"]`).forEach(x => { x.classList.add("ultimo"); x.classList.toggle("hecho", !!(r && r.ok)); });
  aplicarEstado(await api().estado());
});
function pintarEstiloWord(){ $$("#seg-estilo button").forEach(b => b.classList.toggle("on", b.dataset.e === estiloWord)); }
$("#seg-estilo").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; estiloWord = b.dataset.e; try { localStorage.setItem("dt-estilo-word", estiloWord); } catch(x){} pintarEstiloWord(); });
pintarEstiloWord();


/* ===== guía inicial ===== */
const GUIA = [
  {grupo: "Flujo principal (en este orden)"},
  {accion: "Reportes", titulo: "Carpeta Reportes", req: "Obligatorio",
   archivo: "Carpeta con los Excel «Reporte de perforación» (uno por máquina, .xlsx). Cada hoja es un turno y se llama «dd-mm-aa DIA» o «dd-mm-aa NOCHE».",
   habilita: "Calcula los metros por día, el panel, el calendario y las observaciones. Habilita el Control de Proceso."},
  {accion: "CtrlProceso", titulo: "Control de Proceso", req: "Obligatorio",
   archivo: "Excel «DDH Avance Plan» con las hojas «Control de Proceso» y «DDH» (plataforma, sondaje, estado, largo, fechas).",
   habilita: "Cuenta los taladros (perforados de planeados), cruza metros con los reportes y habilita el Plan de Perforación."},
  {accion: "PlanPerf", titulo: "Plan Perforación (m)", req: "Obligatorio",
   archivo: "Excel con las columnas «Fecha» y «Plan_Acumulado» (metros planificados acumulados por día).",
   habilita: "Curva S, Vista en Planta, Avance metros x Día, Paradas / Eficiencia, Reporte Semanal (Word) y Archivo de Labores."},
  {grupo: "Opcionales"},
  {accion: "FileAlmacen", titulo: "Archivo Almacén", req: "Opcional",
   archivo: "Excel GeoCore con las hojas Recepción, Fotografía, L_Geotécnico, L_Geológico, Corte, Muestreo y «Perforación por Equipo».",
   habilita: "Avance Almacén y la validación Reportes vs Almacén (días sin hoja, diferencias de metros). Puede cargarse antes o después de los reportes."},
  {accion: "Topografia", titulo: "Carpeta Topo", req: "Opcional",
   archivo: "Carpeta con los archivos de topografía en formato .dxf.",
   habilita: "Dibuja la topografía de fondo en la Vista en Planta."},
  {accion: "FileLab", titulo: "Archivo de Labores", req: "Opcional",
   archivo: "Un archivo .dxf con las labores (se habilita tras cargar el Plan de Perforación).",
   habilita: "Ploteo de Labores."},
  {accion: "Desviacion", titulo: "Archivo de Medición", req: "Opcional",
   archivo: "Archivo .csv de «Control Standard Rep» con las columnas Hora, Profundidad, Norte, Este y Elevación.",
   habilita: "Gráficos de Desviación (entrada vs salida del sondaje)."},
  {accion: "CarpetaPlan", titulo: "Carpeta Plan (DXF)", req: "Opcional",
   archivo: "Carpeta con los DXF de planificación: SEM, PERFO, Progress y Vías.",
   habilita: "Generar Plan Perforación; luego la Plantilla de Plan Manual y su carga (requiere haber cargado el Control de Proceso)."},
];
function pintarGuia(){
  let n = 0, hechos = 0, oblig = 0, html = "", i = 0;
  GUIA.forEach(g => {
    if (g.grupo){ html += `<div class="guia-grupo">${esc(g.grupo)}</div>`; return; }
    const btn = $(`.accion[data-accion="${g.accion}"]`), hecho = btn && btn.classList.contains("hecho"), deshab = !btn || btn.disabled, opc = g.req === "Opcional";
    if (!opc){ oblig++; if (hecho) hechos++; }
    n += opc ? 0 : 1;
    html += `<div class="paso ${opc ? "opc" : ""} ${hecho ? "hecho" : ""}" style="--i:${i++}"><div class="num">${hecho ? ic("check") : (opc ? "+" : n)}</div>
      <div class="txt"><b>${esc(g.titulo)}</b><span class="tag">${esc(g.req)}</span>${hecho ? '<span class="hecho-t">✓ cargado</span>' : ""}
      <div class="archivo">${esc(g.archivo)}</div><div class="habilita"><b>Habilita:</b> ${esc(g.habilita)}</div></div>
      <button class="btn btn-paso" data-guia-accion="${esc(g.accion)}" ${deshab ? "disabled" : ""} title="${deshab ? "Se habilita al cargar el paso anterior" : "Abrir el selector de archivo"}">${hecho ? "Cargar de nuevo" : "Cargar"}</button></div>`;
  });
  $("#guia-cuerpo").innerHTML = html;
  $("#guia-prog").textContent = `Flujo principal: ${hechos} de ${oblig} pasos cargados en esta sesión`;
}
function abrirGuia(){ pintarGuia(); $("#capa-guia").classList.add("visible"); $("#capa-guia").setAttribute("aria-hidden", "false"); $("#btn-guia").classList.remove("nueva"); try { localStorage.setItem("dt-guia-vista", "1"); } catch(e){} }
function cerrarGuia(){ $("#capa-guia").classList.remove("visible"); $("#capa-guia").setAttribute("aria-hidden", "true"); }
$("#btn-guia").onclick = abrirGuia; $("#guia-cerrar").onclick = cerrarGuia; $("#guia-ok").onclick = cerrarGuia;
$("#capa-guia").addEventListener("click", e => { if (e.target.id === "capa-guia") cerrarGuia(); });
$("#guia-cuerpo").addEventListener("click", e => { const b = e.target.closest("[data-guia-accion]"); if (!b || b.disabled) return; cerrarGuia(); const a = $(`.accion[data-accion="${b.dataset.guiaAccion}"]`); if (a) setTimeout(() => a.click(), 200); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#capa-guia").classList.contains("visible")) cerrarGuia(); });
try { if (!localStorage.getItem("dt-guia-vista")) $("#btn-guia").classList.add("nueva"); } catch(e){ $("#btn-guia").classList.add("nueva"); }

/* ===== recorrido guiado ===== */
const TOUR = [
  {sel: '.accion[data-accion="Reportes"]', titulo: "Importa la carpeta de reportes",
   txt: "Todo empieza aquí. Elige la carpeta con los Excel «Reporte de perforación» (uno por máquina).\n\nCon ellos se calculan los metros por día, el panel, el calendario y las observaciones."},
  {sel: '.accion[data-accion="CtrlProceso"]', titulo: "Carga el Control de Proceso",
   txt: "Es el Excel «DDH Avance Plan». Permite contar los taladros (perforados de planeados) y cruzar los metros con los reportes.\n\nSe habilita al terminar el paso 1."},
  {sel: '.accion[data-accion="PlanPerf"]', titulo: "Carga el Plan de Perforación",
   txt: "Excel con las columnas «Fecha» y «Plan_Acumulado». Habilita la Curva S, la Vista en Planta, Avance metros x Día, Paradas y el Reporte Semanal."},
  {sel: '.accion[data-accion="FileAlmacen"]', titulo: "Archivos opcionales",
   txt: "El archivo de Almacén (GeoCore) y la carpeta Topo no son obligatorios: suman la validación Reportes vs Almacén y la topografía de fondo en planta. Puedes cargarlos antes o después."},
  {sel: ".dash1", titulo: "Resultados al instante",
   txt: "Al cargar, aquí verás los metros perforados, el avance contra la meta, los taladros y las observaciones vigentes. Cada tarjeta lleva a su detalle."},
  {sel: "#nav", titulo: "Navega entre vistas",
   txt: "Panel visual, Gráficos modernos, Calendario máquina × día y Revisión de reportes (con las observaciones a corregir). Todo dentro de la aplicación, sin ventanas externas."},
  {sel: ".word-card", titulo: "Genera el Reporte Semanal",
   txt: "Cuando los pasos 1 a 3 estén cargados, elige el estilo de los gráficos (Clásico o Moderno) y genera el Word.\n\nPuedes repetir este recorrido con «Recorrido» o consultar la «Guía inicial»."},
];
let tourI = -1;
function tourDestino(){ const sel = TOUR[tourI].sel; let el = $(sel); return el && el.offsetParent !== null ? el : null; }
function tourPosicionar(){
  if (tourI < 0) return;
  const el = tourDestino(), foco = $("#tour-foco"), pop = $("#tour-pop"), vw = innerWidth, vh = innerHeight, m = 10;
  if (!el){ foco.style.cssText = `left:${vw/2}px;top:${vh/2}px;width:0;height:0`; pop.style.left = Math.max(12, vw/2 - pop.offsetWidth/2) + "px"; pop.style.top = Math.max(12, vh/2 - pop.offsetHeight/2) + "px"; return; }
  const r = el.getBoundingClientRect(), pad = 6;
  foco.style.left = (r.left - pad) + "px"; foco.style.top = (r.top - pad) + "px";
  foco.style.width = (r.width + pad*2) + "px"; foco.style.height = (r.height + pad*2) + "px";
  foco.style.borderRadius = (parseFloat(getComputedStyle(el).borderRadius) || 12) + pad + "px";
  const pw = pop.offsetWidth, ph = pop.offsetHeight;
  let x, y;
  if (r.bottom + pad + m + ph <= vh) { y = r.bottom + pad + m; x = r.left; }          // debajo
  else if (r.top - pad - m - ph >= 0) { y = r.top - pad - m - ph; x = r.left; }       // encima
  else if (r.right + pad + m + pw <= vw) { x = r.right + pad + m; y = Math.max(12, Math.min(r.top, vh - ph - 12)); }  // a la derecha
  else { x = Math.max(12, r.left - pad - m - pw); y = Math.max(12, Math.min(r.top, vh - ph - 12)); }                    // a la izquierda
  pop.style.left = Math.max(12, Math.min(x, vw - pw - 12)) + "px"; pop.style.top = Math.max(12, Math.min(y, vh - ph - 12)) + "px";
}
function tourMostrar(i){
  if (i < 0 || i >= TOUR.length) return tourCerrar(true);
  tourI = i; const p = TOUR[i];
  if (vistaActual !== "operacion") irA("operacion");
  $("#tour-paso").textContent = `Paso ${i + 1} de ${TOUR.length}`;
  $("#tour-tit").textContent = p.titulo; $("#tour-txt").textContent = p.txt;
  $("#tour-ant").hidden = i === 0; $("#tour-sig").textContent = i === TOUR.length - 1 ? "Finalizar" : "Siguiente";
  const el = $(p.sel); if (el) el.scrollIntoView({block: "center", behavior: "auto"});
  setTimeout(tourPosicionar, 30); setTimeout(tourPosicionar, 260);
}
function tourIniciar(){
  if ($("#capa-guia").classList.contains("visible")) cerrarGuia();
  $("#tour").classList.add("visible"); $("#tour").setAttribute("aria-hidden", "false");
  try { localStorage.setItem("dt-tour-visto", "1"); } catch(e){}
  tourMostrar(0);
}
function tourCerrar(){ tourI = -1; $("#tour").classList.remove("visible"); $("#tour").setAttribute("aria-hidden", "true"); }
$("#btn-recorrido").onclick = tourIniciar;
$("#tour-saltar").onclick = tourCerrar;
$("#tour-sig").onclick = () => tourMostrar(tourI + 1);
$("#tour-ant").onclick = () => tourMostrar(tourI - 1);
addEventListener("resize", tourPosicionar);
document.addEventListener("keydown", e => {
  if (tourI < 0) return;
  if (e.key === "Escape") tourCerrar();
  else if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); tourMostrar(tourI + 1); }
  else if (e.key === "ArrowLeft") tourMostrar(Math.max(0, tourI - 1));
});
function tourAutomatico(){ try { if (localStorage.getItem("dt-tour-visto")) return; } catch(e){ return; } setTimeout(tourIniciar, 700); }

/* ===== barra superior ===== */
$("#busca-global").addEventListener("keydown", e => { if (e.key !== "Enter") return; filtro.txt = e.target.value; $("#f-txt").value = filtro.txt; irA("obs"); if (datosObs) pintarObs(); else cargarObs(); });
$("#btn-campana").onclick = () => { irA("obs"); filtro.prio = new Set(["Alta"]); $$(".chip[data-prio]").forEach(c => c.classList.toggle("on", c.dataset.prio === "Alta")); (datosObs ? Promise.resolve() : cargarObs()).then(pintarObs); };
function abrirAcerca(){
  const ver = (estado.info && estado.info.version) ? `<div style="color:var(--suave);font-size:12px;margin-top:10px">Versión ${esc(String(estado.info.version).replace(/\s*\(.*\)\s*$/, ""))}</div>` : "";
  colaModal.push({id: "local", tipo: "info", titulo: "", html: `<div style="text-align:center;padding:4px 0 2px"><img src="logo.png" alt="" style="width:92px;height:92px;border-radius:50%;box-shadow:var(--sombra)"><h3 style="margin:12px 0 2px;padding:0;font-size:18px">DRILLTRACKING</h3><div style="color:var(--suave)">Seguimiento MREDP 2026</div><div style="margin-top:14px;font-size:12px;color:var(--suave)">Realizado por</div><div style="font-size:16px;font-weight:600">Felix Recines Trinidad</div>${ver}</div>`, botones: ["ok"], local: () => {}}); mostrarModal();
}
$("#btn-credito").onclick = abrirAcerca; $("#logo").onclick = abrirAcerca;
$("#btn-salir").onclick = () => confirmarLocal("Cerrar la aplicación", "¿Desea cerrar DRILLTRACKING?", () => { if (api()) api().salir(); });

/* ===== gráficos SVG (sin librerías) ===== */
function escala(max, n=5){
  if (!(max > 0)) return {max: 1, paso: 0.2};
  const bruto = max / n, mag = Math.pow(10, Math.floor(Math.log10(bruto))), r = bruto / mag;
  const paso = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * mag;
  return {max: Math.ceil(max / paso) * paso, paso};
}
function grafico(b, ancho=700, alto=270){
  const horiz = b.kind === "barras_h";
  const etq = b.etiquetas || [], n = etq.length; if (!n) return "<div class='vacio'>Sin datos</div>";
  const series = b.series || [], k = series.length || 1;
  const refs = (b.refs || []).filter(r => r && typeof r.valor === "number");
  const apilada = b.kind === "apiladas";
  let max = 0;
  for (let i = 0; i < n; i++){
    if (apilada) max = Math.max(max, series.reduce((s, x) => s + (x.valores[i] || 0), 0));
    else series.forEach(x => max = Math.max(max, x.valores[i] || 0));
  }
  refs.forEach(r => max = Math.max(max, r.valor));
  const esc_ = escala(max * 1.05, 5);
  const mL = horiz ? Math.min(210, 12 + Math.max(...etq.map(t => String(t).length)) * 6.2) : 50, mR = 14, mT = 12, mB = horiz ? 26 : (n > 14 ? 54 : 34);
  const W = ancho, H = horiz ? Math.max(120, 26 + n * 26) : alto, iw = W - mL - mR, ih = H - mT - mB;
  let s = `<svg class="graf" viewBox="0 0 ${W} ${H}" role="img">`;
  const ticks = Math.round(esc_.max / esc_.paso);
  for (let t = 0; t <= ticks; t++){
    const v = t * esc_.paso;
    if (horiz){ const x = mL + iw * v / esc_.max; s += `<line class="eje" x1="${x}" x2="${x}" y1="${mT}" y2="${mT + ih}" opacity=".5"/><text x="${x}" y="${H - 8}" text-anchor="middle">${fmt(v, 1)}</text>`; }
    else { const y = mT + ih - ih * v / esc_.max; s += `<line class="eje" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}" opacity=".6"/><text x="${mL - 6}" y="${y + 4}" text-anchor="end">${fmt(v, 1)}</text>`; }
  }
  const cada = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(iw / 44))));
  if (horiz){
    const gh = ih / n, bh = Math.min(18, gh * 0.7);
    for (let i = 0; i < n; i++){
      const y = mT + gh * i + (gh - bh) / 2, v = series[0].valores[i] || 0, w_ = iw * v / esc_.max;
      s += `<rect x="${mL}" y="${y}" width="${Math.max(0, w_)}" height="${bh}" rx="4" fill="${series[0].color}"><title>${esc(etq[i])}: ${fmt(v)} ${esc(b.unidad)}</title></rect>`;
      s += `<text x="${mL - 6}" y="${y + bh / 2 + 4}" text-anchor="end">${esc(String(etq[i]).slice(0, 34))}</text><text x="${mL + w_ + 4}" y="${y + bh / 2 + 4}">${fmt(v, 1)}</text>`;
    }
  } else if (b.kind === "lineas"){
    series.forEach(x => {
      const pts = x.valores.map((v, i) => [mL + (n === 1 ? iw / 2 : iw * i / (n - 1)), mT + ih - ih * (v || 0) / esc_.max]);
      s += `<polyline fill="none" stroke="${x.color}" stroke-width="2.2" points="${pts.map(p => p.join(",")).join(" ")}"/>`;
      pts.forEach((p, i) => { s += `<circle cx="${p[0]}" cy="${p[1]}" r="${n > 40 ? 1.5 : 3}" fill="${x.color}"><title>${esc(etq[i])}: ${fmt(x.valores[i])} ${esc(b.unidad)}</title></circle>`; });
    });
    for (let i = 0; i < n; i += cada){ const x = mL + (n === 1 ? iw / 2 : iw * i / (n - 1)); s += `<text transform="translate(${x},${mT + ih + 14}) rotate(${n > 14 ? -40 : 0})" text-anchor="${n > 14 ? "end" : "middle"}">${esc(etq[i])}</text>`; }
  } else {
    const gw = iw / n, bw = apilada ? gw * 0.72 : Math.min(40, gw * 0.8 / k);
    for (let i = 0; i < n; i++){
      let acum = 0;
      series.forEach((x, j) => {
        const v = x.valores[i] || 0, h = ih * v / esc_.max;
        const bx = apilada ? mL + gw * i + (gw - bw) / 2 : mL + gw * i + (gw - bw * k) / 2 + bw * j;
        const by = apilada ? mT + ih - ih * (acum + v) / esc_.max : mT + ih - h;
        if (v > 0) s += `<rect x="${bx}" y="${by}" width="${Math.max(1, bw - (apilada ? 0 : 1))}" height="${h}" fill="${x.color}" rx="2"><title>${esc(etq[i])} · ${esc(x.nombre)}: ${fmt(v)} ${esc(b.unidad)}</title></rect>`;
        if (!apilada && n <= 14 && v > 0) s += `<text x="${bx + bw / 2}" y="${by - 3}" text-anchor="middle">${fmt(v, 1)}</text>`;
        acum += v;
      });
      if (i % cada === 0) s += `<text transform="translate(${mL + gw * i + gw / 2},${mT + ih + 14}) rotate(${n > 14 ? -40 : 0})" text-anchor="${n > 14 ? "end" : "middle"}">${esc(etq[i])}</text>`;
    }
  }
  refs.forEach(r => {
    if (horiz){ const x = mL + iw * r.valor / esc_.max; s += `<line class="ref" x1="${x}" x2="${x}" y1="${mT}" y2="${mT + ih}"/><text class="ref-t" x="${x + 3}" y="${mT + 10}">${esc(r.texto)}</text>`; }
    else { const y = mT + ih - ih * r.valor / esc_.max; s += `<line class="ref" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="ref-t" x="${W - mR - 2}" y="${y - 4}" text-anchor="end">${esc(r.texto)}</text>`; }
  });
  s += `</svg>`;
  const leyenda = (k > 1 || apilada) ? `<div class="leyenda">${series.map(x => `<span><i style="background:${x.color}"></i>${esc(x.nombre)}</span>`).join("")}</div>` : "";
  return leyenda + s;
}

/* ===== bloques de comparación ===== */
function tablaHTML(cols, filas, resaltar=[]){
  const num = filas.length ? cols.map((_, j) => filas.every(f => f[j] === null || typeof f[j] === "number")) : [];
  return `<div class="scroll-x"><table class="c"><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
    filas.map((f, i) => `<tr class="${resaltar.includes(i) ? "res" : ""}">${f.map((v, j) => `<td class="${num[j] ? "num" : ""}">${fmt(v)}</td>`).join("")}</tr>`).join("") + `</tbody></table></div>`;
}
function bloqueHTML(b){
  let h = `<div class="bloque"><h4>${esc(b.titulo)}</h4>`;
  if (b.tipo === "kv") h += `<table class="c"><tbody>${b.filas.map(f => `<tr><th style="width:38%">${esc(f[0])}</th><td>${fmt(f[1])}</td></tr>`).join("")}</tbody></table>`;
  else if (b.tipo === "comparar") h += `<table class="c"><thead><tr><th>Concepto</th><th>${esc(b.col_a)}</th><th>${esc(b.col_b)}</th><th>Diferencia</th></tr></thead><tbody>` +
    b.filas.map(f => `<tr class="${f[4]}"><td>${esc(f[0])}</td><td class="num">${fmt(f[1])}</td><td class="num">${fmt(f[2])}</td><td class="num dif">${f[3] === null ? (f[4] === "dif" ? "≠" : f[4] === "ok" ? "=" : "") : (f[3] > 0 ? "+" : "") + fmt(f[3])}</td></tr>`).join("") + `</tbody></table>`;
  else if (b.tipo === "tabla") h += tablaHTML(b.columnas, b.filas, b.resaltar || []);
  else if (b.tipo === "grafico") h += grafico(b);
  if (b.nota) h += `<div class="nota">${esc(b.nota)}</div>`;
  return h + `</div>`;
}

/* ===== observaciones ===== */
let filtrados = [], idActual = null;
const filtro = {prio: new Set(["Alta", "Media", "Baja"]), tipo: "", maq: "", txt: "", pagadas: false, orden: null, dir: 1};
async function cargarObs(){
  if (!api()) return;
  datosObs = await api().obs_listar(); obsSucia = false; estado.conteo = datosObs.conteo; pintarBadge();
  const tipos = [...new Set(datosObs.filas.map(f => f.tipo))].sort(), maqs = [...new Set(datosObs.filas.map(f => f.maquina).filter(Boolean))].sort();
  const sel = (id, lista, base, actual) => { const el = $(id); el.innerHTML = `<option value="">${base}</option>` + lista.map(x => `<option ${x === actual ? "selected" : ""}>${esc(x)}</option>`).join(""); };
  sel("#f-tipo", tipos, "Todos los tipos", filtro.tipo); sel("#f-maq", maqs, "Todas las máquinas", filtro.maq);
  $("#n-pagadas").textContent = datosObs.conteo.pagadas;
  const c = datosObs.conteo;
  $("#obs-resumen").textContent = datosObs.filas.length ? `${c.total} vigentes (${c.alta} alta · ${c.media} media · ${c.baja} baja) · corte ${datosObs.corte}` : "Aún no hay observaciones: cargue la carpeta de reportes.";
  pintarObs(); pintarInicio();
}
function pintarChipsTipos(base){
  const cuenta = {}; base.forEach(f => cuenta[f.tipo] = (cuenta[f.tipo] || 0) + 1);
  $("#chips-tipos").innerHTML = Object.entries(cuenta).sort((a, b) => b[1] - a[1]).map(([t, n]) =>
    `<span class="chip ${filtro.tipo === t ? "on" : ""}" data-tipo="${esc(t)}" title="${esc((datosObs.tipos[t] || {}).detecta || "")}">${esc(t)} · ${n}</span>`).join("");
}
function pintarObs(){
  if (!datosObs) return;
  const q = filtro.txt.trim().toLowerCase();
  let base = datosObs.filas.filter(f => (filtro.pagadas || !f.pagada) && filtro.prio.has(f.prioridad) && (!filtro.maq || f.maquina === filtro.maq) &&
    (!q || (f.sondaje + " " + f.hoja + " " + f.detalle + " " + f.plataforma + " " + f.maquina + " " + f.tipo).toLowerCase().includes(q)));
  pintarChipsTipos(base);
  filtrados = base.filter(f => !filtro.tipo || f.tipo === filtro.tipo);
  if (filtro.orden){
    const k = filtro.orden; const rango = {Alta: 0, Media: 1, Baja: 2};
    const v = f => k === "prioridad" ? rango[f.prioridad] : k === "fecha" ? (f.fecha.split("/").reverse().join("")) : (f[k] ?? "");
    filtrados = [...filtrados].sort((a, b) => (v(a) > v(b) ? 1 : v(a) < v(b) ? -1 : 0) * filtro.dir);
  }
  $("#tabla-obs tbody").innerHTML = filtrados.map(f => `<tr class="fila ${f.pagada ? "pagada" : ""} ${f.id === idActual ? "sel" : ""}" data-id="${f.id}">
    <td><span class="prio ${f.prioridad}">${f.prioridad}</span></td><td>${esc(f.tipo)}${f.pagada ? '<span class="tag">pagada</span>' : ""}</td><td>${esc(f.maquina)}</td>
    <td>${esc(f.sondaje || f.plataforma)}</td><td>${esc(f.fecha)}</td><td class="num">${fmt(f.metros)}</td><td class="detalle-obs col-detalle">${esc(f.detalle)}</td></tr>`).join("");
  $("#obs-vacio").style.display = filtrados.length ? "none" : "block";
  $("#f-pagadas").classList.toggle("on", filtro.pagadas);
}
$("#tabla-obs thead").addEventListener("click", e => { const th = e.target.closest("th"); if (!th) return; const k = th.dataset.k; filtro.dir = filtro.orden === k ? -filtro.dir : 1; filtro.orden = k; pintarObs(); });
$("#tabla-obs tbody").addEventListener("click", e => { const tr = e.target.closest("tr.fila"); if (tr) abrirComparacion(+tr.dataset.id); });
$$(".chip[data-prio]").forEach(c => c.onclick = () => { const p = c.dataset.prio; filtro.prio.has(p) ? filtro.prio.delete(p) : filtro.prio.add(p); c.classList.toggle("on"); pintarObs(); });
$("#f-tipo").onchange = e => { filtro.tipo = e.target.value; pintarObs(); };
$("#f-maq").onchange = e => { filtro.maq = e.target.value; pintarObs(); };
$("#f-txt").oninput = e => { filtro.txt = e.target.value; pintarObs(); };
$("#f-pagadas").onclick = () => { filtro.pagadas = !filtro.pagadas; pintarObs(); };
$("#chips-tipos").addEventListener("click", e => { const c = e.target.closest("[data-tipo]"); if (!c) return; filtro.tipo = filtro.tipo === c.dataset.tipo ? "" : c.dataset.tipo; $("#f-tipo").value = filtro.tipo; pintarObs(); });
$("#btn-abrir-rev").onclick = async () => { const r = await api().abrir_revision(); if (r && !r.ok) toast(r.error); };

async function abrirComparacion(id){
  if (!api()) return;
  idActual = id; $$("#tabla-obs tr.fila").forEach(tr => tr.classList.toggle("sel", +tr.dataset.id === id));
  const sel = $(`#tabla-obs tr.fila[data-id="${id}"]`); if (sel) sel.scrollIntoView({block: "nearest"});
  $("#drawer").classList.add("abierto"); $("#obs-layout").classList.add("con-drawer"); $("#d-cuerpo").innerHTML = "<div class='vacio'>Cargando comparación…</div>";
  const d = await api().obs_comparacion(id);
  if (idActual !== id) return;
  if (d.error){ $("#d-cuerpo").innerHTML = `<div class="aviso"><b>Error</b>${esc(d.error)}</div>`; return; }
  $("#d-titulo").innerHTML = `<span class="prio ${d.prioridad}">${d.prioridad}</span> ${esc(d.tipo)}`;
  $("#d-sub").textContent = [d.maquina, d.sondaje || d.plataforma, d.fecha].filter(Boolean).join(" · ");
  let h = `<div class="aviso"><b>Qué se encontró</b>${esc(d.detalle)}</div><div class="aviso"><b>Qué detecta</b>${esc(d.que_detecta)}</div><div class="aviso"><b>Cómo corregirlo</b>${esc(d.que_revisar)}</div>`;
  if (d.pagada) h += `<div class="aviso pagada"><b>Ya pagada</b>Fecha hasta el cierre de pagos: no se puede cambiar, solo queda registrada.</div>`;
  h += d.bloques.map(bloqueHTML).join("");
  if (d.acciones && d.acciones.length) h += `<div class="acciones">${d.acciones.map(a => `<button class="negro" data-accion="${esc(a.boton)}">${ic("open")}Abrir: ${esc(a.texto)}</button>`).join("")}</div>`;
  $("#d-cuerpo").classList.remove("cambio"); void $("#d-cuerpo").offsetWidth; $("#d-cuerpo").innerHTML = h; $("#d-cuerpo").scrollTop = 0; $("#d-cuerpo").classList.add("cambio");
}
function moverSeleccion(delta){
  if (!filtrados.length) return; let i = filtrados.findIndex(f => f.id === idActual); i = Math.min(filtrados.length - 1, Math.max(0, i < 0 ? 0 : i + delta)); abrirComparacion(filtrados[i].id);
}
$("#d-prev").onclick = () => moverSeleccion(-1); $("#d-sig").onclick = () => moverSeleccion(1);
$("#d-cerrar").onclick = () => { $("#drawer").classList.remove("abierto"); $("#obs-layout").classList.remove("con-drawer"); idActual = null; pintarObs(); };
document.addEventListener("keydown", e => {
  if (modalActivo) return;
  if (vistaActual !== "obs") return;
  if (e.key === "Escape") { $("#d-cerrar").click(); return; }
  if (e.target.matches("input,select")) return;
  if (e.key === "ArrowDown") { e.preventDefault(); moverSeleccion(1); } else if (e.key === "ArrowUp") { e.preventDefault(); moverSeleccion(-1); }
});

/* ===== inicio, panel y calendario ===== */
let celdaSel = null, actTab = "obs";
const PALETA = Charts.PAL;
const COLOR_ESTADO = {Ejecutado: "#14213d", Perforando: "#e09f3e", Programado: "#aab4c4", Abortado: "#b23a48", Preinicio: "#6a4c93"};
const humano = t => String(t || "").toLowerCase().replace(/_/g, " ").replace(/^./, c => c.toUpperCase());

function pintarInicio(){
  const d = datosPanel, o = estado.conteo || {};
  if (!d || d.vacio){
    $("#h-metros").textContent = "—"; $("#h-corte").textContent = ""; $("#h-spark").innerHTML = ""; $("#h-pct").textContent = "—"; $("#h-obs").textContent = "—";
    $("#st-meta").textContent = "—"; $("#st-obs").textContent = "—"; $("#st-maq").textContent = "—";
    $("#act-lista").innerHTML = `<div class="vacio">Cargue la carpeta de reportes para comenzar.<br><small>Use la <b>Guía inicial</b> para ver qué archivos cargar.</small></div>`; return;
  }
  const k = d.kpis;
  $("#h-metros").textContent = fmt(k.metros, 1) + " m"; $("#h-corte").textContent = "Corte " + d.corte;
  Charts.spark($("#h-spark"), d.analitica.semanal.valores);
  $("#h-meta").textContent = fmt(k.meta, 0) + " m"; $("#h-pct").textContent = fmt(k.pct_meta, 1) + "%"; $("#h-obs").textContent = o.total ?? 0;
  // donut de taladros
  const e = k.taladros_estados || {};
  if (k.taladros_planeados){
    const segs = [["Ejecutado", "Perforados"], ["Perforando", "Perforando"], ["Programado", "Programados"]].map(([c, n]) => ({nombre: n, valor: e[c] || 0, color: COLOR_ESTADO[c]}));
    Charts.donut($("#dn-tal"), {segmentos: segs, centro: [String(k.taladros_perforados), "de " + k.taladros_planeados], tam: 160});
    $("#dn-leg").innerHTML = segs.map(s => `<li><i style="background:${s.color}"></i>${s.nombre}<b>${s.valor}</b></li>`).join("") + (e.Abortado ? `<li style="color:var(--suave)"><i style="background:${COLOR_ESTADO.Abortado}"></i>Abortados<b>${e.Abortado}</b></li>` : "");
  } else { $("#dn-tal").innerHTML = ""; $("#dn-leg").innerHTML = `<li style="color:var(--suave)">Cargue el Control de Proceso</li>`; }
  // tarjetas con barra
  $("#st-meta").textContent = fmt(k.pct_meta, 1) + "%"; $("#st-meta-b").style.width = Math.min(100, k.pct_meta || 0) + "%";
  $("#st-obs").textContent = (o.total ?? 0) + (o.alta ? ` · ${o.alta} alta` : ""); $("#st-obs-b").style.width = o.total ? Math.round((o.alta || 0) / o.total * 100) + "%" : "0%";
  const al_dia = (d.maquinas_resumen || []).filter(m => m.desfase <= 3).length, tot = (d.maquinas_resumen || []).length;
  $("#st-maq").textContent = `${al_dia} de ${tot}`; $("#st-maq-b").style.width = tot ? Math.round(al_dia / tot * 100) + "%" : "0%";
  // barras semanales (destacar la mayor)
  const sem = d.analitica.semanal, n = 7, et = sem.etiquetas.slice(-n), va = sem.valores.slice(-n);
  Charts.barras($("#bar-semana"), {etiquetas: et, series: [{nombre: "Metros", valores: va, color: "#2f6690"}], destacar: "max", alto: 230, ancho: 500, unidad: "m", leyenda: false});
  $("#sem-ult").textContent = fmt(va[va.length - 1], 1) + " m";
  pintarActividad();
}

function pintarActividad(){
  const cont = $("#act-lista"), d = datosPanel; $$("#act-tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === actTab));
  if (actTab === "obs"){
    if (!datosObs){ cont.innerHTML = `<div class="vacio">Cargando…</div>`; return; }
    const lista = datosObs.filas.filter(f => !f.pagada).slice(0, 6);
    if (!lista.length){ cont.innerHTML = `<div class="vacio">No hay observaciones vigentes.</div>`; return; }
    const col = {Alta: ["var(--p-rojo)", "var(--alta)"], Media: ["var(--p-amarillo)", "var(--media)"], Baja: ["var(--p-gris)", "var(--baja)"]};
    cont.innerHTML = lista.map(f => `<div class="fila-act" data-obs="${f.id}"><span class="ico" style="background:${col[f.prioridad][0]};color:${col[f.prioridad][1]}">${ic("alert")}</span>
      <span class="tx"><b>${esc(humano(f.tipo))}</b><small>${esc([f.maquina, f.sondaje || f.plataforma, f.fecha].filter(Boolean).join(" · "))}</small></span>
      <span class="der">${f.metros != null ? `<span>${fmt(f.metros, 1)} m</span>` : ""}<span class="chipm ${f.prioridad}">${f.prioridad}</span></span></div>`).join("") +
      `<div style="text-align:right;margin-top:6px"><button class="btn" data-ir="obs">Ver todas (${datosObs.conteo.total}) ${ic("chev")}</button></div>`;
  } else {
    if (!d || d.vacio || !d.maquinas_resumen){ cont.innerHTML = `<div class="vacio">Sin datos.</div>`; return; }
    cont.innerHTML = d.maquinas_resumen.map(m => `<div class="fila-act" data-ir="calendario"><span class="ico" style="background:${m.desfase > 3 ? "var(--p-gris)" : "var(--negro)"};color:${m.desfase > 3 ? "var(--suave)" : "#fff"};font-size:12px">${esc(m.iniciales)}</span>
      <span class="tx"><b>${esc(m.nombre)}</b><small>Último reporte ${esc(m.ultimo)}</small></span>
      <span class="der"><span>${fmt(m.metros_7d, 0)} m · 7 d</span><span class="chipm ${m.desfase > 3 ? "Baja" : "ok"}">${m.desfase > 3 ? "Sin reporte " + m.desfase + " d" : "Al día"}</span></span></div>`).join("");
  }
}
$("#act-tabs").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; actTab = b.dataset.t; pintarActividad(); });
$("#act-lista").addEventListener("click", e => {
  const o = e.target.closest("[data-obs]"); if (!o) return; const id = +o.dataset.obs; irA("obs");
  (datosObs ? Promise.resolve() : cargarObs()).then(() => { const f = datosObs.filas.find(x => x.id === id); if (f && f.pagada && !filtro.pagadas){ filtro.pagadas = true; pintarObs(); } abrirComparacion(id); });
});

async function cargarPanel(){
  if (!api()) return; const d = await api().panel_datos(75); datosPanel = d;
  const vacio = !d || d.vacio;
  pintarInicio();
  const pc = $("#panel-contenido"), mc = $("#mapa-contenido");
  if (vacio){ const m = `<div class="vacio">${d && d.error ? esc(d.error) : "Cargue la carpeta de reportes para ver esta vista."}</div>`; pc.innerHTML = m; mc.innerHTML = m; return; }
  const k = d.kpis, o = k.obs || {};
  const tarjeta = (t, v, s, clase="") => `<div class="kpi2 ${clase}"><div class="t">${t}</div><div class="v">${v}</div><div class="s">${s || ""}</div></div>`;
  pc.innerHTML = `<div class="kpis4">` +
    tarjeta("Metros perforados", fmt(k.metros, 1) + " m", `de ${fmt(k.meta, 0)} m (${fmt(k.pct_meta, 1)}%)`, "grad") +
    (k.taladros_planeados ? tarjeta("Taladros perforados", `${k.taladros_perforados} de ${k.taladros_planeados}`, "Según Control de Proceso") : tarjeta("Taladros", "—", "Cargue el Control de Proceso")) +
    tarjeta("Observaciones vigentes", `<span style="color:${o.total ? "var(--alta)" : "var(--ok)"}">${o.total || 0}</span>`, `${o.alta || 0} alta · ${o.media || 0} media · ${o.baja || 0} baja`) +
    tarjeta("Reportes cargados", fmt(k.hojas, 0), `${k.maquinas} máquinas · corte ${d.corte}`, "neg") + `</div>
    <div class="tarjeta"><h2>Metros por día y máquina (últimos ${d.dias.length} días)</h2><div id="pn-diario"></div></div>` +
    (d.tipos_obs.length ? `<div class="tarjeta"><h2>Observaciones vigentes por tipo</h2><div id="pn-tipos"></div></div>` : "");
  Charts.barras($("#pn-diario"), {etiquetas: d.diario.etiquetas, series: d.diario.series.map((s, i) => ({...s, color: PALETA[i % PALETA.length]})), apilada: true, unidad: "m", alto: 300});
  if (d.tipos_obs.length) Charts.hbarras($("#pn-tipos"), {etiquetas: d.tipos_obs.map(t => t.tipo), series: [{nombre: "Cantidad", valores: d.tipos_obs.map(t => t.cantidad), color: "#2f6690"}], unidad: ""});
  mc.innerHTML = `<div class="tarjeta"><h2>Calendario de reportes: máquina × día</h2><div class="mapa-wrap">${mapaHTML(d)}</div>
    <div class="leyenda-mapa"><span><i class="cuadro" style="background:var(--negro);opacity:.25"></i>pocos m</span><span><i class="cuadro" style="background:var(--negro)"></i>muchos m</span>
    <span><i class="cuadro celda sinhoja"></i>sin hojas</span><span><i class="cuadro" style="background:var(--alta);border-radius:50%;width:9px;height:9px"></i>obs. alta</span><span><i class="cuadro" style="background:var(--media);border-radius:50%;width:9px;height:9px"></i>media</span>
    <span>Número en la casilla = hojas del día (normal: 2). Clic en una casilla para ver sus hojas y observaciones.</span></div>
    <div id="panel-dia" style="margin-top:16px"></div></div>`;
  if (celdaSel) mostrarDia(celdaSel.maquina, celdaSel.fecha);
}

function mapaHTML(d){
  const todos = d.metros.flat().filter(v => typeof v === "number" && v > 0).sort((a, b) => a - b), p95 = todos.length ? todos[Math.floor(todos.length * 0.95)] : 1;
  let s = `<table class="mapa"><tr><td></td>`;
  let mesPrev = ""; d.dias.forEach(f => { const m = f.slice(3, 5) + "/" + f.slice(8); s += `<td class="mes">${m !== mesPrev ? m : ""}</td>`; mesPrev = m; });
  s += "</tr>";
  d.maquinas.forEach((m, i) => {
    s += `<tr><td class="nombre">${esc(m)}</td>`;
    d.dias.forEach((f, j) => {
      const v = d.metros[i][j], nh = d.hojas[i][j], no = d.obs[i][j], pr = d.prio[i][j];
      let est = ""; let cls = "celda";
      if (!nh) cls += " sinhoja"; else { const a = 0.16 + 0.84 * Math.min(1, (v || 0) / p95); est = `background:color-mix(in srgb, var(--negro) ${Math.round(a * 100)}%, var(--card))`; }
      const tip = `${m} · ${f}\n${nh} hoja(s) · ${v === null || v === undefined ? "—" : fmt(v)} m${no ? `\n${no} observación(es)` : ""}`;
      s += `<td class="${cls}${celdaSel && celdaSel.maquina === m && celdaSel.fecha === f ? " sel" : ""}" style="${est}" data-m="${esc(m)}" data-f="${f}" title="${esc(tip)}">${no ? `<span class="m ${pr}"></span>` : ""}${nh && nh !== 2 ? `<span class="u">${nh}</span>` : ""}</td>`;
    });
    s += "</tr>";
  });
  return s + "</table>";
}
function enlazarPanel(cont){
  cont.addEventListener("click", e => {
    const c = e.target.closest("td.celda");
    if (c){ celdaSel = {maquina: c.dataset.m, fecha: c.dataset.f}; $$("td.celda.sel", cont).forEach(x => x.classList.remove("sel")); c.classList.add("sel"); mostrarDia(c.dataset.m, c.dataset.f); return; }
    const o = e.target.closest("[data-obs]");
    if (o){ irA("obs"); (datosObs ? Promise.resolve() : cargarObs()).then(() => { const id = +o.dataset.obs; const f = datosObs.filas.find(x => x.id === id); if (f && f.pagada && !filtro.pagadas){ filtro.pagadas = true; pintarObs(); } abrirComparacion(id); }); return; }
    const t = e.target.closest("[data-tipo]"); if (t){ irA("obs"); filtro.tipo = t.dataset.tipo; pintarObs(); }
  });
}
enlazarPanel($("#panel-contenido")); enlazarPanel($("#mapa-contenido"));
async function mostrarDia(maquina, fecha){
  const cont = $("#panel-dia"); if (!cont || !api()) return;
  const d = await api().panel_dia(maquina, fecha); if (d.error){ cont.innerHTML = `<div class="aviso"><b>Error</b>${esc(d.error)}</div>`; return; }
  let h = `<h4 style="margin:0 0 8px">${esc(maquina)} · ${esc(fecha)} — ${fmt(d.metros)} m en ${d.filas.length} hoja(s)</h4>`;
  h += d.filas.length ? tablaHTML(d.columnas, d.filas) : `<div class="aviso"><b>Sin hojas</b>No hay hojas de esta máquina ese día.</div>`;
  if (d.obs.length) h += `<div class="bloque"><h4>Observaciones de este día (clic para ver la comparación)</h4>` + d.obs.map(o =>
    `<div class="aviso" style="cursor:pointer" data-obs="${o.id}"><span class="prio ${o.prioridad}">${o.prioridad}</span> <b style="display:inline">${esc(o.tipo)}${o.pagada ? " · pagada" : ""}</b> ${esc(o.detalle)}</div>`).join("") + `</div>`;
  cont.innerHTML = h;
}

/* ===== vista Gráficos (modernos) ===== */
let mapaCtl = null;
const RENDER = {};
const cab = (t, s, clasica, extra="") => `<div class="gcab"><div><h2>${t}</h2><div class="gsub">${s || ""}</div></div><div class="acc">${extra}${clasica ? `<button class="btn" data-accion="${clasica}">${ic("open")}Versión clásica</button>` : ""}</div></div>`;
const kpi2 = (t, v, s, c="") => `<div class="kpi2 ${c}"><div class="t">${t}</div><div class="v">${v}</div><div class="s">${s || ""}</div></div>`;
function sincronizarAcciones(){ $$("#graf-contenido [data-accion]").forEach(b => { const o = $(`.accion[data-accion="${b.dataset.accion}"]`); if (o) b.disabled = o.disabled; }); }
function chipsHTML(id, opciones, activo){ return `<div class="chips" id="${id}">${opciones.map(([v, t]) => `<button class="chipg ${String(v) === String(activo) ? "on" : ""}" data-v="${esc(v)}">${esc(t)}</button>`).join("")}</div>`; }
function enlazarChips(id, alElegir){ const c = $("#" + id); if (!c) return; c.addEventListener("click", e => { const b = e.target.closest(".chipg"); if (!b) return; $$(".chipg", c).forEach(x => x.classList.toggle("on", x === b)); alElegir(b.dataset.v); }); }

$("#gtabs").addEventListener("click", e => { const b = e.target.closest(".gtab"); if (!b) return; grafActual = b.dataset.g; $$(".gtab").forEach(t => t.classList.toggle("on", t === b)); cargarGrafico(grafActual); });

async function cargarGrafico(nombre){
  const cont = $("#graf-contenido"); if (!api()) return;
  if (mapaCtl){ mapaCtl.destruir(); mapaCtl = null; }
  let d = cacheGraf[nombre];
  if (!d){ cont.innerHTML = `<div class="vacio">Cargando…</div>`; d = await api().grafico(nombre); if (d && !d.faltante && !d.error) cacheGraf[nombre] = d; }
  if (nombre !== grafActual) return;
  if (!d || d.error){ cont.innerHTML = `<div class="tarjeta falta"><h3>No se pudo generar el gráfico</h3><p>${esc(d && d.error || "Error desconocido")}</p></div>`; return; }
  if (d.faltante){
    const m = {curva_s: ["PlanPerf", "Plan Perforación (m)"], planta: ["CtrlProceso", "Control de Proceso"], almacen: ["FileAlmacen", "Archivo Almacén"], desviacion: ["Desviacion", "Archivo de Medición"], labores: ["FileLab", "Archivo de Labores"]}[nombre] || ["Reportes", "Carpeta Reportes"];
    cont.innerHTML = `<div class="tarjeta falta"><h3>Falta información</h3><p>${esc(d.faltante)}</p><button class="negro" data-accion="${m[0]}">${ic("folder")} Cargar ${m[1]}</button>${nombre === "labores" ? `<p style="margin:12px 0 0;font-size:12px">El Archivo de Labores se habilita después de cargar el Plan de Perforación (m); también necesita el Control de Proceso.</p>` : ""}</div>`; sincronizarAcciones(); return;
  }
  RENDER[nombre](cont, d); sincronizarAcciones();
}

/* --- Curva S --- */
RENDER.curva_s = (cont, d) => {
  const n = d.fechas.length; let iu = d.real.length - 1; while (iu > 0 && d.real[iu] === null) iu--;
  cont.innerHTML = `<div class="kpis4">${kpi2("Real acumulado", fmt(d.real_corte, 0) + " m", "al " + d.corte, "grad")}${kpi2("Plan a la fecha", fmt(d.plan_corte, 0) + " m", "")}${kpi2("Cumplimiento", fmt(d.cumplimiento, 1) + "%", "real vs plan a la fecha")}${kpi2("Avance del proyecto", fmt(d.avance_pct, 1) + "%", "meta " + fmt(d.meta_total, 0) + " m", "neg")}</div>
    <div class="tarjeta">${cab("Curva S — Plan vs Real", "Metros acumulados por día", "CurvaS", chipsHTML("rng", [[0, "Todo"], [120, "120 días"], [60, "60 días"]], 0))}<div id="g-curva"></div></div>
    <div class="tarjeta">${cab("Avance diario real", "Últimos 60 días con reporte (neto de descuentos)")}<div id="g-diario"></div></div>`;
  const dibujar = r => {
    const a = r > 0 ? Math.max(0, iu - r) : 0, b = r > 0 ? Math.min(n, iu + 31) : n, sl = arr => arr.slice(a, b);
    Charts.lineas($("#g-curva"), {etiquetas: sl(d.fechas).map(f => f.slice(0, 5)), series: [{nombre: "Plan", valores: sl(d.plan), color: "#14213d", area: false, dash: true, ancho: 2.2}, {nombre: "Real", valores: sl(d.real), color: "#2f6690"}],
      refs: [{valor: d.meta_total, texto: "Meta " + fmt(d.meta_total, 0) + " m"}], unidad: "m", alto: 340});
  };
  dibujar(0); enlazarChips("rng", v => dibujar(+v));
  const a2 = Math.max(0, iu - 59);
  Charts.barras($("#g-diario"), {etiquetas: d.fechas.slice(a2, iu + 1).map(f => f.slice(0, 5)), series: [{nombre: "Metros netos", valores: d.diario.slice(a2, iu + 1), color: "#2a9d8f"}], destacar: "max", unidad: "m", alto: 240, leyenda: false});
};

/* --- Avance diario por máquina --- */
RENDER.avance = (cont, d) => {
  let mes = d.lista_meses[d.lista_meses.length - 1];
  cont.innerHTML = `<div class="tarjeta">${cab("Avance de metros por día", "Por máquina · mes de pago (20 al 19)", "Dashboard", chipsHTML("mes", [["", "Todo"], ...d.lista_meses.map(m => [m, m])], mes))}<div class="kpis4" id="av-k" style="margin-top:6px"></div><div id="g-av"></div></div>`;
  const dibujar = () => {
    const idx = d.fechas.map((_, i) => i).filter(i => !mes || d.meses[i] === mes);
    const tot = idx.map(i => d.maquinas.reduce((a, m) => a + (d.valores[m][i] || 0), 0)), suma = tot.reduce((a, b) => a + b, 0), conAv = tot.filter(v => v > 0).length, mejor = Math.max(0, ...tot), im = tot.indexOf(mejor);
    $("#av-k").innerHTML = kpi2("Total del período", fmt(suma, 1) + " m", mes || "Todo el proyecto", "grad") + kpi2("Promedio diario", fmt(conAv ? suma / conAv : 0, 1) + " m", `${conAv} días con avance`) + kpi2("Mejor día", fmt(mejor, 1) + " m", im >= 0 ? d.fechas[idx[im]] : "") + kpi2("Máquinas con avance", String(d.maquinas.filter(m => idx.some(i => d.valores[m][i] > 0)).length), `de ${d.maquinas.length}`, "neg");
    Charts.barras($("#g-av"), {etiquetas: idx.map(i => d.fechas[i].slice(0, 5)), series: d.maquinas.map((m, k) => ({nombre: m, valores: idx.map(i => d.valores[m][i]), color: PALETA[k % PALETA.length]})), apilada: true, unidad: "m", alto: 340,
      linea: d.meta ? {nombre: "Meta diaria del contrato", valores: idx.map(i => d.meta[i]), color: "#b23a48"} : null});
  };
  dibujar(); enlazarChips("mes", v => { mes = v; dibujar(); });
};

/* --- Eficiencia / paradas --- */
RENDER.eficiencia = (cont, d) => {
  let ventana = "30";
  cont.innerHTML = `<div class="tarjeta">${cab("Eficiencia operativa semanal", "% de horas operativas sobre lo reportado (semana miércoles a martes)", "Paradas")}<div id="g-ef"></div></div>
    ${d.disponibilidad ? `<div class="tarjeta">${cab("Disponibilidad real", "Horas operativas sobre las horas de calendario de cada semana")}<div id="g-di"></div></div>` : ""}
    <div class="tarjeta">${cab("Distribución de horas por máquina", "Perforación normal, horas cargables y tiempo muerto", "", chipsHTML("vent", [["30", "Últimos 30 días"], ["total", "Todo"]], "30"))}<div id="g-ho"></div></div>`;
  const serie = o => d.maquinas.map((m, i) => ({nombre: m, valores: o[m], color: PALETA[i % PALETA.length], area: false}));
  Charts.lineas($("#g-ef"), {etiquetas: d.semanas, series: serie(d.eficiencia), unidad: "%", alto: 300, area: false, suave: false});
  if (d.disponibilidad) Charts.lineas($("#g-di"), {etiquetas: d.semanas, series: serie(d.disponibilidad), unidad: "%", alto: 300, area: false, suave: false});
  const dib = () => { const lst = ventana === "30" ? d.dist_30 : d.dist_total;
    Charts.hbarras($("#g-ho"), {etiquetas: lst.map(x => x.maquina), unidad: "h", series: [{nombre: "Perforación normal", valores: lst.map(x => x.perforacion), color: "#14213d"}, {nombre: "Horas cargables", valores: lst.map(x => x.cargables), color: "#e09f3e"}, {nombre: "Tiempo muerto", valores: lst.map(x => x.muertas), color: "#2f6690"}]}); };
  dib(); enlazarChips("vent", v => { ventana = v; dib(); });
};

/* --- Vista en planta (mapa interactivo) --- */
RENDER.planta = (cont, d) => {
  const estados = ["Perforando", "Ejecutado", "Programado", "Preinicio", "Abortado"].filter(e => d.puntos.some(p => p.estado === e));
  const cuenta = e => d.puntos.filter(p => p.estado === e).length, activos = new Set(estados);
  cont.innerHTML = `<div class="tarjeta">${cab("Estado de perforación — MREDP 2026", `${d.puntos.length} puntos · rueda para acercar, arrastre para mover, doble clic para ajustar`, "Plano")}
    <div class="mapa-g"><div><div class="mapa-caja"><div class="mapa-filtros" id="mp-fil">${estados.map(e => `<button class="chipg on" data-e="${e}"><i style="background:${COLOR_ESTADO[e] || "#999"}"></i>${e} · ${cuenta(e)}</button>`).join("")}</div>
      <div class="mapa-ctl"><button id="mz-mas" title="Acercar">+</button><button id="mz-menos" title="Alejar">−</button><button id="mz-fit" title="Ajustar a la vista">⤢</button></div><div id="mp-cv" style="position:absolute;inset:0"></div></div>
      ${d.tiene_topo ? "" : `<div class="gsub" style="margin-top:8px">Cargue <b>Carpeta Topo</b> para ver las curvas de nivel de fondo.</div>`}</div>
      <div class="lado-g"><input type="search" id="mp-bus" placeholder="Buscar plataforma, sondaje o máquina" style="width:100%"><div id="mp-det"></div><div id="mp-lista"></div></div></div></div>`;
  const det = p => {
    $("#mp-det").innerHTML = p ? `<div class="det-pto"><h4>${esc(p.plataforma)} <span class="chipm" style="background:${COLOR_ESTADO[p.estado] || "#999"};color:#fff">${esc(p.estado)}</span></h4>
      ${p.sondaje ? `<div class="tf">Sondaje<b>${esc(p.sondaje)}</b></div>` : ""}${p.maquina ? `<div class="tf">Máquina<b>${esc(p.maquina)}</b></div>` : ""}<div class="tf">Largo planeado<b>${fmt(p.largo, 1)} m</b></div><div class="tf">Avance<b>${fmt(p.avance, 1)} m</b></div>${p.faltante != null ? `<div class="tf">Faltante<b>${fmt(p.faltante, 1)} m</b></div>` : ""}${p.dias != null ? `<div class="tf">Días restantes (proy.)<b>${fmt(p.dias, 1)}</b></div>` : ""}</div>` : "";
  };
  mapaCtl = Charts.mapa($("#mp-cv"), {puntos: d.puntos, topografia: d.topografia, colores: COLOR_ESTADO, alSeleccionar: det});
  $("#mp-fil").addEventListener("click", e => { const b = e.target.closest(".chipg"); if (!b) return; const s = b.dataset.e; activos.has(s) ? activos.delete(s) : activos.add(s); b.classList.toggle("on", activos.has(s)); mapaCtl.filtrar(new Set(activos)); });
  $("#mz-mas").onclick = () => mapaCtl.zoom(1.3); $("#mz-menos").onclick = () => mapaCtl.zoom(1 / 1.3); $("#mz-fit").onclick = () => mapaCtl.ajustar();
  $("#mp-bus").addEventListener("input", e => mapaCtl.buscar(e.target.value));
  const col = pct => pct >= 85 ? "#2a9d8f" : pct >= 40 ? "#2f6690" : "#e09f3e";
  const perf = d.puntos.filter(p => p.estado === "Perforando").sort((a, b) => (b.pct || 0) - (a.pct || 0));
  $("#mp-lista").innerHTML = (perf.length ? `<div class="gsub" style="margin:2px 4px 6px;font-weight:600">PROGRESO DE PERFORACIÓN</div>` : "") + perf.map((p, i) => `<div class="prog-item" data-i="${i}"><div class="r1"><span>${esc(p.plataforma)} / ${esc(p.sondaje)}</span><span style="color:${col(p.pct || 0)}">${fmt(p.pct, 1)}%</span></div>
    <div class="pbar"><i style="width:${p.pct || 0}%;background:${col(p.pct || 0)}"></i></div><div class="r2">${esc(p.maquina)}${p.dias != null ? " · " + fmt(p.dias, 1) + " d restantes" : ""}</div></div>`).join("");
  $("#mp-lista").addEventListener("click", e => { const it = e.target.closest(".prog-item"); if (!it) return; const p = perf[+it.dataset.i]; mapaCtl.seleccionar(p); det(p); });
};

/* --- Almacén --- */
RENDER.almacen = (cont, d) => {
  let modo = "semanal"; const col = ["#14213d", "#2f6690", "#2a9d8f", "#e09f3e", "#5b8bb5", "#2a9d8f"];
  cont.innerHTML = `<div class="tarjeta">${cab("Avance de trabajos en almacén", "Total acumulado a la fecha por etapa", "PlotAlmacenBtn")}<div class="flujo">${d.total.map(t => `<div class="etapa"><small>${esc(t.etapa)}</small><b>${fmt(t.total, 0)}</b><small>${esc(t.unidad)}</small></div>`).join("")}</div></div>
    <div class="tarjeta">${cab("Avance por período", "Cada etapa con su propia escala", "", chipsHTML("alm", [["semanal", "Semanal (mié a mar)"], ["mensual", "Mensual"]], "semanal"))}<div class="multiples" id="g-al"></div></div>`;
  const dib = () => { const s = d[modo]; $("#g-al").innerHTML = s.etapas.map((e, i) => `<div><div class="gsub" style="font-weight:600;color:var(--texto);margin-bottom:2px">${esc(e.nombre)} <span style="font-weight:400">(${esc(e.unidad)})</span></div><div id="al-${i}"></div></div>`).join("") || `<div class="vacio">Sin datos</div>`;
    s.etapas.forEach((e, i) => Charts.barras($("#al-" + i), {etiquetas: s.etiquetas, series: [{nombre: e.nombre, valores: e.valores, color: col[i % col.length]}], unidad: e.unidad, alto: 210, destacar: "max", leyenda: false, ancho: 520})); };
  dib(); enlazarChips("alm", v => { modo = v; dib(); });
};


/* --- Desviación (archivo de medición) --- */
RENDER.desviacion = (cont, d) => {
  const ok = a => a.map((v, k) => [v, k]).filter(([v]) => v !== null);
  const pts = t => { const n = t.x.length; const r = []; for (let k = 0; k < n; k++) if (t.x[k] !== null && t.y[k] !== null && t.z[k] !== null) r.push([t.x[k], t.y[k], t.z[k]]); return r; };
  const nAl = d.incl.a10.x.length + d.incl.a100.x.length;
  cont.innerHTML = `<div class="kpis4">${kpi2("Pozo", esc(d.id), `${d.puntos} lecturas · prof. ${fmt(d.prof_max, 1)} m`, "grad")}${kpi2("Error de cierre", fmt(d.cierre, 3) + " m", "entrada vs salida a 0 m")}${kpi2("Desviación máxima", fmt(d.maximo, 3) + " m", "error 3D máximo")}${kpi2("Alertas de inclinación", String(nAl), `${d.incl.a10.x.length} (cada 10 m) · ${d.incl.a100.x.length} (cada 100 m)`, "neg")}</div>
    <div class="tarjeta">${cab("Trayectoria 3D", "Arrastre para rotar · rueda para zoom · doble clic para restablecer", "GrafDesv", chipsHTML("v3b", [["iso", "ISO"], ["planta", "Planta"], ["derecha", "Derecha"], ["frente", "Frente"]], "iso"))}<div class="mapa-caja" style="height:min(62vh,540px)"><div id="v3-desv" style="position:absolute;inset:0"></div></div></div>
    <div class="tarjeta">${cab("QA/QC de inclinación", "Línea suavizada · alertas cuando la inclinación varía más de 1°")}<div id="g-incl"></div></div>
    <div class="dos"><div class="tarjeta">${cab("Error 3D entrada vs salida", "Distancia entre ambas trayectorias a igual profundidad")}<div id="g-dist"></div></div>
    <div class="tarjeta">${cab("Desvío en planta", "Este vs Norte, relativos al collar")}<div id="g-plan"></div></div></div>`;
  const ent = pts(d.tray.entrada), sal = pts(d.tray.salida), prof = ent.map(p => [0, 0, p[2]]);
  mapaCtl = Charts.vista3d($("#v3-desv"), {lineas: [{nombre: "Planeado (−90°)", pts: prof, color: "#8d99ae", dash: true, ancho: 2}, {nombre: "Entrada (bajada)", pts: ent, color: "#2a9d8f", ancho: 2.8}, {nombre: "Salida (subida)", pts: sal, color: "#b23a48", ancho: 2.4}],
    ejes: ["Este (m)", "Norte (m)", "Elevación (m)"], caja: [1, 1, 2]});
  enlazarChips("v3b", v => mapaCtl.vista(v));
  Charts.xy($("#g-incl"), {series: [{nombre: "Entrada", x: d.incl.entrada.x, y: d.incl.entrada.y, color: "#2a9d8f", ancho: 3}, {nombre: "Salida", x: d.incl.salida.x, y: d.incl.salida.y, color: "#b23a48", dash: true, ancho: 2.2}],
    puntos: [{nombre: "Alerta >1° (10 m)", x: d.incl.a10.x, y: d.incl.a10.y, color: "#e09f3e", r: 5}, {nombre: "Alerta >1° (100 m)", x: d.incl.a100.x, y: d.incl.a100.y, color: "#b23a48", r: 7, ancho: 3.2}],
    refs: [{valor: -90, texto: "Objetivo −90°"}], xlabel: "Profundidad (m)", ylabel: "Inclinación (°)", unidad: {x: "m", y: "°"}, alto: 330});
  Charts.xy($("#g-dist"), {series: [{nombre: "Error 3D", x: d.dist.x, y: d.dist.y, color: "#2f6690", area: true, ancho: 2.6}], xlabel: "Profundidad (m)", ylabel: "Error 3D (m)", unidad: {x: "m", y: "m"}, ancho: 560, alto: 300});
  Charts.xy($("#g-plan"), {series: [{nombre: "Entrada", x: d.tray.entrada.x, y: d.tray.entrada.y, color: "#2a9d8f", ancho: 2.6}, {nombre: "Salida", x: d.tray.salida.x, y: d.tray.salida.y, color: "#b23a48", ancho: 2.2, dash: true}], xlabel: "Este (m)", ylabel: "Norte (m)", unidad: {x: "m", y: "m"}, ancho: 560, alto: 300});
};

/* --- Labores: cruces de cada sondaje con las labores --- */
RENDER.labores = (cont, d) => {
  let texto = "", modo = "todos", actual = null;
  cont.innerHTML = `<div class="tarjeta">${cab("Cruces de sondajes con labores", `${d.sondajes.length} sondajes · ${fmt(d.segmentos, 0)} segmentos de labor · halo de ${d.halo} m`, "PlotLab")}
    <div class="lab-g"><div class="lado-g"><input type="search" id="lb-bus" placeholder="Buscar plataforma o sondaje" style="width:100%">${chipsHTML("lb-modo", [["todos", "Todos"], ["con", "Con cruces"]], "todos")}<div id="lb-lista"></div></div>
    <div id="lb-der"><div class="vacio">Seleccione un sondaje de la lista para ver sus cruces.</div></div></div></div>`;
  const col = n => n >= 3 ? "#b23a48" : n >= 1 ? "#e09f3e" : "#8d99ae";
  const lista = () => { const q = texto.trim().toLowerCase(); const f = d.sondajes.filter(s => (modo === "todos" || s.n_cruces > 0) && (!q || (s.plataforma + " " + s.sondaje).toLowerCase().includes(q))).slice(0, 250);
    $("#lb-lista").innerHTML = f.map(s => `<div class="prog-item ${actual === s.i ? "act" : ""}" data-i="${s.i}"><div class="r1"><span>${esc(s.plataforma)}</span><span class="chipm" style="background:${s.n_cruces ? "var(--media-bg)" : "var(--baja-bg)"};color:${col(s.n_cruces)}">${s.n_cruces} cruce${s.n_cruces === 1 ? "" : "s"}</span></div><div class="r2">${esc(s.sondaje || "—")} · ${esc(s.estado || "")} · ${fmt(s.largo, 0)} m</div></div>`).join("") || `<div class="vacio" style="padding:14px">Sin resultados</div>`; };
  lista();
  $("#lb-bus").addEventListener("input", e => { texto = e.target.value; lista(); });
  enlazarChips("lb-modo", v => { modo = v; lista(); });
  $("#lb-lista").addEventListener("click", async e => {
    const it = e.target.closest(".prog-item"); if (!it) return; actual = +it.dataset.i; lista(); const der = $("#lb-der"); der.innerHTML = `<div class="vacio">Calculando cruces…</div>`;
    const t = await api().labor_detalle(actual); if (actual !== +it.dataset.i && false) return;
    if (t.error){ der.innerHTML = `<div class="vacio">${esc(t.error)}</div>`; return; }
    der.innerHTML = `<div class="kpis4">${kpi2("Sondaje", esc(t.plataforma), esc(t.sondaje || ""), "grad")}${kpi2("Largo planeado", fmt(t.largo, 1) + " m", "vertical desde el collar")}${kpi2("Niveles que cruza", String(t.cruces.length), `${t.n_cruces_total} segmentos dentro del halo`)}${kpi2("Cota del collar", fmt(t.collar[2], 1), "msnm", "neg")}</div>
      <div class="dos"><div class="tarjeta" style="background:var(--panel)">${cab("Sección vertical", "Sondaje, halo y cruces")}<div id="lb-sec"></div></div>
      <div class="tarjeta" style="background:var(--panel)">${cab("Vista 3D", "Rotar con arrastre · rueda = zoom", "", chipsHTML("lb-v3", [["iso", "ISO"], ["planta", "Planta"], ["derecha", "Derecha"]], "iso"))}<div class="mapa-caja" style="height:430px;background:var(--card)"><div id="lb-3d" style="position:absolute;inset:0"></div></div></div></div>
      <div class="tarjeta">${cab("Detalle de cruces", "Un cruce por nivel (el más cercano al sondaje)")}${t.cruces.length ? tablaHTML(["Cota (msnm)", "Metraje del sondaje (m)", "Distancia horizontal (m)", "Lado"], t.cruces.map(c => [c.z, c.metraje, c.dist, c.x < 0 ? "Oeste" : "Este"])) : `<div class="vacio">Este sondaje no cruza labores dentro del halo.</div>`}</div>`;
    Charts.seccion($("#lb-sec"), {ancho: 470, alto: 440, nombre: t.plataforma, largo: t.largo, collar: t.collar, fin: t.fin, cruces: t.cruces, halo: t.halo});
    if (mapaCtl){ mapaCtl.destruir(); }
    const lineas = [{nombre: t.plataforma, pts: [t.collar, t.fin], color: "#14213d", ancho: 4.5}, ...t.tramos.map(tr => ({nombre: "Labor", pts: tr, color: "#2f6690", ancho: 2.4}))];
    mapaCtl = Charts.vista3d($("#lb-3d"), {lineas, puntos: [{nombre: "Collar", p: t.collar, color: "#b23a48", r: 6, etiqueta: t.plataforma}], ejes: ["Este (m)", "Norte (m)", "Elevación (m)"], caja: [1, 1, 1],
      rangos: [[t.collar[0] - 60, t.collar[0] + 60], [t.collar[1] - 60, t.collar[1] + 60], [t.fin[2] - 10, t.collar[2] + 10]]});
    enlazarChips("lb-v3", v => mapaCtl.vista(v));
  });
};

/* ===== arranque ===== */
function escalonar(){
  $$(".vista .accion, .vista .stat, .vista .kpi2").forEach((el, i) => el.style.setProperty("--i", i % 14));
  $$(".vista > .tarjeta").forEach((el, i) => el.style.setProperty("--i", i));
}
escalonar();
async function iniciar(){
  if (!api()) return;
  aplicarEstado(await api().estado()); cargarObs(); cargarPanel(); tourAutomatico();
}
window.addEventListener("pywebviewready", iniciar);
if (window.pywebview && window.pywebview.api) iniciar();
