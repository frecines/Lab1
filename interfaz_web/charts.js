/* Motor de gráficos de DRILLTRACKING (SVG/Canvas sin librerías): barras, líneas, donut, barras horizontales y mapa con zoom. */
"use strict";
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const PAL = ["#14213d", "#2f6690", "#2a9d8f", "#e09f3e", "#8d99ae", "#6a4c93", "#b23a48", "#5b8bb5", "#81b29a", "#9a7b4f"];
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
          let c = colorDe(series[i], i); if (destacar >= 0 && k !== destacar) c = "#d3dae4";
          s += `<path d="${barraPath(bx, by, Math.max(2, bw - (apilada ? 0 : 2)), h, apilada && j < vis.length - 1 ? 0 : r)}" fill="${c}" class="cbar" style="animation-delay:${Math.min(k * 14, 500)}ms"/>`;
          acum += v;
        });
        if (k === destacar){ const v = apilada ? acum : (series[vis[0]].valores[k] || 0); s += `<text class="cdest" x="${mL + gw * k + gw / 2}" y="${Y(v) - 8}" text-anchor="middle">${fmt(v, 0)}</text>`; }
        if (k % cada === 0) s += `<text class="ctxt" transform="translate(${mL + gw * k + gw / 2},${mT + ih + 16}) rotate(${n > 16 ? -38 : 0})" text-anchor="${n > 16 ? "end" : "middle"}">${esc(etq[k])}</text>`;
      }
      (o.refs || []).forEach(rf => { const y = Y(rf.valor); s += `<line class="cref" x1="${mL}" x2="${W - mR}" y1="${y}" y2="${y}"/><text class="creft" x="${W - mR}" y="${y - 6}" text-anchor="end">${esc(rf.texto)}</text>`; });
      if (o.linea){ const pts = o.linea.valores.map((v, k) => v === null || v === undefined ? null : [mL + gw * k + gw / 2, Y(v)]).filter(Boolean); s += `<path d="${suave(pts, 0.12)}" fill="none" stroke="${o.linea.color || "#14213d"}" stroke-width="2.2" stroke-dasharray="6 5"/>`; }
      s += `<rect class="chit" x="${mL}" y="${mT}" width="${iw}" height="${ih}"/></svg>`;
      el.innerHTML = (o.leyenda === false || series.length < 2 ? "" : leyendaHTML(series, ocultas)) + `<div class="cwrap">${s}</div>`;
      el.querySelectorAll(".cley").forEach(b => b.onclick = () => { const i = +b.dataset.i; ocultas.has(i) ? ocultas.delete(i) : ocultas.add(i); dibujar(); });
      const svg = el.querySelector("svg");
      el.querySelector(".chit").addEventListener("mousemove", ev => {
        const r_ = svg.getBoundingClientRect(), x = (ev.clientX - r_.left) / r_.width * W, k = Math.max(0, Math.min(n - 1, Math.floor((x - mL) / gw)));
        let filas = "", tot = 0; vis.forEach(i => { const v = series[i].valores[k]; if (v === null || v === undefined) return; tot += v || 0; if (v) filas += `<div class="tf"><i style="background:${colorDe(series[i], i)}"></i>${esc(series[i].nombre)}<b>${fmt(v)} ${esc(unidad)}</b></div>`; });
        if (apilada && vis.length > 1) filas += `<div class="tf tot">Total<b>${fmt(tot)} ${esc(unidad)}</b></div>`;
        if (o.linea && o.linea.valores[k] != null) filas += `<div class="tf"><i style="background:${o.linea.color || "#14213d"}"></i>${esc(o.linea.nombre)}<b>${fmt(o.linea.valores[k])} ${esc(unidad)}</b></div>`;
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
    let off = 0, s = `<svg viewBox="0 0 170 170" width="${tam}" height="${tam}" class="cdonut"><circle cx="85" cy="85" r="${R}" fill="none" stroke="${o.fondo || "#e3e8ef"}" stroke-width="20"/>`;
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
      ctx.lineWidth = 1; ctx.strokeStyle = o.colorTopo || "#cfd7e2"; ctx.beginPath();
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
        if (p.estado === "Abortado"){ ctx.strokeStyle = "#14213d"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x - 5, y - 5); ctx.lineTo(x + 5, y + 5); ctx.moveTo(x + 5, y - 5); ctx.lineTo(x - 5, y + 5); ctx.stroke(); }
        if (p === sel || p === hover){ ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 7); ctx.lineWidth = 2.4; ctx.strokeStyle = "#14213d"; ctx.stroke(); }
        const prioritario = p.estado === "Perforando" || p === sel || p === hover;
        let ponerEt = prioritario;
        if (zoomEt && !prioritario){
          ctx.font = "600 10.5px 'Segoe UI',sans-serif"; const w = ctx.measureText(p.plataforma).width, caja = [x + 9, y - 17, x + 9 + w, y - 5];
          ponerEt = !cajas.some(c => caja[0] < c[2] && caja[2] > c[0] && caja[1] < c[3] && caja[3] > c[1]); if (ponerEt) cajas.push(caja);
        }
        if (prioritario){ ctx.font = "700 10.5px 'Segoe UI',sans-serif"; const w = ctx.measureText(p.plataforma).width; cajas.push([x + 9, y - 17, x + 9 + w, y - 5]); }
        if (ponerEt){
          ctx.font = (p === sel ? "700 " : "600 ") + "10.5px 'Segoe UI',sans-serif"; ctx.fillStyle = "#26304a"; ctx.textAlign = "left";
          ctx.fillText(p.plataforma, x + 9, y - 7); if (p.estado === "Perforando" && p.pct != null){ ctx.font = "700 10px 'Segoe UI',sans-serif"; ctx.fillStyle = "#b23a48"; ctx.fillText(p.pct + "%", x + 9, y + 5); }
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

  /* ---------- XY numérico (líneas + marcadores de alerta) ---------- */
  function ticksRango(min, max, n = 5){
    const paso = nice(Math.max(max - min, 1e-9), n).paso, t = []; for (let v = Math.ceil(min / paso) * paso; v <= max + paso * 1e-6; v += paso) t.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
    return {t, paso};
  }
  function xy(el, o){
    const id = ++uid, series = o.series || [], puntos = o.puntos || [], todos = [...series.map(s => ({...s, _s: true})), ...puntos.map(p => ({...p, _s: false}))], ocultas = new Set(), refs = o.refs || [], unidad = o.unidad || {};
    const W = o.ancho || 900, H = o.alto || 300, mL = 62, mR = 18, mT = 14, mB = 44, iw = W - mL - mR, ih = H - mT - mB;
    function dibujar(){
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      todos.forEach((s, i) => { if (ocultas.has(i)) return; s.x.forEach((v, k) => { const y = s.y[k]; if (v === null || y === null) return; x0 = Math.min(x0, v); x1 = Math.max(x1, v); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }); });
      refs.forEach(r => { y0 = Math.min(y0, r.valor); y1 = Math.max(y1, r.valor); });
      if (!isFinite(x0)){ el.innerHTML = "<div class='vacio'>Sin datos</div>"; return; }
      if (o.ylim){ y0 = o.ylim[0]; y1 = o.ylim[1]; } else { const pad = ((y1 - y0) || 1) * 0.08; y0 -= pad; y1 += pad; }
      if (o.xlim){ x0 = o.xlim[0]; x1 = o.xlim[1]; } else if (x0 === x1){ x0 -= 1; x1 += 1; }
      const X = v => mL + iw * (v - x0) / (x1 - x0), Y = v => mT + ih - ih * (v - y0) / (y1 - y0), ty = ticksRango(y0, y1, 5), tx = ticksRango(x0, x1, 8);
      let s = `<svg viewBox="0 0 ${W} ${H}" class="csvg"><defs>`;
      todos.forEach((sr, i) => { const c = sr.color || PAL[i % PAL.length]; s += `<linearGradient id="xg${id}_${i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c}" stop-opacity=".25"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient>`; });
      s += `</defs>`;
      ty.t.forEach(v => { s += `<line class="cgrid" x1="${mL}" x2="${W - mR}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ctxt" x="${mL - 10}" y="${Y(v) + 4}" text-anchor="end">${fmt(v, ty.paso < 1 ? 2 : 0)}</text>`; });
      tx.t.forEach(v => { s += `<text class="ctxt" x="${X(v)}" y="${mT + ih + 16}" text-anchor="middle">${fmt(v, tx.paso < 1 ? 2 : 0)}</text>`; });
      if (o.xlabel) s += `<text class="ctxt dk" x="${mL + iw / 2}" y="${H - 6}" text-anchor="middle">${esc(o.xlabel)}</text>`;
      if (o.ylabel) s += `<text class="ctxt dk" transform="translate(14,${mT + ih / 2}) rotate(-90)" text-anchor="middle">${esc(o.ylabel)}</text>`;
      refs.forEach(r => { s += `<line class="cref" x1="${mL}" x2="${W - mR}" y1="${Y(r.valor)}" y2="${Y(r.valor)}"/><text class="creft" x="${W - mR}" y="${Y(r.valor) - 6}" text-anchor="end">${esc(r.texto)}</text>`; });
      todos.forEach((sr, i) => {
        if (ocultas.has(i)) return; const c = sr.color || PAL[i % PAL.length];
        if (sr._s){
          const pts = sr.x.map((v, k) => [X(v), Y(sr.y[k])]).filter(p => isFinite(p[0]) && isFinite(p[1])), d = "M" + pts.map(p => p[0].toFixed(1) + "," + p[1].toFixed(1)).join("L");
          if (sr.area) s += `<path d="${d}L${pts[pts.length - 1][0]},${mT + ih}L${pts[0][0]},${mT + ih}Z" fill="url(#xg${id}_${i})" class="carea"/>`;
          s += `<path d="${d}" fill="none" stroke="${c}" stroke-width="${sr.ancho || 2.4}" stroke-linecap="round" stroke-linejoin="round" ${sr.dash ? 'stroke-dasharray="3 5"' : ""} class="clinea"/>`;
        } else sr.x.forEach((v, k) => { const px = X(v), py = Y(sr.y[k]), r = sr.r || 5;
          s += sr.forma === "o" ? `<circle cx="${px}" cy="${py}" r="${r}" fill="${c}" stroke="#fff" stroke-width="1.6"/>` : `<path d="M${px - r},${py - r}L${px + r},${py + r}M${px + r},${py - r}L${px - r},${py + r}" stroke="${c}" stroke-width="${sr.ancho || 2.6}" stroke-linecap="round"/>`; });
      });
      s += `<line id="xg${id}" class="cguia" y1="${mT}" y2="${mT + ih}" style="opacity:0"/><rect class="chit" x="${mL}" y="${mT}" width="${iw}" height="${ih}"/></svg>`;
      el.innerHTML = (todos.length > 1 ? `<div class="cleyenda">${todos.map((sr, i) => `<button class="cley ${ocultas.has(i) ? "off" : ""}" data-i="${i}"><i style="background:${sr.color || PAL[i % PAL.length]}"></i>${esc(sr.nombre)}</button>`).join("")}</div>` : "") + `<div class="cwrap">${s}</div>`;
      el.querySelectorAll(".cley").forEach(b => b.onclick = () => { const i = +b.dataset.i; ocultas.has(i) ? ocultas.delete(i) : ocultas.add(i); dibujar(); });
      const svg = el.querySelector("svg"), guia = el.querySelector("#xg" + id);
      el.querySelector(".chit").addEventListener("mousemove", ev => {
        const r = svg.getBoundingClientRect(), xv = x0 + ((ev.clientX - r.left) / r.width * W - mL) / iw * (x1 - x0); let filas = "", xg = null;
        todos.forEach((sr, i) => { if (ocultas.has(i) || !sr.x.length) return; let k = 0, mejor = Infinity; sr.x.forEach((v, j) => { const d = Math.abs(v - xv); if (d < mejor){ mejor = d; k = j; } });
          if (sr._s || mejor < (x1 - x0) * 0.02){ if (xg === null) xg = sr.x[k]; filas += `<div class="tf"><i style="background:${sr.color || PAL[i % PAL.length]}"></i>${esc(sr.nombre)}<b>${fmt(sr.y[k], 3)} ${esc(unidad.y || "")}</b></div>`; } });
        if (xg !== null){ guia.setAttribute("x1", X(xg)); guia.setAttribute("x2", X(xg)); guia.style.opacity = 1; }
        mostrarTip(`<div class="tt">${esc(o.xlabel || "x")}: ${fmt(xg ?? xv, 1)} ${esc(unidad.x || "")}</div>${filas}`, ev);
      });
      el.querySelector(".chit").addEventListener("mouseleave", () => { guia.style.opacity = 0; ocultarTip(); });
    }
    dibujar();
  }

  /* ---------- visor 3D (canvas): rotación con arrastre, zoom con rueda, vistas ISO / Planta / Derecha ---------- */
  const VISTAS3D = {iso: [30, 45], planta: [90, -90], derecha: [0, 0], frente: [0, -90]};
  function vista3d(el, o){
    el.innerHTML = ""; const cv = document.createElement("canvas"); cv.className = "cmapa"; el.appendChild(cv); const ctx = cv.getContext("2d");
    const lineas = o.lineas || [], puntos = o.puntos || [], caja = o.caja || [1, 1, 1], ejes = o.ejes || ["X", "Y", "Z"];
    const todos = []; lineas.forEach(l => l.pts.forEach(p => todos.push(p))); puntos.forEach(p => todos.push(p.p));
    const mn = [0, 1, 2].map(k => o.rangos ? o.rangos[k][0] : Math.min(...todos.map(p => p[k]))), mx = [0, 1, 2].map(k => o.rangos ? o.rangos[k][1] : Math.max(...todos.map(p => p[k])));
    const ext = mn.map((v, k) => (mx[k] - v) || 1), ctr = mn.map((v, k) => (v + mx[k]) / 2);
    const norm = p => [(p[0] - ctr[0]) / ext[0] * caja[0], (p[1] - ctr[1]) / ext[1] * caja[1], (p[2] - ctr[2]) / ext[2] * caja[2]];
    let [elev, azim] = VISTAS3D.iso, zoom = 1, W = 0, H = 0, dpr = Math.max(1, devicePixelRatio || 1), proyectados = [];
    const diag = Math.hypot(...caja);
    function proy(n){
      const a = azim * Math.PI / 180, e = elev * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a), ce = Math.cos(e), se = Math.sin(e), S = Math.min(W, H) * 0.84 * zoom / diag;
      return [W / 2 + (n[0] * -sa + n[1] * ca) * S, H / 2 - (n[0] * -ca * se + n[1] * -sa * se + n[2] * ce) * S, n[0] * ca * ce + n[1] * sa * ce + n[2] * se];
    }
    function dibujar(){
      ctx.clearRect(0, 0, W, H); proyectados = [];
      const h = caja.map(c => c / 2), C = []; for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) C.push([x * h[0], y * h[1], z * h[2]]);
      const PC = C.map(proy), aristas = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
      ctx.lineWidth = 1; ctx.strokeStyle = "#cfd5de"; ctx.beginPath(); aristas.forEach(([a, b]) => { ctx.moveTo(PC[a][0], PC[a][1]); ctx.lineTo(PC[b][0], PC[b][1]); }); ctx.stroke();
      // rejilla del piso (z mínimo)
      ctx.strokeStyle = "#e3e7ee"; ctx.beginPath(); for (let i = 1; i < 5; i++){ const t = -1 + i * 0.4;
        let a = proy([t * h[0], -h[1], -h[2]]), b = proy([t * h[0], h[1], -h[2]]); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);
        a = proy([-h[0], t * h[1], -h[2]]); b = proy([h[0], t * h[1], -h[2]]); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); } ctx.stroke();
      // etiquetas de ejes en el piso
      const piso = [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([x, y]) => ({x, y, p: proy([x * h[0], y * h[1], -h[2]])})); const cerca = piso.reduce((a, b) => (b.p[2] > a.p[2] ? b : a));
      ctx.font = "600 11px 'Segoe UI',sans-serif"; ctx.fillStyle = "#4b5668"; ctx.textAlign = "center";
      const fmtE = (k, f) => (mn[k] + (mx[k] - mn[k]) * f).toLocaleString("es-PE", {maximumFractionDigits: 1});
      const ex = proy([0, cerca.y * h[1], -h[2]]), ey = proy([cerca.x * h[0], 0, -h[2]]), ex2 = [proy([-h[0], cerca.y * h[1], -h[2]]), proy([h[0], cerca.y * h[1], -h[2]])], ey2 = [proy([cerca.x * h[0], -h[1], -h[2]]), proy([cerca.x * h[0], h[1], -h[2]])];
      const dirx = [cerca.y * 14, cerca.y * 14], fuera = (a, b, k) => { const dx = a[0] - b[0], dy = a[1] - b[1], l = Math.hypot(dx, dy) || 1; return [dx / l * k, dy / l * k]; };
      let f = fuera(ex, [W / 2, H / 2], 20); ctx.fillText(ejes[0], ex[0] + f[0], ex[1] + f[1]); ctx.font = "10px 'Segoe UI',sans-serif"; ctx.fillStyle = "#7b8798";
      const fx = cerca.x < 0 ? 1 : 0; ctx.fillText(fmtE(0, fx), ex2[fx][0] + f[0] * .7, ex2[fx][1] + f[1] * .7);
      ctx.font = "600 11px 'Segoe UI',sans-serif"; ctx.fillStyle = "#4b5668"; f = fuera(ey, [W / 2, H / 2], 20); ctx.fillText(ejes[1], ey[0] + f[0], ey[1] + f[1]); ctx.font = "10px 'Segoe UI',sans-serif"; ctx.fillStyle = "#7b8798";
      const fy = cerca.y < 0 ? 1 : 0; ctx.fillText(fmtE(1, fy), ey2[fy][0] + f[0] * .7, ey2[fy][1] + f[1] * .7);
      const lz = piso.reduce((a, b) => (b.p[0] < a.p[0] ? b : a)), zb = proy([lz.x * h[0], lz.y * h[1], -h[2]]), zt = proy([lz.x * h[0], lz.y * h[1], h[2]]);
      ctx.textAlign = "right"; ctx.fillText(fmtE(2, 0), zb[0] - 6, zb[1]); ctx.fillText(fmtE(2, 1), zt[0] - 6, zt[1] + 8); ctx.font = "600 11px 'Segoe UI',sans-serif"; ctx.fillStyle = "#4b5668"; ctx.fillText(ejes[2], Math.max(78, (zb[0] + zt[0]) / 2 - 10), (zb[1] + zt[1]) / 2);
      // líneas
      lineas.forEach(l => { ctx.beginPath(); ctx.strokeStyle = l.color || "#14213d"; ctx.lineWidth = l.ancho || 2.4; ctx.setLineDash(l.dash ? [7, 6] : []); ctx.lineJoin = "round"; ctx.lineCap = "round";
        l.pts.forEach((p, i) => { const q = proy(norm(p)); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); if (i % Math.max(1, Math.floor(l.pts.length / 60)) === 0) proyectados.push({x: q[0], y: q[1], p, n: l.nombre, c: l.color}); }); ctx.stroke(); }); ctx.setLineDash([]);
      puntos.forEach(pt => { const q = proy(norm(pt.p)); ctx.beginPath(); ctx.arc(q[0], q[1], pt.r || 5, 0, 7); ctx.fillStyle = pt.color || "#b23a48"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#fff"; ctx.stroke(); proyectados.push({x: q[0], y: q[1], p: pt.p, n: pt.nombre, c: pt.color});
        if (pt.etiqueta){ ctx.font = "600 11px 'Segoe UI',sans-serif"; ctx.fillStyle = "#26304a"; ctx.textAlign = "left"; ctx.fillText(pt.etiqueta, q[0] + 9, q[1] - 7); } });
    }
    function tam(){ const r = el.getBoundingClientRect(); W = Math.max(300, r.width); H = Math.max(300, r.height); cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
    let arr = null; cv.style.cursor = "grab";
    cv.addEventListener("mousedown", e => { arr = {x: e.clientX, y: e.clientY, az: azim, el: elev}; cv.style.cursor = "grabbing"; });
    window.addEventListener("mouseup", () => { arr = null; cv.style.cursor = "grab"; });
    window.addEventListener("mousemove", e => { if (!arr) return; azim = arr.az - (e.clientX - arr.x) * 0.5; elev = Math.max(-90, Math.min(90, arr.el + (e.clientY - arr.y) * 0.5)); dibujar(); });
    cv.addEventListener("wheel", e => { e.preventDefault(); zoom = Math.max(0.4, Math.min(6, zoom * (e.deltaY < 0 ? 1.12 : 1 / 1.12))); dibujar(); }, {passive: false});
    cv.addEventListener("dblclick", () => { [elev, azim] = VISTAS3D.iso; zoom = 1; dibujar(); });
    cv.addEventListener("mousemove", e => { if (arr) return; const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; let m = null, d2 = 100;
      proyectados.forEach(q => { const d = (q.x - mx) ** 2 + (q.y - my) ** 2; if (d < d2){ d2 = d; m = q; } });
      if (m) mostrarTip(`<div class="tt">${esc(m.n || "")}</div><div class="tf">${esc(ejes[0])}<b>${fmt(m.p[0], 2)}</b></div><div class="tf">${esc(ejes[1])}<b>${fmt(m.p[1], 2)}</b></div><div class="tf">${esc(ejes[2])}<b>${fmt(m.p[2], 2)}</b></div>`, e); else ocultarTip(); });
    cv.addEventListener("mouseleave", ocultarTip);
    const ro = new ResizeObserver(() => { tam(); dibujar(); }); ro.observe(el); tam(); dibujar();
    return {vista(n){ const v = VISTAS3D[n]; if (v){ [elev, azim] = v; zoom = 1; dibujar(); } }, destruir(){ ro.disconnect(); }};
  }

  /* ---------- sección vertical de un sondaje con sus cruces de labores ---------- */
  function seccion(el, o){
    const W = o.ancho || 760, H = o.alto || 460, mL = 64, mR = 16, mT = 16, mB = 40, iw = W - mL - mR, ih = H - mT - mB, rx = o.rangoX || 55, z0 = o.fin[2] - 15, z1 = o.collar[2] + 15;
    const X = v => mL + iw * (v + rx) / (2 * rx), Y = v => mT + ih - ih * (v - z0) / (z1 - z0), tz = ticksRango(z0, z1, 7), halo = o.halo || 30;
    let s = `<svg viewBox="0 0 ${W} ${H}" class="csvg">`;
    tz.t.forEach(v => { s += `<line class="cgrid" x1="${mL}" x2="${W - mR}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ctxt" x="${mL - 8}" y="${Y(v) + 4}" text-anchor="end">${fmt(v, 0)}</text>`; });
    [-50, -25, 0, 25, 50].forEach(v => { s += `<text class="ctxt" x="${X(v)}" y="${mT + ih + 16}" text-anchor="middle">${v}</text>`; });
    s += `<text class="ctxt dk" x="${mL + iw / 2}" y="${H - 6}" text-anchor="middle">Distancia a la labor (m)</text><text class="ctxt dk" transform="translate(14,${mT + ih / 2}) rotate(-90)" text-anchor="middle">Elevación (msnm)</text>`;
    s += `<rect x="${X(-halo)}" y="${mT}" width="${X(halo) - X(-halo)}" height="${ih}" fill="#e09f3e" opacity=".10"/><text class="creft" x="${X(halo) - 4}" y="${mT + 12}" text-anchor="end" style="fill:#b9791d">Halo ±${halo} m</text>`;
    s += `<line x1="${X(0)}" x2="${X(0)}" y1="${Y(o.collar[2])}" y2="${Y(o.fin[2])}" stroke="#14213d" stroke-width="5" stroke-linecap="round"/><circle cx="${X(0)}" cy="${Y(o.collar[2])}" r="7" fill="#b23a48" stroke="#fff" stroke-width="2"/>`;
    s += `<text class="ctxt dk" x="${X(0) + 12}" y="${Y(o.collar[2]) + 4}">${esc(o.nombre)} · ${fmt(o.largo, 1)} m</text>`;
    (o.cruces || []).forEach((c, i) => {
      const px = X(c.x), pz = Y(c.z), sx = X(0), sz = Y(o.collar[2] - c.metraje), izq = c.x < 0, tx = px + (izq ? -8 : 8);
      s += `<line x1="${sx}" y1="${sz}" x2="${px}" y2="${pz}" stroke="#2f6690" stroke-width="1.6" stroke-dasharray="3 4"/><rect x="${px - 6}" y="${pz - 6}" width="12" height="12" rx="3" fill="#2f6690" stroke="#fff" stroke-width="2" class="ccruce" data-i="${i}"/>`;
      s += `<g transform="translate(${tx},${pz - 14})"><rect x="${izq ? -148 : 0}" y="-14" width="148" height="30" rx="8" fill="#fff7e6" stroke="#e09f3e" stroke-width="1"/><text x="${izq ? -140 : 8}" y="1" style="font-size:10.5px;font-weight:600;fill:#14213d;font-family:inherit">Cruce a ${fmt(c.metraje, 1)} m</text><text x="${izq ? -140 : 8}" y="13" style="font-size:10px;fill:#6f7487;font-family:inherit">Dist. ${fmt(c.dist, 1)} m · cota ${fmt(c.z, 0)}</text></g>`;
    });
    el.innerHTML = s + `</svg>`;
    el.querySelectorAll(".ccruce").forEach(r => { const c = o.cruces[+r.dataset.i]; r.addEventListener("mousemove", ev => mostrarTip(`<div class="tt">Cruce a ${fmt(c.metraje, 1)} m del collar</div><div class="tf">Distancia horizontal<b>${fmt(c.dist, 1)} m</b></div><div class="tf">Cota de la labor<b>${fmt(c.z, 1)} msnm</b></div>`, ev)); r.addEventListener("mouseleave", ocultarTip); });
  }

  window.Charts = {lineas, barras, hbarras, donut, spark, mapa, xy, vista3d, seccion, PAL, fmt, esc};
})();
