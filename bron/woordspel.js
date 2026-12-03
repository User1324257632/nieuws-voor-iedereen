/* ======================================================================
   Woordspel: woorden leggen op een bord van 15 bij 15, tegen de computer.
   In vier talen, met tien standen (net als schaken en dammen).
   ====================================================================== */
const WS_N = 15, WS_MIDDEN = 7 * 15 + 7, WS_BINGO = 50;
const WS_TALEN = {
  nl: {naam:"Nederlands", vlag:"NL", verdeling:"A6 B2 C2 D5 E18 F2 G3 H2 I4 J2 K3 L3 M3 N10 O6 P2 Q1 R5 S5 T5 U3 V2 W2 X1 Y1 Z2 ?2",
       waarde:"A1 B3 C5 D2 E1 F4 G3 H4 I1 J4 K3 L3 M3 N1 O1 P3 Q10 R2 S2 T2 U4 V4 W5 X8 Y8 Z4"},
  en: {naam:"English", vlag:"GB", verdeling:"A9 B2 C2 D4 E12 F2 G3 H2 I9 J1 K1 L4 M2 N6 O8 P2 Q1 R6 S4 T6 U4 V2 W2 X1 Y2 Z1 ?2",
       waarde:"A1 B3 C3 D2 E1 F4 G2 H4 I1 J8 K5 L1 M3 N1 O1 P3 Q10 R1 S1 T1 U1 V4 W4 X8 Y4 Z10"},
  de: {naam:"Deutsch", vlag:"DE", verdeling:"A5 Ä1 B2 C2 D4 E15 F2 G3 H4 I6 J1 K2 L3 M4 N9 O3 Ö1 P1 Q1 R6 S7 T6 U6 Ü1 V1 W1 X1 Y1 Z1 ?2",
       waarde:"A1 Ä6 B3 C4 D1 E1 F4 G2 H2 I1 J6 K4 L2 M3 N1 O2 Ö8 P4 Q10 R1 S1 T1 U1 Ü6 V6 W3 X8 Y10 Z3"},
  fr: {naam:"Français", vlag:"FR", verdeling:"A9 B2 C2 D3 E15 F2 G2 H2 I8 J1 K1 L5 M3 N6 O6 P2 Q1 R6 S6 T6 U6 V2 W1 X1 Y1 Z1 ?2",
       waarde:"A1 B3 C3 D2 E1 F4 G2 H4 I1 J8 K10 L1 M2 N1 O1 P3 Q8 R1 S1 T1 U1 V4 W10 X10 Y10 Z10"},
};
const wsWaarden = taal => Object.fromEntries(WS_TALEN[taal].waarde.split(" ").map(x => [x[0], +x.slice(1)]));
const wsAlfabet = taal => WS_TALEN[taal].waarde.split(" ").map(x => x[0]);
/* Bonusvakjes: L = letter, W = woord */
const WS_BONUS = (() => {
  const b = Array(225).fill("");
  const zet = (lijst, s) => lijst.forEach(([r, c]) => { [[r, c], [r, 14 - c], [14 - r, c], [14 - r, 14 - c]].forEach(([a, k]) => b[a * 15 + k] = s); });
  zet([[0, 0], [0, 7], [7, 0]], "W3");
  zet([[1, 1], [2, 2], [3, 3], [4, 4], [7, 7]], "W2");
  zet([[1, 5], [5, 1], [5, 5]], "L3");
  zet([[0, 3], [2, 6], [3, 0], [3, 7], [6, 2], [6, 6], [7, 3]], "L2");
  return b;
})();

/* ---------------- Woordenboek (een boom van letters) ---------------- */
const WS_BOEK = {};
async function wsLaadBoek(taal){
  if (WS_BOEK[taal]) return WS_BOEK[taal];
  const d = await api("/api/woorden?taal=" + taal);
  const wortel = {k:{}, e:false};
  for (const w of d.woorden.split("\n")){
    if (!w) continue;
    let n = wortel;
    for (const ch of w){ n = n.k[ch] || (n.k[ch] = {k:{}, e:false}); }
    n.e = true;
  }
  const basis = new Set(d.basis ? d.basis.split("\n") : []);
  return WS_BOEK[taal] = {wortel, basis};
}
function wsIsWoord(boek, w){
  let n = boek.wortel;
  for (const ch of w){ n = n.k[ch]; if (!n) return false; }
  return n.e;
}

/* ---------------- Het spel ---------------- */
function wsNieuw(o){
  const zak = [];
  WS_TALEN[o.taal].verdeling.split(" ").forEach(x => { for (let i = 0; i < +x.slice(1); i++) zak.push(x[0]); });
  for (let i = zak.length - 1; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [zak[i], zak[j]] = [zak[j], zak[i]]; }
  const g = {soort:"woordspel", opties:o, taal:o.taal, bord:Array(225).fill(null), zak, rek:{mens:[], comp:[]}, score:{mens:0, comp:0},
             beurt:o.begint === "comp" ? "comp" : o.begint === "willekeurig" ? (Math.random() < .5 ? "mens" : "comp") : "mens",
             passen:0, log:[], laatste:[], uitkomst:null, gelegd:[], sel:-1};
  wsVul(g, "mens"); wsVul(g, "comp");
  return g;
}
function wsVul(g, wie){ while (g.rek[wie].length < 7 && g.zak.length) g.rek[wie].push(g.zak.pop()); }
const wsLeeg = g => g.bord.every(x => !x);
const wsLetter = (g, i) => g.bord[i] ? g.bord[i].l : (g.gelegd.find(t => t.i === i) || {}).l;

/* Controleert een zet (lijst van gelegde letters {i, l, blanco}) en telt de punten */
function wsBeoordeel(g, gelegd, boek){
  if (!gelegd.length) return {ok:false, fout:"Leg eerst letters op het bord."};
  const W = wsWaarden(g.taal);
  const rijen = new Set(gelegd.map(t => Math.floor(t.i / 15))), kols = new Set(gelegd.map(t => t.i % 15));
  if (rijen.size > 1 && kols.size > 1) return {ok:false, fout:"Leg alle letters op één rij, of allemaal onder elkaar."};
  const opBord = i => g.bord[i] || gelegd.find(t => t.i === i);
  const richting = gelegd.length === 1 ? null : rijen.size === 1 ? 1 : 15;
  const leeg = wsLeeg(g);
  if (leeg && !gelegd.some(t => t.i === WS_MIDDEN)) return {ok:false, fout:"Het eerste woord moet over het sterretje in het midden gaan."};
  if (leeg && gelegd.length < 2) return {ok:false, fout:"Het eerste woord moet minstens twee letters hebben."};
  /* geen gaten */
  if (richting){
    const pos = gelegd.map(t => t.i).sort((a, b) => a - b);
    for (let i = pos[0]; i <= pos[pos.length - 1]; i += richting) if (!opBord(i)) return {ok:false, fout:"Er zit een gat tussen uw letters."};
  }
  const buren = i => [i % 15 ? i - 1 : -1, i % 15 < 14 ? i + 1 : -1, i - 15, i + 15].filter(j => j >= 0 && j < 225);
  if (!leeg && !gelegd.some(t => buren(t.i).some(j => g.bord[j]))) return {ok:false, fout:"Uw woord moet aansluiten op letters die al op het bord liggen."};
  /* alle woorden die ontstaan */
  const woordOp = (start, stap) => {
    let a = start;
    const terug = stap === 1 ? (i => i % 15 > 0) : (i => i >= 15);
    const verder = stap === 1 ? (i => i % 15 < 14) : (i => i < 210);
    while (terug(a) && opBord(a - stap)) a -= stap;
    const cellen = [a];
    while (verder(cellen[cellen.length - 1]) && opBord(cellen[cellen.length - 1] + stap)) cellen.push(cellen[cellen.length - 1] + stap);
    return cellen;
  };
  const woorden = [];
  const tel = cellen => {
    let som = 0, keer = 1;
    for (const i of cellen){
      const nieuw = gelegd.find(t => t.i === i), t = nieuw || g.bord[i];
      let w = t.blanco ? 0 : W[t.l];
      if (nieuw){ const b = WS_BONUS[i]; if (b === "L2") w *= 2; if (b === "L3") w *= 3; if (b === "W2") keer *= 2; if (b === "W3") keer *= 3; }
      som += w;
    }
    return som * keer;
  };
  const hoofdStap = richting || (opBord(gelegd[0].i - 1) && gelegd[0].i % 15 || opBord(gelegd[0].i + 1) && gelegd[0].i % 15 < 14 ? 1 : 15);
  const hoofd = woordOp(gelegd[0].i, hoofdStap);
  if (hoofd.length >= 2) woorden.push(hoofd);
  const dwars = hoofdStap === 1 ? 15 : 1;
  for (const t of gelegd){ const c = woordOp(t.i, dwars); if (c.length >= 2) woorden.push(c); }
  if (!woorden.length) return {ok:false, fout:"Een woord heeft minstens twee letters."};
  const lijst = woorden.map(c => ({cellen:c, woord:c.map(i => (gelegd.find(t => t.i === i) || g.bord[i]).l).join(""), punten:tel(c)}));
  const fout = boek ? lijst.filter(w => !wsIsWoord(boek, w.woord)) : [];
  const punten = lijst.reduce((s, w) => s + w.punten, 0) + (gelegd.length === 7 ? WS_BINGO : 0);
  if (fout.length) return {ok:false, woorden:lijst, punten, fout:(fout.length === 1 ? "Dit woord staat niet in het woordenboek: " : "Deze woorden staan niet in het woordenboek: ") + fout.map(w => w.woord).join(", "), onbekend:fout.map(w => w.woord)};
  return {ok:true, woorden:lijst, punten, bingo:gelegd.length === 7};
}

/* ---------------- De computer zoekt zetten (anker-methode van Appel en Jacobson) ---------------- */
function wsZetten(g, rek, boek, opties = {}){
  const maxLen = opties.maxLen || 15, alleenBasis = opties.basis && boek.basis.size;
  const zetten = new Map();
  const leeg = wsLeeg(g);
  for (const dir of [0, 1]){
    if (leeg && dir === 1) continue;
    const idx = (r, c) => dir ? c * 15 + r : r * 15 + c;
    const vak = (r, c) => g.bord[idx(r, c)];
    for (let r = 0; r < 15; r++){
      /* wat mag er op elk leeg vakje in deze rij (vanwege de woorden dwars erop)? */
      const mag = Array(15).fill(null);
      for (let c = 0; c < 15; c++){
        if (vak(r, c)) continue;
        let boven = "", onder = "";
        for (let k = r - 1; k >= 0 && vak(k, c); k--) boven = vak(k, c).l + boven;
        for (let k = r + 1; k < 15 && vak(k, c); k++) onder += vak(k, c).l;
        if (!boven && !onder) continue;
        const s = new Set();
        let n = boek.wortel; for (const ch of boven){ n = n && n.k[ch]; }
        if (n) for (const [ch, kind] of Object.entries(n.k)){
          let m = kind; for (const o of onder){ m = m && m.k[o]; }
          if (m && m.e) s.add(ch);
        }
        mag[c] = s;
      }
      const anker = c => !vak(r, c) && (leeg ? idx(r, c) === WS_MIDDEN :
        (c > 0 && vak(r, c - 1)) || (c < 14 && vak(r, c + 1)) || (r > 0 && vak(r - 1, c)) || (r < 14 && vak(r + 1, c)));
      const gelegd = [];
      const bewaar = (eindKol, woord) => {
        if (!gelegd.length || woord.length > maxLen) return;
        if (alleenBasis && !boek.basis.has(woord)) return;
        const lijst = gelegd.map(t => ({i:idx(r, t.c), l:t.l, blanco:t.blanco}));
        const sleutel = lijst.map(t => t.i + t.l + (t.blanco ? "*" : "")).sort().join(",");
        if (!zetten.has(sleutel)) zetten.set(sleutel, {gelegd:lijst, woord});
      };
      const pak = (l, fn) => {
        let k = rek.indexOf(l);
        if (k >= 0){ rek.splice(k, 1); fn(false); rek.splice(k, 0, l); }
        k = rek.indexOf("?");
        if (k >= 0){ rek.splice(k, 1); fn(true); rek.splice(k, 0, "?"); }
      };
      const rechts = (deel, n, c, ankerKol) => {
        if (c < 15 && !vak(r, c)){
          if (n.e && c > ankerKol) bewaar(c - 1, deel);
          if (deel.length >= maxLen) return;
          for (const [ch, kind] of Object.entries(n.k)){
            if (mag[c] && !mag[c].has(ch)) continue;
            if (!rek.includes(ch) && !rek.includes("?")) continue;
            pak(ch, blanco => { gelegd.push({c, l:ch, blanco}); rechts(deel + ch, kind, c + 1, ankerKol); gelegd.pop(); });
          }
        } else if (c < 15){
          const kind = n.k[vak(r, c).l];
          if (kind) rechts(deel + vak(r, c).l, kind, c + 1, ankerKol);
        } else if (n.e && c > ankerKol) bewaar(c - 1, deel);
      };
      const links = (deel, n, ruimte, ankerKol) => {
        rechts(deel, n, ankerKol, ankerKol);
        if (ruimte <= 0) return;
        for (const [ch, kind] of Object.entries(n.k)){
          if (!rek.includes(ch) && !rek.includes("?")) continue;
          pak(ch, blanco => {
            gelegd.forEach(t => t.c--);               /* alles schuift één vakje naar links */
            gelegd.unshift({c:ankerKol - 1, l:ch, blanco});
            links(deel + ch, kind, ruimte - 1, ankerKol);
            gelegd.shift(); gelegd.forEach(t => t.c++);
          });
        }
      };
      for (let c = 0; c < 15; c++){
        if (!anker(c)) continue;
        if (c > 0 && vak(r, c - 1)){
          let k = c - 1, voor = "";
          while (k >= 0 && vak(r, k)){ voor = vak(r, k).l + voor; k--; }
          let n = boek.wortel; for (const ch of voor){ n = n && n.k[ch]; }
          if (n) rechts(voor, n, c, c);
        } else {
          let ruimte = 0;
          for (let k = c - 1; k >= 0 && !vak(r, k) && !anker(k); k--) ruimte++;
          links("", boek.wortel, Math.min(ruimte, 7), c);
        }
      }
    }
  }
  /* punten erbij */
  return [...zetten.values()].map(z => { const b = wsBeoordeel(g, z.gelegd, null); return {...z, punten:b.punten, woorden:b.woorden}; });
}
/* Hoe goed zijn de letters die je overhoudt? (alleen voor de sterkste standen) */
function wsRestWaarde(rest, taal){
  const klinkers = "AEIOUÄÖÜ" + (taal === "en" ? "" : "");
  let s = 0;
  const k = rest.filter(l => klinkers.includes(l)).length, m = rest.length - k;
  s -= Math.abs(k - m) * 1.5;
  const tel = {}; rest.forEach(l => tel[l] = (tel[l] || 0) + 1);
  Object.values(tel).forEach(n => { if (n > 1) s -= (n - 1) * 2.5; });
  rest.forEach(l => { if (l === "?") s += 8; else if (l === "S") s += 3; else if ("QXYZJ".includes(l)) s -= 3; });
  return s;
}
/* Per stand: hoe lang de woorden mogen zijn, alleen gewone woorden, en hoe hoog in de lijst hij kiest */
const WS_STAND = [null, {max:4, basis:true, plek:.6}, {max:4, basis:true, plek:.5}, {max:5, basis:true, plek:.4}, {max:5, basis:true, plek:.3},
  {max:6, basis:false, plek:.22}, {max:7, basis:false, plek:.15}, {max:8, basis:false, plek:.08}, {max:10, basis:false, plek:.03}, {max:15, plek:0}, {max:15, plek:0, rest:true}];
function wsComputerZet(g, boek, niveau){
  const P = WS_STAND[niveauNr(niveau)];
  const rek = [...g.rek.comp];
  /* met twee blanco’s wordt het zoeken traag: de zwakke standen houden er één achter */
  const zoekRek = rek.filter(l => l === "?").length > 1 && niveauNr(niveau) < 9 ? (() => { const r = [...rek]; r.splice(r.indexOf("?"), 1); return r; })() : rek;
  let zetten = wsZetten(g, zoekRek, boek, {maxLen:P.max, basis:P.basis});
  if (!zetten.length && P.basis) zetten = wsZetten(g, zoekRek, boek, {maxLen:P.max + 2});
  if (!zetten.length) return null;
  if (P.rest) zetten.forEach(z => { const r = [...rek]; z.gelegd.forEach(t => r.splice(r.indexOf(t.blanco ? "?" : t.l), 1)); z.waarde = z.punten + wsRestWaarde(r, g.taal); });
  zetten.sort((a, b) => (b.waarde ?? b.punten) - (a.waarde ?? a.punten));
  const plek = Math.max(0, Math.min(1, P.plek + (P.plek ? (Math.random() - .5) * .2 : 0)));
  return zetten[Math.round(plek * (zetten.length - 1))];
}

/* ---------------- Het menu ---------------- */
VIEWS.woordspel = v => {
  const o = S.spelOpties.woordspel = S.spelOpties.woordspel || {niveau:4, taal:WS_TALEN[S.start.inst.taal] ? S.start.inst.taal : "nl", begint:"mens"};
  o.niveau = niveauNr(o.niveau);
  const bewaard = (S.bewaardSpel || {}).woordspel;
  const lopend = (S.ws && !S.ws.uitkomst) || !!bewaard;
  zetKop("Woordspel", "Leg woorden op het bord met uw letters. Wie de meeste punten haalt, wint.", [{t:"Spelregels", ic:"hulp", f:wsRegels}]);
  const groep = (titel, sleutel, opties) => `<div class="smgroep"><h3>${titel}</h3><div class="smopties" data-optie="${sleutel}">${opties.map(([w, n, sub, extra]) =>
    `<button type="button" class="smoptie" data-w='${JSON.stringify(w)}' aria-pressed="${o[sleutel] === w}">${extra || ""}<b>${n}</b>${sub ? `<span>${sub}</span>` : ""}</button>`).join("")}</div></div>`;
  inhoud(`<div class="spelmenu" style="--c:#B5651D">
    <div class="smkop"><span class="smicoon">${ic("letters")}</span><div><h2>Woordspel</h2><p>Kies hoe u wilt spelen en klik op ‘Begin’. Het spel opent over het hele scherm.</p></div></div>
    ${niveauGroep(o)}
    ${groep("In welke taal?", "taal", Object.entries(WS_TALEN).map(([k, l]) => [k, `<span class="notrans">${l.naam}</span>`, "", vlag(l.vlag)]))}
    ${groep("Wie begint?", "begint", [["mens", "U begint"], ["comp", "De computer"], ["willekeurig", "Willekeurig", "", `<span class="smdobbel">${ic("dobbel")}</span>`]])}
    <p class="smstats" id="smstats"></p>
    <div class="smstart">${lopend ? `<button class="knop groot" type="button" id="wsverder">${ic("play")} Verder met het vorige spel</button>` : ""}
      <button class="knop hoofd groot smbegin" type="button" id="wsbegin">${ic("play")} Begin</button></div></div>`);
  const toonStats = () => {
    const el = $("#smstats"); if (!el) return;
    const r = (S.spelStats || {})[`woordspel|${o.niveau}|0`];
    el.innerHTML = r && r.gespeeld ? `${ic("ster")} Op deze stand: ${r.gespeeld} keer gespeeld, ${r.gewonnen} keer gewonnen.` : "";
  };
  $$(".smopties").forEach(gr => gr.querySelectorAll(".smoptie").forEach(b => b.onclick = () => {
    o[gr.dataset.optie] = JSON.parse(b.dataset.w);
    gr.querySelectorAll(".smoptie").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    toonStats(); niveauUitleg(o, "woordspel");
  }));
  toonStats(); niveauUitleg(o, "woordspel");
  api("/api/spelstats").then(d => { S.spelStats = d.stats; toonStats(); niveauUitleg(o, "woordspel"); }).catch(() => {});
  $("#wsbegin").onclick = () => wsStart({...o});
  if ($("#wsverder")) $("#wsverder").onclick = () => wsHervat();
  if (!lopend && !(S.bewaardGevraagd || {}).woordspel){
    (S.bewaardGevraagd = S.bewaardGevraagd || {}).woordspel = true;
    api("/api/spelbewaar?soort=woordspel").then(d => { if (d.spel && d.spel.bord){ (S.bewaardSpel = S.bewaardSpel || {}).woordspel = d.spel; if (S.view.soort === "woordspel") VIEWS.woordspel(S.view); } }).catch(() => {});
  }
};
function wsRegels(){
  dialoog("Spelregels van het woordspel", `<ul class="regels">
    <li>U heeft steeds zeven letters. Leg er een of meer op het bord, zodat er een woord ontstaat. Alle letters op één rij, of allemaal onder elkaar.</li>
    <li>Het eerste woord gaat over het sterretje in het midden. Daarna moet elk woord aansluiten op letters die er al liggen.</li>
    <li>Elke letter heeft een waarde (het kleine getal). Op de gekleurde vakjes krijgt u meer punten. Lichtblauw en blauw: die letter telt twee of drie keer. Roze en rood: het hele woord telt twee of drie keer.</li>
    <li>Gebruikt u alle zeven letters in één keer, dan krijgt u ${WS_BINGO} punten extra.</li>
    <li>Een lege steen (de blanco) mag elke letter zijn, maar is 0 punten waard.</li>
    <li>Weet u niets? Klik op ‘Tip’, wissel letters, of pas. Het spel is afgelopen als de letters op zijn.</li></ul>`, [{t:"Begrepen", hoofd:true}]);
}

/* ---------------- Spelen ---------------- */
async function wsVoorbereiden(taal){
  if (WS_BOEK[taal]) return WS_BOEK[taal];
  let el = $("#spelvol");
  if (el) el.innerHTML = `<div class="spvol-binnen"><div class="anlaad"><span class="smicoon">${ic("letters")}</span><h2>Het woordenboek wordt geladen…</h2><p>Dat duurt alleen de eerste keer even.</p></div></div>`;
  await wachtFrame(); await wacht(60);
  return wsLaadBoek(taal);
}
function wsOpenScherm(){
  stopSpraak(); if (typeof stopRadio === "function") stopRadio();
  let el = $("#spelvol");
  if (!el){ el = document.createElement("div"); el.id = "spelvol"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); document.body.appendChild(el); }
  document.body.classList.add("spelvol-aan");
  if (!S.volledig){ S.spelZetteVol = true; volledigScherm(false, true); }
}
async function wsStart(o){
  wsOpenScherm();
  try { await wsVoorbereiden(o.taal); } catch(e){ wsSluiten(); toast("Het woordenboek kon niet worden geladen."); return; }
  S.ws = wsNieuw(o);
  S.ws.chat = [`${t("Hallo! We spelen in het")} ${WS_TALEN[o.taal].naam}. ${S.ws.beurt === "mens" ? t("U mag beginnen: leg een woord over het sterretje.") : t("Ik begin.")}`];
  wsTeken(); wsOpslaan();
  if (S.ws.beurt === "comp") setTimeout(wsComputer, 900);
}
async function wsHervat(){
  if (S.ws && !S.ws.uitkomst){ wsOpenScherm(); wsTeken(); return; }
  const b = (S.bewaardSpel || {}).woordspel; if (!b) return;
  wsOpenScherm();
  try { await wsVoorbereiden(b.taal); } catch(e){ wsSluiten(); toast("Het woordenboek kon niet worden geladen."); return; }
  S.ws = {...b, gelegd:[], sel:-1, denkt:false};
  S.ws.chat = [...(b.chat || []).slice(-6), t("Welkom terug! We gaan verder waar we gebleven waren.")];
  wsTeken();
  if (S.ws.beurt === "comp") setTimeout(wsComputer, 900);
}
function wsOpslaan(){
  const g = S.ws; if (!g) return;
  clearTimeout(S.wsOpslaanTimer);
  S.wsOpslaanTimer = setTimeout(() => {
    const spel = g.uitkomst ? null : {opties:g.opties, taal:g.taal, bord:g.bord, zak:g.zak, rek:g.rek, score:g.score, beurt:g.beurt, passen:g.passen, log:g.log.slice(-40), laatste:g.laatste, chat:(g.chat || []).slice(-8)};
    (S.bewaardSpel = S.bewaardSpel || {}).woordspel = spel;
    api("/api/spelbewaar", {soort:"woordspel", spel}).catch(() => {});
  }, 300);
}
function wsSluiten(){
  const g = S.ws;
  if (g && g.gelegd && g.gelegd.length) wsTerughalen(true);
  const el = $("#spelvol"); if (el) el.remove();
  document.body.classList.remove("spelvol-aan");
  if (S.spelZetteVol){ S.spelZetteVol = false; if (S.volledig) volledigScherm(false, true); }
  if (g && !g.uitkomst) wsOpslaan();
  if (S.view && S.view.soort === "woordspel") VIEWS.woordspel(S.view);
}
function wsVraagStoppen(){
  const g = S.ws;
  if (!g || g.uitkomst){ wsSluiten(); return; }
  dialoog("Stoppen met spelen?", "<p>Het spel wordt bewaard. U kunt later verder spelen.</p>", [{t:"Nee, verder spelen"}, {t:"Ja, stoppen", hoofd:true, f:wsSluiten}]);
}
const wsTegel = (l, blanco, W, extra = "") => `<span class="wstegel${blanco ? " blanco" : ""}${extra}"><b>${l === "?" ? "" : esc(l)}</b><i>${l === "?" || blanco ? "" : W[l]}</i></span>`;
function wsTeken(){
  const g = S.ws, el = $("#spelvol"); if (!g || !el) return;
  const W = wsWaarden(g.taal), boek = WS_BOEK[g.taal];
  const mijnBeurt = g.beurt === "mens" && !g.uitkomst && !g.denkt;
  /* tijdens het leggen alleen de punten; of het woord bestaat, blijkt pas bij 'Leggen' */
  const voorbeeld = g.gelegd.length ? wsBeoordeel(g, g.gelegd, null) : null;
  const laatste = new Set(g.laatste || []);
  const naam = {mens:t("U"), comp:t("Computer")};
  el.innerHTML = `<div class="spvol-binnen ws" style="--c:#B5651D">
    <aside class="spvol-links wslinks">
      <div class="spvol-titel"><span class="smicoon">${ic("letters")}</span><b>Woordspel</b><span class="wstaal notrans">${vlag(WS_TALEN[g.taal].vlag)}</span></div>
      <div class="wsscores"><div class="wsscore${g.beurt === "mens" && !g.uitkomst ? " aan" : ""}"><span>${esc(naam.mens)}</span><b class="notrans">${g.score.mens}</b></div>
        <div class="wsscore${g.beurt === "comp" && !g.uitkomst ? " aan" : ""}"><span>${esc(naam.comp)} <em>${esc(t(niveauNaam(g.opties.niveau)))}</em></span><b class="notrans">${g.score.comp}</b>${g.denkt ? `<span class="spdenkt"><span class="laadstip"><i></i><i></i><i></i></span>denkt na</span>` : ""}</div></div>
      <div class="spelstatus ${g.fout && g.gelegd.length ? "verloren" : ""}" aria-live="polite">${wsStatusTekst(g, voorbeeld)}</div>
      <div class="spvol-knoppen wsknoppen">
        <button class="knop hoofd groot" type="button" id="wsleg" ${mijnBeurt && g.gelegd.length ? "" : "disabled"}>${ic("vink")} Leggen${voorbeeld && voorbeeld.ok ? ` <span class="notrans">(${voorbeeld.punten})</span>` : ""}</button>
        <button class="knop" type="button" id="wsterug" ${g.gelegd.length ? "" : "disabled"}>${ic("vorig")} Terughalen</button>
        <button class="knop" type="button" id="wshussel" ${mijnBeurt ? "" : "disabled"}>${ic("vernieuw")} Husselen</button>
        <button class="knop" type="button" id="wstip" ${mijnBeurt ? "" : "disabled"}>${ic("lamp")} Tip</button>
        <button class="knop" type="button" id="wswissel" ${mijnBeurt && g.zak.length >= 7 ? "" : "disabled"}>${ic("dobbel")} Wisselen</button>
        <button class="knop" type="button" id="wspas" ${mijnBeurt ? "" : "disabled"}>${ic("verder")} Passen</button>
      </div>
      <p class="wszak">${ic("letters")} <span>${t("Letters in de zak")}: <b class="notrans">${g.zak.length}</b></span></p>
      <ol class="wslog">${g.log.slice(-8).reverse().map(r => `<li><b>${esc(naam[r.wie])}</b> <span class="notrans">${r.woord ? esc(r.woord) : ""}</span> <span>${r.woord ? "" : esc(t(r.wat))}</span><em class="notrans">${r.punten ? "+" + r.punten : ""}</em></li>`).join("")}</ol>
      <button class="knop spstop" type="button" id="wsstop">${ic("kruis")} ${g.uitkomst ? "Naar het menu" : "Stoppen"}</button>
    </aside>
    <div class="wsmidden">
      <div class="wsbord" role="grid" aria-label="Speelbord">${g.bord.map((tg, i) => {
        const nieuw = g.gelegd.find(x => x.i === i), b = WS_BONUS[i];
        const kl = ["wsvak", b ? "b" + b : "", i === WS_MIDDEN ? "midden" : ""];
        if (tg) return `<button type="button" class="${kl.join(" ")} vol${laatste.has(i) ? " recent" : ""}" data-vak="${i}" aria-label="${esc(tg.l)}">${wsTegel(tg.l, tg.blanco, W)}</button>`;
        if (nieuw) return `<button type="button" class="${kl.join(" ")} vol nieuw${g.fout ? " fout" : ""}" data-vak="${i}" aria-label="${esc(nieuw.l)}">${wsTegel(nieuw.l, nieuw.blanco, W)}</button>`;
        return `<button type="button" class="${kl.join(" ")}" data-vak="${i}">${i === WS_MIDDEN ? "★" : b ? `<span class="notrans">${b[0] === "L" ? t("L") : t("W")}×${b[1]}</span>` : ""}</button>`;
      }).join("")}</div>
      <div class="wsrek" aria-label="Uw letters">${g.rek.mens.map((l, k) => `<button type="button" class="wsrektegel${g.sel === k ? " gekozen" : ""}${g.gelegd.some(x => x.rek === k) ? " weg" : ""}" data-rek="${k}" ${g.gelegd.some(x => x.rek === k) ? "disabled" : ""}>${wsTegel(l, false, W)}</button>`).join("")}</div>
      <p class="wsuitleg">${esc(t(g.uitkomst ? "Het spel is afgelopen." : mijnBeurt ? "Klik op een letter en dan op een vakje. Klik op een gelegde letter om hem terug te nemen." : "De computer is aan de beurt."))}</p>
    </div></div>`;
  el.querySelectorAll("[data-rek]").forEach(b => b.onclick = () => { if (!mijnBeurt) return; g.sel = g.sel === +b.dataset.rek ? -1 : +b.dataset.rek; GELUID.speel("tik"); wsTeken(); });
  el.querySelectorAll("[data-vak]").forEach(b => b.onclick = () => wsVakKlik(+b.dataset.vak));
  $("#wsleg").onclick = wsLeg; $("#wsterug").onclick = () => wsTerughalen(); $("#wshussel").onclick = wsHussel;
  $("#wstip").onclick = wsTip; $("#wswissel").onclick = wsWisselVraag; $("#wspas").onclick = wsPasVraag; $("#wsstop").onclick = wsVraagStoppen;
  wsMaat();
}
function wsStatusTekst(g, v){
  if (g.uitkomst) return esc(g.uitkomst === "mens" ? t("U heeft gewonnen!") : g.uitkomst === "comp" ? t("De computer heeft gewonnen.") : t("Gelijkspel!"));
  if (g.denkt) return esc(t("De computer zoekt een woord…"));
  if (g.fout && g.gelegd.length){
    const f = g.fout;
    return esc(t(f.split(":")[0]) + (f.includes(":") ? ":" : "")) + (f.includes(":") ? ` <b class="notrans">${esc(f.split(":")[1])}</b>` : "");
  }
  if (v){
    if (v.ok) return `${esc(t("Waarde van uw zet"))}: <b class="notrans">${v.punten}</b> ${esc(t("punten"))}${v.bingo ? ` (${esc(t("alle letters"))} +${WS_BINGO})` : ""}. ${esc(t("Klik op Leggen om uw woord te controleren."))}`;
    return esc(t("Klik op Leggen om uw woord te controleren."));
  }
  const c = (g.chat || [])[g.chat.length - 1];
  return c ? `<span class="notrans">${esc(c)}</span>` : esc(t("U bent aan de beurt."));
}
function wsMaat(){
  const el = $("#spelvol .wsmidden"); if (!el) return;
  const h = window.innerHeight - 40, b = el.clientWidth;
  const vak = Math.floor(Math.min((h - 150) / 15, b / 15, 58));
  el.style.setProperty("--vak", Math.max(24, vak) + "px");
}
window.addEventListener("resize", () => { if (S.ws && $("#spelvol .wsmidden")) wsMaat(); });

function wsVakKlik(i){
  const g = S.ws; if (!g || g.beurt !== "mens" || g.uitkomst || g.denkt) return;
  const k = g.gelegd.findIndex(t => t.i === i);
  g.fout = null;
  if (k >= 0){ g.gelegd.splice(k, 1); GELUID.speel("tik"); wsTeken(); return; }
  if (g.bord[i]) return;
  let sel = g.sel;
  if (sel < 0) sel = g.rek.mens.findIndex((_, r) => !g.gelegd.some(t => t.rek === r));
  if (sel < 0) return;
  const l = g.rek.mens[sel];
  const leg = (letter, blanco) => { g.gelegd.push({i, l:letter, blanco, rek:sel}); g.sel = -1; GELUID.speel("tik"); wsTeken(); };
  if (l === "?"){
    const el = dialoog("Welke letter wordt de blanco?", `<div class="wsalfabet notrans">${wsAlfabet(g.taal).map(a => `<button class="knop" type="button" data-a="${a}">${a}</button>`).join("")}</div>`, [{t:"Annuleren"}]);
    el.querySelectorAll("[data-a]").forEach(b => b.onclick = () => { el.querySelector(".dialoogknoppen button").click(); leg(b.dataset.a, true); });
  } else leg(l, false);
}
function wsTerughalen(stil){
  const g = S.ws; if (!g) return;
  g.gelegd = []; g.sel = -1; g.fout = null;
  if (!stil){ GELUID.speel("tik"); wsTeken(); }
}
function wsHussel(){
  const g = S.ws; wsTerughalen(true);
  const r = g.rek.mens;
  for (let i = r.length - 1; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [r[i], r[j]] = [r[j], r[i]]; }
  GELUID.speel("tik"); wsTeken();
}
function wsLeg(){
  const g = S.ws, boek = WS_BOEK[g.taal];
  const v = wsBeoordeel(g, g.gelegd, boek);
  if (!v.ok){ g.fout = v.fout; GELUID.speel("fout"); toast(v.fout); wsTeken(); return; }
  g.fout = null;
  wsVoerUit("mens", g.gelegd.map(t => ({i:t.i, l:t.l, blanco:t.blanco})), v);
}
function wsVoerUit(wie, gelegd, v){
  const g = S.ws;
  gelegd.forEach(t => { g.bord[t.i] = {l:t.l, blanco:!!t.blanco}; const k = g.rek[wie].indexOf(t.blanco ? "?" : t.l); if (k >= 0) g.rek[wie].splice(k, 1); });
  g.score[wie] += v.punten; g.passen = 0; g.laatste = gelegd.map(t => t.i); g.gelegd = []; g.sel = -1;
  const woord = v.woorden[0].woord;
  g.log.push({wie, woord, punten:v.punten});
  GELUID.speel(v.bingo ? "klaar" : "bewaar");
  if (wie === "mens"){
    g.chat.push(v.bingo ? `${t("Alle zeven letters! Knap.")} ${woord}: ${v.punten}` : kies([t("Mooi woord!"), t("Goed gevonden."), t("Netjes.")]) + ` ${woord}: ${v.punten}`);
  }
  wsVul(g, wie);
  if (!g.rek[wie].length && !g.zak.length){ wsEinde(wie); return; }
  g.beurt = wie === "mens" ? "comp" : "mens";
  wsTeken(); wsOpslaan();
  if (g.beurt === "comp") setTimeout(wsComputer, 500);
}
function wsPasVraag(){
  dialoog("Passen?", "<p>U legt deze beurt niets en krijgt geen punten.</p>", [{t:"Nee"}, {t:"Ja, passen", hoofd:true, f:() => wsPas("mens", "past")}]);
}
function wsPas(wie, wat){
  const g = S.ws; wsTerughalen(true);
  g.passen++; g.laatste = [];
  g.log.push({wie, wat: wat === "wisselt" ? "wisselt letters" : "past", punten:0});
  if (g.passen >= 6){ wsEinde(null); return; }
  g.beurt = wie === "mens" ? "comp" : "mens";
  wsTeken(); wsOpslaan();
  if (g.beurt === "comp") setTimeout(wsComputer, 700);
}
function wsWisselVraag(){
  const g = S.ws; wsTerughalen(true);
  const W = wsWaarden(g.taal), kies = new Set();
  const el = dialoog("Letters wisselen", `<p>${esc(t("Klik op de letters die u wilt inruilen. U slaat dan deze beurt over."))}</p>
    <div class="wsrek wswisselrek">${g.rek.mens.map((l, k) => `<button type="button" class="wsrektegel" data-w="${k}">${wsTegel(l, false, W)}</button>`).join("")}</div>`,
    [{t:"Annuleren"}, {t:"Wissel deze letters", hoofd:true, f:() => {
      if (!kies.size) return;
      const weg = [...kies].sort((a, b) => b - a).map(k => g.rek.mens.splice(k, 1)[0]);
      wsVul(g, "mens"); g.zak.push(...weg);
      for (let i = g.zak.length - 1; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [g.zak[i], g.zak[j]] = [g.zak[j], g.zak[i]]; }
      wsPas("mens", "wisselt");
    }}]);
  el.querySelectorAll("[data-w]").forEach(b => b.onclick = () => { const k = +b.dataset.w; if (kies.has(k)) kies.delete(k); else kies.add(k); b.classList.toggle("gekozen"); });
}
async function wsTip(){
  const g = S.ws; wsTerughalen(true);
  const knop = $("#wstip"); if (knop){ knop.disabled = true; knop.innerHTML = `<i class="draai" aria-hidden="true"></i> ${esc(t("Even denken…"))}`; }
  await wachtFrame(); await wacht(30);
  const boek = WS_BOEK[g.taal];
  const zetten = wsZetten(g, [...g.rek.mens], boek, {maxLen:8});
  if (!zetten.length){ toast("Ik zie geen woord. Wissel letters, of pas."); wsTeken(); return; }
  zetten.sort((a, b) => b.punten - a.punten);
  const z = zetten[Math.min(zetten.length - 1, Math.floor(zetten.length * .1))];
  const gebruikt = new Set();
  g.gelegd = z.gelegd.map(t => { const r = g.rek.mens.findIndex((l, k) => !gebruikt.has(k) && l === (t.blanco ? "?" : t.l)); gebruikt.add(r); return {...t, rek:r}; });
  wsTeken(); toast("Een tip: dit woord kan. Klik op ‘Leggen’, of haal de letters terug.");
}
async function wsComputer(){
  const g = S.ws; if (!g || g.uitkomst || g.beurt !== "comp") return;
  g.denkt = true; wsTeken();
  const begin = Date.now();
  await wacht(350);
  const boek = WS_BOEK[g.taal];
  let z = null;
  try { z = wsComputerZet(g, boek, g.opties.niveau); } catch(e){ console.warn(e); }
  const nv = niveauNr(g.opties.niveau);
  /* een echte speler zoekt ook even: langer bij een sterkere stand en als er veel letters liggen */
  const denk = (nv <= 3 ? 3500 : nv <= 6 ? 5000 : 6500) + Math.random() * 3500 + (z && z.gelegd ? z.gelegd.length * 400 : 0);
  const rest = denk - (Date.now() - begin); if (rest > 0) await wacht(rest);
  if (S.ws !== g || g.uitkomst) return;
  g.denkt = false;
  if (!z){
    if (g.zak.length >= 7){
      const weg = g.rek.comp.splice(0, Math.min(4, g.rek.comp.length));
      wsVul(g, "comp"); g.zak.push(...weg); g.zak.sort(() => Math.random() - .5);
      g.chat.push(t("Ik wissel een paar letters.")); wsPas("comp", "wisselt");
    } else { g.chat.push(t("Ik kan niets leggen. Ik pas.")); wsPas("comp", "past"); }
    return;
  }
  /* letters één voor één neerleggen */
  for (let k = 1; k <= z.gelegd.length; k++){
    g.gelegd = z.gelegd.slice(0, k).map(t => ({...t, rek:-1})); GELUID.speel("tik"); wsTeken(); await wacht(220);
    if (S.ws !== g) return;
  }
  const v = wsBeoordeel(g, z.gelegd, null);
  g.chat.push(`${t("Ik leg")} ${v.woorden[0].woord}: ${v.punten} ${t("punten")}.`);
  wsVoerUit("comp", z.gelegd, v);
}
function wsEinde(uitgespeeld){
  const g = S.ws; if (!g || g.uitkomst) return;
  const W = wsWaarden(g.taal), som = r => r.reduce((s, l) => s + (l === "?" ? 0 : W[l]), 0);
  const rm = som(g.rek.mens), rc = som(g.rek.comp);
  g.score.mens -= rm; g.score.comp -= rc;
  if (uitgespeeld === "mens") g.score.mens += rc;
  if (uitgespeeld === "comp") g.score.comp += rm;
  g.uitkomst = g.score.mens > g.score.comp ? "mens" : g.score.comp > g.score.mens ? "comp" : "remise";
  g.denkt = false; g.gelegd = [];
  (S.bewaardSpel = S.bewaardSpel || {}).woordspel = null;
  api("/api/spelbewaar", {soort:"woordspel", spel:null}).catch(() => {});
  wsTeken();
  GELUID.speel(g.uitkomst === "mens" ? "klaar" : g.uitkomst === "comp" ? "fout" : "aan");
  const sleutel = `woordspel|${niveauNr(g.opties.niveau)}|0`;
  api("/api/spelstats", {sleutel, uitslag: g.uitkomst === "remise" ? "r" : g.uitkomst === "mens" ? "w" : "v"}).then(d => { S.spelStats = d.stats; }).catch(() => {});
  setTimeout(() => dialoog(g.uitkomst === "mens" ? "Gewonnen!" : g.uitkomst === "comp" ? "Verloren" : "Gelijkspel",
    `<p>${esc(t("Eindstand"))}: ${esc(t("U"))} <b class="notrans">${g.score.mens}</b>, ${esc(t("computer"))} <b class="notrans">${g.score.comp}</b>.</p>
     ${uitgespeeld ? "" : `<p>${esc(t("Er kon niemand meer iets leggen."))}</p>`}
     ${g.uitkomst === "mens" ? `<p>${esc(t(niveauNr(g.opties.niveau) < 10 ? "Zin in een sterkere tegenstander? Kies een hogere stand." : "U heeft de Meester verslagen!"))}</p>` : ""}`,
    [{t:"Bord bekijken"}, {t:"Naar het menu", f:wsSluiten}, {t:"Nog een keer", hoofd:true, f:() => wsStart({...g.opties})}]), 900);
}
