/* ======================================================================
   Regenradar voor elk land: een kaart rond uw woonplaats met de regen van
   de afgelopen twee uur, als filmpje. Radar: RainViewer. Kaart: CARTO/OSM.
   ====================================================================== */
const RADAR_KLEUR = 2;          /* RainViewer "Universal Blue" (het enige gratis kleurenschema) */
function radarTegel(lat, lon, z){
  const n = 2 ** z, x = (lon + 180) / 360 * n;
  const r = lat * Math.PI / 180, y = (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n;
  return [x, y];
}
async function radarTonen(doel){
  const el = typeof doel === "string" ? $(doel) : doel; if (!el) return;
  el.innerHTML = `<div class="radarkaart laden"><p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>De regenradar wordt geladen…</p></div>`;
  let d;
  try { d = await api("/api/radar"); } catch(e){
    el.innerHTML = `<div class="radarkaart leeg"><p>De regenradar is nu niet beschikbaar. Probeer het later nog eens.</p></div>`; return;
  }
  if (!d.beelden || !d.beelden.length){ el.innerHTML = `<div class="radarkaart leeg"><p>Er zijn nu geen radarbeelden.</p></div>`; return; }
  const z = d.zoom, B = 640, H = 480;                                  /* vaste kaartmaat, schaalt mee met CSS */
  const [cx, cy] = radarTegel(d.lat, d.lon, z);
  const px = cx * 256, py = cy * 256;
  const x0 = Math.floor((px - B / 2) / 256), x1 = Math.floor((px + B / 2) / 256);
  const y0 = Math.floor((py - H / 2) / 256), y1 = Math.floor((py + H / 2) / 256);
  const donker = document.documentElement.classList.contains("donker") || document.body.classList.contains("donker");
  const tegels = laag => { let s = ""; for (let tx = x0; tx <= x1; tx++) for (let ty = y0; ty <= y1; ty++){
      const l = Math.round(tx * 256 - px + B / 2), t = Math.round(ty * 256 - py + H / 2);
      s += `<img alt="" draggable="false" style="left:${l / B * 100}%;top:${t / H * 100}%" src="${laag(tx, ty)}">`; } return s; };
  const kaart = tegels((tx, ty) => `https://basemaps.cartocdn.com/${donker ? "dark_all" : "rastertiles/voyager"}/${z}/${tx}/${ty}.png`);
  const lagen = d.beelden.map((b, i) => `<div class="radarlaag" data-i="${i}"${i === d.beelden.length - 1 ? "" : " hidden"}>${tegels((tx, ty) => `${d.host}${b.pad}/256/${z}/${tx}/${ty}/${RADAR_KLEUR}/1_1.png`)}</div>`).join("");
  el.innerHTML = `<div class="radarkaart" style="--b:${B};--h:${H}">
      <div class="radarvlak">${kaart}${lagen}${d.eigen_plek ? `<span class="radarpunt" title="${esc(S.start.woonplaats || "")}"></span>` : ""}</div>
      <div class="radarbalk">
        <button class="knop klein" type="button" id="radarspeel">${ic("pauze")} <span>Pauze</span></button>
        <input type="range" id="radarschuif" min="0" max="${d.beelden.length - 1}" value="${d.beelden.length - 1}" aria-label="Tijdstip">
        <b id="radartijd">${esc(d.beelden[d.beelden.length - 1].tijd)}</b>
      </div>
      <p class="bron notrans">Radar: <a href="#" id="radarbron">RainViewer</a> · © OpenStreetMap, © CARTO</p></div>`;
  const R = {i: d.beelden.length - 1, speelt: true};
  const toon = i => {
    R.i = i;
    el.querySelectorAll(".radarlaag").forEach(l => { l.hidden = +l.dataset.i !== i; });
    $("#radartijd").textContent = d.beelden[i].tijd + (i === d.beelden.length - 1 ? " ·  " + t("Nu") : "");
    $("#radarschuif").value = i;
  };
  toon(R.i);
  clearInterval(S.radarTimer);
  let pauze = 0;
  S.radarTimer = setInterval(() => {
    if (!document.body.contains(el)){ clearInterval(S.radarTimer); return; }
    if (!R.speelt) return;
    if (pauze > 0){ pauze--; return; }
    const n = (R.i + 1) % d.beelden.length;
    toon(n); if (n === d.beelden.length - 1) pauze = 3;
  }, 700);
  $("#radarspeel").onclick = () => {
    R.speelt = !R.speelt;
    $("#radarspeel").innerHTML = R.speelt ? `${ic("pauze")} <span>${esc(t("Pauze"))}</span>` : `${ic("play")} <span>${esc(t("Afspelen"))}</span>`;
  };
  $("#radarschuif").oninput = e => { R.speelt = false; $("#radarspeel").innerHTML = `${ic("play")} <span>${esc(t("Afspelen"))}</span>`; toon(+e.target.value); };
  $("#radarbron").onclick = e => { e.preventDefault(); api("/api/open", {url:"https://www.rainviewer.com"}).catch(() => {}); };
}
