/* ======================================================================
   Spellen: schaken en dammen tegen de computer
   ====================================================================== */
/* Tien sterktes voor elk spel tegen de computer (1 = Beginner, 10 = Meester) */
const NIVEAUS = [[1, "Beginner", "Speelt heel rustig en ziet veel over het hoofd"], [2, "Leerling", "Maakt nog vaak foutjes"],
  [3, "Rustig", "Een vriendelijke tegenstander"], [4, "Gezellig", "Let al beter op"], [5, "Gemiddeld", "Een gewone tegenstander"],
  [6, "Clubspeler", "Speelt zoals iemand van de club"], [7, "Sterk", "Denkt drie zetten vooruit"], [8, "Expert", "Laat weinig liggen"],
  [9, "Kampioen", "Denkt ver vooruit"], [10, "Meester", "Het allersterkst; neemt de tijd"]];
const niveauNr = v => { const n = typeof v === "number" ? v : ({makkelijk:3, gemiddeld:5, moeilijk:9})[v] || parseInt(v, 10) || 5; return Math.max(1, Math.min(10, n)); };
const niveauNaam = v => NIVEAUS[niveauNr(v) - 1][1];
const SPEL_NIVEAUS = NIVEAUS.map(([n, naam]) => [n, naam]);
const wachtFrame = () => new Promise(r => setTimeout(r, 30));
/* =========================== SCHAKEN =========================== */
/* Het bord: 64 vakjes, index 0 = a8 (linksboven vanuit wit), 63 = h1.
   Hoofdletters zijn wit (PNBRQK), kleine letters zwart. */
const SK_WAARDE = {p:100, n:320, b:330, r:500, q:900, k:0};
const SK_PST = {
  p:[0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50, 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5, 0,0,0,22,22,0,0,0, 5,-5,-10,0,0,-10,-5,5, 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0],
  n:[-50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40, -30,0,10,15,15,10,0,-30, -30,5,15,20,20,15,5,-30, -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30, -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50],
  b:[-20,-10,-10,-10,-10,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,10,10,5,0,-10, -10,5,5,10,10,5,5,-10, -10,0,10,10,10,10,0,-10, -10,10,10,10,10,10,10,-10, -10,5,0,0,0,0,5,-10, -20,-10,-10,-10,-10,-10,-10,-20],
  r:[0,0,0,0,0,0,0,0, 5,10,10,10,10,10,10,5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, 0,0,0,5,5,0,0,0],
  q:[-20,-10,-10,-5,-5,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,5,5,5,0,-10, -5,0,5,5,5,5,0,-5, 0,0,5,5,5,5,0,-5, -10,5,5,5,5,5,0,-10, -10,0,5,0,0,0,0,-10, -20,-10,-10,-5,-5,-10,-10,-20],
  k:[-30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -20,-30,-30,-40,-40,-30,-30,-20, -10,-20,-20,-20,-20,-20,-20,-10, 20,20,0,0,0,0,20,20, 20,30,10,0,0,10,30,20],
};
const SK_GLIEF = {k:"♚", q:"♛", r:"♜", b:"♝", n:"♞", p:"♟"};
const SK_NAAM = {k:"koning", q:"dame", r:"toren", b:"loper", n:"paard", p:"pion"};
const SK_LETTER = {k:"K", q:"D", r:"T", b:"L", n:"P", p:""};
const skWit = p => p && p === p.toUpperCase();
const skKleur = p => !p ? null : skWit(p) ? "w" : "b";
const skVeld = i => "abcdefgh"[i & 7] + (8 - (i >> 3));
const SK_PAARD = [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]];
const SK_KONING = [[-1,-1],[-1,0],[-1,1],[0,-1],[0,1],[1,-1],[1,0],[1,1]];
const SK_LOPER = [[-1,-1],[-1,1],[1,-1],[1,1]], SK_TOREN = [[-1,0],[1,0],[0,-1],[0,1]];

function skNieuw(){
  const rij = "rnbqkbnr";
  const b = Array(64).fill("");
  for (let c = 0; c < 8; c++){ b[c] = rij[c]; b[8 + c] = "p"; b[48 + c] = "P"; b[56 + c] = rij[c].toUpperCase(); }
  return {b, beurt:"w", rokade:{K:true, Q:true, k:true, q:true}, ep:-1, rustig:0};
}
function skKopie(st){ return {b:st.b.slice(), beurt:st.beurt, rokade:{...st.rokade}, ep:st.ep, rustig:st.rustig}; }
/* Wordt vakje sq aangevallen door kleur `door`? */
function skAangevallen(b, sq, door){
  const r = sq >> 3, c = sq & 7, op = (rr, cc) => rr >= 0 && rr < 8 && cc >= 0 && cc < 8;
  const pr = door === "w" ? r + 1 : r - 1, pion = door === "w" ? "P" : "p";
  for (const dc of [-1, 1]) if (op(pr, c + dc) && b[pr * 8 + c + dc] === pion) return true;
  const paard = door === "w" ? "N" : "n", koning = door === "w" ? "K" : "k";
  for (const [dr, dc] of SK_PAARD) if (op(r + dr, c + dc) && b[(r + dr) * 8 + c + dc] === paard) return true;
  for (const [dr, dc] of SK_KONING) if (op(r + dr, c + dc) && b[(r + dr) * 8 + c + dc] === koning) return true;
  const schuif = (richtingen, stukken) => {
    for (const [dr, dc] of richtingen){
      let rr = r + dr, cc = c + dc;
      while (op(rr, cc)){
        const p = b[rr * 8 + cc];
        if (p){ if (skKleur(p) === door && stukken.includes(p.toLowerCase())) return true; break; }
        rr += dr; cc += dc;
      }
    }
    return false;
  };
  return schuif(SK_LOPER, "bq") || schuif(SK_TOREN, "rq");
}
function skKoning(b, kleur){ return b.indexOf(kleur === "w" ? "K" : "k"); }
function skSchaak(st, kleur){ return skAangevallen(st.b, skKoning(st.b, kleur || st.beurt), (kleur || st.beurt) === "w" ? "b" : "w"); }
/* Alle zetten zonder te kijken of de eigen koning schaak blijft staan */
function skPseudo(st, alleenSlaan){
  const b = st.b, ik = st.beurt, uit = [], op = (rr, cc) => rr >= 0 && rr < 8 && cc >= 0 && cc < 8;
  for (let v = 0; v < 64; v++){
    const p = b[v]; if (!p || skKleur(p) !== ik) continue;
    const t = p.toLowerCase(), r = v >> 3, c = v & 7;
    const voeg = (n, extra) => { const x = b[n]; if (x && skKleur(x) === ik) return; if (alleenSlaan && !x && !(extra && extra.ep)) return; uit.push({v, n, p, x, ...extra}); };
    if (t === "p"){
      const dir = ik === "w" ? -1 : 1, start = ik === "w" ? 6 : 1, laatste = ik === "w" ? 0 : 7;
      const n1 = (r + dir) * 8 + c;
      if (!alleenSlaan && op(r + dir, c) && !b[n1]){
        uit.push({v, n:n1, p, x:"", promo: r + dir === laatste});
        const n2 = (r + 2 * dir) * 8 + c;
        if (r === start && !b[n2]) uit.push({v, n:n2, p, x:"", dubbel:true});
      }
      for (const dc of [-1, 1]){
        if (!op(r + dir, c + dc)) continue;
        const n = (r + dir) * 8 + c + dc;
        if (b[n] && skKleur(b[n]) !== ik) uit.push({v, n, p, x:b[n], promo: r + dir === laatste});
        else if (n === st.ep) uit.push({v, n, p, x: ik === "w" ? "p" : "P", ep:true});
      }
    } else if (t === "n" || t === "k"){
      for (const [dr, dc] of (t === "n" ? SK_PAARD : SK_KONING)) if (op(r + dr, c + dc)) voeg((r + dr) * 8 + c + dc);
      if (t === "k" && !alleenSlaan){
        const thuis = ik === "w" ? 60 : 4, tegen = ik === "w" ? "b" : "w";
        if (v === thuis && !skAangevallen(b, v, tegen)){
          const K = ik === "w" ? "K" : "k", Q = ik === "w" ? "Q" : "q";
          if (st.rokade[K] && !b[v + 1] && !b[v + 2] && b[v + 3] === (ik === "w" ? "R" : "r") && !skAangevallen(b, v + 1, tegen) && !skAangevallen(b, v + 2, tegen))
            uit.push({v, n:v + 2, p, x:"", rokade:"k"});
          if (st.rokade[Q] && !b[v - 1] && !b[v - 2] && !b[v - 3] && b[v - 4] === (ik === "w" ? "R" : "r") && !skAangevallen(b, v - 1, tegen) && !skAangevallen(b, v - 2, tegen))
            uit.push({v, n:v - 2, p, x:"", rokade:"q"});
        }
      }
    } else {
      const richt = t === "b" ? SK_LOPER : t === "r" ? SK_TOREN : SK_LOPER.concat(SK_TOREN);
      for (const [dr, dc] of richt){
        let rr = r + dr, cc = c + dc;
        while (op(rr, cc)){
          const n = rr * 8 + cc, x = b[n];
          if (x){ if (skKleur(x) !== ik) uit.push({v, n, p, x}); break; }
          if (!alleenSlaan) uit.push({v, n, p, x:""});
          rr += dr; cc += dc;
        }
      }
    }
  }
  return uit;
}
/* Zet uitvoeren op het bord (verandert st) en teruggeven wat nodig is om hem terug te draaien */
function skDoe(st, z){
  const b = st.b, terug = {rokade:{...st.rokade}, ep:st.ep, rustig:st.rustig, epVeld:-1};
  b[z.n] = z.promo ? (skWit(z.p) ? "Q" : "q") : z.p; b[z.v] = "";
  if (z.ep){ const veld = z.n + (skWit(z.p) ? 8 : -8); terug.epVeld = veld; b[veld] = ""; }
  if (z.rokade === "k"){ b[z.v + 1] = b[z.v + 3]; b[z.v + 3] = ""; }
  if (z.rokade === "q"){ b[z.v - 1] = b[z.v - 4]; b[z.v - 4] = ""; }
  st.ep = z.dubbel ? (z.v + z.n) / 2 : -1;
  if (z.p === "K"){ st.rokade.K = st.rokade.Q = false; } if (z.p === "k"){ st.rokade.k = st.rokade.q = false; }
  for (const [veld, recht] of [[63, "K"], [56, "Q"], [7, "k"], [0, "q"]]) if (z.v === veld || z.n === veld) st.rokade[recht] = false;
  st.rustig = (z.x || z.p.toLowerCase() === "p") ? 0 : st.rustig + 1;
  st.beurt = st.beurt === "w" ? "b" : "w";
  return terug;
}
function skTerug(st, z, t){
  const b = st.b;
  b[z.v] = z.p; b[z.n] = z.ep ? "" : z.x;
  if (z.ep) b[t.epVeld] = z.x;
  if (z.rokade === "k"){ b[z.v + 3] = b[z.v + 1]; b[z.v + 1] = ""; }
  if (z.rokade === "q"){ b[z.v - 4] = b[z.v - 1]; b[z.v - 1] = ""; }
  st.rokade = t.rokade; st.ep = t.ep; st.rustig = t.rustig;
  st.beurt = st.beurt === "w" ? "b" : "w";
}
function skLegaal(st, alleenSlaan){
  const ik = st.beurt;
  return skPseudo(st, alleenSlaan).filter(z => { const t = skDoe(st, z); const ok = !skSchaak(st, ik); skTerug(st, z, t); return ok; });
}
function skEvalueer(st){
  let s = 0;
  for (let i = 0; i < 64; i++){
    const p = st.b[i]; if (!p) continue;
    const t = p.toLowerCase();
    if (skWit(p)) s += SK_WAARDE[t] + SK_PST[t][i];
    else s -= SK_WAARDE[t] + SK_PST[t][(7 - (i >> 3)) * 8 + (i & 7)];
  }
  return st.beurt === "w" ? s : -s;
}
const skOrde = z => (z.x ? 10 * SK_WAARDE[z.x.toLowerCase()] - SK_WAARDE[z.p.toLowerCase()] / 10 + 1000 : 0) + (z.promo ? 800 : 0);
function skRustig(st, alfa, beta, diepte){
  const staan = skEvalueer(st);
  if (staan >= beta) return beta;
  if (alfa < staan) alfa = staan;
  if (diepte <= 0) return alfa;
  const zetten = skLegaal(st, true).sort((a, b) => skOrde(b) - skOrde(a));
  for (const z of zetten){
    const t = skDoe(st, z); const s = -skRustig(st, -beta, -alfa, diepte - 1); skTerug(st, z, t);
    if (s >= beta) return beta;
    if (s > alfa) alfa = s;
  }
  return alfa;
}
let SK_GRENS = 0;   /* tijdslimiet voor de sterkste stand */
function skZoek(st, diepte, alfa, beta, ply){
  if (SK_GRENS && Date.now() > SK_GRENS) throw "tijd";
  if (diepte <= 0) return skRustig(st, alfa, beta, 4);
  const zetten = skLegaal(st).sort((a, b) => skOrde(b) - skOrde(a));
  if (!zetten.length) return skSchaak(st) ? -100000 + ply : 0;
  for (const z of zetten){
    const t = skDoe(st, z); const s = -skZoek(st, diepte - 1, -beta, -alfa, ply + 1); skTerug(st, z, t);
    if (s >= beta) return beta;
    if (s > alfa) alfa = s;
  }
  return alfa;
}
/* Per stand: hoe ver vooruit, hoeveel 'menselijke' onzekerheid, en hoe vaak een zomaar-zet */
const SK_STAND = [null, {d:1, ruis:500, wild:.45}, {d:1, ruis:300, wild:.25}, {d:1, ruis:160, wild:.1}, {d:1, ruis:80, wild:.04},
  {d:2, ruis:30, wild:0}, {d:2, ruis:12, wild:0}, {d:3, ruis:8, wild:0}, {d:3, ruis:0, wild:0}, {d:4, ruis:0, wild:0}, {d:5, ruis:0, wild:0, tijd:6000}];
function skScherp(werk, diepte, zetten){
  let beste = null, bs = -1e9;
  for (const z of zetten){
    const t = skDoe(werk, z);
    let s;
    try { s = -skZoek(werk, diepte - 1, -1e9, -bs, 1); } finally { skTerug(werk, z, t); }
    if (s > bs){ bs = s; beste = z; }
  }
  return beste;
}
function skBeste(st, niveau){
  const werk = skKopie(st), P = SK_STAND[niveauNr(niveau)];
  const alle = skLegaal(werk).sort((a, b) => skOrde(b) - skOrde(a));
  if (!alle.length) return null;
  if (P.wild && Math.random() < P.wild) return alle[Math.floor(Math.random() * alle.length)];
  if (P.d >= 3 && !P.ruis){
    if (!P.tijd) return skScherp(werk, P.d, alle);
    /* Meester: eerst 4 diep (altijd klaar), dan proberen 5 diep binnen de tijd */
    const veilig = skScherp(werk, 4, alle);
    SK_GRENS = Date.now() + P.tijd;
    try { return skScherp(werk, 5, [veilig, ...alle.filter(z => z !== veilig)]); }
    catch(e){ if (e !== "tijd") throw e; return veilig; }
    finally { SK_GRENS = 0; }
  }
  const diepte = P.d, ruis = P.ruis;
  const scores = skLegaal(werk).sort((a, b) => skOrde(b) - skOrde(a)).map(z => {
    const t = skDoe(werk, z); const s = -skZoek(werk, diepte - 1, -1e9, 1e9, 1); skTerug(werk, z, t);
    return {z, s: s + (ruis ? Math.random() * ruis : 0)};
  });
  scores.sort((a, b) => b.s - a.s);
  return scores.length ? scores[0].z : null;
}
function skNotatie(z){
  if (z.rokade) return z.rokade === "k" ? "0-0" : "0-0-0";
  return SK_LETTER[z.p.toLowerCase()] + skVeld(z.v) + (z.x ? "x" : "-") + skVeld(z.n) + (z.promo ? "D" : "");
}
function skUitkomst(st){
  const zetten = skLegaal(st);
  if (!zetten.length) return skSchaak(st) ? (st.beurt === "w" ? "zwart" : "wit") : "pat";
  const stukken = st.b.filter(Boolean).map(p => p.toLowerCase()).sort().join("");
  if (stukken === "kk" || stukken === "bkk" || stukken === "kkn") return "remise";
  if (st.rustig >= 100) return "remise";
  return null;
}

/* =========================== DAMMEN =========================== */
/* Internationaal dammen op een bord van 10 bij 10. Wit begint. Slaan is verplicht,
   en u moet de zet kiezen waarmee u de meeste stukken slaat. Een dam mag over de hele diagonaal. */
const DM_RICHT = [[-1,-1],[-1,1],[1,-1],[1,1]];
const dmOp = (r, c) => r >= 0 && r < 10 && c >= 0 && c < 10;
const dmNummer = i => { const r = Math.floor(i / 10), c = i % 10; return r * 5 + Math.floor(c / 2) + 1; };
function dmNieuw(){
  const b = Array(100).fill(0);
  for (let i = 0; i < 100; i++){ const r = Math.floor(i / 10), c = i % 10; if ((r + c) % 2 === 1){ if (r < 4) b[i] = -1; else if (r > 5) b[i] = 1; } }
  return {b, beurt:1, damZetten:0};
}
function dmSlagen(b, kl){
  const res = [];
  const zoek = (start, pos, geslagen, pad, dam) => {
    let verder = false;
    const r0 = Math.floor(pos / 10), c0 = pos % 10;
    const leeg = i => b[i] === 0 || i === start;
    for (const [dr, dc] of DM_RICHT){
      if (dam){
        let r = r0 + dr, c = c0 + dc;
        while (dmOp(r, c) && leeg(r * 10 + c)){ r += dr; c += dc; }
        if (!dmOp(r, c)) continue;
        const sl = r * 10 + c;
        if (Math.sign(b[sl]) !== -kl || geslagen.includes(sl)) continue;
        let r2 = r + dr, c2 = c + dc;
        while (dmOp(r2, c2) && leeg(r2 * 10 + c2)){
          verder = true; const land = r2 * 10 + c2;
          zoek(start, land, [...geslagen, sl], [...pad, land], true);
          r2 += dr; c2 += dc;
        }
      } else {
        const r = r0 + dr, c = c0 + dc, r2 = r0 + 2 * dr, c2 = c0 + 2 * dc;
        if (!dmOp(r2, c2)) continue;
        const sl = r * 10 + c, land = r2 * 10 + c2;
        if (Math.sign(b[sl]) === -kl && !geslagen.includes(sl) && leeg(land)){
          verder = true; zoek(start, land, [...geslagen, sl], [...pad, land], false);
        }
      }
    }
    if (!verder && geslagen.length) res.push({van:start, naar:pos, pad, geslagen});
  };
  for (let i = 0; i < 100; i++) if (Math.sign(b[i]) === kl) zoek(i, i, [], [i], Math.abs(b[i]) === 2);
  const max = res.reduce((m, z) => Math.max(m, z.geslagen.length), 0);
  const gezien = new Set();
  return res.filter(z => z.geslagen.length === max).filter(z => { const k = z.van + ">" + z.naar + ":" + z.geslagen.slice().sort().join(","); if (gezien.has(k)) return false; gezien.add(k); return true; });
}
function dmZetten(st){
  const b = st.b, kl = st.beurt;
  const slagen = dmSlagen(b, kl); if (slagen.length) return slagen;
  const uit = [];
  for (let i = 0; i < 100; i++){
    if (Math.sign(b[i]) !== kl) continue;
    const r0 = Math.floor(i / 10), c0 = i % 10;
    if (Math.abs(b[i]) === 2){
      for (const [dr, dc] of DM_RICHT){ let r = r0 + dr, c = c0 + dc; while (dmOp(r, c) && b[r * 10 + c] === 0){ uit.push({van:i, naar:r * 10 + c, pad:[i, r * 10 + c], geslagen:[]}); r += dr; c += dc; } }
    } else {
      const dr = kl === 1 ? -1 : 1;
      for (const dc of [-1, 1]){ const r = r0 + dr, c = c0 + dc; if (dmOp(r, c) && b[r * 10 + c] === 0) uit.push({van:i, naar:r * 10 + c, pad:[i, r * 10 + c], geslagen:[]}); }
    }
  }
  return uit;
}
function dmDoe(st, z){
  const b = st.b.slice(), stuk = b[z.van];
  b[z.van] = 0; z.geslagen.forEach(i => { b[i] = 0; }); b[z.naar] = stuk;
  const rij = Math.floor(z.naar / 10);
  if (stuk === 1 && rij === 0) b[z.naar] = 2;
  if (stuk === -1 && rij === 9) b[z.naar] = -2;
  return {b, beurt:-st.beurt, damZetten: (Math.abs(stuk) === 2 && !z.geslagen.length) ? st.damZetten + 1 : 0};
}
function dmEvalueer(st){
  let s = 0;
  for (let i = 0; i < 100; i++){
    const p = st.b[i]; if (!p) continue;
    const r = Math.floor(i / 10), c = i % 10;
    let w = Math.abs(p) === 2 ? 320 : 100;
    if (Math.abs(p) === 1){ w += (p > 0 ? 9 - r : r) * 3; if (c >= 3 && c <= 6) w += 4; }
    s += p > 0 ? w : -w;
  }
  return s * st.beurt;
}
/* Dammen: de computer kijkt net als een mens maar een paar zetten vooruit.
   Een slagwisseling rekent hij hooguit twee zetten verder door; lange combinaties ziet hij niet. */
function dmZoek(st, diepte, alfa, beta, ply, grens){
  grens = grens || 4;
  const zetten = dmZetten(st);
  if (!zetten.length) return -100000 + ply;
  if (diepte <= 0 && (!zetten[0].geslagen.length || ply >= grens)) return dmEvalueer(st);
  for (const z of zetten){
    const s = -dmZoek(dmDoe(st, z), diepte - 1, -beta, -alfa, ply + 1, grens);
    if (s >= beta) return beta;
    if (s > alfa) alfa = s;
  }
  return alfa;
}
const DM_STAND = [null, {d:1, ruis:320, kans:.45}, {d:1, ruis:200, kans:.3}, {d:1, ruis:130, kans:.2}, {d:2, ruis:70, kans:.15},
  {d:2, ruis:35, kans:.12}, {d:3, ruis:20, kans:.07}, {d:3, ruis:10, kans:.04}, {d:4, ruis:5, kans:.02}, {d:4, ruis:0, kans:0}, {d:5, ruis:0, kans:0}];
function dmBeste(st, niveau){
  /* Hoe hoger de stand, hoe verder vooruit en hoe minder menselijke onzekerheid. */
  const P = DM_STAND[niveauNr(niveau)];
  const diepte = P.d, ruis = P.ruis;
  const scores = dmZetten(st).map(z => ({z, s: -dmZoek(dmDoe(st, z), diepte - 1, -1e9, 1e9, 1, diepte + 2) + Math.random() * ruis}));
  scores.sort((a, b) => b.s - a.s);
  if (!scores.length) return null;
  /* af en toe kiest hij, net als een mens, een iets mindere zet */
  const kans = P.kans;
  if (scores.length > 1 && Math.random() < kans && scores[1].s > scores[0].s - 60) return scores[1].z;
  return scores[0].z;
}
const dmNotatie = z => dmNummer(z.van) + (z.geslagen.length ? "x" : "-") + dmNummer(z.naar);

function dmRegels(){
  dialoog("Spelregels van dammen", `<ul class="regels">
    <li>Wit begint. U schuift een schijf schuin naar voren, één vakje.</li>
    <li>Slaan doet u door over een schijf van de ander heen te springen. Dat mag ook achteruit.</li>
    <li><b>Slaan is verplicht.</b> Kunt u op meer manieren slaan, dan moet u de manier kiezen waarmee u de meeste schijven slaat.</li>
    <li>Na een sprong mag u meteen doorslaan als dat kan. De app laat zien welke zetten mogen.</li>
    <li>Komt een schijf op de achterste rij van de ander, dan wordt hij een <b>dam</b>. Een dam mag over de hele schuine lijn bewegen en slaan.</li>
    <li>Wie geen zet meer kan doen, heeft verloren.</li></ul>`, [{t:"Begrepen", hoofd:true}]);
}

/* =========================== SPELEN: MENU, VOLLEDIG SCHERM EN KLOK =========================== */
/* Eén verbinding per spel: zo werken schaken en dammen in hetzelfde scherm. */
const SPELLEN = {
  schaken: {
    naam:"Schaken", icoon:"schaak", kleur:"#37474F",
    uitleg:"Speel tegen de computer. Klik op een stuk; de app laat zien waar het heen mag.",
    nieuw: skNieuw,
    beurt: st => st.beurt,
    zetten: st => skLegaal(st),
    speel: (st, z) => { const n = skKopie(st); skDoe(n, z); return n; },
    beste: (st, niveau) => skBeste(st, niveau),
    uitkomst: st => { const u = skUitkomst(st); return !u ? null : u === "wit" ? "w" : u === "zwart" ? "b" : "remise"; },
    reden: (st, u) => u === "remise" ? (skLegaal(st).length ? "remise" : "pat") : "schaakmat",
    van: z => z.v, naar: z => z.n, slaat: z => !!z.x, notatie: skNotatie,
    aantalZetten: st => skLegaal(st).length,
  },
  dammen: {
    naam:"Dammen", icoon:"dam", kleur:"#8D4E2A",
    uitleg:"Op een bord van 10 bij 10, met de echte regels. Slaan is verplicht; de app laat zien welke schijven moeten slaan.",
    nieuw: dmNieuw,
    beurt: st => st.beurt === 1 ? "w" : "b",
    zetten: st => dmZetten(st),
    speel: (st, z) => dmDoe(st, z),
    beste: (st, niveau) => dmBeste(st, niveau),
    uitkomst: st => !dmZetten(st).length ? (st.beurt === 1 ? "b" : "w") : st.damZetten >= 50 ? "remise" : null,
    reden: (st, u) => u === "remise" ? "remise" : "geen zetten",
    van: z => z.van, naar: z => z.naar, slaat: z => z.geslagen.length > 0, notatie: dmNotatie,
  },
};
const TIJDEN = [[0, "Geen klok"], [1, "1 min"], [5, "5 min"], [10, "10 min"], [15, "15 min"], [20, "20 min"]];
S.spelOpties = S.spelOpties || {};

/* ---------------- Het menu ---------------- */
function spelMenu(soort){
  const A = SPELLEN[soort];
  const o = S.spelOpties[soort] = S.spelOpties[soort] || {niveau:5, kleur:"w", tijd:0};
  o.niveau = niveauNr(o.niveau);
  const lopend = (S.spel && S.spel.soort === soort && !S.spel.uitkomst) || !!(S.bewaardSpel || {})[soort];
  zetKop(A.naam, A.uitleg, soort === "dammen" ? [{t:"Spelregels", ic:"hulp", f:dmRegels}, {t:"Leren dammen", ic:"lamp", f:() => ga({soort:"damtraining"})}] : [{t:"Leren schaken", ic:"lamp", f:() => ga({soort:"schaaktraining"})}]);
  const groep = (titel, sleutel, opties, uitleg) => `<div class="smgroep"><h3>${titel}</h3>${uitleg ? `<p>${uitleg}</p>` : ""}
    <div class="smopties" data-optie="${sleutel}">${opties.map(([w, n, sub, extra]) => `<button type="button" class="smoptie" data-w='${JSON.stringify(w)}' aria-pressed="${o[sleutel] === w}">${extra || ""}<b>${n}</b>${sub ? `<span>${sub}</span>` : ""}</button>`).join("")}</div></div>`;
  const stuk = (kl) => soort === "schaken" ? `<span class="smstuk stuk ${kl}">♚︎</span>` : `<span class="smschijf schijf ${kl}"></span>`;
  inhoud(`<div class="spelmenu" style="--c:${A.kleur}">
    <div class="smkop"><span class="smicoon">${ic(A.icoon)}</span><div><h2>${A.naam}</h2><p>Kies hoe u wilt spelen en klik op ‘Begin’. Het spel opent over het hele scherm.</p></div></div>
    ${niveauGroep(o)}
    ${groep("Met welke kleur speelt u?", "kleur", [["w", "Wit", "U begint", stuk("wit")], ["b", "Zwart", "De computer begint", stuk("zwart")], ["willekeurig", "Willekeurig", "Laat het lot beslissen", `<span class="smdobbel">${ic("dobbel")}</span>`]])}
    ${groep("Bedenktijd per speler", "tijd", TIJDEN.map(([w, n]) => [w, n, w ? "per speler" : "Rustig aan"]), "Met een klok heeft elke speler een vaste tijd voor het hele spel. Is uw tijd op, dan heeft u verloren.")}
    ${soort === "dammen" ? `<button class="smtraining" type="button" data-ga="damtraining"><span class="smicoon" style="--c:#2E7D32">${ic("lamp")}</span><span><b>Leren dammen</b><span>Schuiven, slaan, een dam halen en slimme slagen. Met opdrachten op het bord.</span></span>${ic("verder")}</button>` : ""}
    ${soort === "schaken" ? `<button class="smtraining" type="button" data-ga="schaaktraining"><span class="smicoon" style="--c:#2E7D32">${ic("lamp")}</span><span><b>Leren schaken</b><span>50 korte lessen: de stukken, schaakmat zetten, trucs, eindspelen en beroemde partijen. <em class="smlesteller" id="smlesteller"></em></span></span>${ic("verder")}</button>
      <button class="smtraining" type="button" id="smpartijen"><span class="smicoon" style="--c:#6A4C93">${ic("zoek")}</span><span><b>Mijn partijen</b><span>Uw gespeelde partijen terugkijken, met uitleg van de computer.</span></span>${ic("verder")}</button>` : ""}
    ${soort === "dammen" ? `<button class="smtraining" type="button" id="smpartijen"><span class="smicoon" style="--c:#6A4C93">${ic("zoek")}</span><span><b>Mijn partijen</b><span>Uw gespeelde partijen terugkijken, met uitleg van de computer.</span></span>${ic("verder")}</button>` : ""}
    <p class="smstats" id="smstats"></p>
    <div class="smstart">${lopend ? `<button class="knop groot" type="button" id="smverder">${ic("play")} Verder met het vorige spel</button>` : ""}
      <button class="knop hoofd groot smbegin" type="button" id="smbegin">${ic("play")} Begin</button></div>
  </div>`);
  const toonStats = () => {
    const el = $("#smstats"); if (!el) return;
    const r = (S.spelStats || {})[`${soort}|${o.niveau}|${o.tijd}`];
    el.innerHTML = r && r.gespeeld ? `${ic("ster")} Op deze stand: ${r.gespeeld} keer gespeeld, ${r.gewonnen} keer gewonnen${r.remise ? `, ${r.remise} keer gelijk` : ""}.`
      + (r.reeks >= 2 ? ` <span>U heeft ${r.reeks} keer op rij gewonnen!</span>` : r.reeks <= -2 ? ` <span>De computer won ${-r.reeks} keer op rij.</span>` : "") : "";
  };
  $$(".smopties").forEach(g => g.querySelectorAll(".smoptie").forEach(b => b.onclick = () => {
    o[g.dataset.optie] = JSON.parse(b.dataset.w);
    g.querySelectorAll(".smoptie").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    toonStats(); niveauUitleg(o, soort);
  }));
  toonStats(); niveauUitleg(o, soort);
  api("/api/spelstats").then(d => { S.spelStats = d.stats; toonStats(); niveauUitleg(o, soort); }).catch(() => {});
  $("#smbegin").onclick = () => spelStart(soort);
  if ($("#smpartijen")) $("#smpartijen").onclick = () => ga({soort:"partijen", spel:soort});
  const lesTel = () => { const el = $("#smlesteller"); if (el && S.lesKlaar) el.textContent = `${LESSEN.filter(l => S.lesKlaar.includes(l.id)).length} van de ${LESSEN.length} gedaan.`; };
  if (soort === "schaken"){ if (S.lesKlaar) lesTel(); else api("/api/training").then(d => { S.lesKlaar = d.klaar; lesTel(); }).catch(() => {}); }
  if ($("#smverder")) $("#smverder").onclick = () => spelHervat(soort);
  if (!lopend && !(S.bewaardGevraagd || {})[soort]){
    (S.bewaardGevraagd = S.bewaardGevraagd || {})[soort] = true;
    api("/api/spelbewaar?soort=" + soort).then(d => {
      if (d.spel && d.spel.st){ (S.bewaardSpel = S.bewaardSpel || {})[soort] = d.spel; if (S.view && S.view.soort === soort) spelMenu(soort); }
    }).catch(() => {});
  }
}
/* ---------------- De tien sterktes in het menu ---------------- */
function niveauGroep(o){
  return `<div class="smgroep"><h3>Hoe sterk speelt de computer?</h3>
    <div class="smopties smniveaus" data-optie="niveau">${NIVEAUS.map(([n, naam]) => `<button type="button" class="smoptie smniveau" data-w='${n}' aria-pressed="${o.niveau === n}"><span class="smnr notrans">${n}</span><b>${esc(naam)}</b></button>`).join("")}</div>
    <p class="smniveauuitleg" id="smniveauuitleg"></p></div>`;
}
/* Een voorstel op grond van de resultaten tot nu toe */
function niveauVoorstel(soort, nu){
  const per = {};
  Object.entries(S.spelStats || {}).forEach(([k, r]) => {
    const [s, n] = k.split("|"); if (s !== soort) return;
    const nr = niveauNr(n), p = per[nr] = per[nr] || {gespeeld:0, gewonnen:0, reeks:0};
    p.gespeeld += r.gespeeld; p.gewonnen += r.gewonnen; if (nr === nu) p.reeks = r.reeks;
  });
  if (!Object.keys(per).length) return null;
  const huidig = per[nu];
  if (huidig && huidig.reeks >= 3 && nu < 10) return {n:nu + 1, waarom:"U wint de laatste tijd steeds."};
  if (huidig && huidig.reeks <= -3 && nu > 1) return {n:nu - 1, waarom:"De computer won een paar keer op rij."};
  const goed = Object.keys(per).map(Number).filter(n => per[n].gespeeld >= 2 && per[n].gewonnen / per[n].gespeeld >= .5);
  if (goed.length){ const n = Math.min(10, Math.max(...goed) + 1); if (n !== nu) return {n, waarom:"Op de stand eronder wint u vaak."}; return null; }
  const moeilijk = Object.keys(per).map(Number).filter(n => per[n].gespeeld >= 3 && per[n].gewonnen / per[n].gespeeld < .25);
  if (moeilijk.length){ const n = Math.max(1, Math.min(...moeilijk) - 1); if (n !== nu) return {n, waarom:"Een iets rustigere tegenstander is leuker."}; }
  return null;
}
function niveauUitleg(o, soort){
  const el = $("#smniveauuitleg"); if (!el) return;
  const [n, naam, uitleg] = NIVEAUS[o.niveau - 1], vs = niveauVoorstel(soort, o.niveau);
  el.innerHTML = `<span><b><span class="notrans">${n}</span> · ${esc(t(naam))}</b>: ${esc(t(uitleg))}.</span>` +
    (vs ? ` <span class="smvoorstel">${ic("lamp")} <span>${esc(t(vs.waarom))} ${esc(t("Probeer eens stand"))} <b class="notrans">${vs.n}</b> (${esc(t(niveauNaam(vs.n)))}).</span> <button class="linkknop" type="button" id="smvoorstelknop">${esc(t("Kies deze stand"))}</button></span>` : "");
  const k = $("#smvoorstelknop");
  if (k) k.onclick = () => { o.niveau = vs.n; $$(".smniveaus .smoptie").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.w === vs.n))); niveauUitleg(o, soort); GELUID.speel("tik"); };
}
/* ---------------- Bewaren en hervatten ---------------- */
function spelOpslaan(g){
  clearTimeout(S.spelOpslaanTimer);
  S.spelOpslaanTimer = setTimeout(() => {
    const spel = g.uitkomst ? null : {soort:g.soort, opties:g.opties, mens:g.mens, st:g.st, laatste:g.laatste, zetten:g.zetten,
      chat:(g.chat || []).slice(-30), klok:g.klok, partij:(g.partij || []).slice(-300), terug:(g.terug || []).slice(-20)};
    (S.bewaardSpel = S.bewaardSpel || {})[g.soort] = spel;
    api("/api/spelbewaar", {soort:g.soort, spel}).catch(() => {});
  }, 400);
}
function spelHervat(soort){
  if (S.spel && S.spel.soort === soort && !S.spel.uitkomst){ spelOpenen(); return; }
  const b = (S.bewaardSpel || {})[soort]; if (!b) return;
  S.spel = {...b, A:SPELLEN[soort], sel:-1, hint:null, denkt:false, uitkomst:null, reden:"", tik:Date.now(), id:Math.random()};
  S.spel.chat = [...(b.chat || []), {wie:"c", tekst:"Welkom terug! We gaan verder waar we gebleven waren.", soort:""}];
  spelOpenen();
  if (S.spel.A.beurt(S.spel.st) !== S.spel.mens) setTimeout(() => spelComputer(), 900);
}
/* ---------------- Zet terugnemen (makkelijk en gemiddeld) ---------------- */
const magTerug = g => g && niveauNr(g.opties.niveau) <= 8 && !g.uitkomst && !g.denkt && !g.typt && g.A.beurt(g.st) === g.mens && (g.terug || []).some(t => t.mens);
function spelTerug(){
  const g = S.spel; if (!magTerug(g)) return;
  let t;
  do { t = g.terug.pop(); } while (t && !t.mens);
  if (!t) return;
  g.st = t.st; g.laatste = t.laatste; g.zetten.length = t.zn; if (g.partij) g.partij.length = t.pn;
  g.sel = -1; g.hint = null;
  chatZeg(g, "c", kies(["Goed, die zet nemen we terug. Kijk nog eens rustig.", "Geen probleem, we doen hem over.", "Teruggezet. Neem gerust de tijd."]));
  GELUID.speel("tik"); spelTeken(); spelOpslaan(g);
}
VIEWS.schaken = () => spelMenu("schaken");
VIEWS.dammen = () => spelMenu("dammen");

/* ---------------- Een spel beginnen ---------------- */
function spelStart(soort){
  const A = SPELLEN[soort], o = {...S.spelOpties[soort]};
  const mens = o.kleur === "willekeurig" ? (Math.random() < .5 ? "w" : "b") : o.kleur;
  S.spel = {soort, A, opties:o, mens, st:A.nieuw(), sel:-1, laatste:null, hint:null, zetten:[], denkt:false, uitkomst:null, reden:"",
            klok: o.tijd ? {w:o.tijd * 60000, b:o.tijd * 60000} : null, tik:Date.now(), id:Math.random()};
  const nv = niveauNr(o.niveau);
  const groet = nv <= 3 ? "Ik speel rustig, dus neem gerust de tijd." : nv <= 6 ? "Ik zal mijn best doen." : nv <= 8 ? "Ik ga goed opletten." : "Ik ga er eens goed voor zitten.";
  S.spel.chat = [{wie:"c", tekst:`Hallo! Ik speel met ${mens === "w" ? "zwart" : "wit"}. ${groet} Veel plezier!`, soort:""}];
  if (o.tijd) S.spel.chat.push({wie:"c", tekst:`We hebben allebei ${o.tijd} ${o.tijd === 1 ? "minuut" : "minuten"}. Ik denk mee op mijn eigen klok.`, soort:""});
  spelOpenen();
  if (o.kleur === "willekeurig") toast(mens === "w" ? "Het lot heeft gekozen: u speelt met wit en begint." : "Het lot heeft gekozen: u speelt met zwart. De computer begint.");
  if (mens === "b") setTimeout(() => spelComputer(), 700);
}
async function spelOpenen(){
  stopSpraak(); stopRadio();
  let el = $("#spelvol");
  if (!el){ el = document.createElement("div"); el.id = "spelvol"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); document.body.appendChild(el); }
  document.body.classList.add("spelvol-aan");
  if (!S.volledig){ S.spelZetteVol = true; volledigScherm(false, true); }
  spelTeken();
  clearInterval(S.spelKlok); S.spel.tik = Date.now();
  S.spelKlok = setInterval(spelKlokTik, 250);
  [80, 400, 900].forEach(ms => setTimeout(spelMaat, ms));
}
function spelSluiten(){
  clearInterval(S.spelKlok);
  const el = $("#spelvol"); if (el) el.remove();
  document.body.classList.remove("spelvol-aan");
  if (S.spelZetteVol){ S.spelZetteVol = false; if (S.volledig) volledigScherm(false, true); }
  if (S.spel && ["schaken", "dammen"].includes(S.view.soort)) spelMenu(S.spel.soort);
  if (S.spel && !S.spel.uitkomst) spelOpslaan(S.spel);
}
function spelVraagStoppen(){
  const g = S.spel;
  if (!g || g.uitkomst){ spelSluiten(); return; }
  dialoog("Wilt u stoppen met dit spel?", "<p>U kunt later verder spelen via ‘Verder met het vorige spel’ in het menu.</p>",
    [{t:"Nee, verder spelen"}, {t:"Ja, stoppen", hoofd:true, f:spelSluiten}]);
}

/* ---------------- De klok ---------------- */
const tijdTekst = ms => { ms = Math.max(0, ms); const s = Math.ceil(ms / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function spelKlokTik(){
  const g = S.spel; if (!g) return;
  const nu = Date.now(), verschil = nu - g.tik; g.tik = nu;
  if (!g.klok || g.uitkomst) return;
  const aan = g.A.beurt(g.st);
  const voor = g.klok[aan];
  g.klok[aan] -= verschil;
  if (aan === g.mens && g.klok[aan] < 10500 && Math.ceil(voor / 1000) !== Math.ceil(g.klok[aan] / 1000) && g.klok[aan] > 0) GELUID.speel("tik");
  if (g.klok[aan] <= 0){ g.klok[aan] = 0; spelEinde(aan === "w" ? "b" : "w", "tijd"); return; }
  spelKlokTonen();
}
function spelKlokTonen(){
  const g = S.spel; if (!g || !g.klok) return;
  const aan = g.uitkomst ? null : g.A.beurt(g.st);
  [["mens", g.mens], ["computer", g.mens === "w" ? "b" : "w"]].forEach(([wie, kl]) => {
    const el = $(`#klok-${wie}`); if (!el) return;
    el.querySelector(".kltijd").textContent = tijdTekst(g.klok[kl]);
    el.classList.toggle("actief", aan === kl);
    el.classList.toggle("weinig", g.klok[kl] < 30000);
  });
}

/* ---------------- Het scherm ---------------- */
function spelStatus(){
  const g = S.spel;
  if (g.uitkomst){
    if (g.uitkomst === "remise") return [g.reden === "pat" ? "Pat: gelijkspel." : "Gelijkspel.", "remise"];
    const gewonnen = g.uitkomst === g.mens;
    const waarom = g.reden === "tijd" ? (gewonnen ? "De tijd van de computer is op." : "Uw tijd is op.") : g.reden === "schaakmat" ? "Schaakmat!" : (gewonnen ? "De computer kan geen zet meer doen." : "U kunt geen zet meer doen.");
    return [`${waarom} ${gewonnen ? "U heeft gewonnen!" : "De computer heeft gewonnen."}`, gewonnen ? "gewonnen" : "verloren"];
  }
  if (g.denkt) return ["De computer denkt na…", "denkt"];
  if (g.soort === "schaken" && skSchaak(g.st)) return ["Schaak! Uw koning wordt aangevallen.", "schaak"];
  if (g.soort === "dammen"){ const z = dmZetten(g.st); if (z.length && z[0].geslagen.length) return [`U moet slaan${z[0].geslagen.length > 1 ? ` (${z[0].geslagen.length} schijven)` : ""}!`, "schaak"]; }
  return ["U bent aan zet.", "jij"];
}
function spelBordHTML(g){
  const zetten = !g.denkt && !g.uitkomst && g.A.beurt(g.st) === g.mens ? g.A.zetten(g.st) : [];
  g.mogelijk = zetten;
  const doelen = g.sel >= 0 ? zetten.filter(z => g.A.van(z) === g.sel).map(z => g.A.naar(z)) : [];
  if (g.soort === "schaken"){
    const volgorde = [...Array(64).keys()]; if (g.mens === "b") volgorde.reverse();
    const koningSchaak = skSchaak(g.st) ? skKoning(g.st.b, g.st.beurt) : -1;
    return `<div class="schaakbord${g.denkt ? " bezig" : ""}" aria-label="Schaakbord">${volgorde.map(i => {
      const p = g.st.b[i], r = i >> 3, c = i & 7, kl = ["veld", (r + c) % 2 === 0 ? "licht" : "donker"];
      if (i === g.sel) kl.push("gekozen");
      if (g.laatste && (i === g.laatste.v || i === g.laatste.n)) kl.push("vorige");
      if (i === koningSchaak) kl.push("schaak");
      if (g.hint && (i === g.hint.v || i === g.hint.n)) kl.push("hint");
      if (doelen.includes(i)) kl.push(p ? "doel slaan" : "doel");
      const rand = (g.mens === "w" ? c === 0 : c === 7) ? `<span class="coord rij">${8 - r}</span>` : "";
      const lijn = (g.mens === "w" ? r === 7 : r === 0) ? `<span class="coord lijn">${"abcdefgh"[c]}</span>` : "";
      return `<button type="button" class="${kl.join(" ")}" data-veld="${i}" aria-label="${skVeld(i)}${p ? ", " + (skWit(p) ? "witte " : "zwarte ") + SK_NAAM[p.toLowerCase()] : ""}">${rand}${lijn}${p ? `<span class="stuk ${skWit(p) ? "wit" : "zwart"}">${SK_GLIEF[p.toLowerCase()]}︎</span>` : ""}</button>`;
    }).join("")}</div>`;
  }
  const volgorde = [...Array(100).keys()]; if (g.mens === "b") volgorde.reverse();
  const moetSlaan = zetten.length && zetten[0].geslagen.length, beweegbaar = new Set(zetten.map(z => z.van));
  return `<div class="dambord${g.denkt ? " bezig" : ""}" aria-label="Dambord">${volgorde.map(i => {
    const r = Math.floor(i / 10), c = i % 10, p = g.st.b[i];
    if ((r + c) % 2 === 0) return `<span class="veld licht"></span>`;
    const kl = ["veld", "donker"];
    if (i === g.sel) kl.push("gekozen");
    if (moetSlaan && beweegbaar.has(i)) kl.push("moet");
    if (doelen.includes(i)) kl.push("doel");
    if (g.laatste && g.laatste.pad.includes(i)) kl.push("vorige");
    if (g.laatste && g.laatste.geslagen.includes(i)) kl.push("weggeslagen");
    if (g.hint && (i === g.hint.van || i === g.hint.naar)) kl.push("hint");
    return `<button type="button" class="${kl.join(" ")}" data-veld="${i}" aria-label="veld ${dmNummer(i)}${p ? (p > 0 ? ", witte " : ", zwarte ") + (Math.abs(p) === 2 ? "dam" : "schijf") : ""}"><span class="dmnr">${dmNummer(i)}</span>${p ? `<span class="schijf ${p > 0 ? "wit" : "zwart"}${Math.abs(p) === 2 ? " dam" : ""}">${Math.abs(p) === 2 ? "♛︎" : ""}</span>` : ""}</button>`;
  }).join("")}</div>`;
}
function spelTeken(){
  const g = S.spel, el = $("#spelvol"); if (!g || !el) return;
  const [status, soort] = spelStatus();
  const kleurNaam = kl => kl === "w" ? "wit" : "zwart";
  const comp = g.mens === "w" ? "b" : "w";
  const niveau = niveauNaam(g.opties.niveau);
  const klok = (wie, kl, naam) => `<div class="spelspeler ${wie}" id="klok-${wie}">
      <span class="spkleur ${kleurNaam(kl)}"></span><span class="spnaam"><b>${naam}</b><span>${t(kleurNaam(kl))}${wie === "computer" ? `, ${t(niveau)}` : ""}</span></span>
      ${g.klok ? `<span class="kltijd">${tijdTekst(g.klok[kl])}</span>` : ""}
      ${wie === "computer" ? `<span class="spdenkt" ${g.denkt ? "" : "hidden"}><span class="laadstip"><i></i><i></i><i></i></span>denkt na</span>` : ""}</div>`;
  el.innerHTML = `<div class="spvol-binnen" style="--c:${g.A.kleur}">
    <aside class="spvol-links">
      <div class="spvol-titel"><span class="smicoon">${ic(g.A.icoon)}</span><b>${g.A.naam}</b></div>
      <div class="spelstatus ${soort}" aria-live="polite">${esc(status)}</div>
      <div class="spvol-knoppen">
        <button class="knop groot" type="button" id="sptip" ${g.uitkomst || g.denkt || g.A.beurt(g.st) !== g.mens ? "disabled" : ""}>${ic("lamp")} Tip</button>
        ${!g.uitkomst && niveauNr(g.opties.niveau) <= 8 ? `<button class="knop groot" type="button" id="spterug" ${magTerug(g) ? "" : "disabled"}>${ic("vorig")} Zet terug</button>` : ""}
        ${g.uitkomst && (g.partij || []).length > 1 ? `<button class="knop hoofd groot" type="button" id="spbekijk">${ic("zoek")} Partij terugkijken</button>` : ""}
        ${g.uitkomst ? `<button class="knop groot" type="button" id="spopnieuw">${ic("vernieuw")} Nog een keer</button>` : ""}
      </div>
      <ol class="zettenlijst">${g.zetten.slice(-16).map(z => `<li>${esc(z)}</li>`).join("")}</ol>
      <button class="knop spstop" type="button" id="spstop">${ic("kruis")} ${g.uitkomst ? "Naar het menu" : "Stoppen"}</button>
    </aside>
    <div class="spvol-bord bordwrap">${spelBordHTML(g)}</div>
    <aside class="spvol-rechts">${klok("computer", comp, "Computer")}
      <div class="spchatwrap"><div class="spchatkop">${ic("chat")} Wat de computer denkt</div><div class="spchat" id="spchat" aria-live="polite"></div></div>
      ${klok("mens", g.mens, "U")}</aside>
  </div>`;
  el.querySelectorAll("[data-veld]").forEach(b => b.onclick = () => spelKlik(+b.dataset.veld));
  $("#sptip").onclick = spelTip;
  if ($("#spterug")) $("#spterug").onclick = spelTerug;
  $("#spstop").onclick = spelVraagStoppen;
  if ($("#spopnieuw")) $("#spopnieuw").onclick = () => spelStart(g.soort);
  if ($("#spbekijk")) $("#spbekijk").onclick = partijBekijken;
  spelKlokTonen(); spelMaat(); chatTonen(g);
}
function spelMaat(){
  const w = $("#spelvol .spvol-bord"); if (!w) return;
  const links = $("#spelvol .spvol-links"), rechts = $("#spelvol .spvol-rechts");
  const breed = window.innerWidth - (links ? links.offsetWidth : 0) - (rechts ? rechts.offsetWidth : 0) - 150;
  const hoog = window.innerHeight - 48;
  w.style.setProperty("--bord", Math.max(320, Math.min(breed, hoog)) + "px");
}
window.addEventListener("resize", spelMaat);
document.addEventListener("keydown", e => {
  if (!$("#spelvol") || document.querySelector(".dialoogscherm")) return;
  if (e.key === "Escape"){ e.preventDefault(); e.stopImmediatePropagation();
    if (S.les) lesSluiten(); else if (S.ptVol) ptSluiten(); else spelVraagStoppen(); }
}, true);

/* ---------------- Zetten ---------------- */
function spelKlik(i){
  const g = S.spel;
  if (!g || g.denkt || g.uitkomst || g.A.beurt(g.st) !== g.mens) return;
  const zetten = g.mogelijk || g.A.zetten(g.st);
  if (g.sel >= 0){
    const z = zetten.find(z => g.A.van(z) === g.sel && g.A.naar(z) === i);
    if (z){ spelZet(z); return; }
  }
  const eigen = g.soort === "schaken" ? skKleur(g.st.b[i]) === g.mens : Math.sign(g.st.b[i]) === (g.mens === "w" ? 1 : -1);
  if (eigen){
    if (zetten.some(z => g.A.van(z) === i)) g.sel = i;
    else {
      g.sel = -1;
      toast(g.soort === "dammen" && zetten.length && zetten[0].geslagen.length ? "U moet slaan. De schijven met een rode rand kunnen slaan." : "Met dit stuk kunt u nu geen zet doen.");
      GELUID.speel("fout");
    }
  } else g.sel = -1;
  spelTeken();
}
function spelZet(z){
  const g = S.spel;
  const doorMens = g.A.beurt(g.st) === g.mens;
  if (doorMens) chatZeg(g, "u", g.A.mensTekst(z));
  g.vorigeSt = g.st;
  (g.terug = g.terug || []).push({st:g.st, laatste:g.laatste, zn:g.zetten.length, pn:(g.partij || []).length, mens:doorMens});
  if (g.terug.length > 60) g.terug.shift();
  (g.partij = g.partij || []).push({voor: g.soort === "schaken" ? skKopie(g.st) : g.st, z});
  g.zetten.push(g.A.notatie(z));
  g.st = g.A.speel(g.st, z); g.laatste = z; g.sel = -1; g.hint = null;
  try { openingCheck(g, z, doorMens); damOpeningCheck(g, z, doorMens); } catch(e){ console.warn(e); }
  GELUID.speel(g.A.slaat(z) ? "aan" : "tik");
  const u = g.A.uitkomst(g.st);
  if (u){ spelEinde(u, g.A.reden(g.st, u)); return; }
  spelTeken(); spelOpslaan(g);
  if (g.A.beurt(g.st) !== g.mens) spelComputer();
}
/* De computer neemt de tijd, zoals een echte tegenstander: een voor de hand liggende zet gaat vlotter,
   een lastige stelling duurt langer. Met een klok gebruikt hij zijn eigen tijd ongeveer even eerlijk als een mens. */
function bedenktijd(g, zetten, beste){
  const r = (a, b) => a + Math.random() * (b - a);
  const nv = niveauNr(g.opties.niveau);
  let ms;
  if (zetten.length === 1) ms = r(1500, 2500);                                                    /* er is maar één zet */
  else if (g.zetten.length < 6) ms = r(2000, 4000);                                               /* begin van de partij */
  else if (beste && g.A.slaat(beste) && g.laatste && g.A.slaat(g.laatste)) ms = r(2500, 4500);    /* terugslaan */
  else ms = nv <= 3 ? r(3000, 6500) : nv <= 6 ? r(4000, 9000) : r(5000, 12000);
  if (zetten.length > 25) ms *= 1.15;                                                             /* veel keus: langer */
  if (Math.random() < .15 && zetten.length > 3) ms += r(2500, 6000);                              /* af en toe flink twijfelen */
  if (g.klok){
    /* ongeveer 35 zetten per partij: verdeel de resterende tijd, nooit onder 1 seconde */
    const over = g.klok[g.A.beurt(g.st)], nog = Math.max(12, 35 - Math.floor(g.zetten.length / 2));
    ms = Math.max(1000, Math.min(ms * 1.2, over / nog * r(.7, 1.4), over / 8));
  }
  return ms;
}
async function spelComputer(){
  const g = S.spel; if (!g || g.uitkomst) return;
  g.denkt = true; g.typt = true; spelTeken();
  const begin = Date.now();
  const hz = g.zetten.length ? g.laatste : null;
  await wacht(250);
  const voor = g.st, zetten = g.A.zetten(voor);
  const z = g.A.beste(voor, g.opties.niveau);
  if (!z) return;
  let praat = {reactie:[], denk:[], zeg:[]};
  try { praat = g.A.praat(g, voor, z, hz); } catch(e){ console.warn(e); }
  const totaal = bedenktijd(g, zetten, z);
  /* eerst reageren, dan hardop nadenken, verdeeld over de bedenktijd */
  const recent = new Set((g.chat || []).slice(-12).map(m => m.tekst));
  const regels = [...praat.reactie.map(t => [t, ""]), ...praat.denk.map(t => [t, "denk"])].filter(([t]) => !recent.has(t));
  const stap = Math.max(450, (totaal - (Date.now() - begin)) / (regels.length + 1));
  for (const [t, soort] of regels){
    await wacht(stap);
    if (S.spel !== g || g.uitkomst) return;
    chatZeg(g, "c", t, soort);
  }
  const rest = totaal - (Date.now() - begin);
  if (rest > 0) await wacht(rest);
  if (S.spel !== g || g.uitkomst) return;
  /* even het stuk "oppakken" voordat het verschuift */
  g.denkt = false; g.sel = g.A.van(z); spelTeken();
  await wacht(450);
  if (S.spel !== g || g.uitkomst) return;
  g.typt = false;
  praat.zeg.forEach(t => chatZeg(g, "c", t));
  spelZet(z);
}
async function spelTip(){
  const g = S.spel; if (!g || g.denkt || g.uitkomst) return;
  $("#sptip").disabled = true; $("#sptip").innerHTML = `<i class="draai" aria-hidden="true"></i> Even denken…`;
  await wachtFrame();
  g.hint = g.A.beste(g.st, 6);
  if (g.hint) chatZeg(g, "c", g.soort === "schaken" ? `Een tip: probeer uw ${stukNaam(g.hint.p)} naar ${skVeld(g.hint.n)}.` : `Een tip: schuif van ${dmNummer(g.hint.van)} naar ${dmNummer(g.hint.naar)}.`, "tip");
  spelTeken();
  toast(g.soort === "schaken" ? "De groene vakjes laten een goede zet zien." : "De groene vakjes laten een goede zet zien.");
  setTimeout(() => { if (S.spel === g && g.hint){ g.hint = null; spelTeken(); } }, 4000);
}
function spelEinde(winnaar, reden){
  const g = S.spel; if (!g || g.uitkomst) return;
  g.uitkomst = winnaar; g.reden = reden; g.denkt = false; g.sel = -1; g.typt = false;
  spelOpslaan(g); if (S.bewaardSpel) S.bewaardSpel[g.soort] = null;
  chatZeg(g, "c", winnaar === "remise" ? "Gelijkspel. Dat was spannend!" : winnaar === g.mens
    ? kies(["Gefeliciteerd, u heeft gewonnen! Heel goed gespeeld.", "U heeft gewonnen. Knap gedaan!"])
    : kies(["Ik heb gewonnen. Bedankt voor het spel! Nog een keer?", "Deze keer win ik. U speelde goed, hoor."]));
  spelTeken();
  const [tekst, soort] = spelStatus();
  GELUID.speel(soort === "gewonnen" ? "klaar" : soort === "verloren" ? "fout" : "aan");
  /* resultaat bewaren en, na een reeks, advies geven */
  const sleutel = `${g.soort}|${niveauNr(g.opties.niveau)}|${g.opties.tijd}`;
  if ((g.partij || []).length > 1 && !g.uitArchief){
    g.archiefId = g.archiefId || Date.now();
    api("/api/partijen", {partij:{id:g.archiefId, soort:g.soort, datum:new Date().toISOString(), mens:g.mens, opties:{niveau:niveauNr(g.opties.niveau), tijd:g.opties.tijd},
      uitkomst:winnaar, reden, zetten:g.zetten, partij:g.partij, st:g.st, laatste:g.laatste}}).catch(() => {});
  }
  const bewaren = api("/api/spelstats", {sleutel, uitslag: winnaar === "remise" ? "r" : winnaar === g.mens ? "w" : "v"})
    .then(d => { S.spelStats = d.stats; return d.record; }).catch(() => null);
  setTimeout(async () => {
    const r = await bewaren;
    if (S.spel !== g) return;
    const advies = r ? spelAdvies(g, r) : null;
    if (advies) chatZeg(g, "c", advies.zin, "advies");
    const reeks = r && !advies && Math.abs(r.reeks) >= 2 ? `<p class="spreeks">${r.reeks > 0 ? `${r.reeks} keer op rij gewonnen` : `${-r.reeks} keer op rij verloren`} op stand ${niveauNr(g.opties.niveau)} (${esc(niveauNaam(g.opties.niveau))}), ${esc(tijdNaam(g.opties.tijd))}.</p>` : "";
    const el = dialoog(soort === "gewonnen" ? "Gewonnen!" : soort === "verloren" ? "Verloren" : "Gelijkspel",
      `<p>${esc(tekst)}</p>${reeks}${advies ? `<div class="spadvies ${advies.soort}"><p>${esc(advies.zin)}</p>${advies.keuzes.length ? `<div class="rij">${advies.keuzes.map((k, i) => `<button class="knop hoofd" type="button" data-advies="${i}">${ic("play")} ${esc(k.t)}</button>`).join("")}</div>` : ""}</div>` : ""}`,
      [{t:"Bord bekijken"}, {t:"Naar het menu", f:spelSluiten},
       ...((g.partij || []).length > 1 ? [{t:"Partij terugkijken", f:() => setTimeout(partijBekijken, 50)}] : []),
       {t:"Nog een keer", hoofd:!advies || !advies.keuzes.length, f:() => spelStart(g.soort)}]);
    if (advies) el.querySelectorAll("[data-advies]").forEach(b => b.onclick = () => {
      Object.assign(S.spelOpties[g.soort], advies.keuzes[+b.dataset.advies].opties);
      el.querySelector(".dialoogknoppen button").click();
      spelStart(g.soort);
      toast(`Nieuw spel: stand ${niveauNr(S.spelOpties[g.soort].niveau)} (${niveauNaam(S.spelOpties[g.soort].niveau)}), ${tijdNaam(S.spelOpties[g.soort].tijd)}.`);
    });
  }, 700);
}

/* =========================== DE COMPUTER PRAAT MEE =========================== */
/* Na elke zet vertelt de computer in gewone woorden wat hij denkt en waarom hij iets doet.
   Dat komt uit de stelling zelf: wat er geslagen wordt, wat er aangevallen staat, enzovoort. */
const kies = lijst => lijst[Math.floor(Math.random() * lijst.length)];
const stukNaam = p => SK_NAAM[p.toLowerCase()];
const lidw = p => p.toLowerCase() === "p" ? "uw pion" : "uw " + stukNaam(p);
function skMateriaal(b, kleur){ let s = 0; b.forEach(p => { if (p && skKleur(p) === kleur) s += SK_WAARDE[p.toLowerCase()]; }); return s; }
const materiaalTekst = d => d < 200 ? "een pion" : d < 420 ? "een stuk" : d < 700 ? "een toren" : "flink wat";
function skMensTekst(z){
  if (z.rokade) return "U rokeert.";
  const stuk = stukNaam(z.p), veld = skVeld(z.n), wat = z.x ? (z.ep ? "een pion" : "mijn " + stukNaam(z.x)) : "";
  if (z.x && z.promo) return `U: ${stuk} naar ${veld}, slaat ${wat}, wordt een dame.`;
  if (z.x) return `U: ${stuk} naar ${veld}, slaat ${wat}.`;
  if (z.promo) return `U: ${stuk} naar ${veld}, wordt een dame.`;
  return `U: ${stuk} naar ${veld}.`;
}
function skPraat(g, voor, z, hz){
  const comp = voor.beurt, mens = comp === "w" ? "b" : "w";
  const na = skKopie(voor); skDoe(na, z);
  const reactie = [], denk = [], zeg = [];
  const legaal = skLegaal(skKopie(voor));
  /* 1. Reageren op de zet van de mens */
  if (hz){
    if (hz.x) reactie.push(kies([`Au, u heeft ${"mijn " + stukNaam(hz.x)} geslagen.`, `${"Mijn " + stukNaam(hz.x)} is weg. Goed gezien!`, `Ah, daar gaat ${"mijn " + stukNaam(hz.x)}.`]));
    else if (skSchaak(voor)) reactie.push(kies(["Schaak, hè? Daar moet ik iets aan doen.", "Oei, schaak. Even opletten."]));
    else if (z.x && z.n === hz.n && !skAangevallen(na.b, z.n, mens)) reactie.push(`Hm, ${lidw(hz.p)} op ${skVeld(hz.n)} staat onbeschermd.`);
    else if (g.zetten.length <= 2 && hz.p.toLowerCase() === "p" && "de".includes(skVeld(hz.n)[0])) reactie.push("Een klassieke opening. Mooi.");
    else if (hz.rokade) reactie.push("U rokeert. Verstandig, uw koning staat nu veiliger.");
    else if (Math.random() < .3) reactie.push(kies(["Interessante zet.", "Wat bent u van plan…", "Aha. Even kijken wat dat betekent.", "Die had ik niet verwacht."]));
  }
  /* 2. Hardop nadenken: echte overwegingen uit de stelling */
  if (legaal.length === 1) denk.push("Ik heb maar één mogelijke zet…");
  else {
    denk.push(kies(["Even kijken…", "Hmm…", "Laat me even nadenken.", "Wat zijn mijn mogelijkheden…"]));
    if (skSchaak(voor)) denk.push("Eerst moet mijn koning uit het schaak.");
    /* een slagzet die niet goed afloopt */
    const val = legaal.find(a => a.x && a !== z && !(a.v === z.v && a.n === z.n) && (() => { const w = skKopie(voor); skDoe(w, a); return skAangevallen(w.b, a.n, mens) && SK_WAARDE[a.p.toLowerCase()] > SK_WAARDE[a.x.toLowerCase()]; })());
    if (val) denk.push(`${lidw(val.x)[0].toUpperCase() + lidw(val.x).slice(1)} op ${skVeld(val.n)} slaan met ${"mijn " + stukNaam(val.p)}? Nee, dan slaat u terug.`);
    /* twijfel tussen twee goede zetten */
    const werk = skKopie(voor);
    const snel = legaal.map(a => { const t = skDoe(werk, a); const s = -skRustig(werk, -1e9, 1e9, 3); skTerug(werk, a, t); return {a, s}; }).sort((p, q) => q.s - p.s);
    const ander = snel.find(x => !(x.a.v === z.v && x.a.n === z.n));
    const mijn = snel.find(x => x.a.v === z.v && x.a.n === z.n);
    if (ander && mijn && Math.abs(ander.s - mijn.s) < 45 && !ander.a.rokade && !z.rokade && Math.random() < .7)
      denk.push(`Ik twijfel tussen ${"mijn " + stukNaam(z.p)} naar ${skVeld(z.n)} en ${"mijn " + stukNaam(ander.a.p)} naar ${skVeld(ander.a.n)}.`);
    else if (Math.random() < .4) denk.push(kies(["Als ik dit doe, wat doet u dan?", "Staat alles nog gedekt?", "Ik moet op mijn koning letten."]));
  }
  /* 3. De zet zelf uitleggen */
  const stuk = stukNaam(z.p), naar = skVeld(z.n), t = z.p.toLowerCase();
  const eerst = z.p === z.p.toUpperCase() ? 7 : 0;
  if (z.rokade) zeg.push("Ik rokeer. Dan staat mijn koning veilig achter de pionnen.");
  else if (z.promo) zeg.push("Mijn pion haalt de overkant en wordt een dame!");
  else if (z.x) zeg.push(hz && hz.x && hz.n === z.n ? `Ik sla terug: ${"mijn " + stuk} neemt ${lidw(z.x)} op ${naar}.` : `Ik sla ${lidw(z.x)} op ${naar} met ${"mijn " + stuk}.`);
  else if (skAangevallen(voor.b, z.v, mens) && !skAangevallen(na.b, z.n, mens) && t !== "p") zeg.push(`${"Mijn " + stuk} stond aangevallen. Ik zet ${t === "q" ? "haar" : "hem"} in veiligheid op ${naar}.`);
  else if (g.zetten.length < 16 && "nb".includes(t) && (z.v >> 3) === eerst) zeg.push(`Ik breng ${"mijn " + stuk} in het spel, naar ${naar}.`);
  else if (g.zetten.length < 12 && t === "p" && "de".includes(naar[0])) zeg.push(`Ik zet mijn pion naar ${naar}. Zo krijg ik ruimte in het midden.`);
  else zeg.push(kies([`Ik zet ${"mijn " + stuk} naar ${naar}.`, `${"Mijn " + stuk} gaat naar ${naar}.`, `Ik kies voor ${"mijn " + stuk} naar ${naar}.`]));
  /* 4. Wat de zet dreigt */
  if (skSchaak(na)) zeg.push(skLegaal(na).length ? "Schaak!" : "Schaakmat!");
  else {
    let dreig = null;
    for (let i = 0; i < 64; i++){
      const p = na.b[i]; if (!p || skKleur(p) !== mens || p.toLowerCase() === "k") continue;
      if (skAangevallen(na.b, i, comp) && !skAangevallen(voor.b, i, comp) && (!dreig || SK_WAARDE[p.toLowerCase()] > SK_WAARDE[dreig.p.toLowerCase()])) dreig = {i, p};
    }
    if (dreig && dreig.p.toLowerCase() !== "p") zeg.push(kies([`Nu val ik ${lidw(dreig.p)} op ${skVeld(dreig.i)} aan.`, `Let op ${lidw(dreig.p)} op ${skVeld(dreig.i)}!`]));
  }
  /* 5. Hoe het ervoor staat (alleen als het verandert) */
  const verschil = skMateriaal(na.b, comp) - skMateriaal(na.b, mens);
  if (Math.abs(verschil - (g.matVerschil || 0)) >= 100){
    if (verschil >= 100) zeg.push(`Ik sta nu ${materiaalTekst(verschil)} voor.`);
    else if (verschil <= -100) zeg.push(`U staat ${materiaalTekst(-verschil)} voor. Ik moet goed opletten.`);
    else zeg.push("We staan weer gelijk.");
  }
  g.matVerschil = verschil;
  return {reactie, denk: denk.slice(0, 3), zeg};
}

function dmMensTekst(z){
  const n = z.geslagen.length;
  return `U: ${dmNummer(z.van)}${n ? "x" : "-"}${dmNummer(z.naar)}${n ? `, slaat ${n === 1 ? "een schijf" : n + " schijven"}` : ""}.`;
}
function dmPraat(g, voor, z, hz){
  const comp = voor.beurt, mens = -comp, na = dmDoe(voor, z);
  const reactie = [], denk = [], zeg = [];
  const legaal = dmZetten(voor);
  const tel = (st, kl) => st.b.filter(p => Math.sign(p) === kl).length;
  if (hz){
    const n = hz.geslagen.length;
    if (n) reactie.push(n > 1 ? `U slaat er ${n} in één keer. Knap!` : kies(["U slaat een schijf van mij. Goed gezien.", "Au, daar gaat een schijf."]));
    else if (z.geslagen.length) reactie.push(kies(["Daar laat u een opening…", "Hm, daar kan ik iets mee."]));
    else if (Math.random() < .3) reactie.push(kies(["Interessante zet.", "Wat bent u van plan…", "Aha, even kijken."]));
    const rij = Math.floor(hz.naar / 10);
    if (Math.abs(voor.b[hz.naar]) === 2 && !hz.geslagen.length && (rij === 0 || rij === 9) && Math.abs(g.vorigeSt ? g.vorigeSt.b[hz.van] : 0) === 1) reactie.push("Een dam voor u! Die moet ik in de gaten houden.");
  }
  if (legaal.length === 1) denk.push(legaal[0].geslagen.length ? "Ik moet slaan, er is maar één manier…" : "Ik heb maar één mogelijke zet…");
  else {
    denk.push(kies(["Even tellen…", "Hmm…", "Laat me even nadenken.", "Even kijken waar ik heen kan."]));
    if (legaal[0].geslagen.length) denk.push(kies(["Ik moet slaan. Welke kant op…", "Slaan is verplicht. Wat is het beste?"]));
    else {
      /* een zet die een schijf weggeeft */
      const fout = legaal.filter(a => a !== z).map(a => ({a, k: dmSlagen(dmDoe(voor, a).b, mens).reduce((m, s) => Math.max(m, s.geslagen.length), 0)})).filter(x => x.k >= 1).sort((p, q) => q.k - p.k)[0];
      if (fout) denk.push(`Naar ${dmNummer(fout.a.naar)} schuiven? Nee, dan slaat u ${fout.k > 1 ? "er " + fout.k : "mijn schijf"}.`);
      else if (Math.random() < .5) denk.push(kies(["Kan u daarna slaan?", "Ik wil geen schijven weggeven.", "Wat doet u als ik dit doe?"]));
    }
  }
  const n = z.geslagen.length, dam = Math.abs(voor.b[z.van]) === 2;
  if (n) zeg.push(n > 1 ? `Ik sla ${n} schijven in één keer!` : `Ik sla uw schijf op ${dmNummer(z.geslagen[0])}.`);
  else zeg.push(kies([`Ik schuif van ${dmNummer(z.van)} naar ${dmNummer(z.naar)}.`, `Mijn ${dam ? "dam" : "schijf"} gaat naar ${dmNummer(z.naar)}.`]));
  if (!dam && Math.abs(na.b[z.naar]) === 2) zeg.push("Mijn schijf wordt een dam!");
  else {
    const kanSlaan = dmSlagen(na.b, mens);
    const r = Math.floor(z.naar / 10), c = z.naar % 10, tePromo = comp === 1 ? r : 9 - r;
    if (kanSlaan.length){
      const terug = kanSlaan.some(s => dmSlagen(dmDoe(na, s).b, comp).length);
      zeg.push(terug ? kies(["U mag slaan, maar dan sla ik terug.", "Ja, u kunt nu slaan. Dan gaan we ruilen."]) : "Hmm… of kunt u nu slaan?");
    }
    else if (!dam && tePromo <= 2) zeg.push("Nog even en dit wordt een dam.");
    else if (!n && c >= 3 && c <= 6 && Math.random() < .5) zeg.push("In het midden staat hij sterk.");
    else if (!n && Math.random() < .35) zeg.push("Daar staat hij veilig.");
  }
  const a = tel(na, comp), b = tel(na, mens);
  if (a - b !== (g.matVerschil || 0)) zeg.push(a === b ? `We hebben er allebei ${a}.` : `Ik heb er nu ${a}, u ${b}.`);
  g.matVerschil = a - b;
  return {reactie, denk: denk.slice(0, 3), zeg};
}
SPELLEN.schaken.praat = skPraat; SPELLEN.schaken.mensTekst = skMensTekst;
SPELLEN.dammen.praat = dmPraat; SPELLEN.dammen.mensTekst = dmMensTekst;

/* ---------------- Het chatvenster ---------------- */
function chatZeg(g, wie, tekst, soort){
  if (!tekst) return;
  g.chat = g.chat || [];
  g.chat.push({wie, tekst, soort: soort || ""});
  if (g.chat.length > 80){ g.chat.splice(0, g.chat.length - 60); const el = $("#spchat"); if (el) delete el.dataset.n; }
  chatTonen(g);
}
function chatTonen(g){
  const el = $("#spchat"); if (!el || S.spel !== g) return;
  const lijst = g.chat || [], al = el.dataset.n == null ? -1 : +el.dataset.n;
  const bel = m => `<div class="cb ${m.wie}${m.soort ? " " + m.soort : ""}">${esc(m.tekst)}</div>`;
  const typt = `<div class="cb c typt" aria-label="De computer typt"><span class="laadstip"><i></i><i></i><i></i></span></div>`;
  if (al < 0 || al > lijst.length){
    /* scherm opnieuw opgebouwd: alles in één keer tonen, zonder animatie, onderaan beginnen */
    el.classList.add("stil"); el.style.scrollBehavior = "auto";
    el.innerHTML = lijst.map(bel).join("") + (g.typt ? typt : "");
    el.scrollTop = el.scrollHeight;
    requestAnimationFrame(() => { el.classList.remove("stil"); el.style.scrollBehavior = ""; });
  } else {
    const oud = el.querySelector(".typt"); if (oud) oud.remove();
    el.insertAdjacentHTML("beforeend", lijst.slice(al).map(bel).join("") + (g.typt ? typt : ""));
    el.scrollTop = el.scrollHeight;
  }
  el.dataset.n = lijst.length;
}

/* =========================== OPENINGEN HERKENNEN =========================== */
/* [zetten vanaf het begin, naam, lidwoord, uitleg]. De zetten staan als van-naar-velden. */
const OPENINGEN = [
  ["e2e4", "Koningspionopening", "de", "De meest gespeelde eerste zet: de pion naar het midden, zodat dame en loper vrij komen."],
  ["d2d4", "Damepionopening", "de", "Een stevige start: de pion op d4 houdt het midden in de gaten."],
  ["c2c4", "Engelse opening", "de", "Begint aan de zijkant en mikt later op het midden."],
  ["g1f3", "Réti-opening", "de", "Eerst het paard eruit; de pionnen volgen later."],
  ["f2f4", "Bird-opening", "de", "Een ongewone start die vooral op het veld e5 mikt."],
  ["e2e4 e7e5", "Open spel", "het", "Allebei een pion in het midden. Dat geeft een open, levendige partij."],
  ["e2e4 c7c5", "Siciliaanse verdediging", "de", "Zwart vecht vanaf de zijkant om het midden. Een van de meest gespeelde verdedigingen ter wereld."],
  ["e2e4 e7e6", "Franse verdediging", "de", "Zwart bouwt een stevige pionketen en valt het midden later aan."],
  ["e2e4 c7c6", "Caro-Kann-verdediging", "de", "Een solide verdediging: straks steunt de c-pion de opmars naar d5."],
  ["e2e4 d7d5", "Scandinavische verdediging", "de", "Zwart valt de pion op e4 meteen aan."],
  ["e2e4 g8f6", "Aljechin-verdediging", "de", "Zwart lokt de witte pionnen naar voren om ze later aan te vallen."],
  ["e2e4 d7d6", "Pirc-verdediging", "de", "Zwart laat wit eerst het midden nemen en valt het later aan."],
  ["e2e4 e7e5 f2f4", "Koningsgambiet", "het", "Wit offert een pion voor een snelle aanval. Spannend en ouderwets!"],
  ["e2e4 e7e5 b1c3", "Weense partij", "de", "Wit brengt eerst het paard en houdt de pion op f2 achter de hand."],
  ["e2e4 e7e5 g1f3 g8f6", "Russische verdediging", "de", "Ook wel Petrov genoemd: zwart valt meteen terug aan in plaats van te verdedigen."],
  ["e2e4 e7e5 g1f3 d7d6", "Philidor-verdediging", "de", "Een rustige verdediging, genoemd naar een Franse schaker en componist."],
  ["e2e4 e7e5 g1f3 b8c6 f1c4", "Italiaanse partij", "de", "De loper op c4 mikt op het zwakke punt f7. Een van de oudste openingen die er is."],
  ["e2e4 e7e5 g1f3 b8c6 f1b5", "Spaanse partij", "de", "Ook wel Ruy López genoemd. De loper zet druk op het paard dat e5 verdedigt."],
  ["e2e4 e7e5 g1f3 b8c6 d2d4", "Schotse partij", "de", "Wit opent meteen het midden."],
  ["e2e4 e7e5 g1f3 b8c6 b1c3 g8f6", "Vierpaardenspel", "het", "Alle vier de paarden staan klaar. Rustig en degelijk."],
  ["e2e4 e7e5 g1f3 b8c6 f1c4 f8c5", "Giuoco Piano", "de", "Italiaans voor ‘rustig spel’: beide lopers mikken op het midden."],
  ["e2e4 e7e5 g1f3 b8c6 f1c4 g8f6", "Tweepaardenspel", "het", "Zwart valt meteen de pion op e4 aan. Het kan snel scherp worden."],
  ["d2d4 d7d5 c2c4", "Damegambiet", "het", "Wit biedt een pion aan om het midden te veroveren."],
  ["d2d4 d7d5 c2c4 e7e6", "Geweigerd damegambiet", "het", "Zwart neemt de pion niet en houdt het midden stevig vast."],
  ["d2d4 d7d5 c2c4 d5c4", "Aangenomen damegambiet", "het", "Zwart pakt de pion, maar wit krijgt er ruimte voor terug."],
  ["d2d4 d7d5 c2c4 c7c6", "Slavische verdediging", "de", "Zwart steunt de pion op d5 met de c-pion. Heel solide."],
  ["d2d4 d7d5 c1f4", "Londen-systeem", "het", "Een eenvoudig, stevig plan: de loper komt vroeg naar f4."],
  ["d2d4 g8f6 c1f4", "Londen-systeem", "het", "Een eenvoudig, stevig plan: de loper komt vroeg naar f4."],
  ["d2d4 g8f6", "Indische verdediging", "de", "Zwart brengt eerst het paard en wacht af wat wit doet."],
  ["d2d4 g8f6 c2c4 g7g6", "Koningsindische verdediging", "de", "Zwart laat wit het midden nemen en valt het later aan."],
  ["d2d4 g8f6 c2c4 e7e6 b1c3 f8b4", "Nimzo-Indische verdediging", "de", "De loper pint het paard op c3. Een opening voor kenners."],
  ["d2d4 f7f5", "Hollandse verdediging", "de", "Een opening met een Nederlandse naam! Zwart vecht om het veld e4."],
  ["c2c4 e7e5", "Omgekeerde Siciliaan", "de", "De Engelse opening, maar dan met de kleuren omgedraaid."],
].map(([z, naam, lw, uitleg]) => ({zetten: z.split(" "), naam, lw, uitleg}));

function openingCheck(g, z, doorMens){
  if (g.soort !== "schaken") return;
  g.uci = (g.uci || []).concat(skVeld(z.v) + skVeld(z.n));
  g.gemeld = g.gemeld || {};
  const zet = g.uci.join(" ");
  const o = OPENINGEN.find(o => o.zetten.join(" ") === zet && !g.gemeld[o.naam]);
  if (o){
    g.gemeld[o.naam] = true;
    const tekst = doorMens
      ? `${kies(["Ah, ", "Aha, ", "Kijk eens aan: "])}u speelt ${o.lw} ${o.naam}. ${o.uitleg}`
      : `Ik kies voor ${o.lw} ${o.naam}. ${o.uitleg}`;
    setTimeout(() => chatZeg(g, "c", tekst, "opening"), doorMens ? 350 : 150);
  }
  /* het herdersmat: dame en loper vroeg op f7 gericht */
  if (doorMens && !g.gemeld.herder && g.uci.length <= 8){
    const mijn = g.uci.filter((_, i) => (i % 2 === 0) === (g.mens === "w"));
    const dame = g.mens === "w" ? ["d1h5", "d1f3"] : ["d8h4", "d8f6"], loper = g.mens === "w" ? "f1c4" : "f8c5";
    if (mijn.includes(loper) && mijn.some(m => dame.includes(m))){
      g.gemeld.herder = true;
      setTimeout(() => chatZeg(g, "c", "Ik zie wat u van plan bent: het herdersmat! Dame en loper samen op f" + (g.mens === "w" ? "7" : "2") + ". Daar let ik goed op.", "opening"), 350);
    }
  }
}
function damOpeningCheck(g, z, doorMens){
  if (g.soort !== "dammen" || g.zetten.length !== 1 || !doorMens) return;
  const zet = dmNotatie(z);
  const uitleg = {"32-28":"De meest gespeelde eerste zet: recht naar het midden.", "33-28":"Ook een sterke start naar het midden.",
                  "31-27":"Een rustige opening via de linkerkant.", "34-29":"Een opening via de rechterkant.", "33-29":"Een stevige start, iets meer naar rechts."}[zet];
  if (uitleg) setTimeout(() => chatZeg(g, "c", `U opent met ${zet}. ${uitleg}`, "opening"), 350);
}

/* =========================== ADVIES NA EEN REEKS =========================== */
const MOEILIJKER = n => niveauNr(n) < 10 ? niveauNr(n) + 1 : null, MAKKELIJKER = n => niveauNr(n) > 1 ? niveauNr(n) - 1 : null;
const standTekst = n => `stand ${n} (${niveauNaam(n)})`;
const KORTER = {0:10, 20:10, 15:10, 10:5, 5:1}, LANGER = {1:5, 5:10, 10:20, 15:20};
const tijdNaam = t => t ? `${t} ${t === 1 ? "minuut" : "minuten"}` : "zonder klok";
function spelAdvies(g, r){
  const o = g.opties, uit = [];
  if (r.reeks >= 3 && r.reeks % 3 === 0){
    if (MOEILIJKER(o.niveau)) uit.push({t:`Speel op ${standTekst(MOEILIJKER(o.niveau))}`, opties:{niveau:MOEILIJKER(o.niveau)}});
    if (KORTER[o.tijd]) uit.push({t:o.tijd ? `Speel met ${KORTER[o.tijd]} ${KORTER[o.tijd] === 1 ? "minuut" : "minuten"}` : "Speel met een klok van 10 minuten", opties:{tijd:KORTER[o.tijd]}});
    const zin = uit.length
      ? `U heeft nu ${r.reeks} keer op rij gewonnen op ${standTekst(niveauNr(o.niveau))}, ${tijdNaam(o.tijd)}. Tijd voor een grotere uitdaging?`
      : `U heeft nu ${r.reeks} keer op rij gewonnen, op de moeilijkste stand met de kortste klok. U bent bijna niet te verslaan!`;
    return {zin, keuzes: uit, soort:"beter"};
  }
  if (r.reeks <= -3 && r.reeks % 3 === 0){
    if (MAKKELIJKER(o.niveau)) uit.push({t:`Speel op ${standTekst(MAKKELIJKER(o.niveau))}`, opties:{niveau:MAKKELIJKER(o.niveau)}});
    if (o.tijd && LANGER[o.tijd]) uit.push({t:`Speel met ${LANGER[o.tijd]} minuten`, opties:{tijd:LANGER[o.tijd]}});
    if (o.tijd && !LANGER[o.tijd]) uit.push({t:"Speel zonder klok", opties:{tijd:0}});
    if (!uit.length) return null;
    return {zin:`Ik heb nu ${-r.reeks} keer op rij gewonnen. Zal ik het u iets makkelijker maken? Dan wordt het weer leuk.`, keuzes: uit, soort:"rustiger"};
  }
  return null;
}

/* =========================== MIJN PARTIJEN: LATER TERUGKIJKEN =========================== */
VIEWS.partijen = async v => {
  zetKop("Mijn partijen", "Uw laatste 30 partijen schaken en dammen. Klik op een partij om hem terug te kijken, met uitleg van de computer.",
    [{t:"Naar schaken", ic:"schaak", f:() => ga({soort:"schaken"})}, {t:"Naar dammen", ic:"dam", f:() => ga({soort:"dammen"})}]);
  laden("De partijen worden opgehaald…");
  let lijst = [];
  try { lijst = (await api("/api/partijen")).partijen || []; } catch(e){}
  if (S.view !== v) return;
  if (v.spel) lijst.sort((a, b) => (b.soort === v.spel) - (a.soort === v.spel));
  if (!lijst.length){ inhoud(`<div class="leeg"><h2>Nog geen partijen</h2><p>Speel een partij schaken of dammen. Als hij af is, kunt u hem hier later rustig terugkijken.</p>
    <div class="rij" style="justify-content:center"><button class="knop hoofd" type="button" data-ga="schaken">${ic("schaak")} Schaken</button><button class="knop" type="button" data-ga="dammen">${ic("dam")} Dammen</button></div></div>`); return; }
  const uitslag = p => p.uitkomst === "remise" ? ["Gelijkspel", "remise"] : p.uitkomst === p.mens ? ["Gewonnen", "gewonnen"] : ["Verloren", "verloren"];
  const datum = s => { const d = new Date(s); return `${d.getDate()} ${MAANDEN[d.getMonth()]} ${d.getFullYear()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
  inhoud(`<div class="partijlijst">${lijst.map(p => { const [u, kl] = uitslag(p); return `<div class="partijrij">
      <span class="smicoon" style="--c:${SPELLEN[p.soort].kleur}">${ic(SPELLEN[p.soort].icoon)}</span>
      <div class="ptinfo"><b>${esc(SPELLEN[p.soort].naam)}</b> <span class="ptuitslag ${kl}">${esc(u)}</span>
        <span class="tijd">${esc(datum(p.datum))} · ${p.mens === "w" ? "met wit" : "met zwart"} · stand ${p.opties.niveau} (${esc(niveauNaam(p.opties.niveau))}) · ${(p.zetten || []).length} zetten</span></div>
      <button class="knop hoofd" type="button" data-bekijk="${p.id}">${ic("zoek")} Terugkijken</button>
      <button class="knop" type="button" data-wis="${p.id}" aria-label="Verwijderen">${ic("kruis")}</button></div>`; }).join("")}</div>`);
  $$("[data-bekijk]").forEach(b => b.onclick = () => partijOpenen(b.dataset.bekijk));
  $$("[data-wis]").forEach(b => b.onclick = () => dialoog("Partij verwijderen?", "<p>U kunt hem daarna niet meer terugkijken.</p>",
    [{t:"Nee"}, {t:"Ja, verwijderen", hoofd:true, f:async () => { await api("/api/partijen", {wis:b.dataset.wis}).catch(() => {}); ga({soort:"partijen", spel:v.spel}); }}]));
};
async function partijOpenen(id){
  const d = await api("/api/partijen?id=" + encodeURIComponent(id)).catch(() => null);
  const p = d && d.partij; if (!p || !SPELLEN[p.soort]){ toast("Deze partij kon niet worden geopend."); return; }
  S.spel = {soort:p.soort, A:SPELLEN[p.soort], opties:p.opties, mens:p.mens, st:p.st, laatste:p.laatste, zetten:p.zetten || [], partij:p.partij,
    chat:[], klok:null, sel:-1, hint:null, denkt:false, typt:false, uitkomst:p.uitkomst, reden:p.reden, tik:Date.now(), id:Math.random(), uitArchief:true, archiefId:p.id};
  await spelOpenen();
  setTimeout(partijBekijken, 120);
}
