/* ======================================================================
   Welkomstrondleiding: de eerste keer dat de app opent (en later opnieuw
   via Instellingen). Eerst een groot "hallo", daarna stap voor stap de
   belangrijkste keuzes. Alles wat u kiest, ziet u meteen veranderen.
   ====================================================================== */

/* Kleine voorbeeldschermpjes voor licht, donker en automatisch */
function miniScherm(soort){
  const binnen = `<div class="mb"><i></i><u></u></div><div class="mi"><s></s><s></s></div>`;
  if (soort === "auto") return `<div class="minischerm auto" aria-hidden="true">${binnen}<div class="helft minischerm donker">${binnen}</div></div>`;
  return `<div class="minischerm ${soort === "donker" ? "donker" : ""}" aria-hidden="true">${binnen}</div>`;
}
const THEMA_OPTIES = [["licht", "Licht", "zon", "Lichte achtergrond, zoals een krant"],
                      ["donker", "Donker", "maan", "Rustig voor de ogen, ook ’s avonds"],
                      ["auto", "Automatisch", "half", "Volgt de instelling van Windows"]];
function themaKeuzeHTML(huidig){
  return `<div class="themakeuze">${THEMA_OPTIES.map(([id, naam, icoon, uitleg]) =>
    `<button type="button" class="themaoptie" data-thema-kies="${id}" aria-pressed="${huidig === id}">${miniScherm(id)}<span>${ic(icoon)} ${naam}</span><span class="tuitleg">${uitleg}</span></button>`).join("")}</div>`;
}
function bindThemaKeuze(root, I, live){
  root.querySelectorAll("[data-thema-kies]").forEach(b => b.addEventListener("click", () => {
    I.thema = b.dataset.themaKies;
    root.querySelectorAll("[data-thema-kies]").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    if (live) zetThema(I, true);
  }));
}

/* ---------- Taal en land ---------- */
const TAAL_LAND = {nl:"NL", en:"GB", de:"DE", fr:"FR"};
const TAAL_VLAG = {nl:"NL", en:"GB", de:"DE", fr:"FR"};
function vlag(code){
  const s = {
    NL:'<rect width="60" height="10" fill="#AE1C28"/><rect y="10" width="60" height="10" fill="#fff"/><rect y="20" width="60" height="10" fill="#21468B"/>',
    DE:'<rect width="60" height="10" fill="#000"/><rect y="10" width="60" height="10" fill="#DD0000"/><rect y="20" width="60" height="10" fill="#FFCE00"/>',
    FR:'<rect width="20" height="30" fill="#002654"/><rect x="20" width="20" height="30" fill="#fff"/><rect x="40" width="20" height="30" fill="#ED2939"/>',
    GB:'<rect width="60" height="30" fill="#012169"/><path d="M0,0 60,30M60,0 0,30" stroke="#fff" stroke-width="6"/><path d="M0,0 60,30M60,0 0,30" stroke="#C8102E" stroke-width="2.4"/><path d="M30,0v30M0,15h60" stroke="#fff" stroke-width="10"/><path d="M30,0v30M0,15h60" stroke="#C8102E" stroke-width="6"/>',
  }[code] || "";
  return `<svg class="vlag" viewBox="0 0 60 30" aria-hidden="true" preserveAspectRatio="none">${s}</svg>`;
}
function taalLandHTML(I){
  return `<div class="taalblok"><p class="instlabel notrans">Language · Taal · Sprache · Langue</p>
    <div class="keuzes taalkeuze notrans" role="group" aria-label="Language">${S.start.talen.map(l => `<button type="button" data-taal="${l.code}" aria-pressed="${l.code === I.taal}">${vlag(TAAL_VLAG[l.code])}<b>${esc(l.naam)}</b></button>`).join("")}</div>
    <p class="instlabel">${esc(t("Land"))}</p>
    <div class="keuzes landkeuze" role="group" aria-label="${esc(t("Land"))}">${S.start.landen.map(l => `<button type="button" data-land="${l.code}" aria-pressed="${l.code === I.land}">${vlag(l.code)}<b>${esc(t(l.naam))}</b></button>`).join("")}</div></div>`;
}
async function wisselTaalLand(taal, land){
  const nu = S.start.inst;
  if (taal === nu.taal && land === nu.land) return;
  document.body.classList.add("taalwissel");
  try { await api("/api/instellingen", {taal, land, taalgekozen:true}); } catch(e){ document.body.classList.remove("taalwissel"); toast(e.message); return; }
  location.reload();
}
function bindTaalLand(root){
  if (!root) return;
  root.querySelectorAll("[data-taal]").forEach(b => b.onclick = () => {
    const taal = b.dataset.taal, I = S.start.inst;
    /* bij een andere taal ook het bijpassende land, tenzij er bewust een ander land gekozen is */
    const land = I.land === TAAL_LAND[I.taal] ? TAAL_LAND[taal] : I.land;
    wisselTaalLand(taal, land);
  });
  root.querySelectorAll("[data-land]").forEach(b => b.onclick = () => wisselTaalLand(S.start.inst.taal, b.dataset.land));
}

function openSetup(){
  if ($("#setup")) return;
  if (S.view && ["instellingen", "interesses"].includes(S.view.soort)) ga({soort:"home"});
  lade(false);
  const I = JSON.parse(JSON.stringify(S.start.inst));
  ["geluiden", "animaties"].forEach(k => { if (I[k] === undefined) I[k] = true; });
  I.thema = I.thema || "auto"; I.geluid_volume = I.geluid_volume || "normaal";
  I.accent = I.accent || "blauw"; I.lettertype = I.lettertype || "standaard";
  ["home_carrousel", "home_inhetkort", "home_interesses", "home_snel", "uitslagen", "afbeeldingen"].forEach(k => { if (I[k] === undefined) I[k] = true; });
  const optie = (k, icoon, naam, uitleg) => `<button class="su-optie" type="button" data-su-aan="${k}" aria-pressed="${!!I[k]}"><span class="su-optie-ic">${ic(icoon)}</span><b>${esc(naam)}</b><span>${esc(uitleg)}</span><em class="su-aanuit" data-aan="${esc(t("Aan"))}" data-uit="${esc(t("Uit"))}"></em></button>`;
  const stemmen = S.start.stemmen.filter(s => S.start.edge || s.id === "windows");
  if (!stemmen.some(s => s.id === I.stem) && stemmen.length) I.stem = stemmen[0].id;
  const keuze = (sleutel, opties) => `<div class="keuzes" data-su-keuze="${sleutel}" data-sleutel="${sleutel}">${opties.map(o => `<button type="button" data-waarde='${JSON.stringify(o[0])}' aria-pressed="${I[sleutel] === o[0]}">${esc(o[1])}</button>`).join("")}</div>`;

  const STAPPEN = [
    {id:"uiterlijk", ic:"half", kleur:"#5E35B1", titel:"Hoe wilt u dat de app eruitziet?",
     sub:"Klik op een voorbeeld. U ziet het meteen veranderen.", html: themaKeuzeHTML(I.thema)},
    {id:"letters", ic:"letters", kleur:"#1E88E5", titel:"Hoe groot wilt u de letters?",
     sub:"Klik op de knoppen tot u de tekst prettig kunt lezen.",
     html:`<div class="su-letters"><button class="su-rondknop" id="suKleiner" type="button" aria-label="Letters kleiner">A−</button>
       <div class="su-voorbeeld"><b>Storm trekt vannacht over het land</b><p>Het KNMI waarschuwt voor zware windstoten. In het noorden kan het verkeer last hebben van omgewaaide bomen.</p></div>
       <button class="su-rondknop groot" id="suGroter" type="button" aria-label="Letters groter">A+</button></div>
       <div class="schakels su-midden"><button class="schakel" type="button" data-su-aan="hoog_contrast" aria-pressed="${!!I.hoog_contrast}">Hoog contrast: gele letters op zwart</button></div>`},
    {id:"stijl", ic:"ster", kleur:"#00897B", titel:"Kies uw kleur en letters",
     sub:"Klik op een kleur en een lettertype. U ziet het meteen.",
     html:`<p class="su-label">Kleur</p><div class="su-midden">${keuze("accent", [["blauw", "Blauw"], ["groen", "Groen"], ["paars", "Paars"], ["rood", "Rood"], ["grijs", "Grijs"]])}</div>
       <p class="su-label">Lettertype</p><div class="su-midden">${keuze("lettertype", [["standaard", "Standaard"], ["duidelijk", "Extra duidelijk"], ["klassiek", "Klassiek"]])}</div>
       <div class="schakels su-midden" style="margin-top:1.2rem"><button class="schakel" type="button" data-su-aan="knoppen_groot" aria-pressed="${!!I.knoppen_groot}">Grotere knoppen</button>
       <button class="schakel" type="button" data-su-aan="eenvoudig" aria-pressed="${!!I.eenvoudig}">Eenvoudige weergave: alleen grote knoppen</button></div>`},
    {id:"woonplaats", ic:"pin", kleur:"#D84315", titel:"Waar woont u?",
     sub:"Dan ziet u het nieuws uit uw eigen regio en het weer bij u in de buurt. Typ de eerste letters en kies uw woonplaats uit de lijst.", html: plaatsBlok(I)},
    {id:"interesses", ic:"hart", kleur:"#D64550", titel:"Wat vindt u interessant?",
     sub:"Kies zoveel als u wilt. Bij ‘Voor u’ ziet u dan meer van dit nieuws.", html: tegels(I.interesses || [])},
    {id:"voorpagina", ic:"home", kleur:"#3949AB", titel:"Wat wilt u op de voorpagina zien?",
     sub:"Zet aan wat u wilt zien. Wat uit staat, laat de app weg. U kunt dit later altijd veranderen.",
     html:`<div class="su-opties su-opties3">${optie("home_carrousel", "raster", "Grote foto’s", "De belangrijkste berichten bovenaan")}
       ${optie("home_inhetkort", "krant", "In het kort", "Het nieuws in een paar zinnen")}
       ${optie("home_interesses", "hart", "Uw interesses", "Berichten die bij u passen")}
       ${optie("home_snel", "puzzel", "Snelknoppen", "Voetbal, radio en spellen")}
       ${optie("uitslagen", "bal", "Voetbaluitslagen", "De laatste uitslagen en live stand")}
       ${optie("afbeeldingen", "vergroot", "Foto’s", "Foto’s bij de berichten")}</div>`},
    {id:"voorlezen", ic:"luid", kleur:"#2E7D32", titel:"Welke stem leest het nieuws voor?",
     sub: S.start.edge ? "Klik op ‘Luister’ om een stem te horen. Kies daarna de stem die u het prettigst vindt." : "De app leest het nieuws voor met de stem van uw computer. Klik op ‘Luister’ om hem te horen.",
     html:`<div class="stemmen su-stemmen">${stemmen.map(s => `<div class="stemkaart"><button class="stemkies" type="button" data-su-stem="${esc(s.id)}" aria-pressed="${s.id === I.stem}"><b>${esc(s.naam)}</b><span>${esc(s.sub)}</span></button>
       <button class="knop klein" type="button" data-su-proef="${esc(s.id)}">${ic("play")} Luister</button></div>`).join("")}</div>
       <p class="su-label">Hoe snel?</p>${keuze("voorleessnelheid", [["langzaam", "Langzaam"], ["normaal", "Normaal"], ["snel", "Snel"]])}`},
    {id:"geluid", ic:"noot", kleur:"#C27400", titel:"Geluidjes en bewegingen",
     sub:"Een zacht geluidje als u ergens op klikt, en rustige, vloeiende overgangen tussen de schermen.",
     html:`<div class="su-opties">
       <button class="su-optie" type="button" data-su-aan="geluiden" aria-pressed="${!!I.geluiden}"><span class="su-optie-ic">${ic("noot")}</span><b>Geluidjes</b><span>Een zacht tikje bij elke klik</span><em class="su-aanuit" data-aan="${esc(t("Aan"))}" data-uit="${esc(t("Uit"))}"></em></button>
       <button class="su-optie" type="button" data-su-aan="animaties" aria-pressed="${!!I.animaties}"><span class="su-optie-ic">${ic("ster")}</span><b>Bewegingen</b><span>Vloeiende overgangen</span><em class="su-aanuit" data-aan="${esc(t("Aan"))}" data-uit="${esc(t("Uit"))}"></em></button></div>
       <p class="su-label">Hoe hard?</p><div class="rij su-midden">${keuze("geluid_volume", [["zacht", "Zacht"], ["normaal", "Normaal"], ["luid", "Luid"]])}<button class="knop" type="button" id="suProef">${ic("play")} Laat horen</button></div>`},
    {id:"klaar", ic:null, titel:"U bent er klaar voor", sub:"Alles is ingesteld. U kunt het later altijd veranderen bij Instellingen.", html:`<ul class="su-overzicht" id="suOverzicht"></ul>`},
  ];

  const el = document.createElement("div");
  el.id = "setup"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", "Welkom bij Nieuws voor Iedereen");
  const taalNu = S.start.talen.find(l => l.code === I.taal) || S.start.talen[0];
  el.innerHTML = `<div class="su-achter" aria-hidden="true"><i class="b1"></i><i class="b2"></i><i class="b3"></i></div>
    <div class="su-taalhoek"><button class="su-taalknop notrans" type="button" id="suTaalknop" aria-expanded="false">${vlag(TAAL_VLAG[taalNu.code])}<span>${esc(taalNu.naam)}</span>${ic("verder")}</button>
      <div class="su-taalpaneel" id="suTaalpaneel" hidden>${taalLandHTML(I)}</div></div>
    <section class="su-hallo" id="suHallo">
      ${LOGO}
      <svg class="su-schrift" viewBox="0 0 900 250" role="img" aria-label="Hallo"><text x="450" y="185" text-anchor="middle">hallo</text></svg>
      <h1 class="su-welkom">Welkom bij Nieuws voor Iedereen</h1>
      <p class="su-intro">Rustig en overzichtelijk: nieuws, radio, tv en spellen.</p>
      <button class="su-start" type="button" id="suStart"><span>Beginnen</span>${ic("verder")}</button>
      <button class="su-later" type="button" id="suLater">Overslaan en meteen beginnen</button>
    </section>
    <div class="su-kaart" id="suKaart" hidden>
      <div class="su-voortgang"><div class="su-balk"><i id="suBalk"></i></div><span id="suStapTekst"></span></div>
      <div class="su-podium">${STAPPEN.map((s, k) => `<section class="su-stap" data-stap="${s.id}" aria-hidden="true">
        ${s.ic ? `<div class="su-icoon" style="--c:${s.kleur}">${ic(s.ic)}</div>` : `<svg class="su-vink" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52"/><path d="M37 62l16 16 31-33"/></svg>`}
        <h2 tabindex="-1">${esc(s.titel)}</h2><p class="su-sub">${esc(s.sub)}</p><div class="su-inhoud">${s.html}</div></section>`).join("")}</div>
      <div class="su-knoppen"><button class="knop" type="button" id="suTerug">${ic("vorig")} Terug</button>
        <button class="knop hoofd" type="button" id="suVerder"><span>Verder</span>${ic("verder")}</button></div>
    </div>`;
  document.body.appendChild(el);
  const stapEls = [...el.querySelectorAll(".su-stap")];
  let i = -1;

  /* Wat u kiest, ziet u meteen */
  const live = () => {
    Object.assign(S.start.inst, {thema:I.thema, tekstgrootte:I.tekstgrootte, hoog_contrast:I.hoog_contrast, geluiden:I.geluiden, animaties:I.animaties, geluid_volume:I.geluid_volume});
    pasStijlToe({...S.start.inst, accent:I.accent, lettertype:I.lettertype, knoppen_groot:I.knoppen_groot});
    document.documentElement.style.setProperty("--fs", Math.round(I.tekstgrootte * 1.17) + "px");
    zetThema(I, true);
    document.body.classList.toggle("contrast", !!I.hoog_contrast);
    document.body.classList.toggle("anim", animatiesAan());
  };
  bindThemaKeuze(el, I, false);
  el.querySelectorAll("[data-thema-kies]").forEach(b => b.addEventListener("click", live));
  el.querySelectorAll("[data-su-aan]").forEach(b => b.addEventListener("click", () => {
    const k = b.dataset.suAan; I[k] = !I[k]; b.setAttribute("aria-pressed", I[k] ? "true" : "false"); live();
    if (k === "geluiden" && I.geluiden) GELUID.speel("aan");
  }));
  el.querySelectorAll("[data-su-keuze]").forEach(g => g.querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
    I[g.dataset.suKeuze] = JSON.parse(b.dataset.waarde);
    g.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false")); live();
  })));
  $("#suKleiner").onclick = () => { I.tekstgrootte = Math.max(12, I.tekstgrootte - 2); live(); };
  $("#suGroter").onclick = () => { I.tekstgrootte = Math.min(40, I.tekstgrootte + 2); live(); };
  $("#suProef").onclick = () => GELUID.speel("nieuws", {altijd:true, volume:I.geluid_volume});
  el.querySelectorAll("[data-su-stem]").forEach(b => b.onclick = () => {
    I.stem = b.dataset.suStem; el.querySelectorAll("[data-su-stem]").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
  });
  el.querySelectorAll("[data-su-proef]").forEach(b => b.onclick = () => {
    const oud = b.innerHTML; b.disabled = true;
    b.innerHTML = `<i class="draai" aria-hidden="true"></i> Even geduld…`;
    let terug = false; const herstel = () => { if (terug) return; terug = true; b.disabled = false; b.innerHTML = oud; };
    setTimeout(herstel, 12000);
    leesVoor("Goedemorgen! Welkom bij Nieuws voor Iedereen. Het is nu 09:45, en het wordt vandaag 8°.", {stem:b.dataset.suProef, snelheid:I.voorleessnelheid, bijDeel:herstel});
  });
  bindDrukknoppen(el.querySelector('[data-stap="interesses"]'));
  const plaatsOk = bindPlaats(I);

  function overzicht(){
    const naam = (THEMA_OPTIES.find(t => t[0] === I.thema) || THEMA_OPTIES[2])[1];
    const stem = stemmen.find(s => s.id === I.stem);
    const n = gekozen().length;
    $("#suOverzicht").innerHTML = [
      ["pin", "Woonplaats", I.woonplaats || "Nog niet ingesteld"],
      ["half", "Weergave", naam + (I.hoog_contrast ? ", hoog contrast" : "")],
      ["ster", "Kleur en letters", t(I.accent[0].toUpperCase() + I.accent.slice(1)) + ", " + t({standaard:"Standaard", duidelijk:"Extra duidelijk", klassiek:"Klassiek"}[I.lettertype])],
      ["home", "Voorpagina", ["home_carrousel", "home_inhetkort", "home_interesses", "home_snel", "uitslagen", "afbeeldingen"].filter(k => I[k]).length + " " + t("van de 6 onderdelen aan")],
      ["hart", "Interesses", n ? `${n} gekozen` : "Nog niets gekozen"],
      ["luid", "Stem", stem ? stem.naam : "Stem van de computer"],
      ["noot", "Geluidjes", I.geluiden ? "Aan" : "Uit"],
    ].map(([icoon, a, b]) => `<li>${ic(icoon)}<b>${esc(a)}</b><span>${esc(b)}</span></li>`).join("");
  }
  const gekozen = () => [...el.querySelectorAll("[data-int]")].filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.dataset.int);

  function naar(n){
    if (n < 0 || n >= stapEls.length || n === i) return;
    if (stapEls[n].dataset.stap === "klaar") overzicht();
    i = n;
    stapEls.forEach((s, k) => { s.classList.toggle("links", k < n); s.classList.toggle("actief", k === n); s.setAttribute("aria-hidden", k === n ? "false" : "true"); s.inert = k !== n; });
    $("#suBalk").style.width = Math.round(100 * (n + 1) / stapEls.length) + "%";
    $("#suStapTekst").textContent = `Stap ${n + 1} van ${stapEls.length}`;
    $("#suTerug").style.visibility = n === 0 ? "hidden" : "visible";
    const laatste = n === stapEls.length - 1;
    $("#suVerder").querySelector("span").textContent = laatste ? "Begin met lezen" : "Verder";
    $("#suVerder").classList.toggle("laatste", laatste);
    if (laatste) GELUID.speel("klaar");
    setTimeout(() => { const h = stapEls[n].querySelector("h2"); if (h) h.focus({preventScroll:true}); }, 60);
  }
  $("#suTerug").onclick = () => naar(i - 1);
  $("#suVerder").onclick = () => {
    if (stapEls[i].dataset.stap === "woonplaats" && !plaatsOk()){ toast("Kies uw woonplaats uit de lijst, of maak het vak leeg om dit over te slaan"); return; }
    if (i === stapEls.length - 1) klaar(); else naar(i + 1);
  };
  el.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.target.closest("input, button, textarea") && !$("#suKaart").hidden){ e.preventDefault(); $("#suVerder").click(); }
  });

  /* Van "hallo" naar de stappen */
  const naarStappen = () => {
    $("#suHallo").classList.add("weg");
    const hoek = el.querySelector(".su-taalhoek"); if (hoek) hoek.hidden = true;
    setTimeout(() => { $("#suHallo").hidden = true; $("#suKaart").hidden = false; herstart($("#suKaart"), "in"); naar(0); }, animatiesAan() ? 420 : 0);
  };
  $("#suStart").onclick = naarStappen;
  bindTaalLand(el.querySelector("#suTaalpaneel"));
  $("#suTaalknop").onclick = () => { const p = $("#suTaalpaneel"); p.hidden = !p.hidden; $("#suTaalknop").setAttribute("aria-expanded", String(!p.hidden)); };
  $("#suLater").onclick = async () => { await bewaarInst({eerste_start:false, gezien_versie:S.start.versie_app}); sluit(); };
  GELUID.speel("welkom");
  setTimeout(() => { const s = $("#suStart"); if (s) s.focus({preventScroll:true}); }, animatiesAan() ? 2600 : 50);

  async function klaar(){
    $("#suVerder").disabled = true;
    try {
      await bewaarInst({thema:I.thema, tekstgrootte:I.tekstgrootte, hoog_contrast:I.hoog_contrast, geluiden:I.geluiden, animaties:I.animaties,
        geluid_volume:I.geluid_volume, stem:I.stem, voorleessnelheid:I.voorleessnelheid, interesses:gekozen(),
        woonplaats:I.woonplaats, provincie:I.provincie, lat:I.lat, lon:I.lon, eerste_start:false, gezien_versie:S.start.versie_app,
        accent:I.accent, lettertype:I.lettertype, knoppen_groot:I.knoppen_groot, home_carrousel:I.home_carrousel, home_inhetkort:I.home_inhetkort,
        home_interesses:I.home_interesses, home_snel:I.home_snel, uitslagen:I.uitslagen, afbeeldingen:I.afbeeldingen, eenvoudig:I.eenvoudig});
    } catch(e){ $("#suVerder").disabled = false; toast("Opslaan lukte niet: " + e.message); return; }
    sluit();
    gaNaar("home");
    setTimeout(() => toast("Alles is klaar. Veel leesplezier!"), 500);
  }
  function sluit(){
    stopSpraak();
    el.classList.add("weg");
    setTimeout(() => el.remove(), animatiesAan() ? 650 : 0);
  }
}
