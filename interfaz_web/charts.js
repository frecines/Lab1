/* Motor de gráficos de DRILLTRACKING (SVG/Canvas sin librerías): barras, líneas, donut, barras horizontales y mapa con zoom. */
"use strict";
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const PAL = ["#0f1328", "#ee6f57", "#e8478e", "#f4c24a", "#7a8cff", "#3dbba6", "#8a94a6", "#b86bd6", "#5b8def", "#9bc53d"];
  let uid = 0;
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const fmt = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : Number(v).toLocaleString("es-PE", {minimumFractionDigits: 0, maximumFractionDigits: d});

  /* ---------- utilidades ---------- */
  function tipEl(){ let t = document.getElementById("ctip"); if (!t){ t = document.createElement("div"); t.id = "ctip"; t.className = "ctip"; document.body.appendChild(t); } return t; }
  function mostrarTip(html, ev){
    const t = tipEl(); t.innerHTML = html; t.style.opacity = 1;
    const w = t.offsetWidth, h = t.offsetHeight; let x = ev.clientX + 16, y = ev.clientY - h - 12;
    if (x + w > innerWidth - 8) x = ev.clientX - w - 16; if (y < 8) y = ev.clientY + 18;
    t.style.transform = `translate(${x}px,${y}px)`;
  }
  function ocultarTip(){ tipEl().style.opacity = 0; }
  function nice(max, n = 5){
    if (!(max > 0)) return {max: 1, paso: 0.2};
    const bruto = max / n, mag = Math.pow(10, Math.floor(Math.log10(bruto))), r = bruto / mag;
    const paso = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * mag;
    return {max: Math.ceil(max / paso) * paso, paso};
  }
  function suave(pts, t = 0.2){
    if (pts.length < 2) return pts.length ? `M${pts[0][0]},${pts[0][1]}` : "";
    let d = `M${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < pts.length - 1; i++){
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      d += ` C${p1[0] + (p2[0] - p0[0]) * t},${p1[1] + (p2[1] - p0[1]) * t} ${p2[0] - (p3[0] - p1[0]) * t},${p2[1] - (p3[1] - p1[1]) * t} ${p2[0]},${p2[1]}`;
    }
    return d;
  }
  function tramos(valores, X, Y){            // divide por huecos (null) -> lista de listas de puntos
    const t = []; let act = [];
    valores.forEach((v, i) => { if (v === null || v === undefined || Number.isNaN(v)){ if (act.length) t.push(act); act = []; } else act.push([X(i), Y(v), i]); });
    if (act.length) t.push(act); return t;
  }
  const barraPath = (x, y, w, h, r) => { r = Math.max(0, Math.min(r, w / 2, h)); return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`; };
  const colorDe = (s, i) => s.color || PAL[i % PAL.length];
  function leyendaHTML(series, ocultas){
    return `<div class="cleyenda">${series.map((s, i) => `<button class="cley ${ocultas.has(i) ? "off" : ""}" data-i="${i}"><i style="background:${colorDe(s, i)}"></i>${esc(s.nombre)}</button>`).join("")}</div>`;
  }

  /* ---------- líneas ---------- */
  function lineas(el, o){
    const id = ++uid, ocultas = new Set(), series = o.series, etq = o.etiquetas, n = etq.length;
    if (!n){ el.innerHTML = "<div class='vacio'>Sin datos</div>"; return; }
    const W = o.ancho || 900, H = o.alto || 300, mL = 54, mR = 18, mT = 14, mB = 32, iw = W - mL - mR, ih = H - mT - mB, unidad = o.unidad || "";
    function dibujar(){
      let max = 0;
      series.forEach((s, i) => { if (!ocultas.has(i)) s.valores.forEach(v => { if (v !== null && v > max) max = v; }); });
      (o.refs || []).forEach(r => max = Math.max(max, r.valor));
      const sc = nice(max * 1.06 || 1, 5), X = i => mL + (n === 1 ? iw / 2 : iw * i / (n - 1)), Y = v => mT + ih - ih * v / sc.max;
      let s = `<svg viewBox="0 0 ${W} ${H}" class="csvg"><defs>`;
      series.forEach((sr, i) => { const c = colorDe(sr, i); s += `<linearGradient id="lg${id}_${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".28"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient>`; });
      s += `</defs>`;
      for (let t = 0; t <= Math.round(sc.max / sc.paso); t++){ const v = t * sc.paso, y = Y(v); s += `<line class="cgrid" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="ctxt" x="${mL - 10}" y="${y + 4}" text-anchor="end">${fmt(v, sc.paso < 1 ? 1 : 0)}</text>`; }
      const maxL = Math.max(...etq.map(e => String(e).length)), cada = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(iw / (maxL * 6.4 + 14)))));
      etq.forEach((e, i) => { if (i % cada === 0) s += `<text class="ctxt" x="${X(i)}" y="${H - 10}" text-anchor="middle">${esc(e)}</text>`; });
      (o.refs || []).forEach(r => { const y = Y(r.valor); s += `<line class="cref" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="creft" x="${W - mR}" y="${y - 6}" text-anchor="end">${esc(r.texto)}</text>`; });
      series.forEach((sr, i) => {
        if (ocultas.has(i)) return; const c = colorDe(sr, i);
        tramos(sr.valores, X, Y).forEach(tr => {
          const d = o.suave === false ? "M" + tr.map(p => p[0] + "," + p[1]).join("L") : suave(tr.map(p => [p[0], p[1]]), 0.16);
          if (sr.area !== false && o.area !== false) s += `<path d="${d} L${tr[tr.length - 1][0]},${mT + ih} L${tr[0][0]},${mT + ih} Z" fill="url(#lg${id}_${i})" class="carea"/>`;
          s += `<path d="${d}" fill="none" stroke="${c}" stroke-width="${sr.ancho || 2.6}" stroke-linecap="round" stroke-linejoin="round" ${sr.dash ? 'stroke-dasharray="6 5"' : ""} class="clinea"/>`;
        });
        if (n <= 40) sr.valores.forEach((v, k) => { if (v !== null && v !== undefined) s += `<circle cx="${X(k)}" cy="${Y(v)}" r="3.2" fill="#fff" stroke="${c}" stroke-width="2"/>`; });
      });
      s += `<line id="g${id}" class="cguia" y1="${mT}" y2="${mT + ih}" style="opacity:0"/><g id="p${id}"></g><rect class="chit" x="${mL}" y="${mT}" width="${iw}" height="${ih}"/></svg>`;
      el.innerHTML = (o.leyenda === false || series.length < 2 ? "" : leyendaHTML(series, ocultas)) + `<div class="cwrap">${s}</div>`;
      const svg = el.querySelector("svg"), guia = el.querySelector("#g" + id), puntos = el.querySelector("#p" + id);
      el.querySelectorAll(".cley").forEach(b => b.onclick = () => { const i = +b.dataset.i; ocultas.has(i) ? ocultas.delete(i) : ocultas.add(i); dibujar(); });
      el.querySelector(".chit").addEventListener("mousemove", ev => {
        const r = svg.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * W; let k = Math.round((x - mL) / (iw / Math.max(1, n - 1))); k = Math.max(0, Math.min(n - 1, k));
        guia.setAttribute("x1", X(k)); guia.setAttribute("x2", X(k)); guia.style.opacity = 1;
        let filas = "", pts = "";
        series.forEach((sr, i) => { if (ocultas.has(i) || sr.valores[k] === null || sr.valores[k] === undefined) return; const c = colorDe(sr, i);
          filas += `<div class="tf"><i style="background:${c}"></i>${esc(sr.nombre)}<b>${fmt(sr.valores[k])} ${esc(unidad)}</b></div>`; pts += `<circle cx="${X(k)}" cy="${Y(sr.valores[k])}" r="5.2" fill="${c}" stroke="#fff" stroke-width="2.2"/>`; });
        puntos.innerHTML = pts; mostrarTip(`<div class="tt">${esc(etq[k])}</div>${filas}`, ev);
      });
      el.querySelector(".chit").addEventListener("mouseleave", () => { guia.style.opacity = 0; puntos.innerHTML = ""; ocultarTip(); });
    }
    dibujar();
  }

  /* ---------- barras (agrupadas / apiladas) ---------- */
  function barras(el, o){
    const id = ++uid, ocultas = new Set(), series = o.series, etq = o.etiquetas, n = etq.length, apilada = !!o.apilada, unidad = o.unidad || "";
    if (!n){ el.innerHTML = "<div class='vacio'>Sin datos</div>"; return; }
    const W = o.ancho || 900, H = o.alto || 280, mL = 48, mR = 14, mT = 22, mB = n > 16 ? 52 : 32, iw = W - mL - mR, ih = H - mT - mB;
    function dibujar(){
      const vis = series.map((s, i) => i).filter(i => !ocultas.has(i));
      let max = 0, idxMax = -1;
      for (let k = 0; k < n; k++){ const tot = apilada ? vis.reduce((a, i) => a + (series[i].valores[k] || 0), 0) : Math.max(0, ...vis.map(i => series[i].valores[k] || 0)); if (tot > max){ max = tot; idxMax = k; } }
      (o.refs || []).forEach(r => max = Math.max(max, r.valor)); if (o.linea) o.linea.valores.forEach(v => { if (v > max) max = v; });
      const sc = nice(max * 1.08 || 1, 4), Y = v => mT + ih - ih * v / sc.max, gw = iw / n, k_ = vis.length || 1;
      const bw = apilada ? Math.min(46, gw * 0.62) : Math.min(34, gw * 0.74 / k_), r = Math.min(7, bw / 2.2);
      let s = `<svg viewBox="0 0 ${W} ${H}" class="csvg">`;
      for (let t = 0; t <= Math.round(sc.max / sc.paso); t++){ const v = t * sc.paso, y = Y(v); s += `<line class="cgrid" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="ctxt" x="${mL - 10}" y="${y + 4}" text-anchor="end">${fmt(v, 0)}</text>`; }
      const maxL = Math.max(...etq.map(e => String(e).length)), cada = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(iw / (maxL * (n > 16 ? 3.2 : 6.4) + 12)))));
      const destacar = o.destacar === "max" && vis.length === 1 ? idxMax : (typeof o.destacar === "number" ? o.destacar : -1);
      for (let k = 0; k < n; k++){
        let acum = 0;
        vis.forEach((i, j) => {
          const v = series[i].valores[k] || 0, h = ih * v / sc.max; if (!(v > 0)) return;
          const bx = apilada ? mL + gw * k + (gw - bw) / 2 : mL + gw * k + (gw - bw * k_) / 2 + bw * j, by = apilada ? Y(acum + v) : Y(v);
          let c = colorDe(series[i], i); if (destacar >= 0 && k !== destacar) c = "#d8d4cd";
          s += `<path d="${barraPath(bx, by, Math.max(2, bw - (apilada ? 0 : 2)), h, apilada && j < vis.length - 1 ? 0 : r)}" fill="${c}" class="cbar" style="animation-delay:${Math.min(k * 14, 500)}ms"/>`;
          acum += v;
        });
        if (k === destacar){ const v = apilada ? acum : (series[vis[0]].valores[k] || 0); s += `<text class="cdest" x="${mL + gw * k + gw / 2}" y="${Y(v) - 8}" text-anchor="middle">${fmt(v, 0)}</text>`; }
        if (k % cada === 0) s += `<text class="ctxt" transform="translate(${mL + gw * k + gw / 2},${mT + ih + 16}) rotate(${n > 16 ? -38 : 0})" text-anchor="${n > 16 ? "end" : "middle"}">${esc(etq[k])}</text>`;
      }
      (o.refs || []).forEach(rf => { const y = Y(rf.valor); s += `<line class="cref" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="creft" x="${W - mR}" y="${y - 6}" text-anchor="end">${esc(rf.texto)}</text>`; });
      if (o.linea){ const pts = o.linea.valores.map((v, k) => v === null || v === undefined ? null : [mL + gw * k + gw / 2, Y(v)]).filter(Boolean); s += `<path d="${suave(pts, 0.12)}" fill="none" stroke="${o.linea.color || "#0f1328"}" stroke-width="2.2" stroke-dasharray="6 5"/>`; }
      s += `<rect class="chit" x="${mL}" y="${mT}" width="${iw}" height="${ih}"/></svg>`;
      el.innerHTML = (o.leyenda === false || series.length < 2 ? "" : leyendaHTML(series, ocultas)) + `<div class="cwrap">${s}</div>`;
      el.querySelectorAll(".cley").forEach(b => b.onclick = () => { const i = +b.dataset.i; ocultas.has(i) ? ocultas.delete(i) : ocultas.add(i); dibujar(); });
      const svg = el.querySelector("svg");
      el.querySelector(".chit").addEventListener("mousemove", ev => {
        const r_ = svg.getBoundingClientRect(), x = (ev.clientX - r_.left) / r_.width * W, k = Math.max(0, Math.min(n - 1, Math.floor((x - mL) / gw)));
        let filas = "", tot = 0; vis.forEach(i => { const v = series[i].valores[k]; if (v === null || v === undefined) return; tot += v || 0; if (v) filas += `<div class="tf"><i style="background:${colorDe(series[i], i)}"></i>${esc(series[i].nombre)}<b>${fmt(v)} ${esc(unidad)}</b></div>`; });
        if (apilada && vis.length > 1) filas += `<div class="tf tot">Total<b>${fmt(tot)} ${esc(unidad)}</b></div>`;
        if (o.linea && o.linea.valores[k] != null) filas += `<div class="tf"><i style="background:${o.linea.color || "#0f1328"}"></i>${esc(o.linea.nombre)}<b>${fmt(o.linea.valores[k])} ${esc(unidad)}</b></div>`;
        mostrarTip(`<div class="tt">${esc(etq[k])}</div>${filas || "<div class='tf'>Sin avance</div>"}`, ev);
      });
      el.querySelector(".chit").addEventListener("mouseleave", ocultarTip);
    }
    dibujar();
  }

  /* ---------- barras horizontales (apiladas) ---------- */
  function hbarras(el, o){
    const etq = o.etiquetas, n = etq.length, series = o.series, unidad = o.unidad || "";
    if (!n){ el.innerHTML = "<div class='vacio'>Sin datos</div>"; return; }
    const W = o.ancho || 900, fila = 34, H = 20 + n * fila + 26, mL = Math.min(190, 14 + Math.max(...etq.map(t => String(t).length)) * 7), mR = 60, iw = W - mL - mR;
    const tot = etq.map((_, k) => series.reduce((a, s) => a + (s.valores[k] || 0), 0)), sc = nice(Math.max(...tot, 1) * 1.04, 5);
    let s = `<svg viewBox="0 0 ${W} ${H}" class="csvg">`;
    for (let t = 0; t <= Math.round(sc.max / sc.paso); t++){ const x = mL + iw * t * sc.paso / sc.max; s += `<line class="cgrid" x1="${x}" x2="${x}" y1="6" y2="${H - 24}"/><text class="ctxt" x="${x}" y="${H - 8}" text-anchor="middle">${fmt(t * sc.paso, 0)}</text>`; }
    etq.forEach((e, k) => {
      const y = 14 + k * fila, h = 20; let x = mL; s += `<text class="ctxt dk" x="${mL - 12}" y="${y + h / 2 + 4}" text-anchor="end">${esc(e)}</text>`;
      series.forEach((sr, i) => { const v = sr.valores[k] || 0, w = iw * v / sc.max; if (v <= 0) return;
        s += `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w > 8 ? 6 : 2}" fill="${colorDe(sr, i)}" class="chb" data-k="${k}" data-i="${i}" style="animation-delay:${k * 40}ms"/>`; x += w; });
      s += `<text class="ctxt dk" x="${x + 8}" y="${y + h / 2 + 4}">${fmt(tot[k], 0)}</text>`;
    });
    s += `</svg>`;
    el.innerHTML = (series.length > 1 ? leyendaHTML(series, new Set()) : "") + `<div class="cwrap">${s}</div>`;
    el.querySelectorAll(".chb").forEach(r => { r.addEventListener("mousemove", ev => { const k = +r.dataset.k, i = +r.dataset.i; mostrarTip(`<div class="tt">${esc(etq[k])}</div><div class="tf"><i style="background:${colorDe(series[i], i)}"></i>${esc(series[i].nombre)}<b>${fmt(series[i].valores[k])} ${esc(unidad)}</b></div>`, ev); }); r.addEventListener("mouseleave", ocultarTip); });
  }

  /* ---------- donut ---------- */
  function donut(el, o){
    const seg = o.segmentos.filter(s => s.valor > 0), total = o.segmentos.reduce((a, s) => a + s.valor, 0) || 1, R = 64, C = 2 * Math.PI * R, tam = o.tam || 170, gap = seg.length > 1 ? 5 : 0;
    let off = 0, s = `<svg viewBox="0 0 170 170" width="${tam}" height="${tam}" class="cdonut"><circle cx="85" cy="85" r="${R}" fill="none" stroke="${o.fondo || "#e9e6e1"}" stroke-width="20"/>`;
    seg.forEach((g, i) => {
      const largo = Math.max(0, C * g.valor / total - gap);
      s += `<circle class="cseg" cx="85" cy="85" r="${R}" fill="none" stroke="${g.color}" stroke-width="20" stroke-linecap="round" stroke-dasharray="0 ${C}" data-largo="${largo}" data-off="${-off}" transform="rotate(-90 85 85)" style="transition-delay:${i * 90}ms"><title>${esc(g.nombre)}: ${fmt(g.valor, 0)}</title></circle>`;
      off += C * g.valor / total;
    });
    s += `<text x="85" y="${o.centro && o.centro[1] ? 84 : 92}" text-anchor="middle" class="dbig">${esc(o.centro ? o.centro[0] : "")}</text>`;
    if (o.centro && o.centro[1]) s += `<text x="85" y="104" text-anchor="middle" class="dsub">${esc(o.centro[1])}</text>`;
    s += `</svg>`; el.innerHTML = s;
    requestAnimationFrame(() => requestAnimationFrame(() => el.querySelectorAll(".cseg").forEach(c => { c.style.strokeDasharray = `${c.dataset.largo} ${C}`; c.style.strokeDashoffset = c.dataset.off; })));
  }

  /* ---------- sparkline ---------- */
  function spark(el, valores, o = {}){
    const n = valores.length; if (n < 2){ el.innerHTML = ""; return; }
    const W = 360, H = o.alto || 90, mT = 8, mB = 6, mx = Math.max(...valores, 1), mn = Math.min(...valores, 0), X = i => 6 + (W - 12) * i / (n - 1), Y = v => mT + (H - mT - mB) * (1 - (v - mn) / ((mx - mn) || 1));
    const pts = valores.map((v, i) => [X(i), Y(v)]), d = suave(pts, 0.18), c = o.color || "#fff", id = ++uid;
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="cspark" preserveAspectRatio="none"><defs><linearGradient id="sp${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".35"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs>` +
      `<path d="${d} L${pts[n - 1][0]},${H} L${pts[0][0]},${H} Z" fill="url(#sp${id})"/><path d="${d}" fill="none" stroke="${c}" stroke-width="2.4" stroke-linecap="round" vector-effect="non-scaling-stroke" class="clinea"/></svg>`;
  }

  /* ---------- mapa (canvas): zoom, arrastre, etiquetas, hover y selección ---------- */
  function mapa(el, o){
    el.innerHTML = ""; const cv = document.createElement("canvas"); cv.className = "cmapa"; el.appendChild(cv);
    const ctx = cv.getContext("2d"), pts = o.puntos, topo = o.topografia || [];
    let W = 0, H = 0, dpr = Math.max(1, window.devicePixelRatio || 1), esc_ = 1, cx = 0, cy = 0, hover = null, sel = null, visibles = null, busca = "";
    const colores = o.colores || {};
    const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
    const lim = {x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys)};
    function ajustar(){
      const dx = (lim.x1 - lim.x0) || 100, dy = (lim.y1 - lim.y0) || 100; esc_ = Math.min((W - 80) / dx, (H - 80) / dy); cx = (lim.x0 + lim.x1) / 2; cy = (lim.y0 + lim.y1) / 2; dibujar();
    }
    const SX = x => (x - cx) * esc_ + W / 2, SY = y => H / 2 - (y - cy) * esc_;
    function tam(){ const r = el.getBoundingClientRect(); W = Math.max(300, r.width); H = Math.max(300, r.height); cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
    function visible(p){ return (!visibles || visibles.has(p.estado)) && (!busca || (p.plataforma + " " + p.sondaje + " " + p.maquina).toLowerCase().includes(busca)); }
    function dibujar(){
      ctx.clearRect(0, 0, W, H);
      ctx.lineWidth = 1; ctx.strokeStyle = o.colorTopo || "#d6d1c9"; ctx.beginPath();
      topo.forEach(l => { for (let i = 0; i < l.length; i++){ const x = SX(l[i][0]), y = SY(l[i][1]); if (x < -50 && i > 0) {} i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); } });
      ctx.stroke();
      const zoomEt = esc_ > (o.umbralEtiquetas || 0.1), cajas = [];
      const rango = {Perforando: 3, Preinicio: 2, Ejecutado: 1};
      const orden = [...pts].sort((a, b) => (rango[a.estado] || 0) - (rango[b.estado] || 0));
      orden.forEach(p => {
        if (!visible(p)) return; const x = SX(p.x), y = SY(p.y); if (x < -20 || y < -20 || x > W + 20 || y > H + 20) return;
        const c = colores[p.estado] || "#999", r = p.estado === "Perforando" ? 7.5 : 5.5;
        if (p.estado === "Perforando"){ ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 7); ctx.fillStyle = c + "33"; ctx.fill(); }
        ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fillStyle = c; ctx.fill(); ctx.lineWidth = 1.6; ctx.strokeStyle = "#fff"; ctx.stroke();
        if (p.estado === "Abortado"){ ctx.strokeStyle = "#0f1328"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y + 5); ctx.moveTo(x + 5, y - 5); ctx.lineTo(x - 5, y + 5); ctx.stroke(); }
        if (p === sel || p === hover){ ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 7); ctx.lineWidth = 2.4; ctx.strokeStyle = "#0f1328"; ctx.stroke(); }
        const prioritario = p.estado === "Perforando" || p === sel || p === hover;
        let ponerEt = prioritario;
        if (zoomEt && !prioritario){
          ctx.font = "600 10.5px 'Segoe UI',sans-serif"; const w = ctx.measureText(p.plataforma).width, caja = [x + 9, y - 17, x + 9 + w, y - 5];
          ponerEt = !cajas.some(c => caja[0] < c[2] && caja[2] > c[0] && caja[1] < c[3] && caja[3] > c[1]); if (ponerEt) cajas.push(caja);
        }
        if (prioritario){ ctx.font = "700 10.5px 'Segoe UI',sans-serif"; const w = ctx.measureText(p.plataforma).width; cajas.push([x + 9, y - 17, x + 9 + w, y - 5]); }
        if (ponerEt){
          ctx.font = (p === sel ? "700 " : "600 ") + "10.5px 'Segoe UI',sans-serif"; ctx.fillStyle = "#26304a"; ctx.textAlign = "left";
          ctx.fillText(p.plataforma, x + 9, y - 7); if (p.estado === "Perforando" && p.pct != null){ ctx.font = "700 10px 'Segoe UI',sans-serif"; ctx.fillStyle = "#d6453d"; ctx.fillText(p.pct + "%", x + 9, y + 5); }
        }
      });
    }
    function cerca(mx, my){ let mejor = null, d2 = 14 * 14; pts.forEach(p => { if (!visible(p)) return; const dx = SX(p.x) - mx, dy = SY(p.y) - my, d = dx * dx + dy * dy; if (d < d2){ d2 = d; mejor = p; } }); return mejor; }
    let arrastre = null;
    cv.addEventListener("mousedown", e => { arrastre = {x: e.clientX, y: e.clientY, cx, cy, movio: false}; cv.style.cursor = "grabbing"; });
    window.addEventListener("mouseup", () => { arrastre = null; cv.style.cursor = "grab"; });
    window.addEventListener("mousemove", e => { if (!arrastre) return; const dx = e.clientX - arrastre.x, dy = e.clientY - arrastre.y; if (Math.abs(dx) + Math.abs(dy) > 3) arrastre.movio = true; cx = arrastre.cx - dx / esc_; cy = arrastre.cy + dy / esc_; dibujar(); });
    cv.addEventListener("mousemove", e => { if (arrastre) return; const r = cv.getBoundingClientRect(), p = cerca(e.clientX - r.left, e.clientY - r.top); if (p !== hover){ hover = p; dibujar(); }
      if (p) mostrarTip(`<div class="tt">${esc(p.plataforma)} <span class="tg" style="background:${colores[p.estado] || "#999"}">${esc(p.estado)}</span></div>${p.sondaje ? `<div class="tf">Sondaje<b>${esc(p.sondaje)}</b></div>` : ""}${p.maquina ? `<div class="tf">Máquina<b>${esc(p.maquina)}</b></div>` : ""}<div class="tf">Avance<b>${fmt(p.avance)} / ${fmt(p.largo)} m</b></div>${p.pct != null ? `<div class="tf">Progreso<b>${p.pct}%</b></div>` : ""}`, e); else ocultarTip(); });
    cv.addEventListener("mouseleave", () => { hover = null; ocultarTip(); dibujar(); });
    cv.addEventListener("click", e => { if (arrastre && arrastre.movio) return; const r = cv.getBoundingClientRect(), p = cerca(e.clientX - r.left, e.clientY - r.top); sel = p; dibujar(); o.alSeleccionar && o.alSeleccionar(p); });
    cv.addEventListener("dblclick", ajustar);
    cv.addEventListener("wheel", e => { e.preventDefault(); const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, f = e.deltaY < 0 ? 1.18 : 1 / 1.18;
      const wx = (mx - W / 2) / esc_ + cx, wy = cy - (my - H / 2) / esc_; esc_ = Math.max(0.02, Math.min(8, esc_ * f)); cx = wx - (mx - W / 2) / esc_; cy = wy + (my - H / 2) / esc_; dibujar(); }, {passive: false});
    const ro = new ResizeObserver(() => { const primera = !W; tam(); primera ? ajustar() : dibujar(); }); ro.observe(el);
    tam(); ajustar();
    return {
      ajustar, zoom(f){ esc_ = Math.max(0.02, Math.min(8, esc_ * f)); dibujar(); },
      filtrar(set){ visibles = set; dibujar(); }, buscar(t){ busca = (t || "").trim().toLowerCase(); dibujar(); },
      seleccionar(p){ sel = p; if (p){ cx = p.x; cy = p.y; esc_ = Math.max(esc_, 0.35); } dibujar(); }, destruir(){ ro.disconnect(); }
    };
  }

  window.Charts = {lineas, barras, hbarras, donut, spark, mapa, PAL, fmt, esc};
})();
