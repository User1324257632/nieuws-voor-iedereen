/* ======================================================================
   Luisteren (radio en muziek), tv kijken en live voetbal
   ====================================================================== */

/* ---------------- Radio, met reserve-adressen ---------------- */
const initialen = naam => (naam || "?").replace(/^NPO\s+/i, "").replace(/[^A-Za-z0-9% ]/g, "").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase() || "R";
S.zenderMap = {};
function onthoudZenders(lijst){ (lijst || []).forEach(z => { S.zenderMap[z.id] = z; }); }
function zenderKnop(z){
  return `<button class="zender" type="button" data-zender="${esc(z.id)}" style="--c:${esc(z.kleur || "#455A64")}">
    <span class="zlogo"><span class="zinit${(z.kort || "").length > 2 ? " lang" : ""}">${esc(z.kort || initialen(z.naam))}</span>${z.logo ? `<img src="${esc(z.logo)}" alt="" loading="lazy" onerror="this.remove()">` : ""}</span>
    <span class="ztekst"><b>${esc(z.naam)}</b><span>${esc(z.sub || "")}</span></span><span class="zplay">${ic("play")}</span></button>`;
}
function speelRadio(z){
  if (!z) return;
  stopSpraak();
  if (S.radio && S.radio.id === z.id){ stopRadio(); return; }
  S.radio = z; S.radioUrls = [z.url, ...(z.alt || [])].filter((u, i, a) => u && a.indexOf(u) === i); S.radioPoging = 0;
  probeerRadio();
}
function probeerRadio(){
  const z = S.radio; if (!z) return;
  clearTimeout(S.radioTimer);
  const url = S.radioUrls[S.radioPoging];
  if (!url){
    toast(`${z.naam} is nu niet te bereiken. Probeer het later nog eens, of kies een andere zender.`);
    GELUID.speel("fout"); stopRadio(); return;
  }
  S.radioLaden = true; werkBalkenBij(); markeerZenders();
  speler.src = url; speler.volume = S.volume ?? .8;
  speler.play().catch(() => {});
  /* Komt er na 12 seconden nog niets, dan het volgende adres proberen */
  S.radioTimer = setTimeout(() => { if (S.radio === z && S.radioLaden){ S.radioPoging++; probeerRadio(); } }, 12000);
}
function stopRadio(){
  if (!S.radio) return;
  clearTimeout(S.radioTimer);
  S.radio = null; S.radioLaden = false; speler.pause(); speler.removeAttribute("src"); speler.load();
  werkBalkenBij(); markeerZenders();
}
speler.addEventListener("error", () => { if (S.radio && speler.getAttribute("src")){ S.radioPoging++; probeerRadio(); } });
speler.addEventListener("playing", () => { if (S.radio){ clearTimeout(S.radioTimer); S.radioLaden = false; werkBalkenBij(); markeerZenders(); } });
function markeerZenders(){
  $$("[data-zender]").forEach(b => {
    const aan = S.radio && S.radio.id === b.dataset.zender;
    b.classList.toggle("aan", !!aan); b.classList.toggle("verbinden", !!(aan && S.radioLaden));
    const p = b.querySelector(".zplay");
    if (p) p.innerHTML = aan ? (S.radioLaden ? `<i class="draai" aria-hidden="true"></i>` : ic("stop")) : ic("play");
  });
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-zender]"); if (!b) return;
  speelRadio(S.zenderMap[b.dataset.zender] || (S.start.zenders || []).find(z => z.id === b.dataset.zender));
});

VIEWS.luisteren = async v => {
  if (S.start.inst.tv_modus){ ga({soort:"home"}); return; }
  zetKop("Luisteren", "Radio, muziek en het nieuws voorgelezen.");
  onthoudZenders(S.start.zenders);
  inhoud(`<section class="vak luisterkaart">
      <div class="lk-kop"><span class="lk-ic">${ic("luid")}</span><div><h2>Het nieuws voorgelezen</h2>
      <p class="vaksub">De app leest de belangrijkste berichten één voor één voor, net als een radiojournaal. U kunt gewoon doorlezen of iets anders doen.</p></div></div>
      <p style="margin:.2rem 0 .6rem;font-weight:600">Welk nieuws?</p>
      <div class="rij"><div class="keuzes" id="rmbron"><button type="button" aria-pressed="true" data-b="algemeen">Laatste nieuws</button>${S.start.omroep_nu ? `<button type="button" aria-pressed="false" data-b="regio">${esc(S.start.omroep_nu)}</button>` : ""}<button type="button" aria-pressed="false" data-b="aanbevolen">Voor u</button><button type="button" aria-pressed="false" data-b="sport">Sport</button></div>
      <button class="knop hoofd groot" type="button" id="rmstart">${ic("play")} Begin met voorlezen</button></div></section>
    <section class="zoekzender"><h2 class="tussen" style="margin:0 0 .6rem">Radio en muziek</h2>
      <div class="rij"><input class="veld" id="zenderzoek" placeholder="Zoek een zender of soort muziek, bijvoorbeeld ‘jazz’" aria-label="Zoek een zender">
      <button class="knop" type="button" id="zenderzoekknop">${ic("zoek")} Zoeken</button></div><div id="zoekzenders"></div></section>
    <div id="zenderlijst"><p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>De zenders worden klaargezet…</p></div>
    <p class="uitleg">${S.start.land.code === "NL" ? "Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid. Op zaterdag en zondag hoort u op NPO Radio 1 live voetbal in ‘Langs de Lijn’." : "Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid."}</p>`);
  bindDrukknoppen($("#inhoud"));
  $("#rmstart").onclick = () => { const b = $("#rmbron [aria-pressed='true']"); startRadiomodus(b ? b.dataset.b : "algemeen"); };
  const zoek = async () => {
    const q = $("#zenderzoek").value.trim(); if (q.length < 2) return;
    $("#zoekzenders").innerHTML = `<p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>Bezig met zoeken…</p>`;
    try {
      const d = await api("/api/radiozoek?q=" + encodeURIComponent(q));
      onthoudZenders(d.zenders);
      $("#zoekzenders").innerHTML = d.zenders.length ? `<h3 class="zgroep">Gevonden</h3><div class="zenders">${d.zenders.map(zenderKnop).join("")}</div>`
        : `<p class="melding">Geen zender gevonden met ‘${esc(q)}’. Probeer een andere naam of een soort muziek, zoals ‘klassiek’ of ‘schlager’.</p>`;
      markeerZenders();
    } catch(e){ $("#zoekzenders").innerHTML = `<p class="melding">Zoeken lukte niet. Is de computer verbonden met internet?</p>`; }
  };
  $("#zenderzoekknop").onclick = zoek;
  $("#zenderzoek").onkeydown = e => { if (e.key === "Enter") zoek(); };
  const toon = d => {
    if (S.view !== v || !$("#zenderlijst")) return;
    onthoudZenders(d.zenders);
    $("#zenderlijst").innerHTML = d.groepen.map(g => {
      const lijst = d.zenders.filter(z => z.groep === g.id); if (!lijst.length) return "";
      return `<h3 class="zgroep">${esc(g.naam)}</h3><div class="zenders">${lijst.map(zenderKnop).join("")}</div>`;
    }).join("");
    markeerZenders();
  };
  try {
    const d = S.zenderData || await api("/api/zenders"); S.zenderData = d; toon(d);
    /* De logo's en actuele adressen komen soms een paar tellen later binnen */
    if (!d.zenders.some(z => z.logo)) setTimeout(async () => { try { const n = await api("/api/zenders"); if (n.zenders.some(z => z.logo)){ S.zenderData = n; toon(n); } } catch(e){} }, 9000);
  } catch(e){ toon({zenders:S.start.zenders, groepen:[{id:"nieuws", naam:"Zenders"}, {id:"hits", naam:""}, {id:"vroeger", naam:""}, {id:"nl", naam:""}, {id:"rustig", naam:""}]}); }
};

/* ---------------- Tv kijken ---------------- */
async function kijk(id){
  stopRadio(); stopSpraak();
  try { const r = await api("/api/kijk", {id}); toast(`${r.naam} wordt geopend in een eigen venster…`); }
  catch(e){ toast("Openen lukte niet: " + e.message); }
}
VIEWS.kijken = v => {
  if (S.start.inst.tv_modus){ ga({soort:"home"}); return; }
  const L = S.start.land;
  zetKop("Tv kijken", L.code === "NL" ? "Kijk live naar NPO 1, 2 en 3. De zender opent in een eigen, groot venster." : "Kijk live televisie. De zender opent in een eigen, groot venster.");
  const tv = L.tv;
  inhoud(`<div class="tvtegels">${tv.map(([id, nr, naam, sub, kl]) => `<button class="tvtegel" type="button" data-kijk="${id}" style="--c:${kl}">
      <span class="tvnr">${nr}</span><span class="tvtekst"><b>${naam}</b><span>${sub}</span></span><span class="tvplay">${ic("play")} Kijken</span></button>`).join("")}</div>
    <section class="vak" style="margin-top:1.4rem"><div class="vakkop"><h2>Meer om te kijken</h2></div>
      <div class="kijkrij">
        ${L.tv_meer.map(([id, naam]) => `<button class="knop" type="button" data-kijk="${esc(id)}">${ic("tv")} ${esc(naam)}</button>`).join("")}
        <button class="knop" type="button" data-ga="voetbal">${ic("bal")} Voetbal live</button>
      </div></section>
    <p class="uitleg">Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app. ${esc(L.tv_uitleg)}</p>`);
  $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
};

/* ---------------- Voetbal live ---------------- */
VIEWS.voetbal = async v => {
  zetKop("Voetbal live", "Uitslagen van vandaag. Wedstrijden die bezig zijn, worden vanzelf bijgewerkt.",
    [{t:"Vernieuwen", ic:"vernieuw", f:() => laadVoetbal(v, true)}]);
  v.filter = v.filter || "alles";
  laden("De wedstrijden worden opgehaald…", true);
  await laadVoetbal(v);
  clearInterval(S.voetbalTimer);
  S.voetbalTimer = setInterval(() => {
    if (S.view !== v){ clearInterval(S.voetbalTimer); return; }
    if (!document.hidden) laadVoetbal(v, false, true);
  }, 30000);
};
async function laadVoetbal(v, vers, stil){
  let d;
  try { const p = api("/api/voetbal" + (vers ? "?vers=1" : "")); d = stil ? await p : await minstens(p, 600); }
  catch(e){ if (!stil) fout("Het voetbal kon niet worden opgehaald", "Controleer de internetverbinding.", () => laadVoetbal(v, true)); return; }
  if (S.view !== v) return;
  const oud = S.voetbalScores || {}, nieuw = {}, goals = [];
  for (const w of d.wedstrijden){
    const k = w.thuis.score + "-" + w.uit.score; nieuw[w.id] = k;
    if (oud[w.id] !== undefined && oud[w.id] !== k && w.live) goals.push(w.id);
  }
  S.voetbalScores = nieuw; v.data = d;
  toonVoetbal(v, goals);
  if (goals.length){
    const w = d.wedstrijden.find(x => x.id === goals[0]);
    GELUID.speel("nieuws");
    toast(`Doelpunt! ${w.thuis.naam} ${w.thuis.score} – ${w.uit.score} ${w.uit.naam}`);
  }
}
function vbKaart(w, goal){
  const kant = k => `<div class="vbploeg ${k}">${w[k].logo ? `<img src="${esc(w[k].logo)}" alt="" onerror="this.style.visibility='hidden'">` : `<span class="vbgeen"></span>`}<b>${esc(w[k].naam)}</b></div>`;
  const doelp = (w.doelpunten || []).length ? `<div class="vbgoals">${["thuis", "uit"].map(k => `<ul class="${k}">${w.doelpunten.filter(g => g.kant === k).map(g =>
      `<li>${ic("bal")} ${esc(g.minuut)} ${esc(g.speler)}${g.soort === "pen" ? " (strafschop)" : g.soort === "eigen" ? " (eigen doelpunt)" : ""}</li>`).join("")}</ul>`).join("")}</div>` : "";
  return `<article class="vbkaart${w.live ? " live" : ""}${goal ? " goal" : ""}" data-wedstrijd="${esc(w.code)}|${esc(w.id)}" tabindex="0" role="button" aria-label="${esc(w.thuis.naam)} tegen ${esc(w.uit.naam)}, meer informatie">
    <div class="vbkop"><span>${esc(w.competitie)}</span>${w.live ? `<span class="vblive"><i aria-hidden="true"></i>${esc(w.status)}</span>` : `<span>${esc(w.status)}</span>`}</div>
    <div class="vbmidden">${kant("thuis")}<div class="vbscore">${w.staat === "pre" ? `<span class="vbtijd">${esc(w.status)}</span>` : `${esc(w.thuis.score)}<i>–</i>${esc(w.uit.score)}`}</div>${kant("uit")}</div>${doelp}<span class="vbmeer">Goals, kaarten en opstelling ${ic("verder")}</span></article>`;
}
function toonVoetbal(v, goals){
  const d = v.data, f = v.filter;
  const lijst = d.wedstrijden.filter(w => f === "alles" || (f === "nl" ? w.nederlands : !w.nederlands));
  const groep = (titel, staat) => { const l = lijst.filter(w => w.staat === staat); return l.length ? `<h2 class="tussen">${titel}</h2><div class="vbraster">${l.map(w => vbKaart(w, goals.includes(w.id))).join("")}</div>` : ""; };
  const r1 = S.zenderMap.radio1 || (S.start.zenders || []).find(z => z.id === "radio1");
  if (d.regio_radio) onthoudZenders([d.regio_radio]);
  const scroll = $("#hoofd").scrollTop;
  const NLD = S.start.land.code === "NL";
  inhoud(`<div class="rij vbfilter"><div class="keuzes" id="vbfilter">${[["alles", "Alle wedstrijden"], ["nl", NLD ? "Nederlands voetbal" : "Uit eigen land"], ["buiten", "Buitenland"]].map(([k, n]) =>
      `<button type="button" data-f="${k}" aria-pressed="${f === k}">${n}</button>`).join("")}</div><span class="vbbij">Bijgewerkt om ${esc(d.bijgewerkt)}</span></div>
    <section class="vak vbmedia"><div class="vakkop"><h2>Live meeluisteren of kijken</h2></div>
      <div class="kijkrij">
        ${r1 ? `<button class="knop hoofd" type="button" data-zender="radio1">${ic("radio")} Luister live: NPO Radio 1</button>` : ""}
        ${d.regio_radio ? `<button class="knop" type="button" data-zender="regio">${ic("radio")} ${esc(d.regio_radio.naam)}</button>` : ""}
        ${NLD ? `<button class="knop" type="button" data-kijk="noslive">${ic("tv")} NOS Live (gratis)</button>
        <button class="knop" type="button" data-kijk="npo1">${ic("tv")} NPO 1</button>
        <button class="knop" type="button" data-kijk="espn">${ic("tv")} ESPN</button>
        <button class="knop" type="button" data-kijk="ziggo">${ic("tv")} Ziggo Sport</button>
        <button class="knop" type="button" data-kijk="viaplay">${ic("tv")} Viaplay</button>` : [...S.start.land.tv_meer.filter(x => /sport/i.test(x[0])), ...S.start.land.tv.slice(0, 2)].map(x =>
          `<button class="knop" type="button" data-kijk="${esc(x[0])}">${ic("tv")} ${esc(x.length > 2 ? x[2] : x[1])}</button>`).join("")}
      </div>
      ${NLD ? `<p class="vaksub" style="margin:.8rem 0 0">Op de radio hoort u veel wedstrijden gratis live op NPO Radio 1. Live voetbal op tv is meestal alleen te zien met een abonnement:
        de Eredivisie bij ESPN, de Champions League onder andere bij Ziggo Sport. Oranje en grote toernooien zijn vaak gratis te zien bij de NOS op NPO 1.
        Bij ESPN, Ziggo Sport en Viaplay logt u in met uw eigen account.</p>` : `<p class="vaksub" style="margin:.8rem 0 0">Live voetbal op tv is vaak alleen te zien met een abonnement. Grote toernooien zijn meestal gratis te zien bij de publieke omroep.</p>`}</section>
    ${groep("Nu bezig", "in")}${groep("Nog te spelen vandaag", "pre")}${groep("Afgelopen", "post")}
    ${lijst.length ? "" : `<div class="leeg"><h2>Geen wedstrijden</h2><p>Er staan vandaag geen wedstrijden op het programma in deze keuze.</p></div>`}`);
  $("#hoofd").scrollTop = scroll;
  $$("#vbfilter [data-f]").forEach(b => b.onclick = () => { v.filter = b.dataset.f; toonVoetbal(v, []); });
  $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
  markeerZenders();
}

/* ---------------- Eén wedstrijd: verloop, opstelling en statistieken ---------------- */
document.addEventListener("click", e => {
  const k = e.target.closest("[data-wedstrijd]"); if (!k) return;
  e.stopPropagation();
  const [code, id] = k.dataset.wedstrijd.split("|");
  if (S.view.soort === "voetbal") S.voetbalScroll = $("#hoofd").scrollTop;
  ga({soort:"wedstrijd", code, id, tab:"verloop", terugNaar: S.view.soort === "voetbal" ? "voetbal" : "home"});
}, true);

const GEBEURTENIS = {
  goal:["Doelpunt", "bal"], pen:["Doelpunt uit strafschop", "bal"], eigen:["Eigen doelpunt", "bal"], penmis:["Strafschop gemist", "kruis"],
  geel:["Gele kaart", ""], tweedegeel:["Tweede gele kaart, dus rood", ""], rood:["Rode kaart", ""], wissel:["Wissel", ""], var:["Videoscheidsrechter", "tv"],
};
function kaartje(soort){ return soort === "geel" ? `<span class="kaartje geel"></span>` : soort === "rood" ? `<span class="kaartje rood"></span>` : soort === "tweedegeel" ? `<span class="kaartje geel"></span><span class="kaartje rood"></span>` : ""; }
function gebIcoon(soort){
  if (["geel", "rood", "tweedegeel"].includes(soort)) return `<span class="gbic kaart">${kaartje(soort)}</span>`;
  if (soort === "wissel") return `<span class="gbic wissel"><b>↑</b><i>↓</i></span>`;
  return `<span class="gbic ${soort}">${ic((GEBEURTENIS[soort] || ["", "bal"])[1] || "bal")}</span>`;
}

VIEWS.wedstrijd = async v => {
  zetKop("Wedstrijd", "", [{t: v.terugNaar === "voetbal" ? "Alle wedstrijden" : "Terug", ic:"vorig", f:() => ga({soort: v.terugNaar || "voetbal"}, v.terugNaar === "voetbal" ? S.voetbalScroll : 0)},
                          {t:"Vernieuwen", ic:"vernieuw", f:() => laadWedstrijd(v, true)}]);
  laden("De wedstrijd wordt opgehaald…", true);
  await laadWedstrijd(v);
  clearInterval(S.wedstrijdTimer);
  S.wedstrijdTimer = setInterval(() => {
    if (S.view !== v){ clearInterval(S.wedstrijdTimer); return; }
    if (!document.hidden && v.data && v.data.live) laadWedstrijd(v, false, true);
  }, 30000);
};
async function laadWedstrijd(v, vers, stil){
  let d;
  try { const p = api(`/api/wedstrijd?code=${encodeURIComponent(v.code)}&id=${encodeURIComponent(v.id)}${vers ? "&vers=1" : ""}`); d = stil ? await p : await minstens(p, 500); }
  catch(e){ if (!stil) fout("De wedstrijd kon niet worden opgehaald", "Probeer het zo nog eens.", () => laadWedstrijd(v, true)); return; }
  if (S.view !== v || !d.thuis || !d.uit) return;
  const oud = v.data, goal = oud && (oud.thuis.score !== d.thuis.score || oud.uit.score !== d.uit.score);
  v.data = d;
  toonWedstrijd(v, goal);
  if (goal){ GELUID.speel("nieuws"); toast(`Doelpunt! ${d.thuis.naam} ${d.thuis.score} – ${d.uit.score} ${d.uit.naam}`); }
}
function toonWedstrijd(v, goal){
  const d = v.data, scroll = $("#hoofd").scrollTop;
  $("#titel").textContent = `${d.thuis.naam} – ${d.uit.naam}`;
  const scorers = k => d.gebeurtenissen.filter(g => g.kant === k && ["goal", "pen", "eigen"].includes(g.soort))
    .map(g => `<li>${ic("bal")} ${esc(g.speler)} ${esc(g.minuut)}${g.soort === "pen" ? " (strafschop)" : g.soort === "eigen" ? " (eigen doelpunt)" : ""}</li>`).join("");
  const rood = k => d.gebeurtenissen.filter(g => g.kant === k && ["rood", "tweedegeel"].includes(g.soort)).map(g => `<li>${kaartje("rood")} ${esc(g.speler)} ${esc(g.minuut)}</li>`).join("");
  const ploeg = k => `<div class="wdploeg">${d[k].logo ? `<img src="${esc(d[k].logo)}" alt="" onerror="this.style.visibility='hidden'">` : ""}<b>${esc(d[k].naam)}</b><ul class="wdscorers">${scorers(k)}${rood(k)}</ul></div>`;
  const tabs = [["verloop", "Verloop"], ["opstelling", "Opstelling"], ["stats", "Statistieken"]];
  inhoud(`<section class="wdkop${d.live ? " live" : ""}${goal ? " goal" : ""}">
      <div class="wdmeta"><span>${esc(d.competitie)}</span>${d.live ? `<span class="vblive"><i aria-hidden="true"></i>${esc(d.status)}</span>` : `<span class="wdstatus">${esc(d.status)}</span>`}</div>
      <div class="wdmidden">${ploeg("thuis")}<div class="wdscore">${d.staat === "pre" ? `<span class="vbtijd">${esc(d.status)}</span>` : `${esc(d.thuis.score)}<i>–</i>${esc(d.uit.score)}`}</div>${ploeg("uit")}</div>
      ${d.stadion ? `<p class="wdplek">${ic("pin")} ${esc(d.stadion)}${d.plaats ? `, ${esc(d.plaats)}` : ""}${d.toeschouwers ? ` · ${Number(d.toeschouwers).toLocaleString("nl-NL")} toeschouwers` : ""}</p>` : ""}
    </section>
    <div class="rij wdtabs"><div class="keuzes" id="wdtabs">${tabs.map(([k, n]) => `<button type="button" data-tab="${k}" aria-pressed="${v.tab === k}">${n}</button>`).join("")}</div>
      ${d.live ? `<span class="vbbij">Wordt vanzelf bijgewerkt · ${esc(d.bijgewerkt)}</span>` : ""}</div>
    <div id="wdinhoud">${v.tab === "opstelling" ? wdOpstelling(d) : v.tab === "stats" ? wdStats(d) : wdVerloop(d)}</div>`);
  $("#hoofd").scrollTop = scroll;
  $$("#wdtabs [data-tab]").forEach(b => b.onclick = () => { v.tab = b.dataset.tab; toonWedstrijd(v, false); });
}
function wdVerloop(d){
  const lijst = d.gebeurtenissen.filter(g => g.soort !== "aftrap" || d.gebeurtenissen.length < 3);
  if (!lijst.length) return `<div class="leeg"><h2>${d.staat === "pre" ? "Nog niet begonnen" : "Nog niets gebeurd"}</h2><p>${d.staat === "pre" ? "Zodra de wedstrijd begint, ziet u hier de doelpunten, kaarten en wissels." : "Er zijn nog geen doelpunten, kaarten of wissels."}</p></div>`;
  return `<ol class="tijdlijnwd">${lijst.map(g => {
    if (["rust", "einde", "aftrap"].includes(g.soort)) return `<li class="tlscheid"><span>${g.soort === "rust" ? "Rust" : g.soort === "einde" ? "Einde wedstrijd" : "Aftrap"}</span></li>`;
    const [naam] = GEBEURTENIS[g.soort] || [g.soort];
    const tekst = g.soort === "wissel"
      ? `<b class="erin">${esc(g.speler)}</b><span class="eruit">${esc(g.extra)}</span>`
      : `<b>${esc(g.speler)}</b>${g.extra && ["goal", "pen"].includes(g.soort) ? `<span>Aangever: ${esc(g.extra)}</span>` : ""}`;
    return `<li class="tl ${g.kant || "midden"} ${g.soort}"><div class="tlkaart">${gebIcoon(g.soort)}<div class="tltekst"><span class="tlsoort">${esc(naam)}</span>${tekst}</div></div><span class="tlmin">${esc(g.minuut)}</span></li>`;
  }).join("")}</ol>`;
}
function wdOpstelling(d){
  if (!d.thuis.spelers.length) return `<div class="leeg"><h2>Opstelling nog niet bekend</h2><p>Meestal komt de opstelling ongeveer een uur voor de aftrap.</p></div>`;
  const tekstKleur = hex => { const n = parseInt(hex.slice(1), 16); const r = n >> 16, g = (n >> 8) & 255, b = n & 255; return (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#111" : "#fff"; };
  let kl = {thuis: d.thuis.kleur, uit: d.uit.kleur};
  if (kl.thuis.toLowerCase() === kl.uit.toLowerCase()) kl.uit = d.uit.kleur2;
  const helft = k => {
    const basis = d[k].spelers.filter(s => s.basis);
    const linies = [0, 1, 2, 3, 4, 5].map(l => basis.filter(s => s.linie === l).sort((a, b) => a.plek - b.plek));
    const rijen = (k === "thuis" ? linies : linies.slice().reverse()).filter(r => r.length);   /* thuis links (keeper links), uit rechts */
    return `<div class="veldhelft ${k}">${rijen.map(r => `<div class="linie">${r.map(s => `<div class="speler" title="${esc(s.naam)}">
        <span class="shirt" style="background:${kl[k]};color:${tekstKleur(kl[k])}">${esc(s.nr)}${s.goals ? `<i class="sp-goal">${ic("bal")}${s.goals > 1 ? s.goals : ""}</i>` : ""}${s.rood ? `<i class="sp-kaart">${kaartje("rood")}</i>` : s.geel ? `<i class="sp-kaart">${kaartje("geel")}</i>` : ""}${s.eruit ? `<i class="sp-wissel">↓</i>` : ""}</span>
        <span class="spnaamwd">${esc(s.kort)}</span></div>`).join("")}</div>`).join("")}</div>`;
  };
  const wissels = k => {
    const l = d[k].spelers.filter(s => !s.basis);
    return `<div class="wissellijst"><h3>${esc(d[k].naam)}${d[k].formatie ? ` <span>${esc(d[k].formatie)}</span>` : ""}</h3><p class="wdklein">Wissels</p><ul>${l.map(s => `<li class="${s.erin ? "erin" : ""}"><span class="wnr">${esc(s.nr)}</span>${esc(s.naam)}${s.erin ? ` <b>↑ ingevallen</b>` : ""}${s.goals ? ` ${ic("bal")}` : ""}${s.geel ? ` ${kaartje("geel")}` : ""}${s.rood ? ` ${kaartje("rood")}` : ""}</li>`).join("") || "<li>Geen wissels bekend</li>"}</ul></div>`;
  };
  return `<div class="opstelling"><div class="voetbalveld" role="img" aria-label="Opstelling op het veld">
      <div class="veldnaam links">${esc(d.thuis.naam)}${d.thuis.formatie ? ` · ${esc(d.thuis.formatie)}` : ""}</div>
      <div class="veldnaam rechts">${esc(d.uit.naam)}${d.uit.formatie ? ` · ${esc(d.uit.formatie)}` : ""}</div>
      ${helft("thuis")}<div class="middenlijn"></div>${helft("uit")}</div>
    <div class="wissels">${wissels("thuis")}${wissels("uit")}</div></div>`;
}
function wdStats(d){
  if (!d.stats.length) return `<div class="leeg"><h2>Nog geen statistieken</h2><p>Die komen zodra de wedstrijd bezig is.</p></div>`;
  return `<div class="wdstats"><div class="wdstatkop"><b>${esc(d.thuis.naam)}</b><b>${esc(d.uit.naam)}</b></div>${d.stats.map(s => {
    const tot = s.a + s.b, pa = tot ? Math.round(100 * s.a / tot) : 50;
    return `<div class="stat"><div class="statrij"><b class="${s.a > s.b ? "meer" : ""}">${esc(s.thuis)}</b><span>${esc(s.naam)}</span><b class="${s.b > s.a ? "meer" : ""}">${esc(s.uit)}</b></div>
      <div class="statbalk"><i class="t" style="width:${pa}%"></i><i class="u" style="width:${100 - pa}%"></i></div></div>`;
  }).join("")}</div>`;
}
document.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches && e.target.matches("[data-wedstrijd]")) e.target.click(); });
