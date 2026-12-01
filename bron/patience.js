/* ======================================================================
   Patience (Klondike): grote kaarten, klikken is genoeg
   Klik op een kaart en hij gaat vanzelf naar een goede plek.
   Klik nog eens op dezelfde kaart om hem naar een andere plek te zetten.
   ====================================================================== */
const PT_KLEUREN = [{s:"♥", rood:true}, {s:"♦", rood:true}, {s:"♣", rood:false}, {s:"♠", rood:false}];
const PT_RANG = ["", "A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "B", "V", "H"];
const ptRang = r => ((window.I18N_RANG || {})[r]) || PT_RANG[r];
const ptKaart = (k, open) => ({k, open});              /* k: 0..51 → kleur = k % 4, rang = (k >> 2) + 1 */
const ptKl = c => c.k % 4, ptR = c => (c.k >> 2) + 1, ptRood = c => PT_KLEUREN[ptKl(c)].rood;

function ptNieuw(){
  const stapel = [...Array(52).keys()];
  for (let i = 51; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [stapel[i], stapel[j]] = [stapel[j], stapel[i]]; }
  const kolommen = [...Array(7)].map((_, k) => stapel.splice(0, k + 1).map((c, i) => ptKaart(c, i === k)));
  return {pot: stapel.map(c => ptKaart(c, false)), afleg: [], basis: [[], [], [], []], kolommen, zetten: 0, begin: Date.now(), tijd: 0};
}
const ptKopie = st => JSON.parse(JSON.stringify(st));
const ptTop = l => l[l.length - 1];

/* Mag kaart c op de basis (aas tot heer, zelfde kleur)? */
function ptNaarBasis(st, c){
  if (ptR(c) === 1) return st.basis.findIndex(l => !l.length);
  return st.basis.findIndex(l => l.length && ptKl(ptTop(l)) === ptKl(c) && ptR(ptTop(l)) === ptR(c) - 1);
}
/* Mag een reeks die met kaart c begint op kolom k? */
function ptOpKolom(st, c, k){
  const l = st.kolommen[k];
  if (!l.length) return ptR(c) === 13;
  const t = ptTop(l);
  return t.open && ptRood(t) !== ptRood(c) && ptR(t) === ptR(c) + 1;
}
/* Alle plekken waar de kaart (en wat erop ligt) heen kan */
function ptDoelen(st, bron){
  const c = ptKaartBij(st, bron); if (!c || !c.open) return [];
  const doelen = [];
  const enkel = bron.soort !== "kolom" || bron.i === st.kolommen[bron.k].length - 1;
  if (enkel && bron.soort !== "basis"){ const b = ptNaarBasis(st, c); if (b >= 0) doelen.push({soort:"basis", k:b}); }
  for (let k = 0; k < 7; k++){
    if (bron.soort === "kolom" && bron.k === k) continue;
    if (!ptOpKolom(st, c, k)) continue;
    /* een heer die al onderaan een kolom ligt, hoeft niet naar een andere lege kolom */
    if (!st.kolommen[k].length && bron.soort === "kolom" && bron.i === 0) continue;
    doelen.push({soort:"kolom", k});
  }
  /* liefst eerst naar een kolom met kaarten, pas daarna naar een lege */
  doelen.sort((a, b) => (a.soort === "basis" ? -2 : st.kolommen[a.k].length ? -1 : 0) - (b.soort === "basis" ? -2 : st.kolommen[b.k].length ? -1 : 0));
  return doelen;
}
function ptKaartBij(st, bron){
  if (bron.soort === "afleg") return ptTop(st.afleg);
  if (bron.soort === "basis") return ptTop(st.basis[bron.k]);
  return st.kolommen[bron.k][bron.i];
}
function ptVerplaats(st, bron, doel){
  let kaarten;
  if (bron.soort === "afleg") kaarten = [st.afleg.pop()];
  else if (bron.soort === "basis") kaarten = [st.basis[bron.k].pop()];
  else kaarten = st.kolommen[bron.k].splice(bron.i);
  (doel.soort === "basis" ? st.basis[doel.k] : st.kolommen[doel.k]).push(...kaarten);
  if (bron.soort === "kolom"){ const l = st.kolommen[bron.k]; if (l.length && !ptTop(l).open){ ptTop(l).open = true; } }
  st.zetten++;
}
function ptPak(st){
  if (st.pot.length){ const c = st.pot.pop(); c.open = true; st.afleg.push(c); }
  else { st.pot = st.afleg.reverse().map(c => ({...c, open:false})); st.afleg = []; }
  st.zetten++;
}
const ptGewonnen = st => st.basis.every(l => l.length === 13);
const ptAllesOpen = st => !st.pot.length && !st.afleg.length && st.kolommen.every(l => l.every(c => c.open));

/* Een tip: eerst naar de basis, dan iets dat een dichte kaart vrijmaakt, dan de aflegstapel, dan een kaart pakken */
function ptZoekTip(st){
  const bronnen = [];
  st.kolommen.forEach((l, k) => l.forEach((c, i) => { if (c.open) bronnen.push({soort:"kolom", k, i}); }));
  if (st.afleg.length) bronnen.push({soort:"afleg"});
  let best = null, bs = -1;
  for (const b of bronnen){
    for (const d of ptDoelen(st, b)){
      let s = 0;
      if (d.soort === "basis") s = 50;
      else if (b.soort === "kolom" && b.i > 0 && !st.kolommen[b.k][b.i - 1].open) s = 40;
      else if (b.soort === "afleg") s = 30;
      else if (b.soort === "kolom" && b.i === 0 && st.kolommen[d.k].length) s = 0;
      else if (b.soort === "kolom" && b.i === 0) s = 0;
      else continue;
      if (s > bs){ bs = s; best = {bron:b, doel:d}; }
    }
  }
  if (best && bs > 0) return best;
  if (st.pot.length || st.afleg.length) return {pak:true};
  return null;
}

/* ---------------- Menu en volledig scherm ---------------- */
VIEWS.patience = async v => {
  zetKop("Patience", "Het bekende kaartspel. Leg alle kaarten op volgorde op de vier stapels, van aas tot heer.",
    [{t:"Spelregels", ic:"hulp", f:ptRegels}]);
  if (!S.pt){
    try { const d = await api("/api/spelbewaar?soort=patience"); if (d.spel && d.spel.kolommen) S.pt = {st:d.spel, terug:[]}; } catch(e){}
    if (S.view !== v) return;
  }
  const lopend = S.pt && !ptGewonnen(S.pt.st) && S.pt.st.zetten > 0;
  inhoud(`<div class="spelmenu" style="--c:#2F7D4F">
    <div class="smkop"><span class="smicoon">${ic("kaarten")}</span><div><h2>Patience</h2><p>Het spel opent over het hele scherm, met grote kaarten.</p></div></div>
    <ul class="ptuitleg">
      <li>${ic("vink")} Klik op een kaart: hij gaat vanzelf naar een goede plek.</li>
      <li>${ic("vink")} Klik nog eens op dezelfde kaart om hem ergens anders neer te leggen.</li>
      <li>${ic("vink")} Vast? Klik op ‘Tip’, of zet een zet terug.</li>
    </ul>
    <div class="smstart">${lopend ? `<button class="knop groot" type="button" id="ptverder">${ic("play")} Verder met het vorige spel</button>` : ""}
      <button class="knop hoofd groot smbegin" type="button" id="ptbegin">${ic("play")} ${lopend ? "Nieuw spel" : "Begin"}</button></div>
  </div>`);
  $("#ptbegin").onclick = () => { S.pt = {st:ptNieuw(), terug:[]}; ptOpenen(); ptOpslaan(); };
  if ($("#ptverder")) $("#ptverder").onclick = ptOpenen;
};
function ptOpenen(){
  stopSpraak(); stopRadio();
  let el = $("#spelvol");
  if (!el){ el = document.createElement("div"); el.id = "spelvol"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); document.body.appendChild(el); }
  document.body.classList.add("spelvol-aan");
  if (!S.volledig){ S.spelZetteVol = true; volledigScherm(false, true); }
  S.ptVol = true; S.pt.cyclus = null; S.pt.st.begin = Date.now();
  ptTeken();
  clearInterval(S.ptKlok); S.ptKlok = setInterval(ptTijd, 1000);
  [80, 400].forEach(ms => setTimeout(() => ptTeken(), ms));
}
function ptSluiten(){
  if (!S.ptVol) return;
  S.ptVol = false; clearInterval(S.ptKlok); ptOpslaan();
  const el = $("#spelvol"); if (el) el.remove();
  document.body.classList.remove("spelvol-aan");
  if (S.spelZetteVol){ S.spelZetteVol = false; if (S.volledig) volledigScherm(false, true); }
  if (S.view && S.view.soort === "patience") VIEWS.patience(S.view);
}
function ptTijd(){
  const el = $("#pttijd"); if (!el || !S.pt || !S.ptVol) return;
  const s = Math.floor((S.pt.st.tijd + (ptGewonnen(S.pt.st) ? 0 : Date.now() - S.pt.st.begin)) / 1000);
  el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function ptKaartHTML(c, attrs, extra){
  if (!c.open) return `<div class="ptkaart dicht" ${attrs || ""}></div>`;
  const kl = PT_KLEUREN[ptKl(c)], r = ptR(c);
  return `<button type="button" class="ptkaart ${kl.rood ? "rood" : "zwart"} ${extra || ""}" ${attrs || ""} aria-label="${ptRang(r)} ${kl.s}">
    <span class="pthoek"><b>${ptRang(r)}</b><i>${kl.s}</i></span><span class="ptmidden">${r > 10 ? `<b>${ptRang(r)}</b>` : ""}${kl.s}</span></button>`;
}
function ptTeken(){
  const P = S.pt, st = P.st;
  const vol = $("#spelvol"); if (!vol || !S.ptVol) return;
  const maat = ptMaatBereken(st);
  const tip = P.tip || {};
  const isTip = b => tip.bron && tip.bron.soort === b.soort && tip.bron.k === b.k && (b.soort !== "kolom" || tip.bron.i === b.i);
  const isDoel = d => tip.doel && tip.doel.soort === d.soort && tip.doel.k === d.k;
  const basis = st.basis.map((l, k) => `<div class="ptplek ptbasis${isDoel({soort:"basis", k}) ? " pttipdoel" : ""}" data-doel="basis|${k}">
      ${l.length ? ptKaartHTML(ptTop(l), `data-bron="basis|${k}"`) : `<span class="ptleeg">A</span>`}</div>`).join("");
  const kolommen = st.kolommen.map((l, k) => `<div class="ptkolom${isDoel({soort:"kolom", k}) ? " pttipdoel" : ""}" data-doel="kolom|${k}" style="--n:${l.length};--sprong:${maat.sprong[k]}px">
      ${l.length ? l.map((c, i) => `<div class="ptlaag" style="--i:${i};--dicht:${l.slice(0, i).filter(x => !x.open).length}">${ptKaartHTML(c, c.open ? `data-bron="kolom|${k}|${i}"` : "", isTip({soort:"kolom", k, i}) ? "pttip" : "")}</div>`).join("")
        : `<span class="ptleeg">H</span>`}</div>`).join("");
  vol.innerHTML = `<div class="patience ptvol" style="--kw:${maat.kw}px">
    <div class="ptbalk">
      <span class="pttitel">${ic("kaarten")} <b>Patience</b></span>
      <span class="ptinfo">${ic("klok")} <b id="pttijd">0:00</b></span>
      <span class="ptinfo">${st.zetten} ${st.zetten === 1 ? "zet" : "zetten"}</span>
      <span class="ptruimte"></span>
      <button class="knop" type="button" id="ptterug" ${P.terug.length ? "" : "disabled"}>${ic("vorig")} Zet terug</button>
      <button class="knop" type="button" id="pttip">${ic("lamp")} Tip</button>
      ${ptAllesOpen(st) && !ptGewonnen(st) ? `<button class="knop hoofd" type="button" id="ptauto">${ic("verder")} Automatisch afmaken</button>` : ""}
      <button class="knop" type="button" id="ptnieuw">${ic("vernieuw")} Nieuw spel</button>
      <button class="knop spstop" type="button" id="ptstop">${ic("kruis")} Stoppen</button>
    </div>
    <div class="pttafel">
      <div class="ptboven">
        <button type="button" class="ptplek ptpot${tip.pak ? " pttipdoel" : ""}" id="ptpot" aria-label="${st.pot.length ? `Stapel: klik om een kaart om te draaien (nog ${st.pot.length})` : "Stapel leeg: klik om opnieuw te beginnen"}">
          ${st.pot.length ? `<div class="ptkaart dicht"></div><span class="pttel">${st.pot.length}</span>` : `<span class="ptleeg">${ic("vernieuw")}</span>`}</button>
        <div class="ptplek ptafleg">${st.afleg.length ? ptKaartHTML(ptTop(st.afleg), `data-bron="afleg"`, isTip({soort:"afleg"}) ? "pttip" : "") : ""}</div>
        <span class="ptgat"></span>
        ${basis}
      </div>
      <div class="ptkolommen">${kolommen}</div>
    </div>
  </div>`;
  ptTijd();
  $("#ptstop").onclick = ptSluiten;
  $("#ptpot").onclick = () => { ptBewaarTerug(); ptPak(P.st); P.tip = null; P.cyclus = null; GELUID.speel("tik"); ptNaZet(); };
  $$("[data-bron]").forEach(el => el.onclick = e => { e.stopPropagation(); ptKlik(el.dataset.bron); });
  $("#ptterug").onclick = () => { if (!P.terug.length) return; P.st = P.terug.pop(); P.tip = null; P.cyclus = null; GELUID.speel("tik"); ptTeken(); ptOpslaan(); };
  $("#pttip").onclick = () => {
    const t = ptZoekTip(P.st);
    P.tip = t; ptTeken();
    toast(!t ? "Er is geen zet meer mogelijk. Begin een nieuw spel." : t.pak ? "Klik op de stapel linksboven voor een nieuwe kaart." : "De gele rand laat zien welke kaart u kunt verplaatsen, en waarheen.");
    setTimeout(() => { if (S.pt === P && P.tip === t){ P.tip = null; ptTeken(); } }, 4000);
  };
  $("#ptnieuw").onclick = () => {
    if (P.st.zetten > 0 && !ptGewonnen(P.st)) dialoog("Nieuw spel beginnen?", "<p>Het huidige spel stopt dan.</p>", [{t:"Nee, verder spelen"}, {t:"Ja, nieuw spel", hoofd:true, f:ptNieuwSpel}]);
    else ptNieuwSpel();
  };
  if ($("#ptauto")) $("#ptauto").onclick = ptAutomatisch;
}
function ptNieuwSpel(){ S.pt = {st:ptNieuw(), terug:[]}; GELUID.speel("aan"); ptTeken(); ptOpslaan(); }
/* Kaartgrootte uit de schermmaat; lange kolommen schuiven de kaarten wat dichter op elkaar */
function ptMaatBereken(st){
  const breed = window.innerWidth - 48, hoog = window.innerHeight - 110;
  const kw = Math.max(50, Math.min(150, (breed - 6 * 14) / 7.3, hoog / 5.2));
  const kh = kw * 1.42, ruimte = hoog - kh * 1.25 - kw * .3 - kh;
  const sprong = st.kolommen.map(l => {
    const dicht = l.filter(c => !c.open).length, open = l.length - dicht;
    const vrij = ruimte - dicht * kw * .13;
    return Math.round(Math.max(kw * .16, Math.min(kw * .34, open > 1 ? vrij / (open - 1) : kw * .34)));
  });
  return {kw: Math.round(kw), sprong};
}
window.addEventListener("resize", () => { if (S.ptVol) ptTeken(); });
function ptBewaarTerug(){ const P = S.pt; P.terug.push(ptKopie(P.st)); if (P.terug.length > 200) P.terug.shift(); }
function ptKlik(sleutel){
  const P = S.pt, [soort, a, b] = sleutel.split("|");
  const bron = soort === "afleg" ? {soort} : soort === "basis" ? {soort, k:+a} : {soort, k:+a, i:+b};
  const doelen = ptDoelen(P.st, bron);
  if (!doelen.length){ GELUID.speel("fout"); toast("Deze kaart kan nu nergens heen."); P.cyclus = null; return; }
  /* zelfde kaart nog eens: naar de volgende mogelijke plek */
  let n = 0;
  if (P.cyclus && P.cyclus.sleutel === sleutel && P.cyclus.zetten === P.st.zetten - 1){
    const vorige = P.terug.pop(); P.st = vorige;
    n = (P.cyclus.n + 1) % ptDoelen(P.st, bron).length;
  }
  const lijst = ptDoelen(P.st, bron), doel = lijst[n];
  ptBewaarTerug();
  ptVerplaats(P.st, bron, doel);
  P.cyclus = lijst.length > 1 ? {sleutel: ptSleutelNa(P.st, doel, bron), n, zetten: P.st.zetten} : null;
  P.tip = null;
  GELUID.speel(doel.soort === "basis" ? "aan" : "tik");
  ptNaZet();
}
/* Waar de verplaatste kaart nu ligt, zodat nog een klik hem verder zet */
function ptSleutelNa(st, doel, bron){
  if (doel.soort === "basis") return `basis|${doel.k}`;
  const l = st.kolommen[doel.k];
  const aantal = bron.soort === "kolom" ? (S.pt.terug.length ? ptKopieLengte(bron) : 1) : 1;
  return `kolom|${doel.k}|${l.length - aantal}`;
}
function ptKopieLengte(bron){ const vorige = S.pt.terug[S.pt.terug.length - 1]; return vorige.kolommen[bron.k].length - bron.i; }
function ptNaZet(){
  const P = S.pt;
  ptTeken(); ptOpslaan();
  if (ptGewonnen(P.st)) ptKlaar();
}
function ptOpslaan(){
  clearTimeout(S.ptOpslaanTimer);
  S.ptOpslaanTimer = setTimeout(() => {
    const st = S.pt && S.pt.st; if (!st) return;
    const bewaar = ptGewonnen(st) ? null : {...st, tijd: st.tijd + (Date.now() - st.begin), begin: Date.now()};
    if (bewaar){ st.tijd = bewaar.tijd; st.begin = bewaar.begin; }
    api("/api/spelbewaar", {soort:"patience", spel:bewaar}).catch(() => {});
  }, 500);
}
async function ptAutomatisch(){
  const P = S.pt;
  while (!ptGewonnen(P.st)){
    let gezet = false;
    for (let k = 0; k < 7 && !gezet; k++){
      const l = P.st.kolommen[k]; if (!l.length) continue;
      const bron = {soort:"kolom", k, i:l.length - 1};
      const b = ptNaarBasis(P.st, ptTop(l));
      if (b >= 0){ ptBewaarTerug(); ptVerplaats(P.st, bron, {soort:"basis", k:b}); gezet = true; }
    }
    if (!gezet) break;
    GELUID.speel("tik"); ptTeken();
    await wacht(140);
    if (S.pt !== P || !S.ptVol) return;
  }
  ptNaZet();
}
function ptKlaar(){
  const st = S.pt.st, s = Math.floor((st.tijd + Date.now() - st.begin) / 1000);
  st.tijd += Date.now() - st.begin; st.begin = Date.now();
  GELUID.speel("klaar");
  api("/api/spelbewaar", {soort:"patience", spel:null}).catch(() => {});
  api("/api/spellog", {soort:"patience", uitslag:"w"}).catch(() => {});
  $(".pttafel") && $(".pttafel").classList.add("ptfeest");
  dialoog("Gewonnen!", `<p>Alle kaarten liggen op hun plek. Knap gedaan!</p><p>U deed er ${Math.floor(s / 60)} minuten en ${s % 60} seconden over, in ${st.zetten} zetten.</p>`,
    [{t:"Bekijken"}, {t:"Nog een keer", hoofd:true, f:ptNieuwSpel}]);
}
function ptRegels(){
  dialoog("Spelregels van patience", `<ul class="regels">
    <li>Het doel: leg alle kaarten op de vier stapels rechtsboven. Per kleur (♥ ♦ ♣ ♠), van aas tot heer.</li>
    <li>In de zeven kolommen legt u kaarten aflopend neer, steeds om en om rood en zwart. Bijvoorbeeld: een rode 7 op een zwarte 8.</li>
    <li>U mag ook een hele rij open kaarten tegelijk verplaatsen.</li>
    <li>Op een lege kolom mag alleen een heer (H).</li>
    <li>Kunt u niets meer? Klik dan op de stapel linksboven voor een nieuwe kaart. Is de stapel op, klik dan nog eens om opnieuw te beginnen.</li>
    <li>Een dichte kaart draait vanzelf om zodra hij vrij ligt.</li></ul>`, [{t:"Begrepen", hoofd:true}]);
}
