/* ======================================================================
   Extra's: voorlezen, radio, Teletekst, puzzels, ochtendoverzicht, delen
   ====================================================================== */

/* ---------------- Voorlezen (ook voor de radio-modus) ---------------- */
let stemmen = [];
function laadStemmen(){ if (window.speechSynthesis) stemmen = speechSynthesis.getVoices(); }
if (window.speechSynthesis){ laadStemmen(); speechSynthesis.onvoiceschanged = laadStemmen; }
function nlStem(){ const nl = stemmen.filter(s => /^nl/i.test(s.lang)); return nl.find(s => /natural|online/i.test(s.name)) || nl[0]; }
const RM = {aan:false, pauze:false, items:[], i:0, bron:"algemeen"};

const spraakAudio = new Audio();
function delenVan(tekst){
  const alineas = String(tekst).split(/\n\s*\n/).map(a => a.replace(/\s+/g, " ").trim()).filter(Boolean);
  const uit = []; let buf = "";
  for (const a of alineas){
    const stukken = a.length > 650 ? (a.match(/[^.!?]+[.!?]*/g) || [a]) : [a];
    for (const s of stukken){ if ((buf + " " + s).length > 650 && buf){ uit.push(buf); buf = ""; } buf = buf ? buf + " " + s : s.trim(); }
    if (buf.length > 220){ uit.push(buf); buf = ""; }
  }
  if (buf) uit.push(buf);
  return uit.length ? uit : [String(tekst)];
}
/* Leest een tekst voor. Eerst met een natuurlijke stem (via het programma), anders met de stem van de computer. */
function spreek(tekst, klaar, opties){
  if (typeof tSpraak === "function") tekst = tSpraak(tekst);
  S.spraakId = (S.spraakId || 0) + 1; const mijn = S.spraakId;
  stilLokaal();
  opties = opties || {};
  /* Een lijst met stukken (bijv. titel + alinea's) houdt bij welk stuk wordt voorgelezen, voor het meescrollen */
  const lijst = Array.isArray(tekst) ? tekst.flatMap((p, idx) => delenVan(p).map(x => ({x, idx}))) : delenVan(tekst).map(x => ({x, idx:-1}));
  const delen = lijst.map(d => d.x); let i = 0;
  const haal = k => api("/api/spraak", {tekst: delen[k], stem: opties.stem, snelheid: opties.snelheid}).catch(() => ({soort:"tekst", tekst: delen[k]}));
  let volgende = haal(0), binnen = false;
  volgende.then(() => { binnen = true; });
  const verder = async () => {
    if (S.spraakId !== mijn) return;
    if (i >= delen.length){ S.spraakDeel = null; if (klaar) klaar(); return; }
    S.spraakDeel = {i, n: delen.length, laden: !binnen};
    if (!binnen) werkBalkenBij();
    const r = await volgende;
    if (S.spraakId !== mijn) return;
    S.spraakDeel = {i: i + 1, n: delen.length, laden: false}; werkBalkenBij();
    if (opties.bijDeel) opties.bijDeel(lijst[i].idx);
    i++; if (i < delen.length){ binnen = false; volgende = haal(i); volgende.then(() => { binnen = true; }); }
    if (r.soort === "audio"){
      S.spraak = "audio";
      spraakAudio.src = r.url;
      spraakAudio.onended = verder;
      spraakAudio.onerror = () => { if (S.spraakId === mijn) lokaalSpreken(r.tekst, verder, mijn); };
      spraakAudio.play().catch(() => { if (S.spraakId === mijn) lokaalSpreken(r.tekst, verder, mijn); });
    } else lokaalSpreken(r.tekst, verder, mijn);
  };
  verder();
}
function lokaalSpreken(tekst, klaar, mijn){
  const af = () => { if (S.spraakId === mijn) klaar(); };
  const snel = {langzaam:.85, normaal:.95, snel:1.15}[S.start.inst.voorleessnelheid] || .95;
  const stem = window.speechSynthesis && nlStem();
  if (stem){
    S.spraak = "browser";
    const zinnen = tekst.match(/[^.!?]+[.!?]*/g) || [tekst];
    zinnen.forEach((z, k) => { const u = new SpeechSynthesisUtterance(z); u.voice = stem; u.lang = stem.lang; u.rate = snel;
      if (k === zinnen.length - 1) u.onend = af;
      speechSynthesis.speak(u); });
  } else {
    S.spraak = "server";
    api("/api/voorlezen", {tekst}).then(r => {
      if (S.spraakId !== mijn) return;
      if (!r.ok){ S.spraak = null; RM.aan = false; S.voorlezen = false; werkBalkenBij(); toast("Voorlezen is op deze computer helaas niet beschikbaar"); return; }
      S.spraakTimer = setInterval(async () => {
        if (S.spraakId !== mijn){ clearInterval(S.spraakTimer); return; }
        const s = await api("/api/spraakstatus").catch(() => ({bezig:false}));
        if (!s.bezig && S.spraakId === mijn){ clearInterval(S.spraakTimer); af(); }
      }, 1000);
    }).catch(() => {});
  }
}
function stilLokaal(){
  if (window.speechSynthesis) speechSynthesis.cancel();
  spraakAudio.onended = null; spraakAudio.onerror = null; spraakAudio.pause();
  clearInterval(S.spraakTimer);
  if (S.spraak === "server") api("/api/stop", {}).catch(() => {});
  S.spraak = null;
}
function stilte(){ S.spraakId = (S.spraakId || 0) + 1; stilLokaal(); }
function leesVoor(tekst, opties){
  stopRadio(); RM.aan = false; S.voorlezen = true; werkBalkenBij();
  spreek(tekst, () => { S.voorlezen = false; S.spraak = null; werkBalkenBij(); markeerAlinea(-1); }, opties);
}
/* Laat de alinea oplichten die wordt voorgelezen, en scrolt mee */
function markeerAlinea(idx){
  $$(".arttekst .leest, .arttitel.leest").forEach(e => e.classList.remove("leest"));
  if (idx < 0 || S.start.inst.meescrollen === false) return;
  const el = idx === 0 ? $(".arttitel") : $$("#arttekst p")[idx - 1];
  if (!el) return;
  el.classList.add("leest");
  el.scrollIntoView({block:"center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
}
function stopSpraak(){ S.spraakDeel = null; stilte(); RM.aan = false; S.voorlezen = false; werkBalkenBij(); markeerAlinea(-1); }

/* ---------------- Radio-modus: het nieuws achter elkaar voorgelezen ---------------- */
async function startRadiomodus(bron){
  stopRadio(); stopSpraak();
  toast("Het nieuws wordt klaargezet…");
  let items = [];
  try { items = bron === "aanbevolen" ? (await api("/api/aanbevolen")).items : (await api("/api/rubriek?id=" + encodeURIComponent(bron))).items; }
  catch(e){ toast("Het nieuws kon niet worden opgehaald"); return; }
  if (!items || !items.length){ toast("Er zijn nu geen berichten om voor te lezen"); return; }
  Object.assign(RM, {aan:true, pauze:false, items:items.slice(0, 15), i:0, bron});
  rmSpreek();
}
function rmSpreek(){
  if (!RM.aan) return;
  if (RM.i >= RM.items.length){ RM.aan = false; werkBalkenBij(); toast("Dat was het nieuws."); return; }
  RM.pauze = false; werkBalkenBij();
  const it = RM.items[RM.i];
  const tekst = (RM.i === 0 ? "Hier is het nieuws. " : "") + `Bericht ${RM.i + 1}. ${it.titel}. ${it.samenvatting || ""}`;
  spreek(tekst, () => { if (RM.aan && !RM.pauze){ RM.i++; setTimeout(rmSpreek, 700); } });
}
function rmStap(n){ RM.i = Math.max(0, Math.min(RM.items.length - 1, RM.i + n)); rmSpreek(); }
function rmPauze(){ if (RM.pauze) rmSpreek(); else { RM.pauze = true; stilte(); werkBalkenBij(); } }

/* ---------------- Live radio ---------------- */
const speler = new Audio(); speler.preload = "none";
function volume(stap){ S.volume = Math.max(.1, Math.min(1, (S.volume ?? .8) + stap)); speler.volume = S.volume; toast(`Volume ${Math.round(S.volume * 100)}%`); }

/* De balk onderin: wat er nu te horen is */
function werkBalkenBij(){
  const b = $("#spraakbalk"); if (!b) return;
  let h = "";
  if (RM.aan){
    h = `<span>${ic("luid")} Bericht ${RM.i + 1} van ${RM.items.length}</span>
      <button class="knop" type="button" data-rm="-1" aria-label="Vorig bericht">${ic("vorige")}</button>
      <button class="knop" type="button" data-rm="p">${ic(RM.pauze ? "play" : "pauze")} ${RM.pauze ? "Verder" : "Pauze"}</button>
      <button class="knop" type="button" data-rm="1" aria-label="Volgend bericht">${ic("volgende")}</button>
      <button class="knop" type="button" data-rm="lees">Lees dit bericht</button>
      <button class="knop" type="button" data-rm="stop">${ic("stop")} Stoppen</button>`;
  } else if (S.voorlezen){
    const dl = S.spraakDeel;
    h = dl && dl.laden ? `<span class="sb-laden"><i class="draai" aria-hidden="true"></i>${dl.i === 0 ? "Even geduld, de stem wordt klaargemaakt…" : "Het volgende stuk wordt klaargemaakt…"}</span>`
                       : `<span>${ic("luid")} Bezig met voorlezen${dl && dl.n > 1 ? ` (deel ${Math.min(dl.i, dl.n)} van ${dl.n})` : ""}</span>`;
    h += `<button class="knop" type="button" data-rm="stop">${ic("stop")} Stoppen</button>`;
  } else if (S.radio){
    h = S.radioLaden ? `<span class="sb-laden"><i class="draai" aria-hidden="true"></i>Verbinden met ${esc(S.radio.naam)}…</span>` : `<span>${ic("radio")} Nu aan: ${esc(S.radio.naam)}</span>`;
    h += `<button class="knop" type="button" data-rm="zachter">Zachter</button>
      <button class="knop" type="button" data-rm="harder">Harder</button><button class="knop" type="button" data-rm="radiostop">${ic("stop")} Stoppen</button>`;
  }
  const dl = S.spraakDeel;
  if (h && (S.voorlezen || RM.aan) && dl) h += `<div class="sb-voortgang${dl.laden ? " laden" : ""}" aria-hidden="true"><i style="width:${Math.round(100 * dl.i / dl.n)}%"></i></div>`;
  b.innerHTML = h; b.hidden = !h;
}
document.addEventListener("click", e => {
  const k = e.target.closest("[data-rm]"); if (!k) return;
  const a = k.dataset.rm;
  if (a === "stop") stopSpraak();
  else if (a === "p") rmPauze();
  else if (a === "lees"){ const it = RM.items[RM.i]; stopSpraak(); openArtikel(RM.items.indexOf(it), RM.items); }
  else if (a === "zachter") volume(-.15);
  else if (a === "harder") volume(.15);
  else if (a === "radiostop") stopRadio();
  else rmStap(+a);
});

/* ---------------- Teletekst ---------------- */
VIEWS.teletekst = v => {
  const L = S.start.land;
  if (!L.teletekst && L.teletekst_extern){
    zetKop("Teletekst", "De teletekst van de ARD opent in een eigen, groot venster.");
    inhoud(`<div class="tvtegels"><button class="tvtegel" type="button" data-kijk="${esc(L.teletekst_extern)}" style="--c:#1D4A87">
      <span class="tvnr">${ic("teletekst")}</span><span class="tvtekst"><b>ARD Text</b><span>Nieuws, sport, weer en tv-gids, net als op de televisie</span></span><span class="tvplay">${ic("play")} Openen</span></button></div>
      <p class="uitleg">Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app.</p>`);
    $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
    return;
  }
  if (!L.teletekst){ ga({soort:"home"}); return; }
  toonTeletekst(v, "Teletekst", v.p || S.ttLaatste || "101", "Typ een paginanummer met de cijfers, of klik op een nummer in de pagina.");
};
VIEWS.verkeer = v => toonTeletekst(v, "Files en verkeer", v.p || "730", "Bron: ANWB, via NOS Teletekst. Met ‘Volgend deel’ ziet u meer files.");
function toonTeletekst(v, titel, pagina, sub){
  zetKop(titel, sub, [{t:"Volledig scherm", ic:"vergroot", f:() => ttVolledig(true), hoofd:true},
                      {t:"Pagina voorlezen", ic:"luid", f:() => { const el = $("#ttscherm pre"); if (el) leesVoor(el.innerText.replace(/[^\S\n]+/g, " ")); }}]);
  const fav = [["101","Nieuws"],["102","Binnenland"],["103","Buitenland"],["601","Sport"],["702","Weer"],["730","Verkeer"]];
  inhoud(`<div class="ttwrap"><div class="ttscherm" id="ttscherm"><div class="laden" style="color:#bbb">Even geduld…</div></div>
    <div class="ttvolbalk" aria-label="Teletekst bediening">
      <span class="ttvolnr" id="ttnummer2" aria-live="polite">${esc(pagina)}</span>
      <button class="knop" type="button" id="ttvolvorige">${ic("vorig")} Vorige</button><button class="knop" type="button" id="ttvolvolgende">Volgende ${ic("verder")}</button>
      <span class="ttvolhint">Typ een paginanummer met de cijfertoetsen. Pijltjes: vorige en volgende pagina. Esc: terug.</span>
      <button class="knop hoofd" type="button" id="ttvoldicht">${ic("verklein")} Klein scherm</button>
    </div>
    <aside class="afstand" aria-label="Afstandsbediening">
      <div class="ttnummer" id="ttnummer" aria-live="polite">${esc(pagina)}</div>
      <div class="toetsen">${[1,2,3,4,5,6,7,8,9].map(n => `<button type="button" data-cijfer="${n}">${n}</button>`).join("")}
        <button type="button" data-cijfer="wis" aria-label="Wissen">${ic("kruis")}</button><button type="button" data-cijfer="0">0</button><button type="button" data-cijfer="ok" class="ok">OK</button></div>
      <div class="ttnav"><button class="knop" type="button" id="ttvorige">${ic("vorig")} Vorige</button><button class="knop" type="button" id="ttvolgende">Volgende ${ic("verder")}</button></div>
      <div class="ttnav" id="ttsubnav" hidden><button class="knop klein" type="button" id="ttsubvorige">${ic("vorig")} Vorig deel</button><button class="knop klein" type="button" id="ttsubvolgende">Volgend deel ${ic("verder")}</button></div>
      <div class="ttsnel" id="ttsnel"></div>
      <div class="ttfav">${fav.map(([p, n]) => `<button class="knop klein" type="button" data-ttp="${p}"><b>${p}</b> ${n}</button>`).join("")}</div>
    </aside></div>`);
  S.ttInvoer = "";
  $("#ttvoldicht").onclick = () => ttVolledig(false);
  $("#ttvolvorige").onclick = () => $("#ttvorige").click();
  $("#ttvolvolgende").onclick = () => $("#ttvolgende").click();
  $$("[data-cijfer]").forEach(b => b.onclick = () => ttToets(b.dataset.cijfer, v));
  $$("[data-ttp]").forEach(b => b.onclick = () => laadTT(b.dataset.ttp, v));
  $("#ttscherm").addEventListener("click", e => { const a = e.target.closest("[data-tt]"); if (a) laadTT(a.dataset.tt, v); });
  return laadTT(pagina, v);
}
function ttToets(t, v){
  if (t === "wis"){ S.ttInvoer = S.ttInvoer.slice(0, -1); }
  else if (t === "ok"){ if (S.ttInvoer.length === 3) laadTT(S.ttInvoer, v); return; }
  else if (S.ttInvoer.length < 3) S.ttInvoer += t;
  ttNummer((S.ttInvoer + "___").slice(0, 3));
  if (S.ttInvoer.length === 3){ const p = S.ttInvoer; setTimeout(() => laadTT(p, v), 250); }
}
async function laadTT(p, v){
  S.ttInvoer = "";
  ttNummer(p);
  let d;
  try { d = await api("/api/teletekst?p=" + encodeURIComponent(p)); }
  catch(e){ if (S.view === v && $("#ttscherm")) $("#ttscherm").innerHTML = `<pre class="tt"><span class="red">Pagina ${esc(p)} is niet beschikbaar.</span>\n\nKies een ander nummer.</pre>`; ttPas(); return; }
  if (S.view !== v || !$("#ttscherm")) return;
  v.p = p; if (v.soort === "teletekst") S.ttLaatste = p;
  $("#ttscherm").innerHTML = `<pre class="tt">${d.inhoud}</pre>`;
  const zet = (id, doel) => { const b = $(id); b.disabled = !doel; b.onclick = () => doel && laadTT(doel, v); };
  zet("#ttvorige", d.vorige); zet("#ttvolgende", d.volgende);
  if ($("#ttvolvorige")){ $("#ttvolvorige").disabled = !d.vorige; $("#ttvolvolgende").disabled = !d.volgende; }
  $("#ttsubnav").hidden = !d.vorigesub && !d.volgendesub;
  zet("#ttsubvorige", d.vorigesub); zet("#ttsubvolgende", d.volgendesub);
  const kleuren = ["rood", "groen", "geel", "blauw"];
  $("#ttsnel").innerHTML = d.snel.map((s, i) => `<button type="button" class="ttkleur ${kleuren[i]}" data-ttp="${esc(s.pagina)}">${esc(s.titel || s.pagina)}</button>`).join("");
  $$("#ttsnel [data-ttp]").forEach(b => b.onclick = () => laadTT(b.dataset.ttp, v));
  ttPas();
}
function ttPas(){
  const s = $("#ttscherm"), pre = $("#ttscherm pre"); if (!s || !pre) return;
  const breedte = s.clientWidth - 40;
  if (document.body.classList.contains("ttvol")){
    const regels = Math.max(24, pre.textContent.split("\n").length), hoogte = s.clientHeight - 40;
    pre.style.fontSize = Math.max(14, Math.min(breedte / (40 * 0.62), hoogte / (regels * 1.22))) + "px";
  } else pre.style.fontSize = Math.max(14, Math.min(36, breedte / (40 * 0.62))) + "px";
}
function ttNummer(t){ ["#ttnummer", "#ttnummer2"].forEach(id => { const el = $(id); if (el) el.textContent = t; }); herstart($("#ttnummer2"), "pop"); }
/* Teletekst over het hele scherm, zoals op de televisie */
async function ttVolledig(aan){
  if (document.body.classList.contains("ttvol") === aan) return;
  document.body.classList.toggle("ttvol", aan);
  if (aan && !S.volledig){ S.ttZetteVol = true; await volledigScherm(false, true); }
  else if (!aan && S.ttZetteVol){ S.ttZetteVol = false; if (S.volledig) await volledigScherm(false, true); }
  [50, 300, 700].forEach(ms => setTimeout(ttPas, ms));
}
window.addEventListener("resize", ttPas);
document.addEventListener("keydown", e => {
  if (!["teletekst", "verkeer"].includes(S.view.soort) || e.target.matches("input,textarea")) return;
  if (/^[0-9]$/.test(e.key)) ttToets(e.key, S.view);
  else if (e.key === "Backspace") ttToets("wis", S.view);
  else if (e.key === "ArrowLeft" && $("#ttvorige") && !$("#ttvorige").disabled){ e.preventDefault(); $("#ttvorige").click(); }
  else if (e.key === "ArrowRight" && $("#ttvolgende") && !$("#ttvolgende").disabled){ e.preventDefault(); $("#ttvolgende").click(); }
  else if (e.key === "Escape" && document.body.classList.contains("ttvol")){ e.stopImmediatePropagation(); ttVolledig(false); }
  else if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.altKey) ttVolledig(!document.body.classList.contains("ttvol"));
});

/* ---------------- Waarschuwingen ---------------- */
function waarschuwingBanner(lijst){
  if (!lijst || !lijst.length) return "";
  return `<div class="waarschuwingen">${lijst.slice(0, 3).map(w => `<div class="wsch wsch-${esc(w.niveau)}" role="alert">${ic("waarschuwing")}<span class="notrans">${esc(w.tekst)}</span></div>`).join("")}</div>`;
}

/* ---------------- Dialoogvenster ---------------- */
function dialoog(titel, html, knoppen){
  const el = document.createElement("div"); el.className = "dialoogscherm";
  el.innerHTML = `<div class="dialoogkaart" role="dialog" aria-modal="true" aria-label="${esc(titel)}"><h2>${esc(titel)}</h2>${html}<div class="rij dialoogknoppen"></div></div>`;
  const rij = el.querySelector(".dialoogknoppen");
  const sluit = () => { document.removeEventListener("keydown", esc_, true);
    if (animatiesAan()){ el.classList.add("dicht"); setTimeout(() => el.remove(), 200); } else el.remove(); };
  const esc_ = e => { if (e.key === "Escape"){ e.stopPropagation(); sluit(); } };
  (knoppen || [{t:"Sluiten"}]).forEach(k => { const b = document.createElement("button"); b.type = "button"; b.className = "knop" + (k.hoofd ? " hoofd" : ""); b.innerHTML = (k.ic ? ic(k.ic) : "") + esc(k.t);
    b.onclick = async () => { if (k.f){ const r = await k.f(el); if (r === false) return; } sluit(); }; rij.appendChild(b); });
  el.addEventListener("click", e => { if (e.target === el) sluit(); });
  document.addEventListener("keydown", esc_, true);
  document.body.appendChild(el);
  setTimeout(() => { const f = el.querySelector("input,textarea,button.hoofd,button"); if (f) f.focus(); }, 30);
  return el;
}

/* ---------------- Delen per e-mail ---------------- */
function deelArtikel(it){
  dialoog("Artikel delen per e-mail", `<p>Uw e-mailprogramma wordt geopend met dit bericht erin. U kunt het daarna nog aanpassen voordat u het verstuurt.</p>
    <p style="font-weight:700;margin:.8rem 0 .3rem">${esc(it.titel)}</p>
    <label class="veldlabel" for="deelaan">Naar wie? (e-mailadres, mag leeg blijven)</label>
    <input class="veld" id="deelaan" type="email" style="width:100%" placeholder="bijvoorbeeld kleinkind@voorbeeld.nl">`,
    [{t:"Annuleren"}, {t:"E-mail openen", ic:"mail", hoofd:true, f: async el => {
      const r = await api("/api/mail", {id: it.id, aan: el.querySelector("#deelaan").value}).catch(() => ({ok:false}));
      toast(r.ok ? "Uw e-mailprogramma wordt geopend" : "Het e-mailprogramma kon niet worden geopend");
    }}]);
}

/* ---------------- Ochtendoverzicht ---------------- */
async function ochtendCheck(altijd){
  const d = await api("/api/ochtend" + (altijd ? "?altijd=1" : "")).catch(() => null);
  if (!d || !d.toon || $("#ochtend")) return;
  const el = document.createElement("div"); el.id = "ochtend"; el.className = "dialoogscherm";
  el.innerHTML = `<div class="dialoogkaart ochtendkaart" role="dialog" aria-modal="true" aria-labelledby="ochtendtitel">
    <p class="tijd" style="font-size:1rem">${esc(d.datum)}</p><h1 id="ochtendtitel">Goedemorgen</h1>
    ${d.weer ? `<div class="ochtendweer">${weerIcoon(d.weer.code, true)}<div><b>Vandaag ${d.weer.min}° tot ${d.weer.max}°</b><span>${esc(d.weer.omschr)}${d.weer.regen != null ? `, kans op regen ${d.weer.regen}%` : ""}${d.plaats ? ` in ${esc(d.plaats)}` : ""}</span></div></div>` : ""}
    ${waarschuwingBanner(d.waarschuwingen)}
    <h2>Het belangrijkste nieuws</h2>
    <ol class="ochtendlijst">${d.koppen.map((it, i) => `<li><button type="button" data-ochtend="${i}">${chip(it)}<span>${esc(it.titel)}</span></button></li>`).join("")}</ol>
    <div class="rij dialoogknoppen"><button class="knop" type="button" id="ochtendvoor">${ic("luid")} Lees alles voor</button><button class="knop hoofd" type="button" id="ochtenddicht">Naar de voorpagina ${ic("verder")}</button></div></div>`;
  document.body.appendChild(el);
  const sluit = () => { el.remove(); api("/api/ochtendgezien", {}).catch(() => {}); };
  $("#ochtenddicht").onclick = sluit;
  $("#ochtenddicht").focus({preventScroll:true});
  $("#ochtendvoor").onclick = () => {
    let t = `Goedemorgen. Het is ${d.datum}. `;
    if (d.weer) t += `Het weer vandaag${d.plaats ? " in " + d.plaats : ""}: ${d.weer.omschr.toLowerCase()}, tussen de ${d.weer.min} en ${d.weer.max} graden. `;
    (d.waarschuwingen || []).forEach(w => { t += w.tekst + " "; });
    t += "Het belangrijkste nieuws. " + d.koppen.map((it, i) => `Bericht ${i + 1}. ${it.titel}.`).join(" ");
    leesVoor(t);
  };
  el.querySelectorAll("[data-ochtend]").forEach(b => b.onclick = () => { sluit(); openArtikel(+b.dataset.ochtend, d.koppen); });
  el.addEventListener("keydown", e => { if (e.key === "Escape"){ e.stopPropagation(); sluit(); } });
}

/* ---------------- Wat is er nieuw ---------------- */
/* Bij elke nieuwe versie hier een paar korte zinnen toevoegen (nieuwste bovenaan). Staat een versie er niet in,
   dan toont de app de tekst die u bij de release op GitHub schreef. */
/* Soort verandering: nieuw = iets nieuws toegevoegd, beter = verbeterd, opgelost = een fout opgelost */
const WN_SOORT = {nieuw:"Nieuw", beter:"Verbeterd", opgelost:"Opgelost"};
const WAT_NIEUW = {
  "10.12": [["beter", "Schaken, dammen en woordspel: de computer neemt nu echt de tijd om na te denken, net als een echte tegenstander. Met een klok gebruikt hij zijn eigen tijd eerlijk."],
            ["nieuw", "Partij terugkijken: bij elke zet ziet u de zetten ervoor en erna, en u kunt de volgende zetten laten afspelen. Een zet die eerst een fout leek maar een paar zetten later goed uitpakte, heet nu ‘Slim plan’."],
            ["opgelost", "Puzzel van de dag: een paar puzzels klopten niet of hadden een verwarrende uitleg. Ze zijn allemaal opnieuw nagerekend. Na de goede zet ziet u nu op het bord hoe het verdergaat."]],
  "10.11": [["beter", "Woordspel: tijdens het leggen ziet u alleen hoeveel punten uw zet waard is. Of het woord goed is, ziet u pas als u op Leggen klikt."],
            ["beter", "Woordspel: ligt een letter op een speciaal vakje, dan schemert dat vakje er een beetje doorheen."],
            ["beter", "Woordspel: de letters van de laatste zet hebben een donkerdere kleur in plaats van een blauw randje."]],
  "10.10": [["opgelost", "Opent u de app via het pictogram op het bureaublad terwijl hij nog rechtsonder klaarstond, dan komt nu het bestaande venster terug in plaats van een tweede app."],
            ["opgelost", "Openen via het pictogram rechtsonder bij het pijltje liep soms vast. Dat is opgelost."]],
  "10.9": [["nieuw", "Tv-stand: voor een computer aan de tv. De app staat altijd op het hele scherm, kan niet per ongeluk dicht, werkt met alleen de muis (met een toetsenbord op het scherm) en heeft geen radio en tv kijken. Aanzetten bij Instellingen, Uiterlijk en letters."],
           ["nieuw", "Valt de rand van het beeld weg op de tv? In de tv-stand maakt u het beeld iets kleiner, met een gele rand om te controleren."],
           ["beter", "De app kijkt nu elk uur of er een nieuwe versie is, niet alleen bij het opstarten."]],
  "10.8": [["beter", "Kiest u bij een artikel ‘meer’ of ‘minder van dit soort’, dan ziet u een vinkje of kruisje. Dat blijft staan, ook als u het artikel later opnieuw opent. Nog een keer klikken maakt het ongedaan."],
           ["nieuw", "Bij Instellingen kunt u kiezen of de app automatisch op de achtergrond start als de computer aangaat. Dat staat standaard aan."]],
  "10.7": [["beter", "Opent u de app weer via het pictogram rechtsonder of via een melding, dan opent hij weer op het hele scherm."],
           ["nieuw", "De eerste keer dat u het venster sluit, laat de app met een tekening zien waar hij blijft en wat hij doet."],
           ["beter", "Bij ‘Wat is er nieuw’ ziet u nu of iets nieuw is, verbeterd, of een opgeloste fout."]],
  "10.6": [["nieuw", "Sluit u het venster, dan blijft de app heel zuinig rechtsonder bij het pijltje klaarstaan. Zo krijgt u ook meldingen als het venster dicht is."],
           ["nieuw", "Meldingen komen nu van de app zelf. Klik op een melding over nieuws en dat artikel gaat meteen open."],
           ["opgelost", "Bij een update haalt de app altijd de allernieuwste versie op."]],
  "10.5": [["opgelost", "Na een update blijven uw woonplaats en andere instellingen bewaard. De app maakt nu ook een reservekopie."],
           ["opgelost", "‘Wat is er nieuw’ laat alleen zien wat er veranderd is sinds uw vorige versie."],
           ["beter", "Bij een update ruimt de app de bestanden van de oude versie op."]],
  "10.4": [["nieuw", "Nieuw spel: het Woordspel. Leg woorden op het bord tegen de computer, in het Nederlands, Engels, Duits of Frans."],
           ["nieuw", "Schaken, dammen en het woordspel hebben nu tien standen, van Beginner tot Meester. De app stelt zelf een stand voor die bij u past."],
           ["nieuw", "Leren schaken heeft nu 50 lessen, met eindspelen, matpatronen en vijf beroemde partijen om na te spelen."],
           ["nieuw", "Bij ‘Mijn partijen’ kijkt u uw gespeelde partijen later rustig terug, met uitleg van de computer."],
           ["nieuw", "Een vriendelijke melding om te spelen, zoals ‘Zin in een lekker potje schaken?’. Klik erop en het spel opent. Instellen bij Instellingen, Nieuws en voorpagina."],
           ["nieuw", "Elke maandag een weekoverzicht van wat u gespeeld heeft."]],
  "10.3": [["nieuw", "Onderaan bij Instellingen kunt u nu zelf controleren of er een nieuwe versie is."],
           ["beter", "Dit is de eerste update via GitHub. Werkt dit, dan krijgt u voortaan elke nieuwe versie vanzelf."]],
  "10.2": [["beter", "De instellingen zijn verdeeld in vijf onderwerpen. Klik bovenaan op een onderwerp."],
           ["opgelost", "Weerwaarschuwingen staan nu helemaal in uw eigen taal, ook in de meldingen van Windows."],
           ["nieuw", "Bij de eerste start kunt u meteen uw kleur, lettertype en de voorpagina kiezen."],
           ["nieuw", "Na een update ziet u wat er nieuw is. Onderaan bij Instellingen staat welke versie u heeft."]],
  "10.1": [["nieuw", "Regenradar voor elk land."],
           ["beter", "Nieuws uit uw eigen stad staat bovenaan bij ‘Dichtbij huis’."],
           ["nieuw", "Uw eigen stijl: kleur, lettertype, ruimte en grotere knoppen."],
           ["beter", "Voetbal live staat altijd in de onderbalk."]],
};
/* Tekst van een GitHub-release: regels die beginnen met Nieuw:, Verbeterd: of Opgelost: krijgen een label */
function notitiesHTML(tekst){
  const herken = r => { const m = /^\s*[-*•]?\s*(nieuw|new|neu|nouveau|verbeterd|improved|beter|verbessert|amélioré|opgelost|fix(?:ed)?|bug ?fix|behoben|corrigé)\s*[:\-–]\s*(.+)$/i.exec(r);
    if (!m) return null; const w = m[1].toLowerCase();
    return [/^(nieuw|new|neu|nouveau)/.test(w) ? "nieuw" : /^(verbeterd|improved|beter|verbessert|amélioré)/.test(w) ? "beter" : "opgelost", m[2]]; };
  const regels = String(tekst).split(/\r?\n/).map(r => r.trim()).filter(Boolean);
  if (!regels.some(herken)) return `<p class="wnnotities">${esc(tekst)}</p>`;
  return `<ul>${regels.map(r => { const h = herken(r) || ["nieuw", r.replace(/^[-*•]\s*/, "")];
    return `<li><span class="wnsoort ${h[0]}">${esc(t(WN_SOORT[h[0]]))}</span><span class="wntekst">${esc(h[1])}</span></li>`; }).join("")}</ul>`;
}
function versieGetal(v){ return String(v || "0").split(".").map(n => parseInt(n, 10) || 0).reduce((a, n, i) => a + n * Math.pow(1000, 2 - i), 0); }
/* handmatig = via de knop bij Instellingen. Geeft true terug als er iets getoond wordt. */
function watIsNieuw(handmatig){
  const I = S.start.inst, nu = S.start.versie_app;
  if (!handmatig){
    if (I.gezien_versie === nu) return false;
    /* de versie die u vóór de update had: alleen wat daarna kwam is nieuw voor u */
    const oud = [I.gezien_versie, I.vorige_versie].filter(Boolean).sort((a, b) => versieGetal(b) - versieGetal(a))[0] || "";
    api("/api/instellingen", {gezien_versie: nu, vorige_versie: ""}).then(r => { if (r && r.inst) S.start.inst = r.inst; else I.gezien_versie = nu; }).catch(() => {});
    if (!oud && I.eerste_start) return false;   /* nieuwe gebruiker: krijgt de rondleiding */
    if (oud && versieGetal(oud) >= versieGetal(nu)) return false;
    I._vanaf = oud;
  }
  const vanaf = handmatig ? 0 : versieGetal(I._vanaf || "10.0");
  const versies = Object.keys(WAT_NIEUW).filter(v => versieGetal(v) > vanaf && versieGetal(v) <= versieGetal(nu)).sort((a, b) => versieGetal(b) - versieGetal(a)).slice(0, handmatig ? 20 : 6);
  const notities = (I.update_notities && I.update_notities.versie === nu && !WAT_NIEUW[nu]) ? I.update_notities.tekst : "";
  if (!versies.length && !notities){ if (handmatig) toast(t("U heeft versie") + " " + nu); return false; }
  const html = `<div class="watnieuw">${notities ? `<div class="wnversie"><h3 class="notrans">${esc(t("Versie"))} ${esc(nu)}</h3>${notitiesHTML(notities)}</div>` : ""}
    ${versies.map(v => `<div class="wnversie"><h3 class="notrans">${esc(t("Versie"))} ${esc(v)}</h3><ul>${WAT_NIEUW[v].map(r => {
      const [soort, tekst] = Array.isArray(r) ? r : ["nieuw", r];
      return `<li><span class="wnsoort ${soort}">${esc(t(WN_SOORT[soort] || "Nieuw"))}</span><span class="wntekst">${esc(tekst)}</span></li>`; }).join("")}</ul></div>`).join("")}</div>`;
  GELUID.speel("klaar");
  dialoog(handmatig ? "Wat is er nieuw?" : "De app is bijgewerkt", (handmatig ? "" : `<p>${esc(t("U heeft nu versie"))} <b class="notrans">${esc(nu)}</b>. ${esc(t("Dit is er veranderd:"))}</p>`) + html,
    [{t:"Voorlezen", ic:"luid", f:() => { leesVoor([...document.querySelectorAll(".watnieuw li .wntekst, .wnnotities")].map(e => e.textContent).join(" ")); return false; }},
     {t:"Fijn, verder", ic:"vink", hoofd:true, f:() => stopSpraak()}]);
  return true;
}

/* ---------------- Updates ---------------- */
async function updateCheck(handmatig){
  const d = await api("/api/update").catch(() => null);
  if (!d) return;
  if (!d.ingesteld){ if (handmatig) toast("Automatische updates zijn niet ingesteld"); return; }
  if (d.fout){ if (handmatig) dialoog("Kon niet controleren op updates", `<p>${esc(t("Is er internet? Probeer het later nog eens."))}</p>${d.reden ? `<p class="tijd notrans">${esc(d.reden)}</p>` : ""}`); return; }
  if (!d.nieuw){ if (handmatig) toast(`U heeft de nieuwste versie (${d.versie})`); return; }
  dialoog("Er is een nieuwe versie", `<p>Versie ${esc(d.nieuwe_versie)} is beschikbaar. U heeft nu versie ${esc(d.versie)}.</p>${d.notities ? `<p class="tijd">${esc(d.notities)}</p>` : ""}<p>Het bijwerken gaat vanzelf. De app sluit even en start daarna opnieuw.</p>`,
    [{t:"Later"}, {t:"Nu bijwerken", ic:"download", hoofd:true, f: async () => { toast("De nieuwe versie wordt gedownload…"); api("/api/instellingen", {update_notities:{versie:d.nieuwe_versie, tekst:String(d.notities || "").slice(0, 1500)}}).catch(() => {}); const r = await api("/api/bijwerken", {}).catch(() => ({ok:false})); if (!r.ok) toast("Bijwerken lukte niet"); else if (r.pagina) toast("De downloadpagina is geopend. Download daar de nieuwe versie."); }}]);
}

/* ---------------- Puzzels ---------------- */
function rng(zaad){ let s = (zaad >>> 0) || 1; return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
function schud(a, r){ for (let i = a.length - 1; i > 0; i--){ const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
function dagZaad(n){ const d = new Date(); return d.getFullYear() * 10000 + (d.getMonth() + 1) * 100 + d.getDate() + (n || 0) * 7919; }

/* ---------------- Uitnodigingen om te spelen (na een melding) ---------------- */
const DOEL_NAAM = {schaken:"Schaken", dammen:"Dammen", woordspel:"Woordspel", patience:"Patience", schaaktraining:"Puzzel van de dag", weekoverzicht:"Weekoverzicht", puzzels:"Spellen"};
function openDoel(doel){
  doel = String(doel || "");
  if (doel.startsWith("artikel:")){ openArtikel(0, [{id:doel.slice(8), titel:""}]); return; }
  if (doel === "weer"){ ga({soort:"weer"}); return; }
  if (doel === "update"){ updateCheck(true); return; }
  if (doel === "weekoverzicht") weekOverzicht(true);
  else if (doel === "schaaktraining" && typeof dagPuzzelLes === "function"){ ga({soort:"schaaktraining"}); setTimeout(() => lesStart(dagPuzzelLes(), 0), 300); }
  else if (["schaken", "dammen", "woordspel"].includes(doel)){ ga({soort:doel}); setTimeout(() => { const b = $("#smverder") || $("#wsverder"); if (b) b.click(); }, 700); }
  else ga({soort:doel});
}
function meldingStatus(s){
  /* elk uur kijkt de app of er een nieuwe versie is; die vraag één keer per versie laten zien */
  if (s.update && S.updateGemeld !== s.update && !document.querySelector(".dialoogscherm") && !$("#spelvol")){ S.updateGemeld = s.update; updateCheck(false); }
  if (s.doel && !(S.spel && $("#spelvol"))){ S.uitnodiging = null; openDoel(s.doel); }
  const oud = JSON.stringify(S.uitnodiging || null);
  S.uitnodiging = s.uitnodiging || null;
  if (JSON.stringify(S.uitnodiging) !== oud && $("#uitnodigingplek")) $("#uitnodigingplek").innerHTML = uitnodigingHTML(), bindUitnodiging();
}
function uitnodigingHTML(){
  const u = S.uitnodiging; if (!u) return "";
  setTimeout(bindUitnodiging, 0);
  return `<div class="uitnodiging"><span class="unic">${ic(u.doel === "schaken" || u.doel === "schaaktraining" ? "schaak" : u.doel === "dammen" ? "dam" : u.doel === "patience" ? "kaarten" : u.doel === "woordspel" ? "letters" : "ster")}</span>
    <p class="notrans">${esc(u.tekst)}</p><button class="knop hoofd" type="button" id="unja">${ic("play")} ${esc(t(u.doel === "weekoverzicht" ? "Bekijken" : "Speel nu"))}</button>
    <button class="knop" type="button" id="unnee" aria-label="${esc(t("Niet nu"))}">${esc(t("Niet nu"))}</button></div>`;
}
function bindUitnodiging(){
  const ja = $("#unja"), nee = $("#unnee"); if (!ja) return;
  ja.onclick = () => { const d = S.uitnodiging && S.uitnodiging.doel; S.uitnodiging = null; api("/api/uitnodiging", {weg:true}).catch(() => {}); if (d) openDoel(d); };
  nee.onclick = () => { S.uitnodiging = null; $("#uitnodigingplek").innerHTML = ""; api("/api/uitnodiging", {weg:true}).catch(() => {}); };
}

/* ---------------- Weekoverzicht van de spellen ---------------- */
async function weekOverzicht(altijd){
  for (let i = 0; i < 30 && !altijd && document.querySelector(".dialoogscherm"); i++) await wacht(2000);
  const w = await api("/api/weekoverzicht").catch(() => null);
  if (!w || (!altijd && (w.gezien || !w.totaal))) return;
  const NAAM = {schaken:"Schaken", dammen:"Dammen", woordspel:"Woordspel", patience:"Patience", sudoku:"Sudoku", woordzoeker:"Woordzoeker"};
  const rijen = Object.entries(w.spellen).map(([s, r]) => `<li><span>${esc(t(NAAM[s] || s))}</span><b class="notrans">${r.gespeeld}×</b><span>${r.gewonnen ? `${esc(t("gewonnen"))}: <b class="notrans">${r.gewonnen}</b>` : ""}</span></li>`).join("");
  const datum = s => { const d = new Date(s + "T12:00"); return `${d.getDate()} ${t(MAANDEN[d.getMonth()])}`; };
  dialoog("Uw week in spellen", w.totaal ? `<p class="tijd">${esc(datum(w.van))} – ${esc(datum(w.tot))}</p>
    <div class="weekgetal"><div><b class="notrans">${w.gespeeld}</b><span>${esc(t("potjes"))}</span></div><div><b class="notrans">${w.gewonnen}</b><span>${esc(t("gewonnen"))}</span></div>
      <div><b class="notrans">${w.puzzels}</b><span>${esc(t("puzzels opgelost"))}</span></div><div><b class="notrans">${w.lessen}</b><span>${esc(t("lessen gedaan"))}</span></div></div>
    ${rijen ? `<ul class="weekrijen">${rijen}</ul>` : ""}<p>${esc(t(w.gewonnen >= 3 ? "Wat een week! Ga zo door." : w.totaal >= 3 ? "Lekker bezig geweest. Tot volgende week!" : "Fijn dat u speelde. Deze week weer een potje?"))}</p>`
    : `<p>${esc(t("Vorige week is er niet gespeeld. Zin in een potje?"))}</p>`,
    [{t:"Naar de spellen", f:() => ga({soort:"puzzels"})}, {t:"Fijn", hoofd:true}]);
  if (!altijd) api("/api/weekoverzicht", {gezien:w.week}).catch(() => {});
}

VIEWS.puzzels = v => {
  zetKop("Spellen en puzzels", "Rustig aan, er is geen tijdslimiet. Bij schaken en dammen speelt u tegen de computer.");
  inhoud(`<div class="puzzelkeuze">
    <button class="puzzeltegel" type="button" data-ga="schaken"><span class="pz-ic" style="--c:#37474F">${ic("schaak")}</span><span><b>Schaken</b><span>Speel tegen de computer, in tien standen van Beginner tot Meester. Met 50 lessen.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="woordspel"><span class="pz-ic" style="--c:#B5651D">${ic("letters")}</span><span><b>Woordspel</b><span>Leg woorden op het bord met uw letters, tegen de computer. In tien standen.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="dammen"><span class="pz-ic" style="--c:#8D4E2A">${ic("dam")}</span><span><b>Dammen</b><span>Op een bord van 10 bij 10, met de echte regels, in tien standen. De app helpt als u moet slaan.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="patience"><span class="pz-ic" style="--c:#2F7D4F">${ic("kaarten")}</span><span><b>Patience</b><span>Het bekende kaartspel. Klik op een kaart en hij gaat vanzelf naar een goede plek.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="sudoku"><span class="pz-ic" style="--c:#1565C0">${ic("raster")}</span><span><b>Sudoku</b><span>Vul de cijfers 1 tot en met 9 in. Elk cijfer komt in elke rij, kolom en blok één keer voor.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="woordzoeker"><span class="pz-ic" style="--c:#2E7D32">${ic("letters")}</span><span><b>Woordzoeker</b><span>Zoek de verstopte woorden. Klik op de eerste en de laatste letter van een woord.</span></span></button>
  </div>
  <div class="rij" style="margin-top:1.2rem"><button class="knop" type="button" id="weeknu">${ic("ster")} Mijn weekoverzicht</button><button class="knop" type="button" data-ga="partijen">${ic("zoek")} Mijn partijen</button></div>`);
  $("#weeknu").onclick = () => weekOverzicht(true);
};

/* Sudoku */
function sdOk(g, i, n){ const r = Math.floor(i / 9), c = i % 9, br = r - r % 3, bc = c - c % 3;
  for (let k = 0; k < 9; k++){ if (g[r * 9 + k] === n || g[k * 9 + c] === n) return false; }
  for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) if (g[(br + a) * 9 + bc + b] === n) return false; return true; }
function sdTel(g, limiet){
  let beste = -1, kand = null;
  for (let i = 0; i < 81; i++) if (!g[i]){ const k = []; for (let n = 1; n <= 9; n++) if (sdOk(g, i, n)) k.push(n);
    if (!k.length) return 0; if (!kand || k.length < kand.length){ beste = i; kand = k; if (k.length === 1) break; } }
  if (beste < 0) return 1;
  let tot = 0;
  for (const n of kand){ g[beste] = n; tot += sdTel(g, limiet - tot); g[beste] = 0; if (tot >= limiet) break; }
  return tot;
}
function maakSudoku(zaad, niveau){
  const r = rng(zaad), g = Array(81).fill(0);
  const vul = i => { if (i === 81) return true; for (const n of schud([1,2,3,4,5,6,7,8,9], r)){ if (sdOk(g, i, n)){ g[i] = n; if (vul(i + 1)) return true; g[i] = 0; } } return false; };
  vul(0);
  const oplossing = g.slice(), puzzel = g.slice();
  const doel = niveau === "makkelijk" ? 42 : niveau === "moeilijk" ? 28 : 34;
  let gegeven = 81;
  for (const i of schud([...Array(81).keys()], r)){
    if (gegeven <= doel) break;
    const t = puzzel[i]; puzzel[i] = 0;
    if (sdTel(puzzel.slice(), 2) !== 1) puzzel[i] = t; else gegeven--;
  }
  return {puzzel, oplossing};
}
VIEWS.sudoku = v => {
  v.niveau = v.niveau || S.sdNiveau || "makkelijk"; v.nr = v.nr || 0;
  zetKop("Sudoku", "Klik op een leeg vakje en daarna op een cijfer. U kunt ook de cijfertoetsen gebruiken.", [{t:"Terug naar puzzels", ic:"terug", f:() => gaNaar("puzzels")}]);
  if (!v.sd){ const p = maakSudoku(dagZaad(v.nr) + ({makkelijk:1, gemiddeld:2, moeilijk:3}[v.niveau]), v.niveau); v.sd = {...p, invoer:p.puzzel.slice(), sel:-1, fout:new Set()}; }
  inhoud(`<div class="sudokuwrap"><div class="sudoku" id="sudoku" role="grid" aria-label="Sudoku"></div>
    <aside class="puzzelpaneel">
      <div class="keuzes" id="sdniveau">${[["makkelijk","Makkelijk"],["gemiddeld","Gemiddeld"],["moeilijk","Moeilijk"]].map(([k, n]) => `<button type="button" data-n="${k}" aria-pressed="${v.niveau === k}">${n}</button>`).join("")}</div>
      <div class="cijferpad">${[1,2,3,4,5,6,7,8,9].map(n => `<button type="button" data-sdn="${n}">${n}</button>`).join("")}<button type="button" data-sdn="0" class="breed">${ic("kruis")} Wissen</button></div>
      <div class="rij"><button class="knop" type="button" id="sdcheck">${ic("vink")} Controleren</button><button class="knop" type="button" id="sdhint">${ic("hulp")} Hint</button></div>
      <button class="knop" type="button" id="sdnieuw">${ic("vernieuw")} Andere puzzel</button>
      <p class="melding" id="sdmelding"></p></aside></div>`);
  $$("#sdniveau button").forEach(b => b.onclick = () => { S.sdNiveau = b.dataset.n; ga({soort:"sudoku", niveau:b.dataset.n, nr:v.nr}); });
  $$("[data-sdn]").forEach(b => b.onclick = () => sdZet(v, +b.dataset.sdn));
  $("#sdcheck").onclick = () => { const sd = v.sd; sd.fout = new Set(); sd.invoer.forEach((n, i) => { if (n && n !== sd.oplossing[i]) sd.fout.add(i); });
    $("#sdmelding").className = "melding" + (sd.fout.size ? "" : " goed");
    $("#sdmelding").textContent = sd.fout.size ? `Er ${sd.fout.size === 1 ? "is 1 vakje" : `zijn ${sd.fout.size} vakjes`} niet goed. Die zijn rood gemaakt.` : "Alles wat u heeft ingevuld klopt!"; sdTeken(v); };
  $("#sdhint").onclick = () => { const sd = v.sd; const leeg = sd.invoer.map((n, i) => n !== sd.oplossing[i] ? i : -1).filter(i => i >= 0);
    if (!leeg.length) return; const i = sd.sel >= 0 && leeg.includes(sd.sel) ? sd.sel : leeg[Math.floor(Math.random() * leeg.length)];
    sd.invoer[i] = sd.oplossing[i]; sd.sel = i; sd.fout.delete(i); sdTeken(v); sdKlaar(v); };
  $("#sdnieuw").onclick = () => ga({soort:"sudoku", niveau:v.niveau, nr:v.nr + 1});
  sdTeken(v);
};
function sdTeken(v){
  const sd = v.sd, el = $("#sudoku"); if (!el) return;
  const sel = sd.sel, sr = Math.floor(sel / 9), sc = sel % 9, sw = sd.invoer[sel];
  el.innerHTML = sd.invoer.map((n, i) => { const r = Math.floor(i / 9), c = i % 9;
    const cls = ["cel", sd.puzzel[i] ? "vast" : "", i === sel ? "sel" : "", sel >= 0 && (r === sr || c === sc || (Math.floor(r / 3) === Math.floor(sr / 3) && Math.floor(c / 3) === Math.floor(sc / 3))) ? "buur" : "",
      sw && n === sw ? "zelfde" : "", sd.fout.has(i) ? "fout" : "", c % 3 === 2 && c < 8 ? "rr" : "", r % 3 === 2 && r < 8 ? "ro" : ""].join(" ");
    return `<button type="button" class="${cls}" data-cel="${i}" aria-label="Rij ${r + 1}, kolom ${c + 1}${n ? ", " + n : ", leeg"}">${n || ""}</button>`; }).join("");
  el.querySelectorAll("[data-cel]").forEach(b => b.onclick = () => { sd.sel = +b.dataset.cel; sdTeken(v); });
}
function sdZet(v, n){
  const sd = v.sd; if (sd.sel < 0 || sd.puzzel[sd.sel]) { toast("Klik eerst op een leeg vakje"); return; }
  sd.invoer[sd.sel] = n; sd.fout.delete(sd.sel); $("#sdmelding").textContent = ""; sdTeken(v); sdKlaar(v);
}
function sdKlaar(v){ const sd = v.sd; if (sd.invoer.every((n, i) => n === sd.oplossing[i])){ $("#sdmelding").className = "melding goed"; $("#sdmelding").textContent = "Gefeliciteerd! De sudoku is helemaal goed."; GELUID.speel("klaar"); toast("Gefeliciteerd! Puzzel opgelost."); } }
document.addEventListener("keydown", e => {
  if (S.view.soort !== "sudoku" || !S.view.sd || e.target.matches("input,textarea")) return;
  const sd = S.view.sd;
  if (/^[1-9]$/.test(e.key)) sdZet(S.view, +e.key);
  else if (e.key === "Backspace" || e.key === "Delete" || e.key === "0") sdZet(S.view, 0);
  else if (e.key.startsWith("Arrow") && sd.sel >= 0){ e.preventDefault(); e.stopPropagation();
    const d = {ArrowUp:-9, ArrowDown:9, ArrowLeft:-1, ArrowRight:1}[e.key]; sd.sel = (sd.sel + d + 81) % 81; sdTeken(S.view); }
}, true);

/* Woordzoeker */
const WOORDLIJSTEN = {
  "Natuur": ["BOOM","BLAD","BLOEM","RIVIER","HEIDE","DUINEN","VOGEL","EIKEL","KASTANJE","WEIDE","MOERAS","BEEK","VAREN","MOS","STRUIK"],
  "In de keuken": ["PAN","LEPEL","VORK","OVEN","SOEP","BROOD","KAAS","BOTER","KOFFIE","THEE","MELK","RECEPT","TAART","APPEL","SCHAAL"],
  "Nederland": ["MOLEN","KLOMPEN","TULP","DIJK","POLDER","GRACHT","FIETS","HARING","KONING","NOORDZEE","DUIN","KANAAL","SLUIS","WADDEN","HOLLAND"],
  "Dieren": ["KOE","PAARD","SCHAAP","GEIT","KONIJN","EGEL","VOS","OOIEVAAR","MEEUW","ZWAAN","EEND","KIKKER","VLINDER","HOND","MUIS"],
  "Het weer": ["REGEN","ZON","WIND","STORM","WOLK","SNEEUW","HAGEL","MIST","ONWEER","REGENBOOG","DOOI","HITTE","LENTE","WINTER","BUI"],
  "In de tuin": ["SCHEP","HARK","GIETER","ROOS","GRAS","HEG","MOESTUIN","ZAAD","BIET","SLA","KRUIDEN","BANKJE","VIJVER","SCHUUR","TEGEL"],
};
const WOORDLIJSTEN_TAAL = {
  en: {
    "Natuur": ["TREE","LEAF","FLOWER","RIVER","HEATH","DUNES","BIRD","ACORN","CHESTNUT","MEADOW","MARSH","STREAM","FERN","MOSS","BUSH"],
    "In de keuken": ["PAN","SPOON","FORK","OVEN","SOUP","BREAD","CHEESE","BUTTER","COFFEE","TEA","MILK","RECIPE","CAKE","APPLE","BOWL"],
    "Op reis": ["TRAIN","SUITCASE","HOTEL","MAP","BEACH","TICKET","BUS","FERRY","CASTLE","MUSEUM","PASSPORT","CAMERA","HARBOUR","BRIDGE","TOWER"],
    "Dieren": ["COW","HORSE","SHEEP","GOAT","RABBIT","HEDGEHOG","FOX","STORK","GULL","SWAN","DUCK","FROG","BUTTERFLY","DOG","MOUSE"],
    "Het weer": ["RAIN","SUN","WIND","STORM","CLOUD","SNOW","HAIL","FOG","THUNDER","RAINBOW","THAW","HEAT","SPRING","WINTER","SHOWER"],
    "In de tuin": ["SPADE","RAKE","HOSE","ROSE","GRASS","HEDGE","SEEDS","BEETROOT","LETTUCE","HERBS","BENCH","POND","SHED","PATIO","TULIP"]},
  de: {
    "Natuur": ["BAUM","BLATT","BLUME","FLUSS","HEIDE","DUENEN","VOGEL","EICHEL","KASTANIE","WIESE","MOOR","BACH","FARN","MOOS","STRAUCH"],
    "In de keuken": ["TOPF","LOEFFEL","GABEL","OFEN","SUPPE","BROT","KAESE","BUTTER","KAFFEE","TEE","MILCH","REZEPT","KUCHEN","APFEL","SCHALE"],
    "Op reis": ["ZUG","KOFFER","HOTEL","KARTE","STRAND","FAHRKARTE","BUS","FAEHRE","BURG","MUSEUM","PASS","KAMERA","HAFEN","BRUECKE","TURM"],
    "Dieren": ["KUH","PFERD","SCHAF","ZIEGE","HASE","IGEL","FUCHS","STORCH","MOEWE","SCHWAN","ENTE","FROSCH","FALTER","HUND","MAUS"],
    "Het weer": ["REGEN","SONNE","WIND","STURM","WOLKE","SCHNEE","HAGEL","NEBEL","GEWITTER","REGENBOGEN","TAUWETTER","HITZE","FRUEHLING","WINTER","SCHAUER"],
    "In de tuin": ["SPATEN","RECHEN","GIESSKANNE","ROSE","RASEN","HECKE","SAMEN","BEET","SALAT","KRAEUTER","BANK","TEICH","SCHUPPEN","TERRASSE","TULPE"]},
  fr: {
    "Natuur": ["ARBRE","FEUILLE","FLEUR","RIVIERE","LANDE","DUNES","OISEAU","GLAND","CHATAIGNE","PRAIRIE","MARAIS","RUISSEAU","FOUGERE","MOUSSE","BUISSON"],
    "In de keuken": ["POELE","CUILLERE","FOURCHETTE","FOUR","SOUPE","PAIN","FROMAGE","BEURRE","CAFE","THE","LAIT","RECETTE","GATEAU","POMME","BOL"],
    "Op reis": ["TRAIN","VALISE","HOTEL","CARTE","PLAGE","BILLET","BUS","BATEAU","CHATEAU","MUSEE","PASSEPORT","PHOTO","PORT","PONT","TOUR"],
    "Dieren": ["VACHE","CHEVAL","MOUTON","CHEVRE","LAPIN","HERISSON","RENARD","CIGOGNE","MOUETTE","CYGNE","CANARD","GRENOUILLE","PAPILLON","CHIEN","SOURIS"],
    "Het weer": ["PLUIE","SOLEIL","VENT","TEMPETE","NUAGE","NEIGE","GRELE","BROUILLARD","ORAGE","ARCENCIEL","DEGEL","CHALEUR","PRINTEMPS","HIVER","AVERSE"],
    "In de tuin": ["PELLE","RATEAU","ARROSOIR","ROSE","GAZON","HAIE","GRAINES","POTAGER","SALADE","HERBES","BANC","BASSIN","CABANE","TERRASSE","TULIPE"]},
};
function maakWoordzoeker(zaad){
  const LIJST = (typeof TAAL !== "undefined" && WOORDLIJSTEN_TAAL[TAAL]) || WOORDLIJSTEN;
  const r = rng(zaad), N = 12, thema = Object.keys(LIJST)[Math.floor(r() * Object.keys(LIJST).length)];
  const rooster = Array(N * N).fill(""), woorden = [];
  const richtingen = [[0, 1], [1, 0], [1, 1]];
  for (const w of schud(LIJST[thema].slice(), r)){
    if (woorden.length >= 10) break;
    for (let poging = 0; poging < 300; poging++){
      const [dr, dc] = richtingen[Math.floor(r() * richtingen.length)];
      const r0 = Math.floor(r() * N), c0 = Math.floor(r() * N);
      if (r0 + dr * (w.length - 1) >= N || c0 + dc * (w.length - 1) >= N) continue;
      const cellen = [...w].map((_, k) => (r0 + dr * k) * N + c0 + dc * k);
      if (cellen.every((i, k) => !rooster[i] || rooster[i] === w[k])){ cellen.forEach((i, k) => rooster[i] = w[k]); woorden.push({w, cellen, gevonden:false}); break; }
    }
  }
  const vulsel = "EEEEEEEAAAANNNNNTTTTIIIIRRRROOOODDDSSSLLLGGGKKHHUUMMVVWWBBPPJZC";
  for (let i = 0; i < rooster.length; i++) if (!rooster[i]) rooster[i] = vulsel[Math.floor(r() * vulsel.length)];
  woorden.sort((a, b) => a.w.localeCompare(b.w));
  return {N, thema, rooster, woorden, start:-1};
}
const WZ_KLEUR = ["#FFD54F","#81C784","#64B5F6","#F48FB1","#FFB74D","#BA68C8","#4DD0E1","#AED581","#E57373","#90A4AE"];
VIEWS.woordzoeker = v => {
  v.nr = v.nr || 0;
  if (!v.wz) v.wz = maakWoordzoeker(dagZaad(v.nr) + 99);
  zetKop("Woordzoeker", `Thema: ${v.wz.thema}. Klik op de eerste letter en daarna op de laatste letter van een woord.`, [{t:"Terug naar puzzels", ic:"terug", f:() => gaNaar("puzzels")}]);
  inhoud(`<div class="sudokuwrap"><div class="woordrooster" id="wzrooster" style="--n:${v.wz.N}"></div>
    <aside class="puzzelpaneel"><h2 style="margin:0">Zoek deze woorden</h2><ul class="woordlijst" id="wzlijst"></ul>
    <div class="rij"><button class="knop" type="button" id="wzhint">${ic("hulp")} Hint</button><button class="knop" type="button" id="wznieuw">${ic("vernieuw")} Andere puzzel</button></div>
    <p class="melding" id="wzmelding"></p></aside></div>`);
  $("#wznieuw").onclick = () => ga({soort:"woordzoeker", nr:v.nr + 1});
  $("#wzhint").onclick = () => { const w = v.wz.woorden.find(x => !x.gevonden); if (!w) return; v.wz.hint = w.cellen[0]; wzTeken(v); $("#wzmelding").className = "melding"; $("#wzmelding").textContent = `Het woord ${w.w} begint bij het knipperende vakje.`; };
  wzTeken(v);
};
function wzTeken(v){
  const wz = v.wz, el = $("#wzrooster"); if (!el) return;
  const kleurVan = {}; wz.woorden.forEach((w, k) => { if (w.gevonden) w.cellen.forEach(i => kleurVan[i] = WZ_KLEUR[k % WZ_KLEUR.length]); });
  el.innerHTML = wz.rooster.map((l, i) => `<button type="button" class="wzcel${i === wz.start ? " start" : ""}${i === wz.hint ? " hint" : ""}" data-wz="${i}" ${kleurVan[i] ? `style="background:${kleurVan[i]};color:#17212F"` : ""}>${l}</button>`).join("");
  el.querySelectorAll("[data-wz]").forEach(b => b.onclick = () => wzKlik(v, +b.dataset.wz));
  $("#wzlijst").innerHTML = wz.woorden.map(w => `<li class="${w.gevonden ? "gevonden" : ""}">${w.gevonden ? ic("vink") : ""}${esc(w.w)}</li>`).join("");
}
function wzKlik(v, i){
  const wz = v.wz, N = wz.N;
  if (wz.start < 0 || wz.start === i){ wz.start = wz.start === i ? -1 : i; wzTeken(v); return; }
  const r1 = Math.floor(wz.start / N), c1 = wz.start % N, r2 = Math.floor(i / N), c2 = i % N;
  const dr = Math.sign(r2 - r1), dc = Math.sign(c2 - c1), len = Math.max(Math.abs(r2 - r1), Math.abs(c2 - c1)) + 1;
  const rechte = r1 === r2 || c1 === c2 || Math.abs(r2 - r1) === Math.abs(c2 - c1);
  wz.start = -1;
  if (rechte){
    const cellen = [...Array(len).keys()].map(k => (r1 + dr * k) * N + c1 + dc * k);
    const tekst = cellen.map(x => wz.rooster[x]).join("");
    const w = wz.woorden.find(x => !x.gevonden && (x.w === tekst || x.w === [...tekst].reverse().join("")));
    if (w){ w.gevonden = true; wz.hint = -1;
      const over = wz.woorden.filter(x => !x.gevonden).length;
      $("#wzmelding").className = "melding goed";
      $("#wzmelding").textContent = over ? `Goed zo! ${w.w} gevonden. Nog ${over} te gaan.` : "Gefeliciteerd! U heeft alle woorden gevonden.";
      if (!over) GELUID.speel("klaar"); toast("Gefeliciteerd! Puzzel opgelost.");
      wzTeken(v); return;
    }
  }
  $("#wzmelding").className = "melding"; $("#wzmelding").textContent = "Dat is geen woord uit de lijst. Probeer het nog eens.";
  wzTeken(v);
}


/* ---------------- Geen internet ---------------- */
function zetOnline(s){
  if (!s || s.online === undefined) return;
  const was = S.online !== false;
  S.online = s.online;
  const b = $("#offlinebalk");
  if (!s.online){
    b.innerHTML = `${ic("waarschuwing")}<span><b>Geen internet.</b> ${s.laatst_ok ? `U ziet het nieuws van ${esc(s.laatst_ok)}.` : ""} Bewaarde artikelen en puzzels werken gewoon.</span>
      <button class="knop klein" type="button" id="opnieuwverbinden">${ic("vernieuw")} Opnieuw proberen</button>`;
    b.hidden = false;
    $("#opnieuwverbinden").onclick = async () => {
      toast("Even kijken of er internet is…");
      const r = await api("/api/verbinding", {}).catch(() => null);
      if (r) zetOnline(r);
      if (r && !r.online) toast("Er is nog steeds geen internet");
    };
  } else {
    b.hidden = true;
    if (!was){
      toast("Er is weer internet. Het nieuws wordt bijgewerkt.");
      if (S.view.soort === "home"){ delete S.view.data; ga(S.view, $("#hoofd").scrollTop); }
      else if (S.view.soort === "rubriek") laadRubriek(S.view, true, true);
    }
  }
}

/* ---------------- Eenvoudige weergave ---------------- */
async function eenvoudigeHome(v){
  const w = S.start.weer_kort;
  const regio = nieuwsItems().find(x => x.id === "regio");
  const tegels = [["algemeen", "krant", "Het nieuws", "Het laatste nieuws", "#1D4A87"]];
  if (regio) tegels.push(["regio", "pin", "Uit de regio", regio.naam, "#5D4037"]);
  tegels.push(["weer", "weer", "Het weer", w.heeft ? w.tekst : "Woonplaats instellen", "#1E88E5"],
              ["teletekst", "teletekst", "Teletekst", "Pagina 101 en verder", "#2E3B4E"],
              ["luisteren", "radio", "Radio", "Luister naar de radio", "#B3261E"],
              ["puzzels", "puzzel", "Puzzels", "Sudoku en woordzoeker", "#2E7D32"]);
  inhoud(`<div class="eenvoudigkop"><h1>${esc(S.groet)}</h1><p>Het is ${esc(S.datum)}.</p></div>
    <div id="eenvoudigwaarsch"></div>
    <button class="knop hoofd groot voorleesknop" type="button" id="eenvoudigvoorlezen">${ic("luid")} Lees mij het nieuws voor</button>
    <div class="grotetegels">${tegels.map(t => `<button class="grotetegel" type="button" data-ga="${t[0]}"><span class="gt-ic" style="--c:${t[4]}">${ic(t[1])}</span><b>${esc(t[2])}</b><span>${esc(t[3])}</span></button>`).join("")}</div>`);
  $("#eenvoudigvoorlezen").onclick = () => startRadiomodus("algemeen");
  const d = await api("/api/waarschuwingen").catch(() => null);
  if (d && S.view === v && $("#eenvoudigwaarsch")) $("#eenvoudigwaarsch").innerHTML = waarschuwingBanner(d.waarschuwingen);
}

/* ---------------- Alle onderdelen testen ---------------- */
VIEWS.controle = async v => {
  zetKop("Alle onderdelen testen", "De app probeert elke bron één keer. Dit duurt ongeveer tien seconden.",
    [{t:"Opnieuw testen", ic:"vernieuw", f:() => ga({soort:"controle"})}, {t:"Probleem melden", ic:"waarschuwing", f:probleemMelden}]);
  laden("Bezig met testen… even geduld.");
  let d;
  try { d = await api("/api/controle"); } catch(e){ if (S.view === v) fout("Het testen lukte niet", e.message, () => ga({soort:"controle"})); return; }
  if (S.view !== v) return;
  const goed = d.resultaten.filter(r => r.ok === true).length, fout_ = d.resultaten.filter(r => r.ok === false).length;
  inhoud(`<div class="ctrlsamen ${fout_ ? "fout" : "goed"}">${ic(fout_ ? "waarschuwing" : "vink")}<span>${fout_ ? `${goed} onderdelen werken, ${fout_} ${fout_ === 1 ? "werkt" : "werken"} niet.` : "Alles werkt!"}</span></div>
    <div class="controle">${d.resultaten.map(r => `<div class="ctrl ${r.ok === true ? "goed" : r.ok === false ? "fout" : "nvt"}">
      <span class="ctrl-ic">${ic(r.ok === true ? "vink" : r.ok === false ? "kruis" : "min")}</span>
      <div class="ctrl-tekst"><b>${esc(r.naam)}</b><span>${esc(r.detail)}</span></div><span class="tijd">${(r.ms / 1000).toFixed(1)} s</span></div>`).join("")}</div>
    <p class="uitleg">Versie ${esc(d.versie)} op ${esc(d.platform)}. Het resultaat komt ook in het logboek, zodat een helper het later kan nakijken.</p>`);
};

/* ---------------- Probleem melden ---------------- */
function probleemMelden(){
  const mail = S.start.inst.hulp_email;
  dialoog("Probleem melden", `<p>Beschrijf kort wat er misging. De app maakt een rapport met de technische gegevens en zet dat op het bureaublad${mail ? `. U kunt het ook mailen naar ${esc(mail)}` : ""}.</p>
    <label class="veldlabel" for="probleemtekst">Wat ging er mis?</label>
    <textarea class="veld" id="probleemtekst" rows="4" style="width:100%;resize:vertical" placeholder="Bijvoorbeeld: het weer laadt niet"></textarea>
    ${mail ? "" : `<p class="tijd">Tip: vul bij Instellingen het e-mailadres van een helper in. Dan kunt u het rapport ook meteen mailen.</p>`}`,
    [{t:"Annuleren"},
     {t:"Op het bureaublad zetten", ic:"download", hoofd:!mail, f: async el => {
        const r = await api("/api/rapport", {tekst: el.querySelector("#probleemtekst").value}).catch(() => ({ok:false}));
        toast(!r.ok ? "Het rapport kon niet worden gemaakt" : r.bureaublad ? "Het rapport staat op het bureaublad" : `Het rapport staat in de map ‘${r.map}’`); }}]
    .concat(mail ? [{t:"Mailen naar helper", ic:"mail", hoofd:true, f: async el => {
        const r = await api("/api/rapport", {tekst: el.querySelector("#probleemtekst").value, actie:"mail"}).catch(() => ({ok:false}));
        toast(r.ok ? "Uw e-mailprogramma wordt geopend" : "Mailen lukte niet. Het rapport staat wel op het bureaublad."); }}] : []));
}


/* ---------------- Opstartscherm ---------------- */
/* Het opstartscherm blijft minstens ruim twee seconden staan, zodat het geen flits is */
const OPSTART_BEGIN = performance.now();
function opstartKlaar(daarna){
  const el = $("#opstart"); if (!el || el.dataset.klaar){ if (daarna) daarna(); return; }
  el.dataset.klaar = "1";
  const minimaal = S.start && S.start.inst.eerste_start ? 1700 : 2400;
  setTimeout(() => {
    el.classList.add("weg");
    if (daarna) setTimeout(daarna, 250);
    setTimeout(() => el.remove(), 700);
  }, Math.max(0, minimaal - (performance.now() - OPSTART_BEGIN)));
}
setTimeout(() => opstartKlaar(), 9000);

/* ---------------- Net binnen-balk ---------------- */
function zetTicker(lijst){
  const b = $("#tickerbalk"); if (!b) return;
  S.ticker = (lijst || []).filter(x => !x.gelezen);
  if (!S.ticker.length || S.start.inst.eenvoudig){ b.hidden = true; return; }
  if (S.tickerI == null || S.tickerI >= S.ticker.length) S.tickerI = 0;
  const eerste = S.ticker[0].id;
  if (S.tickerEerste && S.tickerEerste !== eerste){ S.tickerI = 0; GELUID.speel("nieuws"); }   /* er is net iets nieuws binnen */
  S.tickerEerste = eerste;
  tickerToon(); b.hidden = false;
}
function tickerToon(){
  const it = S.ticker && S.ticker[S.tickerI]; if (!it) return;
  if ($("#tktitel").textContent !== it.titel){ $("#tktitel").textContent = it.titel; herstart($("#tktitel"), "wissel"); }
  $("#tktijd").textContent = it.tijd;
}
$("#tktitel").onclick = () => { const it = S.ticker && S.ticker[S.tickerI]; if (it) openArtikel(S.tickerI, S.ticker); };
if (!matchMedia("(prefers-reduced-motion: reduce)").matches){
  setInterval(() => { if (S.ticker && S.ticker.length > 1 && !$("#tickerbalk").matches(":hover")){ S.tickerI = (S.tickerI + 1) % S.ticker.length; tickerToon(); } }, 8000);
}

/* ---------------- Nieuw-tellers op de onderwerpen ---------------- */
function zetTellers(tellers){
  S.tellers = tellers || S.tellers || {};
  $$("[data-teller]").forEach(el => { const n = S.tellers[el.dataset.teller] || 0; el.textContent = n > 9 ? "9+" : n; el.hidden = !n; });
}

/* =========================== TV-STAND =========================== */
/* Voor een laptop aan de tv: altijd volledig scherm, niet af te sluiten, alles met de muis,
   een rand tegen afgesneden beeld, en geen radio of tv kijken (dat kan al op de tv zelf). */
const TV_RANDEN = [["klein", "Smal"], ["middel", "Gemiddeld"], ["groot", "Breed"], ["extra", "Extra breed"]];
function tvPaneelHTML(I){
  if (!I.tv_modus) return `<p>Heeft u deze computer aan de tv gekoppeld? In de tv-stand staat de app altijd op het hele scherm, kan hij niet per ongeluk dicht,
    werkt alles met alleen de muis, en zijn radio en tv kijken weg (dat doet u op de tv zelf). Valt de rand van het beeld weg, dan maakt u het beeld iets kleiner.</p>
    <button class="knop hoofd groot" type="button" id="tvaan">${ic("tv")} Tv-stand aanzetten</button>`;
  return `<p class="tvstatus">${ic("tv")} <b>De tv-stand staat aan.</b></p>
    <p class="instlabel">Valt de rand van het beeld weg op de tv? Kies een bredere rand.</p>
    <div class="keuzes" data-sleutel="tv_rand">${TV_RANDEN.map(([w, n]) => `<button type="button" data-waarde='"${w}"' aria-pressed="${(I.tv_rand || "middel") === w}">${esc(n)}</button>`).join("")}</div>
    <div class="rij" style="margin-top:.9rem"><button class="knop" type="button" id="tvtest">${ic("vergroot")} Rand controleren</button></div>
    <p class="instlabel">Tv-stand uitzetten</p>
    <button class="knop tvuit" type="button" id="tvuit"><i class="tvuitbalk"></i><span>${ic("aanuit")} ${esc(t("Houd deze knop 3 seconden ingedrukt"))}</span></button>`;
}
function bindTvPaneel(){
  if ($("#tvaan")) $("#tvaan").onclick = () => dialoog("Tv-stand aanzetten?", `<p>${esc(t("De app gaat op het hele scherm en blijft altijd open. Radio en tv kijken verdwijnen uit het menu. U zet het later weer uit bij Instellingen, Uiterlijk en letters, Tv-stand."))}</p>`,
    [{t:"Annuleren"}, {t:"Aanzetten", ic:"tv", hoofd:true, f:async () => {
      stopSpraak(); if (typeof stopRadio === "function") stopRadio();
      await bewaarInst({tv_modus:true}); renderMenu(); ga({soort:"instellingen", cat:"uiterlijk"}); setTimeout(tvRandTest, 700);
    }}]);
  const g = document.querySelector('[data-sleutel="tv_rand"]');
  if (g) g.addEventListener("click", () => setTimeout(() => { const k = g.querySelector('[aria-pressed="true"]'); if (k) document.body.dataset.tvrand = JSON.parse(k.dataset.waarde); }, 0));
  if ($("#tvtest")) $("#tvtest").onclick = tvRandTest;
  const uit = $("#tvuit");
  if (uit){
    let timer = null;
    const start = e => { e.preventDefault(); uit.classList.add("bezig"); timer = setTimeout(async () => {
      uit.classList.remove("bezig"); await bewaarInst({tv_modus:false}); renderMenu(); GELUID.speel("klaar"); toast("De tv-stand staat uit"); ga({soort:"instellingen", cat:"uiterlijk"}); }, 3000); };
    const stop = () => { clearTimeout(timer); uit.classList.remove("bezig"); };
    uit.addEventListener("pointerdown", start); ["pointerup", "pointerleave", "pointercancel"].forEach(n => uit.addEventListener(n, stop));
  }
}
/* Een rand rondom het scherm om te zien of alles op de tv past */
function tvRandTest(){
  if ($("#tvkader")) return;
  const el = document.createElement("div"); el.id = "tvkader";
  el.innerHTML = `<i class="hoek lb"></i><i class="hoek rb"></i><i class="hoek lo"></i><i class="hoek ro"></i>
    <div class="tvkaart"><h2>${esc(t("Ziet u de gele rand helemaal, ook alle vier de hoekjes?"))}</h2>
      <p>${esc(t("Dan is het goed. Valt er een stukje weg? Kies dan een bredere rand."))}</p>
      <div class="keuzes" data-sleutel="tv_rand_test">${TV_RANDEN.map(([w, n]) => `<button type="button" data-w="${w}" aria-pressed="${(S.start.inst.tv_rand || "middel") === w}">${esc(t(n))}</button>`).join("")}</div>
      <button class="knop hoofd groot" type="button" id="tvkaderklaar">${ic("vink")} ${esc(t("Klaar, zo is het goed"))}</button></div>`;
  document.body.appendChild(el);
  el.querySelectorAll("[data-w]").forEach(b => b.onclick = () => {
    el.querySelectorAll("[data-w]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    document.body.dataset.tvrand = b.dataset.w; GELUID.speel("tik");
  });
  $("#tvkaderklaar").onclick = async () => {
    const rand = document.body.dataset.tvrand; el.remove();
    await bewaarInst({tv_rand:rand}); toast("De rand is opgeslagen");
    const k = document.querySelector(`[data-sleutel="tv_rand"] [data-waarde='"${rand}"']`);
    if (k) document.querySelectorAll('[data-sleutel="tv_rand"] button').forEach(x => x.setAttribute("aria-pressed", String(x === k)));
  };
}
function tvNietSluiten(){
  GELUID.speel("tik");
  toast("In de tv-stand blijft de app altijd open. Uitzetten kan bij Instellingen › Uiterlijk en letters › Tv-stand.");
}

/* Een toetsenbord op het scherm: in de tv-stand is er alleen een muis */
const TV_TOETSEN = ["1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM.,'"];
function tvToetsenbord(veld){
  let el = $("#tvtoetsen");
  if (!el){
    el = document.createElement("div"); el.id = "tvtoetsen"; el.setAttribute("role", "group");
    el.innerHTML = `<div class="tvt-rijen">${TV_TOETSEN.map(r => `<div class="tvt-rij">${[...r].map(c => `<button type="button" class="tvt" data-c="${c}">${c}</button>`).join("")}</div>`).join("")}
      <div class="tvt-rij"><button type="button" class="tvt breed" data-actie="hoofd">⇧</button><button type="button" class="tvt spatie" data-c=" ">${esc(t("spatie"))}</button>
      <button type="button" class="tvt breed" data-actie="weg">⌫</button><button type="button" class="tvt breed hoofdknop" data-actie="ok">${esc(t("Klaar"))} ↵</button></div></div>`;
    document.body.appendChild(el);
    el.addEventListener("pointerdown", e => e.preventDefault());       /* het tekstvak blijft actief */
    el.addEventListener("click", e => {
      const b = e.target.closest(".tvt"); if (!b) return;
      const v = S.tvVeld; if (!v) return;
      GELUID.speel("tik");
      const zet = (waarde, pos) => { v.value = waarde; v.setSelectionRange(pos, pos); v.dispatchEvent(new Event("input", {bubbles:true})); };
      const s = v.selectionStart ?? v.value.length, e2 = v.selectionEnd ?? s;
      if (b.dataset.c !== undefined){
        let c = b.dataset.c; if (!el.classList.contains("hoofd")) c = c.toLowerCase();
        zet(v.value.slice(0, s) + c + v.value.slice(e2), s + 1);
        if (el.classList.contains("hoofd")) el.classList.remove("hoofd");
      } else if (b.dataset.actie === "weg"){
        if (s === e2 && s > 0) zet(v.value.slice(0, s - 1) + v.value.slice(e2), s - 1); else zet(v.value.slice(0, s) + v.value.slice(e2), s);
      } else if (b.dataset.actie === "hoofd") el.classList.toggle("hoofd");
      else if (b.dataset.actie === "ok"){
        v.dispatchEvent(new KeyboardEvent("keydown", {key:"Enter", bubbles:true}));
        const f = v.closest("form"); if (f) f.requestSubmit ? f.requestSubmit() : f.submit();
        tvToetsenbordWeg();
      }
    });
  }
  S.tvVeld = veld; el.hidden = false;
  el.classList.toggle("hoofd", !veld.value);              /* eerste letter vanzelf een hoofdletter */
  document.body.classList.add("toetsenbordopen");
  /* het tekstvak net onder de kop van de pagina zetten, boven het toetsenbord */
  setTimeout(() => {
    const h = $("#hoofd"); if (!h || !h.contains(veld)) return;
    const hr = h.getBoundingClientRect(), vr = veld.getBoundingClientRect(), schaal = h.offsetHeight / (hr.height || 1);
    const kop = $("#kopbalk");
    const ruimte = Math.max(0, (kop && !kop.hidden ? kop.getBoundingClientRect().bottom - hr.top : 0)) + 30;
    h.scrollTo({top: h.scrollTop + (vr.top - hr.top - ruimte) * schaal, behavior: "smooth"});
  }, 60);
}
function tvToetsenbordWeg(){ const el = $("#tvtoetsen"); if (el) el.hidden = true; S.tvVeld = null; document.body.classList.remove("toetsenbordopen"); }
document.addEventListener("focusin", e => {
  const v = e.target;
  if (!(S.start && S.start.inst.tv_modus)) return;
  if (v.matches && v.matches('input[type="text"], input[type="search"], input[type="email"], input:not([type]), textarea')) tvToetsenbord(v);
});
document.addEventListener("focusout", e => { setTimeout(() => { const a = document.activeElement; if (!a || !a.matches || !a.matches("input, textarea")) tvToetsenbordWeg(); }, 150); });
