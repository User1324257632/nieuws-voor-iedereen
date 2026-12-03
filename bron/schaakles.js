/* ======================================================================
   Schaken: partij terugkijken (analyse) en training
   ====================================================================== */
const skVeldIndex = v => (8 - +v[1]) * 8 + "abcdefgh".indexOf(v[0]);
function skFen(fen){
  const [bord, beurt, rok, ep] = fen.split(" ");
  const b = [];
  for (const ch of bord.replace(/\//g, "")){ if (/\d/.test(ch)) for (let i = 0; i < +ch; i++) b.push(""); else b.push(ch); }
  return {b, beurt: beurt || "w", rokade:{K:(rok || "").includes("K"), Q:(rok || "").includes("Q"), k:(rok || "").includes("k"), q:(rok || "").includes("q")},
          ep: !ep || ep === "-" ? -1 : skVeldIndex(ep), rustig:0};
}
const skUci = z => skVeld(z.v) + skVeld(z.n);
const kleurNaamSk = k => k === "w" ? "wit" : "zwart";

/* =========================== PARTIJ TERUGKIJKEN =========================== */
const BEOORDELING = {
  boek:        {naam:"Boekzet",        teken:"📖", kl:"boek"},
  beste:       {naam:"Beste zet",      teken:"★", kl:"beste"},
  uitstekend:  {naam:"Uitstekend",     teken:"!!", kl:"uitstekend"},
  goed:        {naam:"Goede zet",      teken:"✓", kl:"goed"},
  plan:        {naam:"Slim plan",      teken:"!", kl:"plan"},
  onnauwkeurig:{naam:"Onnauwkeurig",   teken:"?!", kl:"onnauwkeurig"},
  fout:        {naam:"Fout",           teken:"?", kl:"fout"},
  gemist:      {naam:"Gemiste kans",   teken:"✗", kl:"gemist"},
  blunder:     {naam:"Blunder",        teken:"??", kl:"blunder"},
};
const winKans = cp => 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * cp)) - 1);
const begrens = s => Math.max(-1500, Math.min(1500, s));
/* De beste zet en zijn waarde (vanuit de speler die aan zet is) */
function skAnalyseStand(voor, diepte){
  const werk = skKopie(voor);
  let beste = null, bs = -1e9;
  for (const z of skLegaal(werk).sort((a, b) => skOrde(b) - skOrde(a))){
    const t = skDoe(werk, z); const s = -skZoek(werk, diepte - 1, -1e9, -bs, 1); skTerug(werk, z, t);
    if (s > bs){ bs = s; beste = z; }
  }
  return {beste, score: bs};
}
function skWaardeNa(voor, z, diepte){
  const werk = skKopie(voor); skDoe(werk, z);
  if (!skLegaal(werk).length) return skSchaak(werk) ? 99999 : 0;
  return -skZoek(werk, diepte - 1, -1e9, 1e9, 1);
}
function stukZin(z){ return `${stukNaam(z.p)} naar ${skVeld(z.n)}`; }
/* "uw paard", "zijn loper": als één geheel, zodat de vertaling het lidwoord goed kan verbuigen */
const bez = (wie, p) => wie + " " + stukNaam(p);

/* In gewone woorden: wat er goed of fout was, en wat beter was */
function skWaarom(a, mens){
  const {voor, z, beste, verlies, soort} = a;
  const ik = voor.beurt, tegen = ik === "w" ? "b" : "w", isMens = ik === mens;
  const wie = isMens ? "u" : "de computer", Wie = isMens ? "U" : "De computer", zijn = isMens ? "uw" : "zijn", Zijn = isMens ? "Uw" : "Zijn";
  const tegenNaam = isMens ? "de computer" : "u", tegenZijn = isMens ? "zijn" : "uw";
  const na = skKopie(voor); skDoe(na, z);
  const regels = [];
  if (["boek", "beste", "uitstekend", "goed"].includes(soort)){
    if (soort === "boek") regels.push("Een bekende openingszet. Prima!");
    else if (soort === "beste") regels.push(isMens ? "Precies de zet die de computer ook zou kiezen." : "Dit was de sterkste zet in deze stelling.");
    if (!skLegaal(na).length && skSchaak(na)) regels.push("Schaakmat!");
    else if (z.x) regels.push(isMens ? `U slaat ${bez("zijn", z.x)} op ${skVeld(z.n)}.` : `De computer slaat ${bez("uw", z.x)} op ${skVeld(z.n)}.`);
    else if (skSchaak(na)) regels.push("Dat geeft schaak.");
    else if (skAangevallen(voor.b, z.v, tegen) && !skAangevallen(na.b, z.n, tegen) && z.p.toLowerCase() !== "p") regels.push(`Zo staat ${bez(zijn, z.p)} weer veilig.`);
    else if (soort !== "boek" && soort !== "beste") regels.push("Een prima zet.");
    return {wat: regels.join(" "), beter: ""};
  }
  /* waarom was het niet goed? */
  const antwoord = skAnalyseStand(na, 2);
  if (antwoord.score > 50000) regels.push(isMens ? "Daarna kan de computer schaakmat zetten." : "Daarna kunt u schaakmat zetten.");
  else if (antwoord.beste && antwoord.beste.x && antwoord.beste.x.toLowerCase() !== "p" && antwoord.score > 80)
    regels.push(isMens ? `Daarna kan de computer ${bez("uw", antwoord.beste.x)} op ${skVeld(antwoord.beste.n)} slaan.` : `Daarna kunt u ${bez("zijn", antwoord.beste.x)} op ${skVeld(antwoord.beste.n)} slaan.`);
  else if (beste && beste.x && soort !== "onnauwkeurig") regels.push(isMens ? `U miste de kans om ${bez("zijn", beste.x)} op ${skVeld(beste.n)} te slaan.` : `De computer miste de kans om ${bez("uw", beste.x)} op ${skVeld(beste.n)} te slaan.`);
  else if (antwoord.beste && antwoord.beste.x) regels.push(isMens ? "Daarna kan de computer een pion winnen." : "Daarna kunt u een pion winnen.");
  else if (z.p.toLowerCase() === "k" && !z.rokade && a.i < 24) regels.push(isMens ? "In het begin met de koning lopen is gevaarlijk: hij staat dan minder veilig en u kunt niet meer rokeren." : "In het begin met de koning lopen is gevaarlijk: hij staat dan minder veilig en de computer kan niet meer rokeren.");
  else if (a.i < 16 && (z.p.toLowerCase() === "r" || (z.p.toLowerCase() === "p" && "abgh".includes(skVeld(z.v)[0]))))
    regels.push("In het begin kunt u beter eerst paarden en lopers in het spel brengen dan met torens of randpionnen schuiven.");
  else if (a.i < 16 && z.p.toLowerCase() === "q") regels.push("De dame vroeg in het spel brengen is riskant: ze kan makkelijk worden aangevallen.");
  else regels.push(verlies >= 100 ? (isMens ? `Hiermee verloor u ongeveer ${materiaalTekst(verlies)} aan waarde.` : `Hiermee verloor de computer ongeveer ${materiaalTekst(verlies)} aan waarde.`) : "Er was een iets betere zet.");
  /* wat was beter, en waarom? */
  let beter = "";
  if (beste){
    const nb = skKopie(voor); skDoe(nb, beste);
    let reden;
    if (!skLegaal(nb).length && skSchaak(nb)) reden = "Dat was direct schaakmat!";
    else if (a.besteScore > 50000) reden = isMens ? "Daarmee kon u in een paar zetten mat geven." : "Daarmee kon de computer in een paar zetten mat geven.";
    else if (beste.x) reden = isMens ? `Daarmee slaat u ${bez("zijn", beste.x)}.` : `Daarmee slaat de computer ${bez("uw", beste.x)}.`;
    else if (skSchaak(nb)) reden = "Dat geeft schaak en houdt het initiatief.";
    else if (beste.rokade) reden = isMens ? "Dan staat uw koning veilig." : "Dan staat zijn koning veilig.";
    else if (skAangevallen(voor.b, beste.v, tegen) && !skAangevallen(nb.b, beste.n, tegen) && beste.p.toLowerCase() !== "p") reden = isMens ? `Daarmee zet u ${bez("uw", beste.p)} in veiligheid.` : `Daarmee zet de computer ${bez("zijn", beste.p)} in veiligheid.`;
    else {
      /* valt de betere zet iets aan? */
      let doel = null;
      for (let k = 0; k < 64; k++){
        const p = nb.b[k]; if (!p || skKleur(p) !== tegen || p.toLowerCase() === "k" || p.toLowerCase() === "p") continue;
        if (skAangevallen(nb.b, k, ik) && !skAangevallen(voor.b, k, ik) && (!doel || SK_WAARDE[p.toLowerCase()] > SK_WAARDE[doel.p.toLowerCase()])) doel = {k, p};
      }
      const t = beste.p.toLowerCase(), eerst = ik === "w" ? 7 : 0;
      if (doel) reden = isMens ? `Daarmee valt u ${bez("zijn", doel.p)} op ${skVeld(doel.k)} aan.` : `Daarmee valt de computer ${bez("uw", doel.p)} op ${skVeld(doel.k)} aan.`;
      else if (a.i < 20 && "nb".includes(t) && (beste.v >> 3) === eerst) reden = `Zo komt ${bez(isMens ? "uw" : "zijn", beste.p)} in het spel.`;
      else if (a.i < 16 && t === "p" && "de".includes(skVeld(beste.n)[0])) reden = "Zo krijgt u meer ruimte in het midden.";
      else if (skAangevallen(na.b, beste.n, tegen) === false && skAangevallen(voor.b, beste.n, tegen)) reden = "Daarmee wordt een zwak punt verdedigd.";
      else reden = kies(["Daarmee blijft alles gedekt en staat het beter.", "Dat geeft een sterkere stelling.", "Daarna staan de stukken beter samen."]);
    }
    beter = `Beter was: ${beste.rokade ? "rokeren" : stukZin(beste)}. ${reden}`;
  }
  return {wat: regels.join(" "), beter};
}
/* Een zet die er in één keer slecht uitziet, kan onderdeel zijn van een plan: eerst iets weggeven,
   en een of twee zetten later meer terugwinnen. Daarom kijken we ook naar wat er daarna in de partij gebeurde. */
function planNakijken(lijst){
  const voorMij = (x, kl) => kl === "w" ? x.evalWit : -x.evalWit;
  lijst.forEach((a, i) => {
    if (!["onnauwkeurig", "fout", "blunder", "gemist"].includes(a.soort) || a.verlies < 90) return;
    for (const stap of [2, 4]){
      const later = lijst[i + stap]; if (!later || later.door !== a.door) break;
      /* maakte de tegenstander er tussendoor zelf een flinke fout? Dan was het geen plan, maar geluk */
      const tussen = lijst.slice(i + 1, i + stap).filter(x => x.door !== a.door);
      if (tussen.some(x => ["fout", "blunder"].includes(x.soort))) break;
      if (voorMij(later, a.door) >= a.voorWaarde - 60){ a.soort = "plan"; a.planNa = stap / 2; a.nauw = Math.max(a.nauw, 90); return; }
    }
  });
  /* een 'gemiste kans' direct na een plan was geen gemiste kans */
  lijst.forEach((a, i) => { if (a.soort === "gemist" && lijst[i - 1] && lijst[i - 1].soort === "plan") a.soort = a.basisSoort; });
}
function planWaarom(a, mens){
  const isMens = a.door === mens;
  const wat = isMens
    ? (a.planNa === 1 ? "Dit leek eerst een fout, want u gaf iets weg. Maar kijk naar de zet daarna: toen stond u er weer goed voor. Dat was een slim plan!"
                      : "Dit leek eerst een fout, want u gaf iets weg. Maar kijk naar de zetten daarna: twee zetten later stond u er weer goed voor. Dat was een slim plan!")
    : (a.planNa === 1 ? "Dit leek eerst een fout van de computer, maar met de zet daarna won hij het weer terug. Een slim plan."
                      : "Dit leek eerst een fout van de computer, maar twee zetten later won hij het weer terug. Een slim plan.");
  return {wat, beter: ""};
}
async function skAnalyseer(g, voortgang){
  if (g.analyse && g.analyse.klaar) return g.analyse;
  const lijst = [], partij = g.partij || [];
  let uciTot = [];
  for (let i = 0; i < partij.length; i++){
    const {voor, z} = partij[i];
    uciTot = uciTot.concat(skUci(z));
    const {beste, score} = skAnalyseStand(voor, 3);
    const zelfde = beste && beste.v === z.v && beste.n === z.n;
    const gespeeld = zelfde ? score : skWaardeNa(voor, z, 3);
    const verlies = Math.max(0, begrens(score) - begrens(gespeeld));
    const boek = OPENINGEN.some(o => o.zetten.length >= uciTot.length && o.zetten.slice(0, uciTot.length).join(" ") === uciTot.join(" "));
    let soort;
    if (boek && verlies <= 60) soort = "boek";
    else if (zelfde || verlies <= 8) soort = zelfde ? "beste" : "uitstekend";
    else if (verlies <= 50) soort = "goed";
    else if (verlies <= 120) soort = "onnauwkeurig";
    else if (verlies <= 300) soort = "fout";
    else soort = "blunder";
    const basisSoort = soort;
    /* gemiste kans: de tegenstander maakte net een fout, en die werd niet afgestraft */
    const vorige = lijst[i - 1];
    if (vorige && ["fout", "blunder"].includes(vorige.soort) && ["fout", "blunder", "onnauwkeurig"].includes(soort) && verlies >= 150) soort = "gemist";
    const evalWit = voor.beurt === "w" ? begrens(gespeeld) : -begrens(gespeeld);
    const winVoor = winKans(begrens(score)), winNa = winKans(begrens(gespeeld));
    const nauw = Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * Math.max(0, winVoor - winNa)) - 3.1669));
    lijst.push({i, voor, z, beste: zelfde ? z : beste, besteScore: score, verlies, soort, basisSoort, voorWaarde: begrens(score), evalWit, nauw, door: voor.beurt});
    if (voortgang) voortgang(i + 1, partij.length);
    await wacht(0);
    if (S.spel !== g) return null;
  }
  planNakijken(lijst);
  lijst.forEach(a => { const w = a.soort === "plan" ? planWaarom(a, g.mens) : skWaarom(a, g.mens); a.wat = w.wat; a.beter = w.beter; });
  g.analyse = {klaar:true, lijst};
  return g.analyse;
}
/* ---------- Dammen: elke zet nagaan ---------- */
function dmAnalyseStand(voor){
  const scores = dmZetten(voor).map(z => ({z, s: -dmZoek(dmDoe(voor, z), 3, -1e9, 1e9, 1, 6)}));
  scores.sort((a, b) => b.s - a.s);
  return scores;
}
const zelfdeDm = (a, b) => a && b && a.van === b.van && a.naar === b.naar && a.geslagen.join() === b.geslagen.join();
const schijven = n => n === 1 ? "één schijf" : `${n} schijven`;
function dmWaarom(a){
  const regels = [], na = dmDoe(a.voor, a.z), antw = dmZetten(na);
  const kl = a.voor.beurt, rij = Math.floor(a.z.naar / 10), kolom = a.z.naar % 10;
  if (a.z.geslagen.length) regels.push(`Er werd ${schijven(a.z.geslagen.length)} geslagen.`);
  if (Math.abs(a.voor.b[a.z.van]) === 1 && Math.abs(na.b[a.z.naar]) === 2) regels.push("De schijf werd een dam!");
  if (antw.length && antw[0].geslagen.length && !["beste", "uitstekend"].includes(a.soort))
    regels.push(`Daarna kon de tegenstander ${schijven(antw[0].geslagen.length)} slaan.`);
  if ((kolom === 0 || kolom === 9) && ["onnauwkeurig", "fout"].includes(a.soort) && !a.z.geslagen.length)
    regels.push("Een schijf aan de rand heeft maar één kant op om te gaan. In het midden staat hij sterker.");
  if (!regels.length){
    if (["beste", "uitstekend"].includes(a.soort)) regels.push(kies(["Een sterke zet.", "Precies goed.", "Dit had de computer ook gedaan."]));
    else if (a.soort === "goed") regels.push("Een prima zet.");
    else regels.push("Deze zet maakt de stelling wat zwakker.");
  }
  let beter = "";
  if (a.beste && !zelfdeDm(a.beste, a.z) && ["onnauwkeurig", "fout", "gemist", "blunder"].includes(a.soort)){
    const nb = dmDoe(a.voor, a.beste), ab = dmZetten(nb);
    let reden = "";
    if (a.beste.geslagen.length) reden = `Daarmee slaat u ${schijven(a.beste.geslagen.length)}.`;
    else if (Math.abs(nb.b[a.beste.naar]) === 2) reden = "Daarmee haalt u een dam.";
    else if (ab.length && ab[0].geslagen.length) reden = "Dat lijkt een offer: de ander móet slaan, maar daarna slaat u er meer terug. Zo’n combinatie heet een ‘slag’.";
    else if (antw.length && antw[0].geslagen.length) reden = "Dan blijven al uw schijven veilig staan.";
    else reden = "Zo blijven uw schijven beter bij elkaar.";
    beter = `Beter was: ${dmNotatie(a.beste)}. ${reden}`;
  }
  return {wat: regels.join(" "), beter};
}
async function dmAnalyseer(g, voortgang){
  if (g.analyse && g.analyse.klaar) return g.analyse;
  const lijst = [], partij = g.partij || [];
  for (let i = 0; i < partij.length; i++){
    const {voor, z} = partij[i];
    const scores = dmAnalyseStand(voor), best = scores[0];
    const eigen = scores.find(x => zelfdeDm(x.z, z)) || {s: best ? best.s : 0};
    const score = best ? best.s : 0, gespeeld = eigen.s;
    const verlies = Math.max(0, begrens(score) - begrens(gespeeld)), zelfde = best && zelfdeDm(best.z, z);
    let soort;
    if (scores.length === 1) soort = "goed";
    else if (zelfde || verlies <= 10) soort = zelfde ? "beste" : "uitstekend";
    else if (verlies <= 45) soort = "goed";
    else if (verlies <= 95) soort = "onnauwkeurig";
    else if (verlies <= 250) soort = "fout";
    else soort = "blunder";
    const basisSoort = soort;
    const vorige = lijst[i - 1];
    if (vorige && ["fout", "blunder"].includes(vorige.soort) && ["fout", "blunder", "onnauwkeurig"].includes(soort) && verlies >= 150) soort = "gemist";
    const door = voor.beurt === 1 ? "w" : "b";
    const evalWit = door === "w" ? begrens(gespeeld) : -begrens(gespeeld);
    const nauw = Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * Math.max(0, winKans(begrens(score)) - winKans(begrens(gespeeld)))) - 3.1669));
    lijst.push({i, voor, z, beste: best ? best.z : null, verlies, soort, basisSoort, voorWaarde: begrens(score), evalWit, nauw, door});
    if (voortgang) voortgang(i + 1, partij.length);
    await wacht(0);
    if (S.spel !== g) return null;
  }
  planNakijken(lijst);
  lijst.forEach(a => { const w = a.soort === "plan" ? planWaarom(a, g.mens) : dmWaarom(a); a.wat = w.wat; a.beter = w.beter; });
  g.analyse = {klaar:true, lijst};
  return g.analyse;
}
function dmPijl(z, mens){
  const pos = i => { let r = Math.floor(i / 10), c = i % 10; if (mens === "b"){ r = 9 - r; c = 9 - c; } return [(c + .5) * 80, (r + .5) * 80]; };
  const [x1, y1] = pos(z.van), [x2, y2] = pos(z.naar);
  const hoek = Math.atan2(y2 - y1, x2 - x1), lengte = Math.hypot(x2 - x1, y2 - y1) - 18;
  return `<svg class="skpijl" viewBox="0 0 800 800" aria-hidden="true"><defs><marker id="pijlpunt" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0 0L4 2L0 4z" fill="#2E9E5B"/></marker></defs>
    <line x1="${x1}" y1="${y1}" x2="${x1 + Math.cos(hoek) * lengte}" y2="${y1 + Math.sin(hoek) * lengte}" stroke="#2E9E5B" stroke-width="14" stroke-linecap="round" opacity=".85" marker-end="url(#pijlpunt)"/></svg>`;
}
/* Wat het terugkijken per spel anders doet */
const REVIEW = {
  schaken: {icoon:"schaak", analyseer:(g, v) => skAnalyseer(g, v), notatie:skNotatie,
    na: cur => { const s = skKopie(cur.voor); skDoe(s, cur.z); return s; }, begin: skNieuw,
    zelfde: (a, b) => a.v === b.v && a.n === b.n,
    bord(g, st, cur, pijl){
      const volgorde = [...Array(64).keys()]; if (g.mens === "b") volgorde.reverse();
      return `<div class="schaakbord review">${volgorde.map(k => {
        const p = st.b[k], r = k >> 3, c = k & 7, kl = ["veld", (r + c) % 2 === 0 ? "licht" : "donker"];
        if (cur && (k === cur.z.v || k === cur.z.n)) kl.push("vorige", cur.soort);
        const rand = (g.mens === "w" ? c === 0 : c === 7) ? `<span class="coord rij">${8 - r}</span>` : "";
        const lijn = (g.mens === "w" ? r === 7 : r === 0) ? `<span class="coord lijn">${"abcdefgh"[c]}</span>` : "";
        const merk = cur && k === cur.z.n ? `<span class="anmerk ${cur.soort}">${BEOORDELING[cur.soort].teken}</span>` : "";
        return `<span class="${kl.join(" ")}">${rand}${lijn}${p ? `<span class="stuk ${skWit(p) ? "wit" : "zwart"}">${SK_GLIEF[p.toLowerCase()]}︎</span>` : ""}${merk}</span>`;
      }).join("")}${pijl ? skPijl(cur.beste, g.mens) : ""}</div>`;
    }},
  dammen: {icoon:"dam", analyseer:(g, v) => dmAnalyseer(g, v), notatie:dmNotatie,
    na: cur => dmDoe(cur.voor, cur.z), begin: dmNieuw, zelfde: zelfdeDm,
    bord(g, st, cur, pijl){
      const volgorde = [...Array(100).keys()]; if (g.mens === "b") volgorde.reverse();
      return `<div class="dambord review">${volgorde.map(i => {
        const r = Math.floor(i / 10), c = i % 10, p = st.b[i];
        if ((r + c) % 2 === 0) return `<span class="veld licht"></span>`;
        const kl = ["veld", "donker"];
        if (cur && cur.z.pad && cur.z.pad.includes(i)) kl.push("vorige", cur.soort);
        else if (cur && (i === cur.z.van || i === cur.z.naar)) kl.push("vorige", cur.soort);
        if (cur && cur.z.geslagen.includes(i)) kl.push("weggeslagen");
        const merk = cur && i === cur.z.naar ? `<span class="anmerk ${cur.soort}">${BEOORDELING[cur.soort].teken}</span>` : "";
        return `<span class="${kl.join(" ")}"><span class="dmnr">${dmNummer(i)}</span>${p ? `<span class="schijf ${p > 0 ? "wit" : "zwart"}${Math.abs(p) === 2 ? " dam" : ""}">${Math.abs(p) === 2 ? "♛︎" : ""}</span>` : ""}${merk}</span>`;
      }).join("")}${pijl ? dmPijl(cur.beste, g.mens) : ""}</div>`;
    }},
};
function evalTekst(cp){
  const a = Math.abs(cp), kant = cp > 0 ? "Wit" : "Zwart";
  if (a > 1400) return `${kant} staat gewonnen`;
  if (a < 40) return "Gelijke stelling";
  if (a < 150) return `${kant} staat iets beter`;
  if (a < 400) return `${kant} staat beter`;
  return `${kant} staat duidelijk beter`;
}

async function partijBekijken(){
  const g = S.spel; if (!g || !REVIEW[g.soort] || !g.partij || !g.partij.length) return;
  const d = document.querySelector(".dialoogscherm"); if (d) d.remove();
  g.review = {i: g.partij.length - 1};
  const el = $("#spelvol"); if (!el) return;
  el.innerHTML = `<div class="spvol-binnen review"><div class="anlaad"><span class="smicoon">${ic(REVIEW[g.soort].icoon)}</span><h2>De partij wordt bekeken…</h2>
    <p>De computer gaat elke zet na en zoekt naar betere zetten.</p><div class="anbalk"><i id="anbalk"></i></div><p id="antel">0 van ${g.partij.length} zetten</p></div></div>`;
  const a = await REVIEW[g.soort].analyseer(g, (n, tot) => { const b = $("#anbalk"); if (b){ b.style.width = Math.round(100 * n / tot) + "%"; $("#antel").textContent = `${n} van ${tot} zetten`; } });
  if (!a || S.spel !== g) return;
  reviewTeken();
}
function reviewSamenvatting(g){
  const a = g.analyse.lijst;
  const per = kl => {
    const l = a.filter(x => x.door === kl);
    const tel = s => l.filter(x => x.soort === s).length;
    const nauw = l.length ? Math.round(l.reduce((t, x) => t + x.nauw, 0) / l.length) : 0;
    return {nauw, tel};
  };
  const comp = g.mens === "w" ? "b" : "w";
  const blok = (kl, naam) => { const p = per(kl); return `<div class="ansom"><b>${naam}</b><span class="annauw">${p.nauw}%</span><span class="ansub">nauwkeurig</span>
    <ul>${["beste", "uitstekend", "goed", "onnauwkeurig", "fout", "gemist", "blunder"].map(s => p.tel(s) ? `<li class="${s}"><i>${BEOORDELING[s].teken}</i><span>${BEOORDELING[s].naam}</span><b class="antal">${p.tel(s)}</b></li>` : "").join("")}</ul></div>`; };
  return `<div class="ansomrij">${blok(g.mens, "U")}${blok(comp, "Computer")}</div>`;
}
function reviewTeken(){
  const g = S.spel, el = $("#spelvol"); if (!g || !el || !g.analyse) return;
  const a = g.analyse.lijst, i = g.review.i, cur = i >= 0 ? a[i] : null;
  const R = REVIEW[g.soort];
  const st = cur ? R.na(cur) : (a[0] ? a[0].voor : R.begin());
  const pijl = cur && cur.beste && !R.zelfde(cur.beste, cur.z) && !["boek", "beste", "uitstekend", "goed", "plan"].includes(cur.soort);
  const bord = R.bord(g, st, cur, pijl);
  const zetten = [];
  for (let k = 0; k < a.length; k += 2){
    const cel = x => x ? `<button type="button" class="anzet ${x.soort}${x.i === i ? " nu" : ""}" data-an="${x.i}"><i>${BEOORDELING[x.soort].teken}</i>${esc(R.notatie(x.z))}</button>` : "<span></span>";
    zetten.push(`<li><span class="annr">${k / 2 + 1}.</span>${cel(a[k])}${cel(a[k + 1])}</li>`);
  }
  const evalWit = cur ? cur.evalWit : 0;
  const balk = Math.max(4, Math.min(96, winKans(evalWit)));
  const wie = cur ? (cur.door === g.mens ? "Uw zet" : "Zet van de computer") : "";
  el.innerHTML = `<div class="spvol-binnen review">
    <aside class="spvol-links">
      <div class="spvol-titel"><span class="smicoon">${ic(R.icoon)}</span><b>Partij terugkijken</b></div>
      ${reviewSamenvatting(g)}
      <ol class="anzetten">${zetten.join("")}</ol>
    </aside>
    <div class="spvol-bord bordwrap">${bord}</div>
    <aside class="spvol-rechts">
      <div class="anuitleg">
        ${cur ? `<p class="anwie"><span>${wie}</span> · ${cur.i % 2 === 0 ? "" : ""}${Math.floor(cur.i / 2) + 1}${cur.door === "w" ? "." : "..."} ${esc(R.notatie(cur.z))}</p>
          <div class="anlabel ${cur.soort}"><i>${BEOORDELING[cur.soort].teken}</i>${BEOORDELING[cur.soort].naam}</div>
          <p class="anwat">${esc(cur.wat)}</p>${cur.beter ? `<p class="anbeter">${ic("lamp")} ${esc(cur.beter)}</p>` : ""}
          ${reviewRondom(g, a, i)}`
        : `<div class="anlabel boek"><i>${g.soort === "dammen" ? "⛀" : "♟︎"}</i>Beginstelling</div><p class="anwat">Klik op ‘Volgende’ of op een zet in de lijst om de partij stap voor stap terug te kijken. De groene pijl laat zien wat beter was.</p>`}
      </div>
      <div class="anstand"><p>${esc(evalTekst(evalWit))}</p><div class="anevbalk"><i style="width:${balk}%"></i></div><div class="anevlabels"><span>Wit</span><span>Zwart</span></div></div>
      <div class="annav">
        <button class="knop" type="button" data-nav="begin" aria-label="Naar het begin">⏮</button>
        <button class="knop" type="button" data-nav="vorige" aria-label="Vorige zet">${ic("vorig")}</button>
        <button class="knop hoofd" type="button" data-nav="volgende" aria-label="Volgende zet">${ic("verder")}</button>
        <button class="knop" type="button" data-nav="eind" aria-label="Naar het einde">⏭</button>
      </div>
      <button class="knop" type="button" id="anfout">${ic("zoek")} Naar mijn volgende fout</button>
      <div class="spvol-ruimte"></div>
      <button class="knop hoofd groot" type="button" id="annieuw">${ic("vernieuw")} Nog een keer spelen</button>
      <button class="knop spstop" type="button" id="anmenu">${ic("kruis")} ${g.uitArchief ? "Terug naar mijn partijen" : "Naar het menu"}</button>
    </aside></div>`;
  el.querySelectorAll("[data-an]").forEach(b => b.onclick = () => { reviewStopAfspelen(g); g.review.i = +b.dataset.an; reviewTeken(); });
  if ($("#anafspelen")) $("#anafspelen").onclick = () => reviewAfspelen(g);
  if ($("#anterug")) $("#anterug").onclick = () => { reviewStopAfspelen(g); g.review.i = g.review.vanaf; g.review.vanaf = null; reviewTeken(); };
  el.querySelectorAll("[data-nav]").forEach(b => b.onclick = () => reviewNav(b.dataset.nav));
  $("#anfout").onclick = () => {
    const volgende = a.find(x => x.i > i && x.door === g.mens && ["onnauwkeurig", "fout", "gemist", "blunder"].includes(x.soort));
    if (volgende){ g.review.i = volgende.i; reviewTeken(); } else toast("Geen fouten meer gevonden na deze zet. Goed gespeeld!");
  };
  $("#annieuw").onclick = () => spelStart(g.soort);
  $("#anmenu").onclick = spelSluiten;
  spelMaat();
  const nu = el.querySelector(".anzet.nu"); if (nu) nu.scrollIntoView({block:"nearest"});
}
/* De zetten vlak vóór en na deze zet, zodat u ziet wat er de bedoeling van was */
function reviewRondom(g, a, i){
  const R = REVIEW[g.soort], van = Math.max(0, i - 2), tot = Math.min(a.length - 1, i + 3);
  const chips = [];
  for (let k = van; k <= tot; k++){
    const x = a[k];
    chips.push(`<button type="button" class="anzet ${x.soort}${k === i ? " nu" : ""}" data-an="${k}"><span class="annr">${Math.floor(k / 2) + 1}${x.door === "w" ? "." : "..."}</span><i>${BEOORDELING[x.soort].teken}</i>${esc(R.notatie(x.z))}</button>`);
  }
  const afspelen = g.review.speelt ? `<button class="knop" type="button" id="anafspelen">${ic("stop")} Stoppen</button>`
    : i < a.length - 1 ? `<button class="knop" type="button" id="anafspelen">${ic("play")} Speel de volgende zetten af</button>` : "";
  const terug = g.review.vanaf != null && g.review.vanaf !== i && !g.review.speelt
    ? `<button class="knop" type="button" id="anterug">${ic("vorig")} Terug naar zet ${Math.floor(g.review.vanaf / 2) + 1}</button>` : "";
  return `<div class="anrondom"><p>Zetten ervoor en erna</p><div class="anchips">${chips.join("")}</div><div class="anrij">${afspelen}${terug}</div></div>`;
}
function reviewStopAfspelen(g){ if (g && g.review && g.review.speelt){ g.review.speelt = null; } }
function reviewAfspelen(g){
  if (g.review.speelt){ reviewStopAfspelen(g); reviewTeken(); return; }
  const n = g.analyse.lijst.length, token = {};
  g.review.vanaf = g.review.i; g.review.speelt = token;
  let k = 0;
  const stap = () => {
    if (S.spel !== g || g.review.speelt !== token) return;
    if (k >= 4 || g.review.i >= n - 1){ g.review.speelt = null; reviewTeken(); return; }
    g.review.i++; k++; GELUID.speel("tik"); reviewTeken();
    setTimeout(stap, 1700);
  };
  reviewTeken();
  setTimeout(stap, 700);
}
function reviewNav(w){
  const g = S.spel; if (!g || !g.review) return;
  reviewStopAfspelen(g);
  const n = g.analyse.lijst.length;
  g.review.i = w === "begin" ? -1 : w === "eind" ? n - 1 : w === "vorige" ? Math.max(-1, g.review.i - 1) : Math.min(n - 1, g.review.i + 1);
  GELUID.speel("tik"); reviewTeken();
}
document.addEventListener("keydown", e => {
  if (!$("#spelvol .review .anuitleg") || document.querySelector(".dialoogscherm")) return;
  const m = {ArrowLeft:"vorige", ArrowRight:"volgende", Home:"begin", End:"eind"}[e.key];
  if (m){ e.preventDefault(); reviewNav(m); }
});
/* Een pijl over het bord, voor de betere zet */
function skPijl(z, mens, kleur){
  const pos = i => { let r = i >> 3, c = i & 7; if (mens === "b"){ r = 7 - r; c = 7 - c; } return [(c + .5) * 100, (r + .5) * 100]; };
  const [x1, y1] = pos(z.v), [x2, y2] = pos(z.n);
  const hoek = Math.atan2(y2 - y1, x2 - x1), lengte = Math.hypot(x2 - x1, y2 - y1) - 22;
  const ex = x1 + Math.cos(hoek) * lengte, ey = y1 + Math.sin(hoek) * lengte;
  return `<svg class="skpijl" viewBox="0 0 800 800" aria-hidden="true"><defs><marker id="pijlpunt" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0 0L4 2L0 4z" fill="${kleur || "#2E9E5B"}"/></marker></defs>
    <line x1="${x1}" y1="${y1}" x2="${ex}" y2="${ey}" stroke="${kleur || "#2E9E5B"}" stroke-width="18" stroke-linecap="round" opacity=".85" marker-end="url(#pijlpunt)"/></svg>`;
}

/* =========================== TRAINING =========================== */
/* Soorten opdrachten:
   sterren   - breng het stuk naar alle sterretjes (zo vaak zetten als u wilt)
   zet       - speel één van de goede zetten (lijst "goed")
   mat       - zet schaakmat in één zet
   weg/tussen/sla - uw koning staat schaak: ga weg / zet er iets tussen / sla de aanvaller
   rokade    - rokeer (k = korte kant, q = lange kant)
   promotie, ep - pion promoveren, en passant slaan */
const LESSEN = [
  {id:"toren", titel:"De toren", stuk:"r", groep:"De stukken", geschiedenis:"Het woord komt van het Perzische ‘rukh’: een strijdwagen. In het oude Indiase spel, zo’n 1400 jaar geleden, was dit stuk ook al een wagen.",
   uitleg:"De toren gaat recht vooruit, achteruit, naar links of naar rechts. Zo ver als u wilt, zolang er niets in de weg staat.",
   taken:[{fen:"8/8/8/8/3R4/8/8/8 w - -", soort:"sterren", sterren:["d8"], tekst:"Breng de toren naar het sterretje."},
          {fen:"8/8/8/8/3R4/8/8/8 w - -", soort:"sterren", sterren:["h4", "h8", "a8"], tekst:"Haal alle sterretjes op. Het mag in meerdere zetten."},
          {fen:"8/8/8/8/R2P4/8/8/8 w - -", soort:"sterren", sterren:["h4"], tekst:"Een eigen pion staat in de weg. Zoek een andere route naar het sterretje."}]},
  {id:"loper", titel:"De loper", stuk:"b", groep:"De stukken", geschiedenis:"In het oude Perzische en Arabische schaak was de loper een olifant die maar twee vakjes schuin mocht springen. In het Spaans heet hij daarom nog steeds ‘alfil’, van het Arabische woord voor olifant. Pas rond 1475 kreeg hij zijn lange stappen.",
   uitleg:"De loper gaat schuin, zo ver als hij wil. Hij blijft altijd op dezelfde kleur vakjes.",
   taken:[{fen:"8/8/8/8/8/8/8/2B5 w - -", soort:"sterren", sterren:["h6"], tekst:"Breng de loper naar het sterretje."},
          {fen:"8/8/8/8/8/8/8/2B5 w - -", soort:"sterren", sterren:["f4", "b8", "a3"], tekst:"Haal alle sterretjes op. Ze staan allemaal op donkere vakjes."}]},
  {id:"dame", titel:"De dame", stuk:"q", groep:"De stukken", geschiedenis:"Tot ongeveer 1475 was de dame juist een zwak stuk: een raadsheer die maar één vakje schuin mocht. In Spanje werd ze toen ineens het sterkste stuk. Het spel werd daardoor veel sneller en spannender, en zo spelen we het nog steeds.",
   uitleg:"De dame is het sterkste stuk. Ze kan alles wat de toren én de loper kunnen: recht en schuin, zo ver als ze wil.",
   taken:[{fen:"8/8/8/8/8/8/8/3Q4 w - -", soort:"sterren", sterren:["d8", "h4", "a7"], tekst:"Haal met de dame alle sterretjes op."}]},
  {id:"paard", titel:"Het paard", stuk:"n", groep:"De stukken", geschiedenis:"Het paard springt al zo’n 1400 jaar precies hetzelfde, sinds het Indiase spel ‘chaturanga’ waar schaken uit is ontstaan. Geen ander stuk is zo weinig veranderd.",
   uitleg:"Het paard springt in een L: twee vakjes rechtdoor en één opzij. Als enige stuk mag het over andere stukken heen springen.",
   taken:[{fen:"8/8/8/8/8/8/8/1N6 w - -", soort:"sterren", sterren:["c3"], tekst:"Spring met het paard naar het sterretje."},
          {fen:"8/8/8/8/8/8/PPPP4/1N6 w - -", soort:"sterren", sterren:["c3", "e4", "f6"], tekst:"Het paard springt gewoon over de pionnen heen. Haal alle sterretjes op."}]},
  {id:"koning", titel:"De koning", stuk:"k", groep:"De stukken", geschiedenis:"Het woord ‘schaak’ komt van het Perzische ‘sjah’, dat koning betekent. Het hele spel is dus naar de koning genoemd.",
   uitleg:"De koning is het belangrijkste stuk, maar hij is langzaam: hij gaat maar één vakje, in elke richting.",
   taken:[{fen:"8/8/8/8/8/8/8/4K3 w - -", soort:"sterren", sterren:["e3", "g3"], tekst:"Loop met de koning naar de sterretjes, steeds één vakje."}]},
  {id:"pion", titel:"De pion", stuk:"p", groep:"De stukken", geschiedenis:"De dubbele stap bij de eerste zet kwam er pas in de middeleeuwen, om het begin van het spel sneller te maken. Daarvoor zette een pion altijd maar één vakje.",
   uitleg:"De pion gaat één vakje vooruit. Bij zijn allereerste zet mag hij er twee. Slaan doet hij schuin vooruit. Komt hij aan de overkant, dan wordt hij een dame.",
   taken:[{fen:"8/8/8/8/8/8/4P3/8 w - -", soort:"sterren", sterren:["e4"], tekst:"Bij de eerste zet mag de pion twee vakjes. Zet hem op het sterretje."},
          {fen:"4k3/8/8/8/8/3p4/4P3/4K3 w - -", soort:"zet", goed:["e2d3"], tekst:"Sla de zwarte pion. Een pion slaat schuin vooruit."},
          {fen:"4k3/P7/8/8/8/8/8/4K3 w - -", soort:"promotie", tekst:"Breng de pion naar de overkant. Hij wordt dan een dame!"}]},
  {id:"slaan", titel:"Slaan: wat staat er vrij?", stuk:"x", groep:"Spelen", uitleg:"Een stuk ‘staat vrij’ als de ander het niet kan terugslaan. Kijk voordat u slaat altijd: kan hij terugslaan?",
   taken:[{fen:"4k3/8/8/3q4/8/8/3R4/4K3 w - -", soort:"zet", goed:["d2d5"], tekst:"De zwarte dame staat vrij. Sla haar!"},
          {fen:"4k3/8/2n5/8/4B3/8/8/4K3 w - -", soort:"zet", goed:["e4c6"], tekst:"Welk zwart stuk kunt u slaan zonder dat het terug kan?"},
          {fen:"4k3/3r4/8/8/b7/8/8/3QK3 w - -", soort:"zet", goed:["d1a4"], tekst:"Twee stukken kunt u slaan, maar één is gedekt door de koning. Sla het juiste stuk."}]},
  {id:"schaak", titel:"Schaak: uw koning redden", stuk:"k", groep:"Spelen", geschiedenis:"Vroeger was het gebruikelijk om hardop ‘schaak!’ te zeggen. Dat hoeft al lang niet meer, maar veel mensen doen het thuis nog steeds.",
   uitleg:"Staat uw koning aangevallen, dan heet dat ‘schaak’. U moet er meteen iets aan doen. Dat kan op drie manieren: weglopen, er iets tussen zetten, of de aanvaller slaan.",
   taken:[{fen:"4k3/8/8/8/8/8/8/r3K3 w - -", soort:"weg", tekst:"Uw koning staat schaak door de toren. Loop met de koning weg."},
          {fen:"4k3/8/8/8/8/8/3B4/r3K3 w - -", soort:"tussen", tekst:"Zet nu een stuk tússen de toren en uw koning."},
          {fen:"4k3/R7/8/8/8/8/8/r3K3 w - -", soort:"sla", tekst:"Sla de toren die uw koning aanvalt."}]},
  {id:"mat", titel:"Schaakmat in één zet", stuk:"q", groep:"Spelen", geschiedenis:"‘Schaakmat’ komt uit het Perzisch: ‘sjah mat’ betekent ‘de koning is verslagen’. Het stikmat staat al in een Spaans schaakboek van Lucena uit 1497.",
   uitleg:"Schaakmat betekent: de koning staat schaak en kan nergens meer heen. Dan is het spel afgelopen. Zoek telkens de zet die meteen mat is.",
   taken:[{fen:"6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - -", soort:"mat", tekst:"De zwarte koning zit achter zijn eigen pionnen opgesloten. Zet mat met de toren."},
          {fen:"k7/8/1K6/8/8/8/8/7R w - -", soort:"mat", tekst:"Uw koning helpt mee. Zet mat met de toren."},
          {fen:"6k1/8/6K1/8/8/8/8/Q7 w - -", soort:"mat", tekst:"Zet mat met de dame."},
          {fen:"r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq -", soort:"mat", tekst:"Het beroemde herdersmat: dame en loper samen. Zet mat!"},
          {fen:"6rk/6pp/8/6N1/8/8/8/6K1 w - -", soort:"mat", tekst:"Het ‘stikmat’: de koning zit klem tussen zijn eigen stukken. Zet mat met het paard."}]},
  {id:"vork", titel:"De vork", stuk:"n", groep:"Slim spelen", geschiedenis:"De naam komt van de hooivork: één steel met twee punten, die twee dingen tegelijk prikken.",
   uitleg:"Bij een vork valt één stuk twee stukken tegelijk aan. De ander kan er maar één redden, dus u wint er één. Het paard is daar heel goed in.",
   taken:[{fen:"r3k3/8/8/3N4/8/8/8/4K3 w - -", soort:"zet", goed:["d5c7"], tekst:"Zet het paard zó dat het de koning én de toren aanvalt."},
          {fen:"6k1/3q4/8/8/4N3/8/8/6K1 w - -", soort:"zet", goed:["e4f6"], tekst:"Val met het paard de koning en de dame tegelijk aan."},
          {fen:"4k3/8/8/2n1r3/8/3P4/8/6K1 w - -", soort:"zet", goed:["d3d4"], tekst:"Ook een pion kan een vork maken. Val twee stukken tegelijk aan."}]},
  {id:"rokeren", titel:"Rokeren", stuk:"k", groep:"Slim spelen", geschiedenis:"Rokeren is de jongste regel van het schaakspel. In de middeleeuwen bestond het nog niet: de koning mocht hooguit één keer een sprongetje maken. In Italië golden tot rond 1880 nog andere rokeerregels dan in de rest van Europa.",
   uitleg:"Rokeren is een speciale zet: de koning gaat twee vakjes opzij en de toren springt over hem heen. Zo staat de koning veilig in de hoek. Klik op de koning en dan twee vakjes opzij.",
   taken:[{fen:"r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq -", soort:"rokade", kant:"k", tekst:"Rokeer naar de korte kant (rechts)."},
          {fen:"r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq -", soort:"rokade", kant:"q", tekst:"Rokeer nu naar de lange kant (links)."}]},
  {id:"enpassant", titel:"En passant", stuk:"p", groep:"Slim spelen", geschiedenis:"‘En passant’ is Frans voor ‘in het voorbijgaan’. De regel kwam er toen pionnen twee stappen mochten zetten: zo kon een pion niet stiekem langs een vijandelijke pion glippen.",
   uitleg:"Een bijzondere regel: zet de ander een pion twee vakjes vooruit, naast uw pion, dan mag u hem meteen ‘in het voorbijgaan’ slaan. U zet uw pion dan schuin achter de zwarte pion.",
   taken:[{fen:"4k3/8/8/3pP3/8/8/8/4K3 w - d6", soort:"ep", tekst:"Zwart zette zijn pion net van d7 naar d5. Sla hem en passant."}]},
  {id:"opening", titel:"Goed beginnen", stuk:"n", groep:"Slim spelen", geschiedenis:"De Franse meester Philidor schreef in 1749: ‘De pionnen zijn de ziel van het schaakspel.’ Hij was ook een bekende componist van opera’s.",
   uitleg:"Drie gouden regels voor het begin: 1. zet een pion in het midden, 2. breng uw paarden en lopers in het spel, 3. rokeer op tijd zodat uw koning veilig staat.",
   taken:[{fen:"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -", soort:"zet", goed:["e2e4", "d2d4"], tekst:"Regel 1: zet een pion naar het midden."},
          {fen:"rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq -", soort:"zet", goed:["g1f3", "b1c3"], tekst:"Regel 2: breng een paard in het spel, richting het midden."},
          {fen:"r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq -", soort:"rokade", kant:"k", tekst:"Regel 3: breng uw koning in veiligheid. Rokeer!"}]},
  /* ---------- Openingen: zet voor zet meespelen ---------- */
  {id:"italiaans", titel:"De Italiaanse opening", stuk:"b", groep:"Openingen leren", kleur:"w",
   geschiedenis:"Een van de oudste openingen die we kennen. De Italiaan Gioachino Greco speelde hem al rond 1620. Zijn partijen werden met de hand overgeschreven en zo door heel Europa verspreid.",
   uitleg:"Een van de oudste en makkelijkste openingen. U brengt snel uw paard en loper naar buiten en mikt op f7, het zwakste plekje van zwart.",
   taken:[{soort:"reeks", kleur:"w", tekst:"U speelt met wit. De computer speelt zwart en legt uit wat hij doet.", zetten:[
     ["e2e4", "Zet uw koningspion twee vakjes vooruit: van e2 naar e4.", "Deze pion pakt het midden en maakt de weg vrij voor uw loper en dame."],
     ["e7e5", "Zwart doet hetzelfde en pakt ook een stukje van het midden."],
     ["g1f3", "Breng uw paard naar f3.", "Het paard valt meteen de zwarte pion op e5 aan."],
     ["b8c6", "Zwart dekt zijn pion met het paard."],
     ["f1c4", "Zet uw loper op c4.", "Dit is de Italiaanse opening! De loper mikt op f7: dat vakje wordt alleen door de zwarte koning verdedigd.", {w:"Dit heet ‘Giuoco Piano’, Italiaans voor ‘het rustige spel’."}],
     ["f8c5", "Zwart zet zijn loper net zo neer. Dit heet ‘het rustige spel’."],
     ["c2c3", "Zet de c-pion één vakje vooruit, naar c3.", "Zo kunt u later d4 spelen. Dan heeft u twee pionnen in het midden."],
     ["g8f6", "Zwart brengt ook zijn tweede paard en valt uw pion op e4 aan."],
     ["d2d3", "Dek uw pion op e4: zet de d-pion naar d3.", "Rustig en stevig: e4 is gedekt en uw andere loper kan straks ook naar buiten."],
     ["d7d6", "Zwart dekt ook rustig zijn pion op e5."],
     ["e1g1", "Rokeer nu naar de korte kant: klik op de koning en dan twee vakjes naar rechts.", "Uw koning staat veilig en de toren doet mee."]],
     slot:"Zo speelt u de Italiaanse opening: e4, paard f3, loper c4, en op tijd rokeren."}]},
  {id:"spaans", titel:"De Spaanse opening", stuk:"b", groep:"Openingen leren", kleur:"w",
   geschiedenis:"Genoemd naar Ruy López de Segura, een Spaanse priester die er in 1561 over schreef in zijn schaakboek. Daarom heet deze opening in veel landen ‘de Ruy Lopez’. Bijna elke wereldkampioen heeft hem gespeeld.",
   uitleg:"De Spaanse opening wordt al 500 jaar gespeeld, ook door wereldkampioenen. De loper valt het paard aan dat de zwarte middenpion beschermt.",
   taken:[{soort:"reeks", kleur:"w", tekst:"U speelt met wit. De computer speelt zwart.", zetten:[
     ["e2e4", "Begin met de koningspion naar e4.", "Het midden pakken: altijd een goed begin."],
     ["e7e5", "Zwart antwoordt met e5."],
     ["g1f3", "Breng uw paard naar f3.", "Het paard valt de pion op e5 aan."],
     ["b8c6", "Zwart dekt zijn pion met het paard."],
     ["f1b5", "Zet uw loper op b5.", "Dit is de Spaanse opening! De loper valt het paard aan dat de pion op e5 beschermt.", {w:"Precies deze zet beschreef Ruy López in 1561. Ruim 450 jaar later wordt hij nog op elk groot toernooi gespeeld."}],
     ["a7a6", "Zwart jaagt de loper weg: ‘ga je slaan, of ga je weg?’", {w:"Dit zetje heet de Morphy-verdediging, naar de Amerikaan Paul Morphy, rond 1858 de sterkste speler ter wereld."}],
     ["b5a4", "Trek de loper terug naar a4.", "De loper houdt het paard in de gaten. Slaan mag ook, maar terugtrekken wordt het meest gespeeld."],
     ["g8f6", "Zwart brengt zijn paard en valt uw pion op e4 aan."],
     ["e1g1", "Rokeer nu al naar de korte kant.", "Uw pion op e4 lijkt los te staan, maar eerst brengt u de koning in veiligheid. De toren helpt zo meteen."],
     ["f8e7", "Zwart zet zijn loper op e7, zodat hij ook kan rokeren."],
     ["f1e1", "Zet uw toren op e1.", "Nu dekt de toren uw pion op e4. Alles staat klaar voor het middenspel."]],
     slot:"Zo speelt u de Spaanse opening: e4, paard f3, loper b5. Een van de beste openingen die er is."}]},
  {id:"damegambiet", titel:"Het damegambiet", stuk:"q", groep:"Openingen leren", kleur:"w",
   geschiedenis:"Al eeuwenoud, maar pas rond 1920 echt populair. In 2020 gaf de Netflix-serie ‘The Queen’s Gambit’ (Engels voor damegambiet) schaken wereldwijd een enorme opleving.",
   uitleg:"Hier begint u met de damepion. Met een tweede pion lokt u zwart weg uit het midden. ‘Gambiet’ betekent: iets aanbieden om er iets voor terug te krijgen.",
   taken:[{soort:"reeks", kleur:"w", tekst:"U speelt met wit. De computer speelt zwart.", zetten:[
     ["d2d4", "Zet uw damepion twee vakjes vooruit: van d2 naar d4.", "De pion op d4 is gedekt door uw dame en pakt het midden."],
     ["d7d5", "Zwart zet zijn pion er recht tegenover."],
     ["c2c4", "Zet de c-pion naar c4.", "Dit is het damegambiet. U biedt een pion aan. Slaat zwart hem, dan pakt u het midden met e4.", {w:"In 1927 speelden Capablanca en Aljechin om de wereldtitel. Van de 34 partijen begonnen er 32 met het damegambiet."}],
     ["e7e6", "Zwart slaat niet, maar dekt d5 stevig. Dit heet ‘damegambiet geweigerd’."],
     ["b1c3", "Breng uw paard naar c3.", "Het paard drukt extra op de zwarte pion op d5."],
     ["g8f6", "Zwart dekt d5 nog een keer, met zijn paard."],
     ["c1g5", "Zet uw loper op g5.", "Nu staat het paard op f6 vast: gaat het weg, dan kunt u de dame op d8 slaan. Dat heet een penning."],
     ["f8e7", "Zwart zet zijn loper ertussen. Nu is de penning weg."],
     ["e2e3", "Zet de e-pion één vakje vooruit.", "Zo kan ook uw andere loper naar buiten, en d4 staat extra stevig."],
     ["e8g8", "Zwart rokeert en zet zijn koning veilig."],
     ["g1f3", "Breng uw laatste paard naar f3.", "Nu kunt u ook bijna rokeren. Mooi opgebouwd!"]],
     slot:"Zo speelt u het damegambiet: d4 en c4, dan paarden en lopers naar buiten."}]},
  {id:"londen", titel:"Het Londen-systeem", stuk:"b", groep:"Openingen leren", kleur:"w",
   geschiedenis:"Genoemd naar een groot toernooi in Londen in 1922, waar meerdere spelers deze opstelling kozen. Lang vond men het saai, maar de laatste jaren spelen zelfs wereldkampioenen het.",
   uitleg:"Het Londen-systeem is ideaal om mee te beginnen: u zet uw stukken bijna altijd op dezelfde plekken, wat zwart ook doet.",
   taken:[{soort:"reeks", kleur:"w", tekst:"U speelt met wit. De computer speelt zwart.", zetten:[
     ["d2d4", "Begin met de damepion naar d4.", "Het midden pakken, en uw loper op c1 kan nu naar buiten."],
     ["d7d5", "Zwart zet zijn pion er tegenover."],
     ["c1f4", "Zet uw loper meteen naar f4.", "Dit is het kenmerk van het Londen-systeem: eerst de loper eruit, dan pas de e-pion. Zo zit de loper niet opgesloten.", {w:"Op het toernooi in Londen van 1922 speelde de latere wereldkampioen Capablanca het ook. Hij won dat toernooi."}],
     ["g8f6", "Zwart brengt zijn paard."],
     ["e2e3", "Zet de e-pion één vakje vooruit.", "Nu kan ook uw andere loper naar buiten."],
     ["e7e6", "Zwart doet hetzelfde."],
     ["g1f3", "Breng uw paard naar f3.", "Het paard dekt d4 en kijkt naar het midden."],
     ["c7c5", "Zwart valt uw pion op d4 aan met zijn c-pion."],
     ["c2c3", "Dek d4 met de c-pion: zet hem naar c3.", "Nu staan uw pionnen als een muur: c3, d4 en e3."],
     ["b8c6", "Zwart zet nog meer druk op d4."],
     ["b1d2", "Zet uw andere paard op d2.", "Daar staat het niet in de weg. Hierna: loper naar d3 en rokeren."]],
     slot:"Zo speelt u het Londen-systeem: d4, loper f4, e3, paard f3, c3 en paard d2. Makkelijk te onthouden!"}]},
  {id:"siciliaans", titel:"De Siciliaanse verdediging", stuk:"p", groep:"Openingen leren", kleur:"b",
   geschiedenis:"De Italiaan Giulio Polerio schreef er al in 1594 over. De naam komt van het eiland Sicilië. Bobby Fischer en Garri Kasparov, twee van de grootste spelers ooit, waren er dol op.",
   uitleg:"Nu speelt u met zwart. De Siciliaanse is de populairste verdediging als wit met e4 begint. U kiest een strijdlustig spel in plaats van alles na te doen.",
   taken:[{soort:"reeks", kleur:"b", tekst:"U speelt met zwart; het bord staat nu omgedraaid. De computer speelt wit en begint.", zetten:[
     ["e2e4", "Wit begint met de koningspion naar e4."],
     ["c7c5", "Antwoord met uw c-pion naar c5.", "Dit is de Siciliaanse verdediging. Uw pion houdt het vakje d4 in de gaten.", {w:"Deze zet staat al in een Italiaans handschrift van Giulio Polerio uit 1594."}],
     ["g1f3", "Wit brengt zijn paard naar f3."],
     ["d7d6", "Zet uw d-pion één vakje vooruit.", "Nu kan uw loper van c8 straks naar buiten."],
     ["d2d4", "Wit opent het midden met d4."],
     ["c5d4", "Sla de pion op d4.", "U ruilt uw c-pion tegen een middenpion van wit. Zo krijgt u straks meer pionnen in het midden."],
     ["f3d4", "Wit slaat terug met het paard."],
     ["g8f6", "Breng uw paard naar f6.", "Het paard valt de pion op e4 aan. Wit moet hem dekken."],
     ["b1c3", "Wit dekt e4 met zijn andere paard."],
     ["a7a6", "Zet de a-pion naar a6.", "Dit is de beroemde Najdorf. Een klein zetje, maar wit kan nu niet meer naar b5.", {w:"Genoemd naar Miguel Najdorf. Hij was in 1939 met het Poolse team in Argentinië voor de Schaakolympiade toen de Tweede Wereldoorlog uitbrak. Hij bleef daar wonen en werd een van de beste spelers van zijn tijd."}]],
     slot:"Zo speelt u de Siciliaanse verdediging: c5 tegen e4. Spannend en vol kansen."}]},
  {id:"frans", titel:"De Franse verdediging", stuk:"p", groep:"Openingen leren", kleur:"b",
   geschiedenis:"Kreeg zijn naam in 1834, bij een wedstrijd per brief tussen schakers uit Londen en Parijs. De Parijzenaars speelden deze verdediging, en sindsdien heet hij ‘Frans’.",
   uitleg:"Met zwart: een stevige verdediging. U zet eerst een kleine stap en valt daarna het midden van wit aan.",
   taken:[{soort:"reeks", kleur:"b", tekst:"U speelt met zwart. De computer speelt wit en begint.", zetten:[
     ["e2e4", "Wit begint met e4."],
     ["e7e6", "Zet uw e-pion maar één vakje vooruit, naar e6.", "Dit is de Franse verdediging. U bereidt d5 voor.", {w:"Met deze zet won Parijs in 1834 de briefwedstrijd tegen Londen. Zo kreeg de opening de naam ‘Frans’."}],
     ["d2d4", "Wit zet nog een pion in het midden."],
     ["d7d5", "Zet nu uw d-pion naar d5.", "Nu valt u de pion op e4 aan. Uw pion op d5 is gedekt door de pion op e6."],
     ["b1c3", "Wit dekt e4 met zijn paard."],
     ["g8f6", "Breng uw paard naar f6.", "Nog meer druk op e4."],
     ["e4e5", "Wit schuift zijn pion door en valt uw paard aan."],
     ["f6d7", "Zet het paard terug naar d7.", "Een stapje terug, maar het paard staat klaar om de witte pionnen aan te vallen."],
     ["f2f4", "Wit maakt zijn pion op e5 extra stevig."],
     ["c7c5", "Val de witte pionnen aan met c5.", "Dit is het idee van de Franse: de witte pionnenrij van onderaf aanvallen."]],
     slot:"Zo speelt u de Franse verdediging: e6 en d5, en daarna aanvallen met c5."}]},
  {id:"carokann", titel:"De Caro-Kann", stuk:"p", groep:"Openingen leren", kleur:"b",
   geschiedenis:"Genoemd naar twee schakers uit de 19e eeuw: de Engelsman Horatio Caro en de Oostenrijker Marcus Kann, die de opening in de jaren 1880 onderzochten. Oud-wereldkampioen Anatoli Karpov speelde hem graag.",
   uitleg:"Met zwart: een heel degelijke verdediging. Net als bij de Franse speelt u d5, maar uw loper komt makkelijker naar buiten.",
   taken:[{soort:"reeks", kleur:"b", tekst:"U speelt met zwart. De computer speelt wit en begint.", zetten:[
     ["e2e4", "Wit begint met e4."],
     ["c7c6", "Zet uw c-pion één vakje vooruit, naar c6.", "Dit is de Caro-Kann. Zo kunt u straks d5 spelen.", {w:"Horatio Caro en Marcus Kann publiceerden hun onderzoek naar deze zet in 1886."}],
     ["d2d4", "Wit zet nog een pion in het midden."],
     ["d7d5", "Zet uw d-pion naar d5.", "Nu valt u e4 aan, en de pion op c6 dekt d5."],
     ["b1c3", "Wit dekt e4 met zijn paard."],
     ["d5e4", "Sla de pion op e4.", "U ruilt een pion. Zo ontstaat er ruimte voor uw stukken."],
     ["c3e4", "Wit slaat terug met het paard."],
     ["c8f5", "Zet uw loper op f5.", "De loper komt naar buiten en valt het paard aan. Daarom speelden we c6 en niet e6."],
     ["e4g3", "Wit zet zijn paard weg en valt uw loper aan."],
     ["f5g6", "Zet de loper terug naar g6.", "Daar staat hij veilig. U heeft een stevige stelling zonder zwakke plekken."]],
     slot:"Zo speelt u de Caro-Kann: c6 en d5, dan de loper naar f5."}]},

  /* ---------- Slimme trucs ---------- */
  {id:"penning", titel:"De penning", stuk:"b", groep:"Slimme trucs",
   uitleg:"Bij een penning staat een stuk ‘vastgepind’: als het weggaat, kunt u een belangrijker stuk erachter slaan. Staat de koning erachter, dan mag het stuk helemaal niet weg.",
   taken:[{fen:"4k3/8/2n5/8/8/8/8/4KB2 w - -", soort:"zet", goed:["f1b5"], tekst:"Zet de loper zo neer dat het zwarte paard vastzit voor zijn koning."},
          {fen:"4k3/8/2n5/1B6/3P4/8/8/4K3 w - -", soort:"zet", goed:["d4d5"], tekst:"Het paard kan niet weg. Val het nu aan met een pion."},
          {fen:"4k3/8/8/4q3/8/8/5K2/R7 w - -", soort:"zet", goed:["a1e1"], tekst:"Pin de zwarte dame vast voor haar koning met uw toren."}]},
  {id:"spies", titel:"De spies", stuk:"r", groep:"Slimme trucs",
   uitleg:"De spies is een penning andersom: u valt een groot stuk aan, het moet weg, en dan slaat u het stuk dat erachter stond.",
   taken:[{fen:"4q3/8/8/8/4k3/8/8/R5K1 w - -", soort:"reeks", kleur:"w", tekst:"De zwarte koning en dame staan op één lijn.", zetten:[
     ["a1e1", "Geef schaak met de toren op e1.", "De koning staat schaak en moet weg. Kijk wat er achter hem staat..."],
     ["e4d4", "De koning gaat opzij."],
     ["e1e8", "Sla nu de dame!", "Gewonnen! De koning moest weg, en daardoor kwam de dame vrij te staan."]],
     slot:"Dat is een spies: eerst het grote stuk aanvallen, dan pakt u wat erachter staat."}]},
  {id:"aftrek", titel:"Aftrekschaak", stuk:"r", groep:"Slimme trucs",
   geschiedenis:"In 1956 won de pas 13-jarige Bobby Fischer met een hele reeks aftrekschaken een partij die nu ‘de partij van de eeuw’ heet.",
   uitleg:"Bij aftrekschaak gaat een stuk opzij en geeft het stuk erachter ineens schaak. Het stuk dat wegging, kan dan vrij iets aanvallen of slaan.",
   taken:[{fen:"q3k3/8/8/8/4B3/8/8/4R1K1 w - -", soort:"zet", goed:["e4a8"], tekst:"Uw loper staat tussen de toren en de zwarte koning. Zet de loper weg en sla meteen iets groots."},
          {fen:"3qk3/8/8/4N3/8/8/8/4R1K1 w - -", soort:"zet", goed:["e5c6"], tekst:"Nu met het paard: zet het weg zodat de toren schaak geeft, en val tegelijk de dame aan."}]},
  {id:"laddermat", titel:"Het laddermat", stuk:"r", groep:"Slimme trucs",
   uitleg:"Met twee torens duwt u de koning stap voor stap naar de rand, als een ladder. De ene toren houdt een rij dicht, de andere geeft schaak op de volgende rij.",
   taken:[{fen:"8/8/8/4k3/8/8/1R6/R5K1 w - -", soort:"reeks", kleur:"w", tekst:"Duw de zwarte koning met uw twee torens naar de bovenrand.", zetten:[
     ["a1a5", "Geef schaak met de toren op a5.", "Nu kan de koning niet meer naar rij 5 of lager."],
     ["e5e6", "De koning moet een rij omhoog."],
     ["b2b6", "Geef schaak met de andere toren op b6.", "De ene toren houdt rij 5 dicht, de andere duwt."],
     ["e6d7", "De koning gaat weer een rij omhoog."],
     ["a5a7", "Geef weer schaak, nu op a7.", "Nog één rij te gaan."],
     ["d7e8", "De koning staat aan de rand."],
     ["b6b8", "Geef mat op b8!", "Schaakmat! Rij 7 is dicht door de ene toren, rij 8 door de andere."]],
     slot:"Zo werkt het laddermat. Let op: houd uw torens ver genoeg van de koning, anders slaat hij ze."}]},
  {id:"pat", titel:"Pas op voor pat!", stuk:"q", groep:"Slimme trucs",
   geschiedenis:"De regels voor pat waren vroeger anders. In Engeland telde pat een tijd lang zelfs als verlies voor wie het veroorzaakte. Pas in de 19e eeuw werd het overal gelijkspel.",
   uitleg:"Pat is als de ander géén schaak staat, maar ook geen enkele zet meer kan doen. Dan is het gelijkspel, ook al staat u ver voor! Geef dus altijd ruimte, of geef mat.",
   taken:[{fen:"k7/8/1K6/8/8/8/8/2Q5 w - -", soort:"mat", tekst:"Zet mat met de dame. Let op: één verkeerde zet en het is pat."},
          {fen:"7k/8/5K2/8/8/8/8/6Q1 w - -", soort:"mat", tekst:"Weer zet mat in één. Dame naar g6 lijkt mooi, maar is pat. Wat dan wel?"}]},

  /* ---------- Valstrikken ---------- */
  {id:"narrenmat", titel:"Het narrenmat", stuk:"q", groep:"Valstrikken",
   geschiedenis:"In het Engels heet dit ‘Fool’s mate’: het mat van de dwaas. Het is het snelst mogelijke schaakmat.",
   uitleg:"Het snelste mat dat er bestaat: al na twee zetten. Het gebeurt als iemand in het begin de pionnen voor zijn koning naar voren zet.",
   taken:[{soort:"reeks", kleur:"b", tekst:"U speelt met zwart. Kijk wat wit doet...", zetten:[
     ["f2f3", "Wit zet zijn f-pion vooruit. Niet zo slim: dit maakt de koning zwakker."],
     ["e7e5", "Zet uw koningspion naar e5.", "Goed: het midden pakken en de weg vrijmaken voor uw dame."],
     ["g2g4", "Nog een fout! Nu ligt de witte koning helemaal open."],
     ["d8h4", "Zet uw dame op h4. Kijk wat er gebeurt...", "Schaakmat! De koning kan nergens heen en niets kan ertussen.", {w:"Twee zetten: sneller kan een partij niet eindigen."}]],
     slot:"Les: zet in het begin nooit zomaar de f- en g-pion voor uw koning naar voren."}]},
  {id:"herdersmat", titel:"Herdersmat voorkomen", stuk:"q", groep:"Valstrikken",
   geschiedenis:"In het Engels heet het ‘Scholar’s mate’, het mat van de scholier, omdat zoveel beginners erin trappen. Ook nu nog, overal ter wereld.",
   uitleg:"Veel mensen proberen in het begin snel mat te geven met dame en loper op f7. Hier leert u hoe u dat rustig afslaat.",
   taken:[{soort:"reeks", kleur:"b", tekst:"U speelt met zwart. Wit gaat proberen u snel mat te zetten.", zetten:[
     ["e2e4", "Wit begint met e4."],
     ["e7e5", "Antwoord met e5.", "Een prima begin."],
     ["f1c4", "Wit zet zijn loper op c4. Die mikt op f7!"],
     ["b8c6", "Breng uw paard naar c6.", "Het paard dekt uw pion op e5."],
     ["d1h5", "Pas op! Dame én loper mikken nu op f7. Wit dreigt mat: dame slaat f7."],
     ["g7g6", "Zet de g-pion naar g6 en jaag de dame weg.", "De dame moet weg. Let op: paard naar f6 was hier fout geweest, dan slaat de dame op f7 en staat u mat!"],
     ["h5f3", "De dame komt terug en dreigt wéér op f7."],
     ["g8f6", "Zet nu wel uw paard op f6.", "Het paard staat nu tussen de dame en f7. De dreiging is weg."]],
     slot:"Herdersmat afgeslagen! Wit heeft veel tijd verspild met de dame, en uw stukken staan mooi."}]},
  {id:"legal", titel:"De val van Légal", stuk:"n", groep:"Valstrikken",
   geschiedenis:"Genoemd naar de Fransman Kermur de Légal, de sterkste speler van Parijs rond 1750. Hij was de leraar van Philidor, die later nog veel beroemder werd.",
   uitleg:"Een beroemde val van bijna 300 jaar oud. U biedt uw dame aan, en als de ander hem pakt, zet u mat met drie kleine stukken.",
   taken:[{soort:"reeks", kleur:"w", tekst:"U speelt met wit. Zwart gaat zich vergissen...", zetten:[
     ["e2e4", "Begin met e4.", "Het midden pakken."],
     ["e7e5", "Zwart antwoordt met e5."],
     ["g1f3", "Breng uw paard naar f3.", "Het paard valt e5 aan."],
     ["d7d6", "Zwart dekt e5 met een pion."],
     ["f1c4", "Zet uw loper op c4.", "De loper mikt op f7."],
     ["c8g4", "Zwart zet zijn loper op g4. Nu staat uw paard vast voor uw dame."],
     ["b1c3", "Breng uw andere paard naar c3.", "Dit paard speelt straks de hoofdrol."],
     ["g7g6", "Zwart doet een rustige zet. Dat is de fout!"],
     ["f3e5", "Nu de truc: sla met uw paard de pion op e5, ook al kan zwart dan uw dame slaan!", "Pakt zwart de dame, dan volgt er mat."],
     ["g4d1", "Zwart pakt gretig uw dame..."],
     ["c4f7", "Sla op f7 met de loper: schaak!", "De koning kan alleen nog naar e7."],
     ["e8e7", "De koning moet naar e7."],
     ["c3d5", "Zet het paard op d5. Mat!", "Schaakmat, zonder dame! Drie lichte stukken werken samen.", {w:"Légal speelde deze partij rond 1750 in Café de la Régence in Parijs, het beroemdste schaakcafé van die tijd. Ook Napoleon kwam daar schaken."}]],
     slot:"Les: pak niet zomaar een groot stuk zonder te kijken wat de ander daarna kan doen."}]},
  /* ---------- Eindspelen ---------- */
  {id:"kdk", titel:"Mat met dame en koning", stuk:"q", groep:"Eindspelen",
   geschiedenis:"Dit is het eerste eindspel dat schakers leren. Al in het schaakboek van Lucena uit 1497 staat hoe het moet.",
   uitleg:"Met dame en koning tegen een kale koning wint u altijd. Duw de koning met uw dame naar de rand, haal uw eigen koning erbij en geef dan mat. Let op: laat de koning altijd een vakje over, anders is het pat.",
   taken:[{fen:"k7/8/1K6/8/8/8/8/3Q4 w - -", soort:"mat", tekst:"De zwarte koning staat in de hoek. Uw koning helpt al mee. Zet mat met de dame."},
          {fen:"7k/8/6K1/8/8/8/8/1Q6 w - -", soort:"mat", tekst:"Weer in de hoek. Zet mat met de dame."},
          {fen:"4k3/8/4K3/8/8/8/8/7Q w - -", soort:"mat", tekst:"Nu staat de koning midden op de rand. Uw koning staat er recht tegenover. Zet mat."}]},
  {id:"ktk", titel:"Mat met toren en koning", stuk:"r", groep:"Eindspelen",
   geschiedenis:"Een toren is minder sterk dan een dame, maar ook toren en koning winnen altijd. Wel duurt het wat langer: soms wel zestien zetten.",
   uitleg:"Met een toren gaat het net zo: de toren duwt de koning naar de rand, uw koning komt er recht tegenover staan, en dan geeft de toren mat langs de rand.",
   taken:[{fen:"4k3/8/4K3/8/8/8/8/7R w - -", soort:"mat", tekst:"De koningen staan tegenover elkaar. Geef mat met de toren langs de bovenrand."},
          {fen:"k7/2K5/8/8/8/8/8/7R w - -", soort:"mat", tekst:"De koning zit in de hoek. Zet mat met de toren."},
          {fen:"7k/8/6K1/8/8/8/8/R7 w - -", soort:"mat", tekst:"Nog één keer: zet mat met de toren."}]},
  {id:"promoveren", titel:"Promoveren: een nieuwe dame", stuk:"p", groep:"Eindspelen",
   geschiedenis:"In het oude Arabische schaak werd een pion aan de overkant maar een zwakke raadsheer. Pas toen de dame rond 1475 sterk werd, werd promoveren zo belangrijk.",
   uitleg:"Komt een pion aan de overkant van het bord, dan wordt hij een nieuw stuk. Bijna altijd kiest u een dame, het sterkste stuk. De app doet dat vanzelf.",
   taken:[{fen:"8/4P3/8/8/8/8/k7/4K3 w - -", soort:"promotie", tekst:"Schuif de pion naar de overkant. Hij wordt een dame."},
          {fen:"8/1k2P3/8/8/8/8/8/4K3 w - -", soort:"promotie", tekst:"De zwarte koning is te ver weg. Maak een nieuwe dame."},
          {fen:"3r3k/4P3/8/8/8/8/8/4K3 w - -", soort:"zet", goed:["e7d8"], tekst:"Een pion slaat schuin. Sla de toren en promoveer tegelijk!"}]},
  {id:"vierkant", titel:"Het vierkant van de pion", stuk:"k", groep:"Eindspelen",
   uitleg:"Een handige truc: denk een vierkant vanaf de pion tot de overkant. Staat de koning in dat vierkant, of kan hij er meteen in stappen, dan haalt hij de pion in. Staat hij erbuiten, dan is de pion te snel.",
   taken:[{fen:"k7/8/8/7p/2K5/8/8/8 w - -", soort:"zet", goed:["c4d3", "c4d4", "c4d5"], tekst:"De zwarte pion loopt naar h1. Zet uw koning in het vierkant van de pion (de lijnen d tot en met h), dan haalt u hem in."},
          {fen:"8/8/8/5k2/P7/8/8/K7 w - -", soort:"zet", goed:["a4a5"], tekst:"Nu andersom: de zwarte koning staat buiten het vierkant van uw pion. Loop meteen met de pion!", goedTekst:"Goed! Het vierkant wordt kleiner en de koning komt er niet meer in."}]},
  {id:"koningpion", titel:"De koning helpt de pion", stuk:"k", groep:"Eindspelen", kleur:"w",
   geschiedenis:"Steinitz, de eerste officiële wereldkampioen (1886), zei al: in het eindspel is de koning een sterk stuk. Laat hem meedoen!",
   uitleg:"Met alleen een pion tegen de koning wint u als uw eigen koning vóór de pion loopt en de weg vrijmaakt.",
   taken:[{fen:"4k3/8/5K2/4P3/8/8/8/8 w - -", soort:"reeks", kleur:"w", tekst:"U speelt met wit. Breng uw pion met hulp van uw koning naar de overkant.", zetten:[
     ["f6e6", "Zet uw koning recht voor de pion, op e6.", "Uw koning houdt de zwarte koning weg van de pion."],
     ["e8d8", "De zwarte koning gaat opzij."],
     ["e6f7", "Zet uw koning op f7.", "Nu bewaakt uw koning e7 en e8. De pion kan niet meer tegengehouden worden."],
     ["d8d7", "Zwart komt dichterbij."],
     ["e5e6", "Schuif de pion naar e6. Schaak!", "De pion geeft schaak en loopt gewoon door."],
     ["d7d6", "De koning moet opzij."],
     ["e6e7", "Schuif door naar e7.", "Nog één stap."],
     ["d6d7", "Zwart probeert het nog."],
     ["e7e8", "Promoveer naar e8!", "Een nieuwe dame, beschermd door uw koning. Gewonnen!"]],
     slot:"Onthoud: in het eindspel loopt de koning vóór de pion uit."}]},
  {id:"torenachter", titel:"De toren achter de vrijpion", stuk:"r", groep:"Eindspelen",
   geschiedenis:"Dit is de beroemde regel van de Duitse meester Siegbert Tarrasch (rond 1900): zet de toren áchter de vrijpion, nooit ervoor.",
   uitleg:"Een vrijpion is een pion die door geen enkele pion meer tegengehouden kan worden. Zet uw toren achter zo’n pion: hoe verder de pion loopt, hoe meer ruimte de toren krijgt.",
   taken:[{fen:"6k1/8/8/P7/8/8/5PK1/7R w - -", soort:"zet", goed:["h1a1"], tekst:"Uw a-pion is een vrijpion. Zet de toren erachter, op de a-lijn."},
          {fen:"6k1/8/8/P7/8/8/5PK1/R7 w - -", soort:"zet", goed:["a5a6"], tekst:"De toren staat goed. Schuif de pion nu op: de toren beschermt hem van achteren."}]},

  /* ---------- Matpatronen ---------- */
  {id:"achterrij", titel:"Mat op de achterste rij", stuk:"r", groep:"Matpatronen",
   geschiedenis:"Dit mat komt zo vaak voor dat schakers het ‘het achterste-rij-mat’ noemen. Ook grootmeesters trappen er nog weleens in.",
   uitleg:"Staat de koning achter zijn eigen pionnen en is de achterste rij niet goed bewaakt, dan geeft een toren of dame daar mat. Tip voor uzelf: maak op tijd een ‘luchtgat’ voor uw koning.",
   taken:[{fen:"6k1/5ppp/8/8/8/8/1Q3PPP/6K1 w - -", soort:"mat", tekst:"De koning zit achter zijn pionnen. Zet mat met de dame."},
          {fen:"3r2k1/5ppp/8/8/8/8/5PPP/3RR1K1 w - -", soort:"mat", tekst:"Zwart heeft maar één toren om de achterste rij te bewaken. Zet mat!"},
          {fen:"7k/6pp/8/8/8/8/6PP/4R1K1 w - -", soort:"mat", tekst:"Zet mat met de toren."}]},
  {id:"arabisch", titel:"Het Arabische mat", stuk:"n", groep:"Matpatronen",
   geschiedenis:"Dit mat met toren en paard staat al in Arabische schaakboeken van meer dan duizend jaar geleden. Daarom heet het zo.",
   uitleg:"Paard en toren werken samen: het paard beschermt de toren en bewaakt een vluchtveld van de koning. Samen zetten ze de koning in de hoek mat.",
   taken:[{fen:"7k/R7/5N2/8/8/8/8/6K1 w - -", soort:"mat", tekst:"Het paard staat al klaar. Zet mat met de toren."},
          {fen:"7k/8/5N2/8/8/8/8/6RK w - -", soort:"mat", tekst:"Nu staat de toren op de g-lijn. Zet weer mat."}]},
  {id:"dameloper", titel:"Dame en loper samen", stuk:"q", groep:"Matpatronen",
   uitleg:"Een loper die een veld naast de koning bewaakt, en een dame die daar heen gaat: dat is een van de meest voorkomende matten. De loper beschermt de dame, zodat de koning haar niet kan slaan.",
   taken:[{fen:"5rk1/5pp1/8/7Q/8/3B4/8/6K1 w - -", soort:"mat", tekst:"Uw loper mikt op h7. Zet mat met de dame."},
          {fen:"6k1/5p1p/5Qp1/8/8/2B5/8/6K1 w - -", soort:"mat", tekst:"Nu mikt de loper op g7. Zet mat."}]},
  {id:"dubbelschaak", titel:"Dubbelschaak", stuk:"n", groep:"Matpatronen",
   geschiedenis:"In 1910 won Richard Réti in Wenen in maar elf zetten van Savielly Tartakower, met een prachtig dubbelschaak. U speelt die partij na bij ‘Beroemde partijen’.",
   uitleg:"Bij dubbelschaak geven twee stukken tegelijk schaak. Dan helpt ertussen zetten of slaan niet meer: de koning móet lopen. Kan hij nergens heen, dan is het mat.",
   taken:[{fen:"3qkb2/3p4/8/8/4N3/8/8/4R1K1 w - -", soort:"mat", tekst:"Zet het paard weg zodat de toren schaak geeft, en geef met het paard óók schaak. Dat is mat!"},
          {fen:"2bkr3/2p1p3/8/8/3N4/8/8/3R2K1 w - -", soort:"mat", tekst:"Nog een dubbelschaak, nu op de d-lijn. Zet mat."}]},
  {id:"epaulet", titel:"Het epaulettenmat", stuk:"q", groep:"Matpatronen",
   geschiedenis:"Epauletten zijn de schouderstukken op een uniform. De twee torens naast de koning lijken daarop, en ze zitten hem precies in de weg.",
   uitleg:"Staan er aan beide kanten van de koning eigen stukken, dan kan hij niet opzij. Een dame recht ervoor is dan genoeg voor mat.",
   taken:[{fen:"3rkr2/8/8/8/8/8/Q7/4K3 w - -", soort:"mat", tekst:"De torens staan naast de koning als epauletten. Zet mat met de dame."},
          {fen:"2rkr3/8/8/8/8/8/7Q/6K1 w - -", soort:"mat", tekst:"Weer twee torens naast de koning. Zet mat."}]},
  {id:"tweelopers", titel:"Mat met twee lopers", stuk:"b", groep:"Matpatronen",
   geschiedenis:"Het mat met twee kruisende lopers heet ‘het mat van Boden’, naar de Engelse schaker Samuel Boden. Hij speelde het in 1853 in Londen.",
   uitleg:"Twee lopers die elkaar kruisen, sluiten samen alle vluchtvelden af. De ene geeft schaak, de andere bewaakt de velden ernaast.",
   taken:[{fen:"2kr4/3n4/8/8/5B2/8/4B3/6K1 w - -", soort:"mat", tekst:"De loper op f4 bewaakt b8 en c7. Zet mat met de andere loper."},
          {fen:"k7/p7/8/8/5B2/3B4/8/6K1 w - -", soort:"mat", tekst:"De koning staat in de hoek. Zet mat met een loper."}]},

  /* ---------- Middenspel ---------- */
  {id:"openlijn", titel:"Een open lijn voor de toren", stuk:"r", groep:"Middenspel",
   geschiedenis:"De Letse wereldkampioen Aaron Nimzowitsch schreef in 1925: een toren hoort op een open lijn. Daar kan hij ver kijken en diep in het kamp van de ander komen.",
   uitleg:"Een open lijn is een lijn zonder pionnen. Een toren staat daar het best: hij kan van voor naar achter over het hele bord.",
   taken:[{fen:"r4rk1/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R4RK1 w - -", soort:"zet", goed:["a1d1", "a1e1", "f1d1", "f1e1"], tekst:"De d- en de e-lijn zijn open. Zet een toren op een open lijn."}]},
  {id:"diagonaal", titel:"De lange diagonaal", stuk:"b", groep:"Middenspel",
   uitleg:"Een loper op g2 (of b2) kijkt over de hele lange diagonaal, van hoek tot hoek. Dit heet een ‘fianchetto’, Italiaans voor ‘op de flank’.",
   taken:[{fen:"rnbqkb1r/ppp1pppp/5n2/3p4/8/5NP1/PPPPPP1P/RNBQKB1R w KQkq -", soort:"zet", goed:["f1g2"], tekst:"U heeft de g-pion al één stap gezet. Zet uw loper op g2."},
          {fen:"r3k3/8/8/8/8/8/6B1/6K1 w - -", soort:"zet", goed:["g2a8"], tekst:"Kijk hoe ver de loper kijkt: helemaal tot de hoek. Sla de toren!"}]},
  {id:"sterkveld", titel:"Een sterk veld voor het paard", stuk:"n", groep:"Middenspel",
   uitleg:"Een paard is het sterkst in het midden, op een veld waar geen pion van de ander het kan wegjagen. Zo’n veld heet een ‘voorpost’.",
   taken:[{fen:"r1bq1rk1/pp3ppp/2np1n2/4p3/4P3/2N5/PPP1BPPP/R1BQ1RK1 w - -", soort:"zet", goed:["c3d5"], tekst:"Zwart heeft geen c-pion meer, dus geen pion kan d5 ooit nog aanvallen. Zet uw paard op dat sterke veld."}]},
  {id:"zevenderij", titel:"De toren op de zevende rij", stuk:"r", groep:"Middenspel",
   geschiedenis:"Schakers noemen een toren op de zevende rij soms ‘een varken’: hij eet alle pionnen op die hij tegenkomt.",
   uitleg:"Op de zevende rij staan de pionnen van de ander nog op hun beginplek. Een toren daar valt ze allemaal tegelijk aan, en houdt de koning vast op de achterste rij.",
   taken:[{fen:"6k1/1p3ppp/8/8/8/8/5PPP/3R2K1 w - -", soort:"zet", goed:["d1d7"], tekst:"Zet uw toren op de zevende rij. Kijk hoeveel pionnen hij dan aanvalt."}]},
  {id:"vrijpion", titel:"Een vrijpion moet lopen", stuk:"p", groep:"Middenspel", kleur:"w",
   geschiedenis:"Nimzowitsch noemde een vrijpion ‘een misdadiger die achter slot en grendel hoort’. Voor de ander is hij levensgevaarlijk.",
   uitleg:"Heeft u een vrijpion en kan de koning van de ander er niet bij, schuif hem dan door! Elke stap brengt een nieuwe dame dichterbij.",
   taken:[{fen:"7k/5ppp/8/3P4/8/8/5PPP/6K1 w - -", soort:"reeks", kleur:"w", tekst:"U speelt met wit. Uw d-pion is een vrijpion.", zetten:[
     ["d5d6", "Schuif de pion naar d6.", "Geen enkele zwarte pion kan hem nog tegenhouden."],
     ["h8g8", "De zwarte koning komt eraan."],
     ["d6d7", "Door naar d7!", "De koning is te laat."],
     ["g8f8", "De koning doet een laatste poging."],
     ["d7d8", "Promoveer!", "Een nieuwe dame, en ze geeft meteen schaak."]],
     slot:"Een vrijpion die ver is opgerukt, is vaak een stuk waard."}]},

  /* ---------- Beroemde partijen ---------- */
  {id:"onsterfelijk", titel:"De Onsterfelijke Partij (1851)", stuk:"b", groep:"Beroemde partijen", kleur:"w",
   geschiedenis:"Adolf Anderssen speelde deze partij in 1851 in Londen tegen Lionel Kieseritzky, in een pauze van het eerste grote schaaktoernooi ooit. Kieseritzky was zo onder de indruk dat hij de zetten meteen naar Parijs stuurde.",
   uitleg:"Anderssen offert een loper, twee torens en zelfs zijn dame, en zet dan mat met zijn laatste kleine stukken. Speel de slotzetten met wit mee.",
   taken:[{fen:"rnb1k1nr/p2p1ppp/8/1pbN1N1P/4PBP1/3P1Q2/PqP5/R4KR1 w kq -", soort:"reeks", kleur:"w", tekst:"U speelt met wit (Anderssen). Zwart heeft al veel stukken gewonnen, maar uw stukken staan klaar.", zetten:[
     ["f4d6", "Zet uw loper op d6.", "Een rustige zet, maar uw toren op g1 staat nu vrij om te slaan. Anderssen let er niet op."],
     ["c5g1", "Zwart slaat uw toren."],
     ["e4e5", "Schuif de pion naar e5.", "Nu kan de zwarte dame niet meer terug om haar koning te helpen."],
     ["b2a1", "Zwart slaat ook uw andere toren. Schaak!"],
     ["f1e2", "Zet uw koning op e2.", "Twee torens kwijt, maar de aanval gaat door."],
     ["b8a6", "Zwart brengt zijn paard naar a6."],
     ["f5g7", "Sla met het paard op g7. Schaak!", "Het paard jaagt de koning op."],
     ["e8d8", "De koning moet naar d8."],
     ["f3f6", "Zet uw dame op f6. Schaak!", "Het grootste offer: de dame!"],
     ["g8f6", "Zwart slaat de dame met het paard."],
     ["d6e7", "Zet de loper op e7. Mat!", "Schaakmat met drie kleine stukken. Daarom heet dit de Onsterfelijke Partij.", {w:"Anderssen gaf een loper, twee torens en zijn dame weg, en won toch."}]],
     slot:"Deze partij wordt al meer dan 170 jaar overal ter wereld nagespeeld."}]},
  {id:"altijdgroen", titel:"De Altijdgroene Partij (1852)", stuk:"q", groep:"Beroemde partijen", kleur:"w",
   geschiedenis:"Opnieuw Adolf Anderssen, nu in 1852 in Berlijn tegen Jean Dufresne. De grote Wilhelm Steinitz noemde deze partij later ‘de altijdgroene in de lauwerkrans van Anderssen’.",
   uitleg:"Zwart dreigt zelf mat, maar wit is net eerder. Met een toren- en een dameoffer drijft wit de koning in een mat met twee lopers.",
   taken:[{fen:"1r2k1r1/pbppnp1p/1bn2P2/8/Q7/B1PB1q2/P4PPP/3RR1K1 w - -", soort:"reeks", kleur:"w", tekst:"U speelt met wit (Anderssen). Zwart dreigt uw koning mat te zetten. Wit moet nu doorpakken.", zetten:[
     ["e1e7", "Sla met de toren op e7. Schaak!", "Een offer: zwart moet terugslaan."],
     ["c6e7", "Zwart slaat terug met het paard."],
     ["a4d7", "Sla met de dame op d7. Schaak!", "Het dameoffer! De koning moet haar slaan."],
     ["e8d7", "De koning slaat de dame."],
     ["d3f5", "Zet de loper op f5. Dubbelschaak!", "Loper en toren geven tegelijk schaak."],
     ["d7e8", "De koning vlucht naar e8."],
     ["f5d7", "Zet de loper op d7. Schaak!", "De koning wordt verder opgejaagd."],
     ["e8f8", "De koning gaat naar f8."],
     ["a3e7", "Sla met de andere loper op e7. Mat!", "Schaakmat met twee lopers. Een van de mooiste aanvallen ooit.", {w:"Dufresne was een goede vriend van Anderssen. Ze speelden vaak samen in Berlijn."}]],
     slot:"Les: soms is aanvallen de beste verdediging."}]},
  {id:"operapartij", titel:"Morphy in de opera (1858)", stuk:"r", groep:"Beroemde partijen", kleur:"w",
   geschiedenis:"Paul Morphy uit New Orleans speelde deze partij in 1858 in de opera van Parijs, in een loge tijdens de voorstelling, tegen een hertog en een graaf die samen speelden. Hij keek liever naar het podium en speelde daarom heel snel.",
   uitleg:"Morphy brengt al zijn stukken snel in het spel en offert er een paar om de zwarte koning in het midden te vangen. Speel mee vanaf zijn paardoffer.",
   taken:[{fen:"rn2kb1r/p3qppp/2p2n2/1p2p1B1/2B1P3/1QN5/PPP2PPP/R3K2R w KQkq b6", soort:"reeks", kleur:"w", tekst:"U speelt met wit (Morphy). Zwart heeft zijn koning nog niet in veiligheid gebracht.", zetten:[
     ["c3b5", "Sla met uw paard op b5.", "Een offer om de lijnen te openen."],
     ["c6b5", "Zwart slaat het paard."],
     ["c4b5", "Sla terug met de loper. Schaak!", "Nu staat het zwarte paard op d7 straks vast."],
     ["b8d7", "Zwart zet zijn paard ertussen."],
     ["e1c1", "Rokeer naar de lange kant.", "Uw toren komt meteen op de d-lijn."],
     ["a8d8", "Zwart dekt het paard met de toren."],
     ["d1d7", "Sla met de toren op d7!", "Nog een offer."],
     ["d8d7", "Zwart slaat terug."],
     ["h1d1", "Zet uw andere toren op d1.", "Weer staat de zwarte toren vast."],
     ["e7e6", "Zwart probeert te helpen met de dame."],
     ["b5d7", "Sla met de loper op d7. Schaak!", "De toren is weg."],
     ["f6d7", "Zwart slaat terug met het paard."],
     ["b3b8", "Zet uw dame op b8. Schaak!", "Het laatste offer: de dame."],
     ["d7b8", "Zwart moet de dame slaan."],
     ["d1d8", "Zet de toren op d8. Mat!", "Schaakmat! Morphy gebruikte bijna al zijn stukken, zwart nauwelijks.", {w:"Morphy wordt nog steeds een van de grootste talenten ooit genoemd."}]],
     slot:"Les: breng snel uw stukken in het spel, en houd uw koning niet te lang in het midden."}]},
  {id:"retitartakower", titel:"Réti tegen Tartakower (1910)", stuk:"b", groep:"Beroemde partijen", kleur:"w",
   geschiedenis:"Richard Réti en Savielly Tartakower speelden deze korte partij in 1910 in een café in Wenen. Hij duurde maar elf zetten.",
   uitleg:"Een prachtig dameoffer, gevolgd door een dubbelschaak. Speel mee vanaf de lange rokade.",
   taken:[{fen:"rnb1kb1r/pp3ppp/2p2n2/4q3/4N3/3Q4/PPPB1PPP/R3KBNR w KQkq -", soort:"reeks", kleur:"w", tekst:"U speelt met wit (Réti).", zetten:[
     ["e1c1", "Rokeer naar de lange kant.", "Uw toren staat nu op de d-lijn, recht op de zwarte koning."],
     ["f6e4", "Zwart slaat uw paard."],
     ["d3d8", "Zet de dame op d8. Schaak!", "Een dameoffer! De koning moet haar slaan."],
     ["e8d8", "De koning slaat de dame."],
     ["d2g5", "Zet de loper op g5. Dubbelschaak!", "Loper en toren geven allebei schaak. De koning moet lopen."],
     ["d8c7", "De koning vlucht naar c7."],
     ["g5d8", "Zet de loper op d8. Mat!", "Schaakmat in elf zetten!", {w:"Tartakower was een geestige man. Van hem is de uitspraak: ‘De fouten liggen klaar op het bord, ze wachten alleen nog tot iemand ze maakt.’"}]],
     slot:"Dubbelschaak is een van de sterkste zetten in het schaakspel."}]},
  {id:"deepblue", titel:"Deep Blue tegen Kasparov (1997)", stuk:"n", groep:"Beroemde partijen", kleur:"w",
   geschiedenis:"In mei 1997 versloeg de computer Deep Blue van IBM in New York wereldkampioen Garri Kasparov. Het was voor het eerst dat een computer een wedstrijd won van een regerend wereldkampioen. Dit is de laatste, beslissende partij.",
   uitleg:"De computer offert al vroeg een paard op e6, en de zwarte koning komt nooit meer veilig te staan. Speel mee met wit, de computer.",
   taken:[{fen:"r1bqkb1r/pp1n1pp1/2p1pn1p/6N1/3P4/3B1N2/PPP2PPP/R1BQK2R w KQkq -", soort:"reeks", kleur:"w", tekst:"U speelt met wit (Deep Blue).", zetten:[
     ["g5e6", "Sla met het paard op e6!", "Een paardoffer: daarmee openen de lijnen naar de zwarte koning."],
     ["d8e7", "Kasparov zet zijn dame op e7."],
     ["e1g1", "Rokeer: breng uw koning in veiligheid.", "Eerst veilig, dan aanvallen."],
     ["f7e6", "Zwart slaat het paard."],
     ["d3g6", "Zet de loper op g6. Schaak!", "De koning kan niet meer rokeren."],
     ["e8d8", "De koning gaat naar d8."],
     ["c1f4", "Breng de andere loper naar f4.", "Alle stukken doen mee."],
     ["b7b5", "Zwart probeert ruimte te maken."],
     ["a2a4", "Zet de a-pion naar a4.", "Ook aan de andere kant gaat de aanval verder."],
     ["c8b7", "Zwart brengt zijn loper naar b7."],
     ["f1e1", "Zet de toren op e1.", "De toren mikt op de zwarte dame."],
     ["f6d5", "Zwart zet een paard op d5."],
     ["f4g3", "Zet de loper op g3.", "Een rustige zet: de loper blijft gevaarlijk."],
     ["d8c8", "De koning loopt verder weg."],
     ["a4b5", "Sla op b5.", "De lijnen gaan open."],
     ["c6b5", "Zwart slaat terug."],
     ["d1d3", "Zet de dame op d3.", "Ze valt b5 aan en doet mee."],
     ["b7c6", "Zwart dekt met de loper."],
     ["g6f5", "Zet de loper op f5!", "Nog een offer."],
     ["e6f5", "Zwart slaat de loper."],
     ["e1e7", "Sla met de toren de dame op e7!", "De zwarte dame is weg."],
     ["f8e7", "Zwart slaat de toren terug."],
     ["c2c4", "Zet de c-pion naar c4.", "Kasparov gaf het hier op. De computer had gewonnen.", {w:"Kasparov was zo boos dat hij IBM om een herkansing vroeg. Die kwam er nooit: Deep Blue werd na de wedstrijd uit elkaar gehaald."}]],
     slot:"Sinds 1997 spelen computers sterker dan elke mens. Ook de computer in deze app gebruikt dezelfde soort rekenkunst, alleen veel eenvoudiger."}]},
];

/* =========================== DAMLESSEN =========================== */
const DAMLESSEN = [
  {id:"damschuiven", spel:"dammen", titel:"Een schijf schuiven", stuk:"schijf", groep:"De basis",
   geschiedenis:"Het internationale dammen op een bord van 10 bij 10 ontstond in de 18e eeuw in Frankrijk. In het Engels heet het nog steeds ‘Polish draughts’: Pools dammen.",
   uitleg:"Een schijf schuift schuin naar voren, één veld tegelijk. U speelt alleen op de donkere velden. Elk donker veld heeft een nummer, van 1 tot 50.",
   taken:[{stand:{w:[33]}, soort:"sterren", sterren:[28], tekst:"Schuif de schijf naar het sterretje."},
          {stand:{w:[33]}, soort:"sterren", sterren:[19], tekst:"Breng de schijf in een paar zetten naar het sterretje. Steeds één veld schuin vooruit."},
          {stand:{w:[46, 47, 48]}, soort:"sterren", sterren:[37, 38], tekst:"Haal beide sterretjes op. Het mag in meerdere zetten."}]},
  {id:"damslaan", spel:"dammen", titel:"Slaan is verplicht", stuk:"schijf", groep:"De basis",
   uitleg:"U slaat door over een schijf van de ander heen te springen, naar het lege veld erachter. Slaan is verplicht: als het kan, móet u het doen. Slaan mag ook achteruit.",
   taken:[{stand:{w:[32], b:[27]}, soort:"zet", goed:["32x21"], tekst:"Spring over de zwarte schijf heen en sla hem."},
          {stand:{w:[32], b:[27, 17]}, soort:"zet", goed:["32x12"], tekst:"Na een sprong mag u meteen doorslaan. Sla beide zwarte schijven in één beurt."},
          {stand:{w:[23], b:[28]}, soort:"zet", goed:["23x32"], tekst:"Slaan mag ook achteruit. Sla de schijf die achter u staat."}]},
  {id:"dammeeste", spel:"dammen", titel:"Sla zoveel mogelijk", stuk:"schijf", groep:"De basis",
   uitleg:"Kunt u op meer manieren slaan? Dan moet u de manier kiezen waarmee u de meeste schijven slaat. Dat heet de meerderheidsregel. De app laat alleen de zetten toe die mogen.",
   taken:[{stand:{w:[32, 39], b:[27, 17, 34]}, soort:"zet", goed:["32x12"], tekst:"U kunt op twee manieren slaan. Kies de slag met de meeste schijven."}]},
  {id:"damdam", spel:"dammen", titel:"Een dam halen", stuk:"dam", groep:"De dam",
   geschiedenis:"Nederland is een van de sterkste damlanden ter wereld en heeft al veel wereldkampioenen gehad.",
   uitleg:"Komt uw schijf op de bovenste rij (veld 1 tot 5), dan wordt hij een dam. Een dam is veel sterker: hij mag over de hele schuine lijn schuiven, vooruit én achteruit.",
   taken:[{stand:{w:[7], b:[25]}, soort:"damworden", tekst:"Schuif de schijf naar de bovenste rij en haal een dam."},
          {stand:{W:[46], b:[25]}, soort:"sterren", sterren:[5], tekst:"Een dam vliegt over de lijn. Breng hem in één zet naar het sterretje."},
          {stand:{W:[46], b:[28]}, soort:"slaan", tekst:"Een dam slaat ook van een afstand. Sla de zwarte schijf; u mag kiezen waar u landt."}]},
  {id:"damslag", spel:"dammen", titel:"De slag: één voor twee", stuk:"schijf", groep:"Slim spelen",
   uitleg:"Een ‘slag’ is een truc: u geeft eerst een schijf weg. De ander moet slaan, want slaan is verplicht. Daarna slaat u er meer terug.",
   taken:[{stand:{w:[31, 37, 41, 42, 43], b:[21, 23, 26]}, soort:"reeks", kleur:"w", tekst:"Kijk goed: als zwart moet slaan, waar komt zijn schijf dan terecht?", zetten:[
     ["31-27", "Schuif de schijf van 31 naar 27. Ja, die kan geslagen worden!", "Zwart móet nu slaan."],
     ["21x32", "Zwart slaat, want het moet. Zijn schijf landt op 32."],
     ["37x19", "Sla nu terug met de schijf van 37: twee schijven in één keer!", "U gaf er één weg en sloeg er twee terug."]],
     slot:"Zo werkt een slag: eerst iets weggeven, dan meer terugpakken."},
    {stand:{w:[33, 39, 44], b:[11, 14, 16, 22, 24]}, soort:"reeks", kleur:"w", tekst:"Nog een slag, nu met drie schijven als beloning.", zetten:[
     ["33-29", "Schuif de schijf van 33 naar 29.", "Zwart moet slaan en komt op 33 terecht."],
     ["24x33", "Zwart slaat, want het moet."],
     ["39x6", "Sla terug met de schijf van 39, zo ver als het gaat!", "Drie schijven geslagen, en u staat bijna op de bovenste rij."]],
     slot:"Prachtig! Eén schijf gegeven, drie teruggepakt."}]},
  {id:"dambegin", spel:"dammen", titel:"Goed beginnen", stuk:"schijf", groep:"Slim spelen",
   uitleg:"Twee gouden regels: speel naar het midden van het bord, en houd uw schijven bij elkaar. Een schijf die alleen staat, wordt snel geslagen.",
   taken:[{stand:{w:[31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50], b:[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20]}, soort:"zet", goed:["32-28", "33-28", "33-29", "34-29"], tekst:"Regel 1: schuif een schijf naar het midden van het bord."},
          {stand:{w:[28, 37, 38, 41, 42, 43, 46, 47, 48], b:[12, 13, 17, 18, 19, 22]}, soort:"zet", goed:["37-32", "38-32", "38-33"], tekst:"Regel 2: uw schijf op 28 staat alleen. Zet er een schijf achter, zodat hij gedekt is."}]},
];

/* Puzzels van de dag: met de schaakcomputer gezocht en gecontroleerd (precies één goede zet). */
const PUZZELS = [{"fen": "3r3r/2p4k/3b2pp/8/p2p4/P2Q1P1q/1P1B1PR1/R4K2 w - -", "goed": ["d3g6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2kr1b1r/pp2qppp/4bn2/2p1N3/1n2PQ2/8/PPP1NPPP/R1B1KB1R b KQ -", "goed": ["b4c2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r3k2r/pp2bppp/3p4/2p1p1Pn/2N1P3/3PB3/1Pn1NP1P/R2K1BR1 b kq -", "goed": ["c2a1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een toren, en de tegenstander kan niet goed terugslaan.", "vervolg": ["c4d2"], "na": "c2a1"}, {"fen": "6k1/2R5/1r6/5np1/1P5p/P6P/1P3PP1/4R1K1 w - -", "goed": ["e1e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1r4kr/7p/1pn1N1p1/4pN2/P1B5/2P2P1P/1K4P1/4R3 w - -", "goed": ["f5h6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "6k1/R3Q1p1/2p2p1p/2Pb4/3r2P1/P2P3P/5P2/2K5 w - -", "goed": ["e7g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "rnbk1br1/p1ppq1pp/7n/1P2pp2/3P3P/2N2PP1/PP2P3/R1BQKBNR w KQ -", "goed": ["c1g5"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["e5d4", "g5e7"], "na": "c1g5"}, {"fen": "7r/prpk3p/8/4Q3/3Nn2P/P7/2P1PPP1/R3KBR1 w Q -", "goed": ["e5e6"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["d7d8", "d4c6"], "na": "e5e6"}, {"fen": "r5k1/pp4p1/4q1P1/3pP2Q/3B4/P7/1P4P1/1K3R2 w - -", "goed": ["h5h7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "3r3k/4np2/1p6/2ppN2p/7P/1P6/P4PP1/6KR w - -", "goed": ["e5f7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een toren. Kijk op het bord hoe het verdergaat.", "vervolg": ["h8g8", "f7d8"], "na": "e5f7"}, {"fen": "r3k2r/1pp1qpb1/2n1pn2/1B4Np/p2P2b1/4PN2/PPP2PPP/1RBQK1R1 b kq -", "goed": ["e7b4"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["d1d2", "b4b5"], "na": "e7b4"}, {"fen": "7r/pp5k/2b4p/3N4/2B1P1Q1/8/PPK2P2/1R6 w - -", "goed": ["d5f6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2bk2nr/p2n1ppp/3Q4/3NP3/4P3/2P5/PP3PqP/R3K2R w KQ -", "goed": ["d6c7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["d8e8", "c7c8"], "na": "d6c7"}, {"fen": "2b1kr2/1ppp1p1p/2n3p1/r1q1p3/4P1n1/P1PB1N2/1BQP1PPP/R4KR1 b - -", "goed": ["c5f2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1r6/p1p1k1p1/2P3r1/3p1p1p/3Pn3/2B4P/4RPP1/4KB1R b K -", "goed": ["b8b1"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k2b2/p3p2B/4p3/8/2p2r2/7P/PP2nKP1/3R1R2 w - -", "goed": ["f2e2"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een paard, en de tegenstander kan niet goed terugslaan.", "vervolg": ["f4f1"], "na": "f2e2"}, {"fen": "r2r4/ppp1kp1Q/1n6/3q2P1/8/2N2N2/4PKPP/5B1R b - -", "goed": ["d5c5"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een paard. Kijk op het bord hoe het verdergaat.", "vervolg": ["e2e3", "c5c3"], "na": "d5c5"}, {"fen": "1r4k1/5p1p/4R3/3pQ1P1/7q/2P2P2/P1P5/6K1 b - -", "goed": ["b8b1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "5b1r/1QRpk1pp/3p1p1n/1p6/3PP3/3n1N1P/PP3PP1/5K1R w - -", "goed": ["c7d7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["e7e8", "b7c8"], "na": "c7d7"}, {"fen": "2b2b1r/1pkn2pp/2p5/2Pp1p2/3PpPn1/rN2P3/1R2N1PP/2BK1B1R b - -", "goed": ["g4f2"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een toren. Kijk op het bord hoe het verdergaat.", "vervolg": ["d1c2", "f2h1"], "na": "g4f2"}, {"fen": "r2q1rk1/2p1bppp/5n2/p2pnb2/3N4/2P1P3/PP1BNPPP/R2QKB1R b K -", "goed": ["e5d3"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r1bqkb1r/p1pnp3/1p3n2/3pNp2/3P2pp/1PP5/P3PPPP/R1BQKBNR w KQkq -", "goed": ["e5c6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["e7e5", "c6d8"], "na": "e5c6"}, {"fen": "6k1/2p2rpp/r7/3QR1P1/5q2/P6P/2P5/4R1K1 w - -", "goed": ["e5e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1k5r/p1p5/P7/3P1q1p/2P5/r7/4K3/8 b - -", "goed": ["f5c2", "a3d3"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["e2e1", "a3a1"], "na": "f5c2"}, {"fen": "r1b1k2r/ppp2pp1/2n1p2p/1Nq5/Q3PNnP/8/PP1P2B1/R1B1K2R w KQkq -", "goed": ["b5c7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan.", "vervolg": ["e8f8"], "na": "b5c7"}, {"fen": "3r3k/1pp5/2b3R1/p7/3p1P2/8/Pn2K1P1/R7 w - -", "goed": ["a1h1"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k5/6R1/4p3/4Bb1p/2P1pPnP/6K1/6P1/3r4 b - -", "goed": ["d1d3"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "7k/8/5bPp/2pB1P2/8/3P4/1pP3K1/4R3 w - -", "goed": ["e1e8"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["h8g7", "e8g8"], "na": "e1e8"}, {"fen": "5k2/R1P4p/8/1p3P2/8/4P3/1P1n1K2/8 w - -", "goed": ["c7c8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "7k/1p5p/2n5/2r3p1/4P3/4b2P/P5PR/1K3B2 b - -", "goed": ["c5c1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["b1b2", "c1f1"], "na": "c5c1"}, {"fen": "4qr1k/1Q6/B7/4n3/4pn2/2B4P/PP3P1P/1KR3R1 w - -", "goed": ["b7g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1rk4r/1bp2R2/4p1p1/3pP3/6P1/2P1b1P1/P1P1B3/R4K2 b - -", "goed": ["h8h1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "rnb1kb1r/pp1p1pp1/2p2n2/4p2p/2PNP1qP/3P1P2/PP1Q2P1/RNB1KB1R b KQkq -", "goed": ["g4g3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["d2f2", "g3f2"], "na": "g4g3"}, {"fen": "3qr3/2p2p1k/p1p2P1p/2r1P3/6P1/8/1K3PBP/5R2 b - -", "goed": ["d8b8"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["b2a3", "c5a5"], "na": "d8b8"}, {"fen": "6k1/2R5/2b3p1/3pQ3/2q3P1/2P3BP/P4PB1/4K1R1 w - -", "goed": ["e5g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r2k1b1r/ppp2ppp/5n2/3B4/3N4/7P/PPP1KPP1/R1BQ3q b - -", "goed": ["h1d1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "De tegenstander kan wel terugslaan, maar daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["e2d1", "f6d5"], "na": "h1d1"}, {"fen": "2k4r/1b3ppp/2Pbp1n1/3r4/p2N4/P2P4/1Q2KPPP/4RBR1 w - -", "goed": ["b2b7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["c8d8", "b7d7"], "na": "b2b7"}, {"fen": "r1bqkr2/p2n2Q1/2pb4/3p1p2/1p1Pp2p/1P6/PBP1BPP1/R2NK2R w KQq f6", "goed": ["e2h5"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["f8f7", "g7f7"], "na": "e2h5"}, {"fen": "r1bqkb1r/ppp3pp/8/1N2np2/3Q4/4P1P1/PPP2P1P/R1B1KB1R b KQkq -", "goed": ["e5f3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["e1e2", "f3d4"], "na": "e5f3"}, {"fen": "3rk2r/1B6/3bb3/4p2p/p1p2p2/P1P2P1P/1P1B2P1/5RKR b - -", "goed": ["d6c5"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["g1h2", "d8d2"], "na": "d6c5"}, {"fen": "1r2kb1r/p3p1pp/8/1p2NQ2/3Pp3/4P3/PP1P1P2/R1B1KR2 w Qk -", "goed": ["f5d7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r1b2bnr/2p1kppp/pnpqp3/3p4/1Q1PPB2/8/PPPN1PPP/2KR1B1R w - -", "goed": ["f4d6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "De tegenstander kan wel terugslaan, maar daarna wint u een paard. Kijk op het bord hoe het verdergaat.", "vervolg": ["c7d6", "b4b6"], "na": "f4d6"}, {"fen": "r1bk1b1r/1pqnp1pp/8/p2QN3/3P4/8/PP1N1PPP/R1B1K2R w KQ -", "goed": ["e5f7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een toren. Kijk op het bord hoe het verdergaat.", "vervolg": ["d8e8", "f7h8"], "na": "e5f7"}, {"fen": "r1b1kb2/ppp1q1pr/3p4/3Qpp1p/P2n4/4PP1P/1PP3P1/RNB1KBNR b KQq -", "goed": ["d4c2"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een toren. Kijk op het bord hoe het verdergaat.", "vervolg": ["e1d1", "c2a1"], "na": "d4c2"}, {"fen": "4k3/2p2p2/1rq1p2p/Q1bp4/8/2B1PP2/PPP1KP1P/2R5 b - -", "goed": ["b6a6"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["f3f4", "a6a5"], "na": "b6a6"}, {"fen": "7Q/2pqkp1p/1pn3p1/4p3/4P3/1p5P/1r3PBP/2R1K2R b - -", "goed": ["d7d2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["e1f1", "d2c1"], "na": "d7d2"}, {"fen": "r2N1k1r/ppp4p/3bQ3/3n4/2B5/1PN5/P1P2PPP/R4RK1 w - -", "goed": ["e6f7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k2r2/1rp3R1/1p4p1/p2P3p/7P/8/PP6/RK6 b - -", "goed": ["f8f1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een toren. Kijk op het bord hoe het verdergaat.", "vervolg": ["b1c2", "f1a1"], "na": "f8f1"}, {"fen": "2k5/p5Qp/3R2p1/2p2rP1/4R3/8/PP2BPP1/4K3 w - -", "goed": ["e4e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r3kb2/2p2pp1/2p1p2r/p7/P4P2/4qb1P/1PP2N2/RQ3RK1 b q -", "goed": ["h6h3", "h6g6"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["g1h2", "e3f4"], "na": "h6g6"}, {"fen": "r7/2pkppb1/ppn3p1/3p4/3Pn3/1QP1Pq2/PPN2P1P/R1B1KR2 w - -", "goed": ["b3d5"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een paard. Kijk op het bord hoe het verdergaat.", "vervolg": ["d7c8", "d5c6"], "na": "b3d5"}, {"fen": "r1b1kb1r/ppp2p2/2n3p1/8/3Ppqp1/2N5/PPP1PP1P/R1BQNRK1 b kq d3", "goed": ["f4h2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r2k4/1pr3pp/p2b4/4qp2/2B5/PQ4P1/1P3PKP/5R1R b - -", "goed": ["e5e4"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["g2g1", "e4c4"], "na": "e5e4"}, {"fen": "r1bk1b1r/p1p2Qpp/pq2p3/8/1P1PN2P/2P5/P4PP1/R1B1K2R w KQ -", "goed": ["c1g5"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["f8e7", "f7e7"], "na": "c1g5"}, {"fen": "1r2r1k1/2p2pp1/7p/3b4/3P4/P3p2P/1pP1B1PR/1K6 b - -", "goed": ["d5a2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["b1a2", "b2b1"], "na": "d5a2"}, {"fen": "5r2/2pb2kp/8/2P5/8/3r2P1/4p2K/7R b - -", "goed": ["f8f2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden. Kijk op het bord hoe het afloopt.", "vervolg": ["h2g1", "e2e1"], "na": "f8f2"}, {"fen": "r2qk2r/4ppbp/1pp5/pB6/3Bp1b1/P6P/1PP2PP1/R2QK1R1 w Qkq -", "goed": ["b5c6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een loper. Kijk op het bord hoe het verdergaat.", "vervolg": ["e8f8", "h3g4"], "na": "b5c6"}, {"fen": "r2qkb1r/2p1p1pp/p1n1b3/1p1p1p2/1P1PnP2/P2BPNP1/1RPN3P/2BQK2R b Kkq -", "goed": ["e4c3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: daarna wint u een dame. Kijk op het bord hoe het verdergaat.", "vervolg": ["f3g5", "c3d1"], "na": "e4c3"}, {"fen": "r1b2k1r/1pp1bppp/p1q1p2n/4P3/3P2P1/1P2N2P/PBQ1PP2/2KR1B1R b - -", "goed": ["c6h1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een toren, en de tegenstander kan niet goed terugslaan.", "vervolg": ["f1g2"], "na": "c6h1"}];

/* ----- Lesoverzicht (schaken en dammen gebruiken dezelfde lesmotor) ----- */
function lesOverzicht(v, lijst, titel, sub, terug){
  return (async () => {
    zetKop(titel, sub, [terug]);
    let klaar = S.lesKlaar;
    if (!klaar){ try { klaar = S.lesKlaar = (await api("/api/training")).klaar; } catch(e){ klaar = []; } }
    if (S.view !== v) return;
    const groepen = [...new Set(lijst.map(l => l.groep))];
    const aantal = lijst.filter(l => klaar.includes(l.id)).length;
    const dag = lijst === LESSEN ? `<button class="les dagpuzzel" type="button" id="lesdag"><span class="lesstuk">${ic("ster")}</span>
        <span class="lestekst"><b>Puzzel van de dag</b><span>${esc(dagPuzzel().tekst)}</span></span>${S.dagKlaar === vandaagSleutel() ? `<span class="lesvink">${ic("vink")}</span>` : ""}</button>` : "";
    const verder = volgendeLes(lijst, null);
    inhoud(`<div class="lesvoortgang"><b>${aantal} van ${lijst.length} lessen gedaan</b><div class="anbalk"><i style="width:${Math.round(100 * aantal / lijst.length)}%"></i></div>
      ${verder ? `<button class="knop hoofd groot lesverder" type="button" id="lesverder">${ic("play")} <span>${aantal ? "Verder met" : "Begin met"}: <b>${esc(verder.titel)}</b></span></button>` : `<p class="lesallesklaar">${ic("ster")} U heeft alle lessen gedaan!</p>`}</div>
      ${dag ? `<div class="lessen lesdagrij">${dag}</div>` : ""}
      ${groepen.map(gr => `<h2 class="tussen">${esc(gr)}</h2><div class="lessen">${lijst.filter(l => l.groep === gr).map(l => `
        <button class="les${klaar.includes(l.id) ? " klaar" : ""}" type="button" data-les="${l.id}">
          <span class="lesstuk">${lesIcoon(l)}</span>
          <span class="lestekst"><b>${esc(l.titel)}</b><span>${l.taken[0].soort === "reeks" ? (l.kleur === "b" ? "Speel mee met zwart" : l.kleur === "w" ? "Speel mee met wit" : "Speel mee") : `${l.taken.length} ${l.taken.length === 1 ? "opdracht" : "opdrachten"}`}</span></span>
          ${klaar.includes(l.id) ? `<span class="lesvink">${ic("vink")}</span>` : ""}</button>`).join("")}</div>`).join("")}`);
    $$("[data-les]").forEach(b => b.onclick = () => lesStart(b.dataset.les, 0));
    if ($("#lesverder")) $("#lesverder").onclick = () => lesStart(verder.id, 0);
    if ($("#lesdag")) $("#lesdag").onclick = () => lesStart(dagPuzzelLes(), 0);
  })();
}
VIEWS.schaaktraining = v => lesOverzicht(v, LESSEN, "Leren schaken", "Korte lessen met opdrachten op het bord. Begin bovenaan, of kies wat u wilt oefenen.",
  {t:"Naar schaken", ic:"schaak", f:() => ga({soort:"schaken"})});
VIEWS.damtraining = v => lesOverzicht(v, DAMLESSEN, "Leren dammen", "Korte lessen met opdrachten op het dambord: schuiven, slaan, een dam halen en slimme slagen.",
  {t:"Naar dammen", ic:"dam", f:() => ga({soort:"dammen"})});
const lesIcoon = l => l.spel === "dammen" ? `<span class="schijf ${l.stuk === "dam" ? "wit dam" : "wit"} lesschijf">${l.stuk === "dam" ? "♛︎" : ""}</span>` : l.stuk === "x" ? "✕" : SK_GLIEF[l.stuk] + "︎";
const lesLijst = les => les.spel === "dammen" ? DAMLESSEN : LESSEN;
/* De eerste les die nog niet gedaan is, na de les `na` (of vanaf het begin) */
function volgendeLes(lijst, na){
  const klaar = new Set([...(S.lesKlaar || []), ...(na ? [na] : [])]);
  const k = na ? lijst.findIndex(l => l.id === na) : -1;
  const volgorde = [...lijst.slice(k + 1), ...lijst.slice(0, k + 1)];
  return volgorde.find(l => !klaar.has(l.id)) || null;
}
function lesStart(id, taak){
  const les = typeof id === "object" ? id : [...LESSEN, ...DAMLESSEN].find(l => l.id === id); if (!les) return;
  stopSpraak();
  S.les = {les, taak, fouten:0, sel:-1, klaar:false, melding:"", soortMelding:""};
  lesLaadTaak();
  let el = $("#spelvol");
  if (!el){ el = document.createElement("div"); el.id = "spelvol"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); document.body.appendChild(el); }
  document.body.classList.add("spelvol-aan");
  if (!S.volledig){ S.spelZetteVol = true; volledigScherm(false, true); }
  lesTeken(); [80, 400].forEach(ms => setTimeout(spelMaat, ms));
}
function lesSluiten(){
  const L = S.les; stopSpraak(); spelSluiten(); S.les = null;
  ga({soort: L && L.les.spel === "dammen" ? "damtraining" : "schaaktraining"});
}
/* ----- Dammen in lessen: stand opgeven met veldnummers ----- */
const dmIndex = n => { const r = Math.floor((n - 1) / 5), k = (n - 1) % 5; return r * 10 + (r % 2 === 0 ? 2 * k + 1 : 2 * k); };
function dmStand(s){
  const b = Array(100).fill(0);
  (s.w || []).forEach(n => b[dmIndex(n)] = 1); (s.b || []).forEach(n => b[dmIndex(n)] = -1);
  (s.W || []).forEach(n => b[dmIndex(n)] = 2); (s.B || []).forEach(n => b[dmIndex(n)] = -2);
  return {b, beurt: s.beurt === "b" ? -1 : 1, damZetten:0};
}
/* Kleine verschillen tussen schaken en dammen, op één plek */
const isDam = L => L.les.spel === "dammen";
const lzVan = (L, z) => isDam(L) ? z.van : z.v, lzNaar = (L, z) => isDam(L) ? z.naar : z.n;
const lzId = (L, z) => isDam(L) ? dmNotatie(z) : skUci(z);
const lzNot = (L, z) => isDam(L) ? dmNotatie(z) : skNotatie(z);
const lzSlaat = (L, z) => isDam(L) ? z.geslagen.length > 0 : !!z.x;
const lzBeurt = L => isDam(L) ? (L.st.beurt === 1 ? "w" : "b") : L.st.beurt;
const lzEigen = (L, p) => isDam(L) ? p && Math.sign(p) === L.st.beurt : p && skKleur(p) === L.st.beurt;
function lzDoe(L, st, z){ if (isDam(L)) return dmDoe(st, z); const n = skKopie(st); skDoe(n, z); return n; }
const lesZetten = L => isDam(L) ? dmZetten(L.st) : skKoning(L.st.b, L.st.beurt) < 0 ? skPseudo(L.st) : skLegaal(L.st);

function lesLaadTaak(){
  const L = S.les, t = L.les.taken[L.taak];
  L.st = isDam(L) ? dmStand(t.stand) : skFen(t.fen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -");
  L.sterren = new Set((t.sterren || []).map(isDam(L) ? dmIndex : skVeldIndex));
  L.sel = -1; L.fouten = 0; L.klaar = false; L.laatste = null; L.hint = null; L.hintDoel = null;
  L.melding = t.tekst; L.soortMelding = ""; L.draai = t.kleur === "b";
  L.gen = (L.gen || 0) + 1; L.stap = 0; L.wacht = false; L.gespeeld = []; L.waarom = null; L.vorigWeet = null;
  if (t.soort === "reeks"){
    if (lzBeurt(L) === t.kleur) L.melding = [t.tekst, reeksOpdracht(L)];
    else { L.melding = [t.tekst]; reeksComputer(L, 1300); }
  }
}
/* ----- Les die u zet voor zet meespeelt (opening, val of combinatie) ----- */
const reeksStap = L => L.les.taken[L.taak].zetten[L.stap];
const reeksOpdracht = L => "Nu u: " + reeksStap(L)[1];
const reeksZoek = (L, id) => lesZetten(L).find(z => lzId(L, z) === id && (!z.promo || z.promo === true || String(z.promo).toLowerCase() === "q"));
function reeksComputer(L, ms){
  const gen = L.gen; L.wacht = true;
  setTimeout(() => {
    if (S.les !== L || L.gen !== gen) return;
    const [id, uitleg, weet] = reeksStap(L), z = reeksZoek(L, id);
    if (!z){ L.wacht = false; return; }
    L.gespeeld.push(lzNot(L, z)); L.st = lzDoe(L, L.st, z); L.laatste = z; L.stap++; L.wacht = false;
    GELUID.speel(lzSlaat(L, z) ? "aan" : "tik");
    const vorig = L.waarom ? [L.waarom, ...(L.vorigWeet && !(weet && weet.w) ? [L.vorigWeet] : [])] : [];
    L.melding = [...vorig, uitleg, ...(weet && weet.w ? [weet] : []), reeksOpdracht(L)]; L.soortMelding = "";
    lesTeken();
  }, ms);
}
function reeksGespeeld(L){
  const t = L.les.taken[L.taak];
  if (t.soort !== "reeks" || !L.gespeeld.length) return "";
  const start = isDam(L) ? (t.stand.beurt === "b" ? 1 : 0) : (t.fen || " w").split(" ")[1] === "b" ? 1 : 0;
  let s = "";
  L.gespeeld.forEach((n, k) => { const h = k + start; if (h % 2 === 0) s += `<b>${h / 2 + 1}.</b> `; else if (k === 0) s += `<b>1…</b> `; s += `<i>${esc(n)}</i> `; });
  return `<div class="lesgespeeld"><span>Gespeeld</span><p>${s}</p></div>`;
}
function lesBord(L, zetten){
  const doelen = L.sel >= 0 ? zetten.filter(z => lzVan(L, z) === L.sel).map(z => lzNaar(L, z)) : [];
  const hint = i => (L.hint !== null && i === L.hint) || (L.hintDoel !== null && i === L.hintDoel);
  if (isDam(L)){
    const volgorde = [...Array(100).keys()]; if (L.draai) volgorde.reverse();
    const moet = zetten.length && zetten[0].geslagen.length ? new Set(zetten.map(z => z.van)) : new Set();
    return `<div class="dambord">${volgorde.map(i => {
      const r = Math.floor(i / 10), c = i % 10, p = L.st.b[i];
      if ((r + c) % 2 === 0) return `<span class="veld licht"></span>`;
      const kl = ["veld", "donker"];
      if (i === L.sel) kl.push("gekozen");
      if (moet.has(i) && !L.klaar) kl.push("moet");
      if (L.laatste && L.laatste.pad && L.laatste.pad.includes(i)) kl.push("vorige");
      if (L.laatste && L.laatste.geslagen && L.laatste.geslagen.includes(i)) kl.push("weggeslagen");
      if (hint(i)) kl.push("hint");
      if (doelen.includes(i)) kl.push("doel");
      return `<button type="button" class="${kl.join(" ")}" data-veld="${i}" aria-label="veld ${dmNummer(i)}"><span class="dmnr">${dmNummer(i)}</span>${L.sterren.has(i) ? `<span class="lesster">★</span>` : ""}${p ? `<span class="schijf ${p > 0 ? "wit" : "zwart"}${Math.abs(p) === 2 ? " dam" : ""}">${Math.abs(p) === 2 ? "♛︎" : ""}</span>` : ""}</button>`;
    }).join("")}</div>`;
  }
  const schaakVeld = skKoning(L.st.b, L.st.beurt) >= 0 && skSchaak(L.st) ? skKoning(L.st.b, L.st.beurt) : -1;
  const volgorde = [...Array(64).keys()]; if (L.draai) volgorde.reverse();
  return `<div class="schaakbord">${volgorde.map(i => {
    const p = L.st.b[i], r = i >> 3, c = i & 7, kl = ["veld", (r + c) % 2 === 0 ? "licht" : "donker"];
    if (i === L.sel) kl.push("gekozen");
    if (L.laatste && (i === L.laatste.v || i === L.laatste.n)) kl.push("vorige");
    if (i === schaakVeld) kl.push("schaak");
    if (hint(i)) kl.push("hint");
    if (doelen.includes(i)) kl.push(p ? "doel slaan" : "doel");
    const rand = c === (L.draai ? 7 : 0) ? `<span class="coord rij">${8 - r}</span>` : "", lijn = r === (L.draai ? 0 : 7) ? `<span class="coord lijn">${"abcdefgh"[c]}</span>` : "";
    return `<button type="button" class="${kl.join(" ")}" data-veld="${i}" aria-label="${skVeld(i)}">${rand}${lijn}${L.sterren.has(i) ? `<span class="lesster">★</span>` : ""}${p ? `<span class="stuk ${skWit(p) ? "wit" : "zwart"}">${SK_GLIEF[p.toLowerCase()]}︎</span>` : ""}</button>`;
  }).join("")}</div>`;
}
function lesTeken(){
  const L = S.les, el = $("#spelvol"); if (!L || !el) return;
  const t = L.les.taken[L.taak];
  const zetten = L.klaar ? [] : lesZetten(L);
  const laatsteTaak = L.taak === L.les.taken.length - 1;
  el.innerHTML = `<div class="spvol-binnen lesmodus">
    <aside class="spvol-links">
      <div class="spvol-titel"><span class="smicoon lesicoon">${lesIcoon(L.les)}</span><b>${esc(L.les.titel)}</b></div>
      <p class="lesuitleg">${esc(L.les.uitleg)}</p>
      ${L.les.geschiedenis ? `<div class="lesgesch"><span>${ic("boek")} Uit de geschiedenis</span><p>${esc(L.les.geschiedenis)}</p></div>` : ""}
      <div class="lestaken">${L.les.taken.map((_, k) => `<span class="${k < L.taak || (k === L.taak && L.klaar) ? "af" : k === L.taak ? "nu" : ""}"></span>`).join("")}</div>
      ${t.soort === "reeks" ? `<p class="lesteller">${L.draai ? "U speelt met zwart" : "U speelt met wit"}</p>` : `<p class="lesteller">Opdracht ${L.taak + 1} van ${L.les.taken.length}</p>`}
      <div class="spvol-ruimte"></div>
      <button class="knop" type="button" id="lesvoorlees">${ic(S.voorlezen ? "stop" : "luid")} ${S.voorlezen ? "Stop met voorlezen" : "Voorlezen"}</button>
      <button class="knop spstop" type="button" id="lesterug">${ic("vorig")} ${L.les.id === "dagpuzzel" ? "Terug" : "Terug naar de lessen"}</button>
    </aside>
    <div class="spvol-bord bordwrap">${lesBord(L, zetten)}</div>
    <aside class="spvol-rechts">
      <div class="lesopdracht ${L.soortMelding}" aria-live="polite">${L.soortMelding === "goed" ? `<span class="lesgoed">${ic("vink")}</span>` : ""}<div class="lesteksten">${[].concat(L.melding).map(m => m && m.w ? `<p class="lesweet">${ic("boek")}<span><b>Wist u dat?</b> ${esc(m.w)}</span></p>` : `<p>${esc(m)}</p>`).join("")}</div></div>
      ${reeksGespeeld(L)}
      <div class="spvol-knoppen">
        ${L.klaar ? (L.les.id === "dagpuzzel" ? `<button class="knop hoofd groot" type="button" id="lesterug2">${ic("vink")} Klaar</button>`
                    : laatsteTaak ? `<button class="knop hoofd groot" type="button" id="lesvolgendeles">${ic("verder")} Volgende les</button>` : `<button class="knop hoofd groot" type="button" id="lesvolgende">${ic("verder")} Volgende opdracht</button>`)
                  : `<button class="knop groot" type="button" id="lestip">${ic("lamp")} Tip</button><button class="knop" type="button" id="lesopnieuw">${ic("vernieuw")} Opnieuw</button>`}
      </div>
      <div class="spvol-ruimte"></div>
    </aside></div>`;
  el.querySelectorAll("button[data-veld]").forEach(b => b.onclick = () => lesKlik(+b.dataset.veld));
  const opdr = el.querySelector(".lesopdracht"); if (opdr) opdr.scrollTop = opdr.scrollHeight;
  $("#lesterug").onclick = lesSluiten;
  if ($("#lesterug2")) $("#lesterug2").onclick = lesSluiten;
  $("#lesvoorlees").onclick = () => {
    if (S.voorlezen){ stopSpraak(); lesTeken(); return; }
    const delen = [L.les.titel, L.les.uitleg, ...[].concat(L.melding).map(m => m && m.w ? "Wist u dat? " + m.w : m), L.les.geschiedenis ? "Uit de geschiedenis. " + L.les.geschiedenis : ""];
    leesVoor(delen.filter(Boolean).join("\n\n")); setTimeout(() => { if (S.les === L) lesTeken(); }, 60);
  };
  if ($("#lestip")) $("#lestip").onclick = lesTip;
  if ($("#lesopnieuw")) $("#lesopnieuw").onclick = () => { lesLaadTaak(); lesTeken(); };
  if ($("#lesvolgende")) $("#lesvolgende").onclick = () => { L.taak++; lesLaadTaak(); lesTeken(); };
  if ($("#lesvolgendeles")) $("#lesvolgendeles").onclick = () => {
    const volgende = volgendeLes(lesLijst(L.les), L.les.id);
    if (volgende) lesStart(volgende.id, 0);
    else { lesSluiten(); toast("U heeft alle lessen gedaan. Knap! Tijd voor een echte partij."); }
  };
  spelMaat();
}
function lesKlik(i){
  const L = S.les; if (!L || L.klaar || L.wacht) return;
  const zetten = lesZetten(L);
  if (L.sel >= 0){
    const z = zetten.find(z => lzVan(L, z) === L.sel && lzNaar(L, z) === i);
    if (z){ lesZet(z); return; }
  }
  const p = L.st.b[i];
  if (lzEigen(L, p) && zetten.some(z => lzVan(L, z) === i)) L.sel = i;
  else if (lzEigen(L, p)){
    L.sel = -1; GELUID.speel("fout"); L.soortMelding = "fout";
    L.melding = isDam(L) && zetten.length && zetten[0].geslagen.length ? "Slaan is verplicht. Kies een schijf met een rode rand: die kan slaan." : "Met dit stuk kan nu geen zet. Kies een ander stuk.";
  }
  else L.sel = -1;
  lesTeken();
}
function lesGoed(L, z){
  const t = L.les.taken[L.taak];
  if (isDam(L)){
    switch (t.soort){
      case "zet": return t.goed.includes(dmNotatie(z));
      case "slaan": return z.geslagen.length > 0;
      case "damworden": return Math.abs(dmDoe(L.st, z).b[z.naar]) === 2 && Math.abs(L.st.b[z.van]) === 1;
      case "reeks": return dmNotatie(z) === reeksStap(L)[0];
    }
    return false;
  }
  const na = skKopie(L.st); skDoe(na, z);
  switch (t.soort){
    case "zet": return t.goed.includes(skUci(z));
    case "mat": return skKoning(na.b, na.beurt) >= 0 && skSchaak(na) && !skLegaal(na).length;
    case "weg": return z.p.toLowerCase() === "k";
    case "tussen": return z.p.toLowerCase() !== "k" && !z.x;
    case "sla": return !!z.x && skAangevallen(L.st.b, skKoning(L.st.b, L.st.beurt), L.st.beurt === "w" ? "b" : "w") && !skSchaak(na, L.st.beurt);
    case "rokade": return z.rokade === t.kant;
    case "promotie": return !!z.promo;
    case "ep": return !!z.ep;
    case "reeks": return skUci(z) === reeksStap(L)[0] && (!z.promo || z.promo === true || String(z.promo).toLowerCase() === "q");
  }
  return false;
}
const LES_FOUT = {
  zet:"Dat is niet de zet die we zoeken. Kijk nog eens goed en probeer het opnieuw.",
  mat:"Dat is nog geen mat: de koning kan nog ontsnappen. Probeer het opnieuw.",
  weg:"Bij deze opdracht moet de koning zelf weglopen.", tussen:"Zet een ander stuk tussen de toren en de koning.",
  sla:"Sla het stuk dat uw koning aanvalt.", rokade:"Klik op de koning en daarna twee vakjes opzij.",
  promotie:"Breng de pion helemaal naar de bovenste rij.", reeks:"Dat kan ook, maar in deze les spelen we een andere zet.", ep:"Sla schuin naar het vakje áchter de zwarte pion.",
  slaan:"Bij deze opdracht moet u slaan.", damworden:"Breng een schijf naar de bovenste rij, dan wordt hij een dam.",
};
function lesZet(z){
  const L = S.les, t = L.les.taken[L.taak];
  if (t.soort === "sterren"){
    L.st = lzDoe(L, L.st, z);
    if (isDam(L)) L.st.beurt = 1; else { L.st.beurt = "w"; L.st.ep = -1; }
    L.laatste = z; L.sel = -1;
    GELUID.speel("tik");
    const n = lzNaar(L, z);
    if (L.sterren.has(n)){ L.sterren.delete(n); GELUID.speel("aan"); }
    if (!L.sterren.size) lesTaakKlaar();
    else { L.melding = `Goed zo! Nog ${L.sterren.size} ${L.sterren.size === 1 ? "sterretje" : "sterretjes"}.`; L.soortMelding = ""; }
    lesTeken(); return;
  }
  if (lesGoed(L, z)){
    if (t.soort === "reeks"){
      const waarom = reeksStap(L)[2], weet = reeksStap(L)[3];
      L.gespeeld.push(lzNot(L, z)); L.st = lzDoe(L, L.st, z); L.laatste = z; L.sel = -1; L.hint = L.hintDoel = null; L.stap++; L.fouten = 0;
      GELUID.speel(lzSlaat(L, z) ? "aan" : "tik");
      L.waarom = "Goed! " + waarom; L.vorigWeet = weet && weet.w ? weet : null;
      const extra = weet && weet.w ? [weet] : [];
      if (L.stap >= t.zetten.length){ lesTaakKlaar(); L.melding = [L.waarom, ...extra, t.slot || L.melding]; }
      else { L.melding = [L.waarom, ...extra]; L.soortMelding = "goed"; reeksComputer(L, extra.length ? 4200 : 2000); }
      lesTeken(); return;
    }
    L.st = lzDoe(L, L.st, z); L.laatste = z; L.sel = -1;
    GELUID.speel(lzSlaat(L, z) ? "aan" : "tik"); lesTaakKlaar();
    if (t.goedTekst) L.melding = [L.melding, t.goedTekst];
    if (t.vervolg && t.vervolg.length && !isDam(L) && skUci(z) === t.vervolgNa) lesVervolg(L, t.vervolg);
    lesTeken(); return;
  }
  /* fout: even laten zien en dan terugzetten */
  L.fouten++; L.sel = -1;
  const voor = L.st, na = lzDoe(L, voor, z); L.st = na; L.laatste = z; L.wacht = true;
  const pat = !isDam(L) && t.soort === "mat" && skKoning(na.b, na.beurt) >= 0 && !skSchaak(na) && !skLegaal(na).length;
  const uitleg = pat ? "Pat! De koning staat niet schaak, maar kan ook nergens heen. Dat is gelijkspel. Zoek een zet die wél schaak geeft."
               : LES_FOUT[t.soort] + (t.soort === "reeks" ? " " + reeksStap(L)[1] : "");
  L.melding = uitleg + (L.fouten >= 2 ? " Klik op ‘Tip’ als u hulp wilt." : ""); L.soortMelding = "fout";
  GELUID.speel("fout"); lesTeken();
  const gen = L.gen;
  setTimeout(() => { if (S.les === L && L.gen === gen && !L.klaar){ L.st = voor; L.laatste = null; L.wacht = false; lesTeken(); } }, 1100);
}
/* Na de goede zet van een puzzel: laten zien hoe het verdergaat (de zet van de tegenstander en uw antwoord),
   zodat duidelijk is wát u wint, ook als de tegenstander eerst nog terugslaat. */
function lesVervolg(L, zetten){
  const gen = L.gen, eind = Array.isArray(L.melding) ? L.melding : [L.melding];
  L.wacht = true; L.kijkt = true;
  L.melding = ["Goed! Kijk wat er nu gebeurt…"]; L.soortMelding = "goed";
  let k = 0;
  const volgende = () => {
    if (S.les !== L || L.gen !== gen) return;
    if (k >= zetten.length){
      L.wacht = false; L.kijkt = false; L.melding = eind; L.soortMelding = "goed";
      if (!skLegaal(L.st).length && skSchaak(L.st)) L.melding = [eind[0], "Schaakmat! De koning kan nergens meer heen."];
      lesTeken(); return;
    }
    const z = skLegaal(L.st).find(m => skUci(m) === zetten[k]);
    if (!z){ k = zetten.length; volgende(); return; }
    const slaat = lzSlaat(L, z);
    L.st = lzDoe(L, L.st, z); L.laatste = z;
    GELUID.speel(slaat ? "aan" : "tik");
    L.melding = [k % 2 === 0 ? (slaat ? "De tegenstander slaat terug." : "De tegenstander doet deze zet.") : (slaat ? "En nu slaat u." : "En dan uw volgende zet.")];
    k++; lesTeken();
    setTimeout(volgende, 2200);
  };
  setTimeout(volgende, 1600);
}
function lesTaakKlaar(){
  const L = S.les; L.klaar = true; L.hint = null;
  const laatste = L.taak === L.les.taken.length - 1;
  L.melding = L.les.id === "dagpuzzel" ? "Opgelost! Morgen staat er een nieuwe puzzel klaar."
    : laatste ? `${kies(["Prima!", "Heel goed!", "Knap gedaan!"])} U heeft de les ‘${L.les.titel}’ afgerond.` : kies(["Goed zo!", "Heel goed!", "Precies goed!", "Mooi!"]);
  L.soortMelding = "goed";
  GELUID.speel(laatste ? "klaar" : "bewaar");
  if (L.les.id === "dagpuzzel"){ S.dagKlaar = vandaagSleutel(); api("/api/training", {les:"dag" + vandaagSleutel()}).catch(() => {}); return; }
  if (laatste) api("/api/training", {les: L.les.id}).then(d => { S.lesKlaar = d.klaar; }).catch(() => {});
}
function lesTip(){
  const L = S.les; if (!L || L.klaar) return;
  const t = L.les.taken[L.taak], zetten = lesZetten(L);
  let z = null;
  if (t.soort === "sterren"){
    const ster = [...L.sterren][0];
    z = zetten.find(m => lzNaar(L, m) === ster) || zetten[0];
    L.melding = z && lzNaar(L, z) === ster ? "Dit stuk kan in één zet bij een sterretje komen." : "Het sterretje is niet in één zet te halen. Zet het stuk eerst ergens anders neer.";
  } else {
    z = zetten.find(m => lesGoed(L, m));
    if (z && (t.soort === "reeks" || isDam(L))){
      L.hintDoel = lzNaar(L, z);
      const tip = !isDam(L) ? `Tip: zet het gekleurde stuk naar het gekleurde vakje ${skVeld(z.n)}.`
                : Math.abs(L.st.b[z.van]) === 2 ? `Tip: zet de gekleurde dam naar het gekleurde veld ${dmNummer(z.naar)}.` : `Tip: zet de gekleurde schijf naar het gekleurde veld ${dmNummer(z.naar)}.`;
      L.melding = [t.soort === "reeks" ? reeksStap(L)[1] : t.tekst, tip];
    } else L.melding = t.soort === "mat" ? "Kijk naar het gekleurde stuk. Waar kan het heen zodat de koning nergens meer naartoe kan?" : "Het gekleurde stuk is het stuk dat u moet zetten.";
  }
  if (z){ L.hint = lzVan(L, z); L.sel = lzVan(L, z); }
  L.soortMelding = "tip";
  lesTeken();
}
/* ----- Puzzel van de dag ----- */
const vandaagSleutel = () => { const d = new Date(); return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`; };
function dagPuzzel(){
  const d = new Date(), dag = Math.floor((Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) - Date.UTC(2026, 0, 1)) / 864e5);
  return PUZZELS[((dag % PUZZELS.length) + PUZZELS.length) % PUZZELS.length];
}
function dagPuzzelLes(){
  const p = dagPuzzel();
  return {id:"dagpuzzel", titel:"Puzzel van de dag", stuk:"q",
    uitleg:"Elke dag een nieuwe schaakpuzzel. Zoek de beste zet. Lukt het niet? Met ‘Tip’ ziet u welk stuk u moet zetten.",
    taken:[{fen:p.fen, soort:p.mat ? "mat" : "zet", goed:p.goed, tekst:p.tekst, goedTekst:p.waarom, vervolg:p.vervolg, vervolgNa:p.na, kleur:p.fen.split(" ")[1]}]};
}
