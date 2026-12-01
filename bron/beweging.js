/* ======================================================================
   Beweging: vloeiende overgangen, licht/donker, laadbalk, volledig scherm
   Uit te zetten bij Instellingen > Geluiden en beweging. Staat Windows op
   "minder animaties", dan blijft alles vanzelf stil staan.
   ====================================================================== */
const wacht = ms => new Promise(r => setTimeout(r, ms));
const rustigOS = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function animatiesAan(){ return !!(S.start && S.start.inst && S.start.inst.animaties !== false) && !rustigOS(); }

/* Laat een laadscherm altijd even staan, zodat duidelijk is dát er iets geladen wordt */
async function minstens(belofte, ms){
  const [r] = await Promise.all([belofte, wacht(ms == null ? 650 : ms)]);
  return r;
}

/* ---------------- Licht, donker of automatisch ---------------- */
const donkerMedia = matchMedia("(prefers-color-scheme: dark)");
function isDonker(I){
  I = I || S.start.inst;
  if (I.thema === "donker") return true;
  if (I.thema === "licht") return false;
  return S.sysDonker != null ? S.sysDonker : donkerMedia.matches;
}
function zetThema(I, animeer){
  const d = isDonker(I);
  document.documentElement.style.colorScheme = d ? "dark" : "light";
  if (document.body.classList.contains("donker") === d) return;
  const wissel = () => document.body.classList.toggle("donker", d);
  if (animeer && animatiesAan() && document.startViewTransition) document.startViewTransition(wissel);
  else wissel();
}
donkerMedia.addEventListener("change", e => { S.sysDonker = e.matches; if (S.start) zetThema(S.start.inst, true); });
function systeemThema(waarde){
  if (waarde == null || waarde === S.sysDonker) return;
  S.sysDonker = waarde; if (S.start) zetThema(S.start.inst, true);
}

/* ---------------- Overgang tussen schermen ---------------- */
const IN_KLASSEN = ["in-rechts", "in-links", "in-fade", "in-zacht"];
const OPKOMERS = ".lijst > *, .tegels > *, .paneel, .vak, .weerdagen > *, .tijdlijn > *, .snelrij > *, .grotetegels > *, .puzzelkeuze > *, .zenders > *, .waarschuwingen > *, .weernu, .leeg, .stemmen > *, .ochtendlijst > *, .inhetkort > li";
function viewId(v){ return !v ? "" : v.soort === "rubriek" ? v.id : v.soort; }
function bepaalRichting(oud, nieuw){
  if (!oud) return "in-fade";
  if (nieuw.soort === "artikel") return oud.soort === "artikel" && nieuw.i < oud.i ? "in-links" : "in-rechts";
  if (oud.soort === "artikel") return "in-links";
  const volgorde = $$(".pil").map(p => p.dataset.ga);
  const a = volgorde.indexOf(viewId(oud)), b = volgorde.indexOf(viewId(nieuw));
  if (a === b && a >= 0) return "in-zacht";
  if (a >= 0 && b >= 0) return b > a ? "in-rechts" : "in-links";
  return "in-fade";
}
function nieuweView(oud, nieuw){ S.animRichting = bepaalRichting(oud, nieuw); S.gaTijd = performance.now(); }
function animeerInhoud(){
  const el = $("#inhoud");
  if (!animatiesAan()){ el.classList.remove(...IN_KLASSEN); return; }
  let k = null;
  if (S.animRichting){ k = S.animRichting; S.animRichting = null; }
  else if (performance.now() - (S.gaTijd || 0) < 6000){ k = "in-zacht"; S.gaTijd = 0; }
  if (!k) return;
  el.classList.remove(...IN_KLASSEN); void el.offsetWidth; el.classList.add(k);
  if (el.querySelector(".skelet")) return;
  let i = 0;
  el.querySelectorAll(OPKOMERS).forEach(x => { if (i < 14 && !x.closest(".skelet")){ x.style.setProperty("--i", i++); x.classList.add("opkomen"); } });
}
/* Een element opnieuw laten "ploppen" of inschuiven */
function herstart(el, klasse){ if (!el || !animatiesAan()) return; el.classList.remove(klasse); void el.offsetWidth; el.classList.add(klasse); }

/* ---------------- Laadbalk bovenaan (zoals op nieuwssites) ---------------- */
const STIL_LADEN = /^\/api\/(status|spraakstatus|jsfout|spraak|plaats|leer|verbinding)/;
let laadTeller = 0, laadKlaarTimer = null;
function laadStart(pad){
  if (STIL_LADEN.test(pad)) return false;
  laadTeller++; clearTimeout(laadKlaarTimer);
  const l = $("#laadlijn"); if (l && !l.classList.contains("bezig")){ l.classList.remove("klaar"); void l.offsetWidth; l.classList.add("bezig"); }
  return true;
}
function laadStop(){
  laadTeller = Math.max(0, laadTeller - 1);
  if (laadTeller) return;
  laadKlaarTimer = setTimeout(() => { const l = $("#laadlijn"); if (!l) return; l.classList.remove("bezig"); l.classList.add("klaar"); }, 120);
}

/* ---------------- Voetbaluitslagen: rustig doorlopende band ---------------- */
function uitslagenLoop(strip){
  if (!strip || !animatiesAan() || !strip.children.length) return;
  requestAnimationFrame(() => {
    const eenmaal = strip.innerHTML, perRonde = strip.children.length;
    strip.innerHTML = `<div class="looprij">${eenmaal}</div>`;
    strip.classList.add("loopt");
    const rij = strip.firstElementChild;
    /* Eén ronde moet breder zijn dan de strook, anders zie je het begin weer opduiken */
    let ronde = eenmaal, keer = 1;
    while (rij.scrollWidth < strip.clientWidth + 80 && keer < 10){ ronde += eenmaal; keer++; rij.innerHTML = ronde; }
    const aantal = rij.children.length;
    rij.innerHTML = ronde + ronde;                      /* twee keer achter elkaar: naadloos */
    [...rij.children].forEach((c, k) => { if (k >= perRonde) c.setAttribute("aria-hidden", "true"); });
    const afstand = rij.children[aantal].offsetLeft - rij.children[0].offsetLeft;
    rij.style.setProperty("--afstand", -afstand + "px");
    rij.style.animationDuration = Math.max(20, afstand / 30) + "s";   /* ongeveer 30 beeldpunten per seconde */
  });
}

/* ---------------- Volledig scherm (F11) ---------------- */
async function volledigScherm(viaToets, stil){
  if (S.start && S.start.inst.tv_modus){ if (!stil) tvNietSluiten(); return; }
  const r = await api("/api/volledig", {}).catch(() => ({ok:false}));
  if (r.ok) S.volledig = r.aan;
  else {
    if (viaToets) return;                            /* in Edge/Chrome regelt F11 dit zelf */
    if (!document.fullscreenElement){ await document.documentElement.requestFullscreen().catch(() => {}); S.volledig = true; }
    else { await document.exitFullscreen().catch(() => {}); S.volledig = false; }
  }
  zetVolledigKnop();
  if (!stil) toast(S.volledig ? "Volledig scherm. Druk op F11 of Esc om terug te gaan." : "Weer een gewoon venster");
}
function zetVolledigKnop(){
  const b = $("#volledigknop"); if (!b) return;
  b.innerHTML = ic(S.volledig ? "verklein" : "vergroot") + `<span>${S.volledig ? "Volledig scherm uit" : "Volledig scherm"}</span>`;
}
document.addEventListener("fullscreenchange", () => { S.volledig = !!document.fullscreenElement; zetVolledigKnop(); });
document.addEventListener("keydown", e => {
  if (e.key === "F11"){ e.preventDefault(); volledigScherm(true); }
  else if (e.key === "Escape" && S.volledig && !document.body.classList.contains("ttvol") && !document.body.classList.contains("spelvol-aan") && !document.querySelector(".dialoogscherm, #setup") && !$("#lade").classList.contains("open") && S.view && S.view.soort !== "artikel"){ volledigScherm(true); }
}, true);

/* ---------------- De eerste keer sluiten: met een tekening laten zien wat er gebeurt ---------------- */
function achtergrondTekening(){
  const plaats = S.start && S.start.inst.woonplaats;
  const kop = plaats ? t("Nieuws over {0}").replace("{0}", plaats) : t("Nieuws voor u");
  const logo = (x, y, m) => `<rect x="${x}" y="${y}" width="${m}" height="${m}" rx="${m * .22}" fill="#FFC53D"/>` + LOGO.replace("<svg", `<svg x="${x + m * .1}" y="${y + m * .1}" width="${m * .8}" height="${m * .8}"`);
  return `<svg class="agtekening" viewBox="0 0 560 300" role="img" aria-label="${esc(t("Tekening: het pictogram rechtsonder en een melding"))}">
    <rect x="1" y="1" width="558" height="298" rx="16" class="ag-scherm"/>
    <!-- melding -->
    <g class="ag-melding"><rect x="300" y="26" width="236" height="84" rx="12"/>${logo(314, 40, 30)}
      <text x="354" y="52" class="ag-titel notrans">${esc(kop.length > 22 ? kop.slice(0, 21) + "…" : kop)}</text>
      <rect x="354" y="64" width="160" height="8" rx="4" class="ag-lijn"/><rect x="354" y="80" width="118" height="8" rx="4" class="ag-lijn"/></g>
    <path d="M478 100 l0 30 l8 -8 l7 15 l6 -3 l-7 -14 l11 -1 z" class="ag-wijzer"/>
    <circle cx="526" cy="30" r="15" class="ag-nr"/><text x="526" y="36" class="ag-nrtekst notrans">2</text>
    <!-- uitklapmenu boven het pijltje -->
    <g class="ag-vak"><rect x="356" y="176" width="140" height="62" rx="10"/>
      <rect x="370" y="192" width="30" height="30" rx="7" class="ag-ander"/><rect x="452" y="192" width="30" height="30" rx="7" class="ag-ander"/>
      <rect x="406" y="187" width="40" height="40" rx="9" class="ag-ring"/>${logo(410, 191, 32)}</g>
    <circle cx="452" cy="170" r="15" class="ag-nr"/><text x="452" y="176" class="ag-nrtekst notrans">1</text>
    <!-- taakbalk -->
    <rect x="1" y="252" width="558" height="47" class="ag-balk"/>
    <rect x="22" y="264" width="24" height="24" rx="5" class="ag-start"/>
    <rect x="200" y="266" width="20" height="20" rx="4" class="ag-ander"/><rect x="230" y="266" width="20" height="20" rx="4" class="ag-ander"/><rect x="260" y="266" width="20" height="20" rx="4" class="ag-ander"/>
    <rect x="410" y="260" width="32" height="32" rx="7" class="ag-pijlvak"/><path d="M418 280 l8 -8 l8 8" class="ag-pijl"/>
    <text x="510" y="274" class="ag-klok notrans">${new Date().getHours()}:${String(new Date().getMinutes()).padStart(2, "0")}</text>
    <text x="510" y="289" class="ag-klok klein notrans">${new Date().getDate()}-${new Date().getMonth() + 1}</text>
  </svg>`;
}
function achtergrondUitleg(){
  if (document.querySelector(".aguitleg")) return;
  lade(false); GELUID.speel("tik");
  const sluit = async extra => { S.afsluitenOk = true; stopSpraak(); stopRadio(); if (S.start) S.start.achtergrond_uitgelegd = true; await api("/api/afsluiten", {uitgelegd:true, ...extra}).catch(() => ({ok:false})); };
  const el = dialoog("De app blijft voor u klaarstaan", `${achtergrondTekening()}
    <ol class="agstappen">
      <li><b class="notrans">1</b><span>${esc(t("Het venster gaat dicht, maar de app blijft heel zuinig aan. U vindt hem rechtsonder in de taakbalk: klik op het pijltje en dan op het pictogram om hem weer te openen."))}</span></li>
      <li><b class="notrans">2</b><span>${esc(t("Zo krijgt u meldingen over nieuws uit uw buurt, weeralarm en spelletjes. Klik op een melding en het artikel opent meteen."))}</span></li>
      <li><b class="notrans">3</b><span>${esc(t("Wilt u de app helemaal uitzetten? Klik dan met de rechtermuisknop op het pictogram en kies ‘Helemaal afsluiten’."))}</span></li></ol>`,
    [{t:"Nee, blijven"}, {t:"Liever helemaal afsluiten", f:() => sluit({helemaal:true, niet_achtergrond:true})},
     {t:"Begrepen, venster sluiten", ic:"vink", hoofd:true, f:() => sluit({})}]);
  el.classList.add("aguitleg");
}

/* ---------------- Afsluiten, met de vraag of u het zeker weet ---------------- */
function vraagAfsluiten(){
  if (S.start && S.start.inst.tv_modus){ tvNietSluiten(); return; }
  if (document.querySelector(".afsluitvraag")){ herstart(document.querySelector(".afsluitvraag .dialoogkaart"), "schud"); return; }
  lade(false); GELUID.speel("tik");
  if (S.start && S.start.systeemvak && S.start.inst.achtergrond && !S.start.achtergrond_uitgelegd){ achtergrondUitleg(); return; }
  if (S.start && S.start.windows && S.start.eigen_venster && S.start.inst.achtergrond){
    /* de app blijft rechtsonder klaarstaan voor meldingen */
    const sluit = async helemaal => { S.afsluitenOk = true; stopSpraak(); stopRadio(); await api("/api/afsluiten", {helemaal}).catch(() => ({ok:false})); };
    const el = dialoog("Het venster sluiten?", `<div class="afsluitbeeld">${LOGO}<span class="afsluitic">${ic("aanuit")}</span></div>
      <p>De app blijft rechtsonder bij het pijltje klaarstaan, zodat u meldingen krijgt. Klik daar op het pictogram om hem weer te openen.</p>`,
      [{t:"Nee, blijven"}, {t:"Helemaal afsluiten", f:() => sluit(true)}, {t:"Venster sluiten", ic:"aanuit", hoofd:true, f:() => sluit(false)}]);
    el.classList.add("afsluitvraag");
    return;
  }
  const el = dialoog("Weet u zeker dat u wilt afsluiten?", `<div class="afsluitbeeld">${LOGO}<span class="afsluitic">${ic("aanuit")}</span></div>
    <p>Het programma wordt gesloten. Uw bewaarde artikelen en instellingen blijven bewaard. Tot de volgende keer!</p>`,
    [{t:"Nee, blijven"}, {t:"Ja, afsluiten", ic:"aanuit", hoofd:true, f: async () => {
      S.afsluitenOk = true; stopSpraak(); stopRadio();
      const r = await api("/api/afsluiten", {}).catch(() => ({ok:false}));
      if (!r.eigen_venster){ window.close(); setTimeout(() => inhoud(`<div class="leeg"><h2>Het programma is afgesloten</h2><p>U kunt dit venster nu sluiten.</p></div>`), 400); }
    }}]);
  el.classList.add("afsluitvraag");
  const nee = [...el.querySelectorAll(".dialoogknoppen button")].find(b => !b.classList.contains("hoofd"));
  if (nee) setTimeout(() => nee.focus(), 40);      /* Enter betekent: blijven */
}
/* In Edge/Chrome vraagt de browser het zelf bij het kruisje; het eigen venster doet dat met een eigen vraag */
window.addEventListener("beforeunload", e => { if (S.start && !S.start.eigen_venster && !S.afsluitenOk){ e.preventDefault(); e.returnValue = ""; } });
