/* ======================================================================
   Talen: de app is in het Nederlands geschreven; deze vertaler zet alle
   teksten op het scherm om naar de gekozen taal (Engels, Duits of Frans).
   - Vaste teksten worden opgezocht in I18N_DATA.
   - Teksten met getallen of namen erin ({0}, {1}) worden als patroon herkend.
   - Stuknamen krijgen het juiste lidwoord ({0|a} = vierde naamval, enz.).
   ====================================================================== */
let TAAL = "nl";
const T_EXACT = new Map(), T_PAT = new Map(), T_PAT_VRIJ = [];
const T_TALEN = {en: 1, de: 2, fr: 3};
const T_SLA_OVER = "script,style,textarea,input,.notrans,.arttekst,.ttscherm,.ttpagina,pre";

const I18N_WOORD = {
  en: {maandag:"Monday", dinsdag:"Tuesday", woensdag:"Wednesday", donderdag:"Thursday", vrijdag:"Friday", zaterdag:"Saturday", zondag:"Sunday",
       januari:"January", februari:"February", maart:"March", april:"April", mei:"May", juni:"June", juli:"July", augustus:"August", september:"September", oktober:"October", november:"November", december:"December",
       noord:"north", noordoost:"northeast", oost:"east", zuidoost:"southeast", zuid:"south", zuidwest:"southwest", west:"west", noordwest:"northwest", uur:"h", vandaag:"today", morgen:"tomorrow", gisteren:"yesterday"},
  de: {maandag:"Montag", dinsdag:"Dienstag", woensdag:"Mittwoch", donderdag:"Donnerstag", vrijdag:"Freitag", zaterdag:"Samstag", zondag:"Sonntag",
       januari:"Januar", februari:"Februar", maart:"März", april:"April", mei:"Mai", juni:"Juni", juli:"Juli", augustus:"August", september:"September", oktober:"Oktober", november:"November", december:"Dezember",
       noord:"Norden", noordoost:"Nordosten", oost:"Osten", zuidoost:"Südosten", zuid:"Süden", zuidwest:"Südwesten", west:"Westen", noordwest:"Nordwesten", uur:"Uhr", vandaag:"heute", morgen:"morgen", gisteren:"gestern"},
  fr: {maandag:"lundi", dinsdag:"mardi", woensdag:"mercredi", donderdag:"jeudi", vrijdag:"vendredi", zaterdag:"samedi", zondag:"dimanche",
       januari:"janvier", februari:"février", maart:"mars", april:"avril", mei:"mai", juni:"juin", juli:"juillet", augustus:"août", september:"septembre", oktober:"octobre", november:"novembre", december:"décembre",
       noord:"nord", noordoost:"nord-est", oost:"est", zuidoost:"sud-est", zuid:"sud", zuidwest:"sud-ouest", west:"ouest", noordwest:"nord-ouest", uur:"h", vandaag:"aujourd’hui", morgen:"demain", gisteren:"hier"},
};
/* Stukken en schijven: [woord, geslacht, (vierde naamval)] */
const I18N_STUK = {
  en: {koning:["king"], dame:["queen"], toren:["rook"], loper:["bishop"], paard:["knight"], pion:["pawn"], stuk:["piece"], schijf:["piece"], dam:["king"]},
  de: {koning:["König","m"], dame:["Dame","f"], toren:["Turm","m"], loper:["Läufer","m"], paard:["Springer","m"], pion:["Bauer","m","Bauern"], stuk:["Figur","f"], schijf:["Stein","m"], dam:["Dame","f"]},
  fr: {koning:["roi","m"], dame:["dame","f"], toren:["tour","f"], loper:["fou","m"], paard:["cavalier","m"], pion:["pion","m"], stuk:["pièce","f"], schijf:["pion","m"], dam:["dame","f"]},
};
const I18N_LETTER = {en:{k:"K", q:"Q", r:"R", b:"B", n:"N", p:""}, de:{k:"K", q:"D", r:"T", b:"L", n:"S", p:""}, fr:{k:"R", q:"D", r:"T", b:"F", n:"C", p:""}};
const I18N_KAART = {en:{1:"A", 11:"J", 12:"Q", 13:"K"}, de:{1:"A", 11:"B", 12:"D", 13:"K"}, fr:{1:"A", 11:"V", 12:"D", 13:"R"}};

/* "mijn paard", "uw pion", "een toren" of "loper" in de juiste vorm zetten */
function tStuk(waarde, vorm){
  const m = /^(mijn|uw|zijn|een|de|het)?\s*(koning|dame|toren|loper|paard|pion|stuk|schijf|dam)$/i.exec((waarde || "").trim());
  if (!m) return null;
  const tabel = I18N_STUK[TAAL]; if (!tabel) return null;
  const [woord, gesl, acc] = tabel[m[2].toLowerCase()];
  vorm = vorm || "";
  const hoofd = vorm && vorm[0] === vorm[0].toUpperCase() && /[a-z]/i.test(vorm[0]);
  let v = vorm.toLowerCase(), det = (m[1] || "").toLowerCase();
  if (/^(mijn|uw|zijn)/.test(v)){ det = v.match(/^(mijn|uw|zijn)/)[1]; v = v.slice(det.length); }
  const naamval = v === "a" ? "a" : v === "d" ? "d" : "n";
  let uit;
  if (v === "fe") return gesl === "f" ? "e" : "";
  if (v === "p"){
    uit = TAAL === "de" ? (gesl === "f" ? "sie" : "ihn") : TAAL === "fr" ? (gesl === "f" ? "la" : "le") : "it";
  } else if (TAAL === "en"){
    uit = ({mijn:"my ", uw:"your ", zijn:"his ", een:"a "}[det] ?? (det ? "the " : "")) + woord;
  } else if (TAAL === "fr"){
    const f = gesl === "f";
    uit = ({mijn: f ? "ma " : "mon ", uw:"votre ", zijn: f ? "sa " : "son ", een: f ? "une " : "un "}[det] ?? (det ? (f ? "la " : "le ") : "")) + woord;
  } else {
    const f = gesl === "f";
    const stam = {mijn:"mein", uw:"Ihr", zijn:"sein", een:"ein"}[det];
    let lw;
    if (stam) lw = f ? (naamval === "d" ? stam + "er" : stam + "e") : naamval === "a" ? stam + "en" : naamval === "d" ? stam + "em" : stam;
    else lw = det ? (f ? (naamval === "d" ? "der" : "die") : naamval === "a" ? "den" : naamval === "d" ? "dem" : "der") : "";
    const w = (naamval !== "n" && acc) ? acc : woord;
    uit = (lw ? lw + " " : "") + w;
  }
  return hoofd ? uit[0].toUpperCase() + uit.slice(1) : uit;
}

function i18nLaad(taal){
  TAAL = T_TALEN[taal] ? taal : "nl";
  document.documentElement.lang = TAAL;
  T_EXACT.clear(); T_PAT.clear(); T_PAT_VRIJ.length = 0;
  if (TAAL === "nl") return;
  const k = T_TALEN[TAAL];
  for (const rij of I18N_DATA){
    const nl = rij[0], doel = rij[k];
    if (!doel) continue;
    if (!/\{\d\}/.test(nl)){ T_EXACT.set(nl, doel); continue; }
    const delen = nl.split(/(\{\d\})/);
    const volgorde = [];
    const bouw = groep => new RegExp("^" + delen.map(d => { const m = /^\{(\d)\}$/.exec(d); if (m){ if (groep === 0) volgorde.push(+m[1]); return groep === 0 ? "((?:(?![.!?]\\s)[\\s\\S])*?)" : "([\\s\\S]*?)"; } return d.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("") + "$");
    const p = {re: bouw(0), los: bouw(1), volgorde, doel, lengte: nl.replace(/\{\d\}/g, "").length};
    const eerste = /^\{\d\}/.test(nl) ? null : (nl.match(/^[^\s{]+/) || [""])[0];
    if (eerste){ if (!T_PAT.has(eerste)) T_PAT.set(eerste, []); T_PAT.get(eerste).push(p); }
    else T_PAT_VRIJ.push(p);
  }
  for (const l of [...T_PAT.values(), T_PAT_VRIJ]) l.sort((a, b) => b.lengte - a.lengte);
  /* notatie en kaarten in de eigen taal */
  if (typeof SK_LETTER !== "undefined") Object.assign(SK_LETTER, I18N_LETTER[TAAL]);
  window.I18N_RANG = I18N_KAART[TAAL];
  if (typeof DAGEN !== "undefined") ["zondag","maandag","dinsdag","woensdag","donderdag","vrijdag","zaterdag"].forEach((d, i) => { DAGEN[i] = I18N_WOORD[TAAL][d]; });
  if (typeof MAANDEN !== "undefined") ["januari","februari","maart","april","mei","juni","juli","augustus","september","oktober","november","december"].forEach((d, i) => { MAANDEN[i] = I18N_WOORD[TAAL][d]; });
}

function tVul(p, groepen){
  return p.doel.replace(/\{(\d)(?:\|([A-Za-z]+))?\}/g, (_, n, vorm) => {
    const idx = p.volgorde.indexOf(+n);
    const w = idx >= 0 ? groepen[idx] : "";
    return (vorm ? tStuk(w, vorm) : null) ?? tStuk(w, "") ?? t(w);
  });
}
/* De vertaling van één tekst (of de tekst zelf als er geen vertaling is) */
function t(s){
  if (TAAL === "nl" || !s) return s;
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
  const kern = m[2];
  if (!kern || !/[A-Za-zÀ-ÿ]/.test(kern)) return s;
  let uit = T_EXACT.get(kern);
  if (uit === undefined && kern.length < 400){
    const eerste = (kern.match(/^[^\s]+/) || [""])[0];
    const lijsten = [T_PAT.get(eerste) || [], T_PAT_VRIJ];
    /* streng: een waarde loopt niet over een zin heen (ruim komt pas na zin-voor-zin, verderop) */
    for (const veld of ["re"]){
      for (const lijst of lijsten){
        for (const p of lijst){
          const g = p[veld].exec(kern);
          if (g){ uit = tVul(p, g.slice(1)); break; }
        }
        if (uit !== undefined) break;
      }
      if (uit !== undefined) break;
    }
  }
  if (uit === undefined){
    const getal = /^(\d+) (.+)$/.exec(kern);
    if (getal){ const r = t(getal[2]); if (r !== getal[2]) uit = getal[1] + " " + r; }
  }
  if (uit === undefined){ const st = tStuk(kern, ""); if (st) uit = st; }
  if (uit === undefined){
    /* "loper naar b2" */
    const z = /^(koning|dame|toren|loper|paard|pion) naar ([a-h][1-8])$/.exec(kern);
    if (z) uit = tStuk(z[1], "") + {en:" to ", de:" nach ", fr:" en "}[TAAL] + z[2];
  }
  if (uit === undefined && /^[a-zà-ÿ]/.test(kern)){
    /* kleine letter aan het begin: zoek de versie met hoofdletter */
    const h = T_EXACT.get(kern[0].toUpperCase() + kern.slice(1));
    if (h) uit = h[0].toLowerCase() + h.slice(1);
  }
  if (uit === undefined && /[.!?:]\s+\S/.test(kern) && kern.length < 1200){
    /* meerdere zinnen achter elkaar: zin voor zin */
    const zinnen = kern.split(/(?<=[.!?:])\s+/);
    if (zinnen.length > 1){
      const vertaald = zinnen.map(z => t(z));
      const anders = vertaald.map((v, i) => v !== zinnen[i]);
      if (anders.every(Boolean)) uit = vertaald.join(" ");
      else if (anders.some(Boolean)) var deels = vertaald.join(" ");
    }
  }
  if (uit === undefined && kern.length < 80){
    const w = I18N_WOORD[TAAL];
    const r = kern.replace(/[A-Za-zÀ-ÿ]+/g, x => w[x.toLowerCase()] ? (x[0] === x[0].toUpperCase() ? w[x.toLowerCase()][0].toUpperCase() + w[x.toLowerCase()].slice(1) : w[x.toLowerCase()]) : x);
    if (r !== kern) uit = r;
  }
  if (uit === undefined && kern.length < 400){
    const eerste = (kern.match(/^[^\s]+/) || [""])[0];
    for (const lijst of [T_PAT.get(eerste) || [], T_PAT_VRIJ]){
      for (const p of lijst){ const g = p.los.exec(kern); if (g){ uit = tVul(p, g.slice(1)); break; } }
      if (uit !== undefined) break;
    }
  }
  if (uit === undefined && typeof deels === "string") uit = deels;
  return uit === undefined ? s : m[1] + uit + m[3];
}
/* Voor voorlezen: zin voor zin vertalen */
function tSpraak(tekst){
  if (TAAL === "nl" || !tekst) return tekst;
  const heel = t(tekst); if (heel !== tekst) return heel;
  return tekst.split(/\n+/).map(r => { const h = t(r); return h !== r ? h : r.split(/(?<=[.!?])\s+/).map(z => t(z)).join(" "); }).join("\n");
}

/* ---- Alles op het scherm vertalen, ook wat er later bij komt ---- */
const T_LAATST = new WeakMap();
function tKnoop(n){
  const v = n.nodeValue;
  if (!v || T_LAATST.get(n) === v || !/[A-Za-zÀ-ÿ]/.test(v)) return;
  const ouder = n.parentElement;
  if (ouder && ouder.closest(T_SLA_OVER)) return;
  const nieuw = t(v);
  T_LAATST.set(n, nieuw);
  if (nieuw !== v) n.nodeValue = nieuw;
}
function tAttr(el){
  for (const a of ["title", "aria-label", "placeholder", "alt"]){
    const v = el.getAttribute && el.getAttribute(a);
    if (v){ const n = t(v); if (n !== v) el.setAttribute(a, n); }
  }
}
function tBoom(root){
  if (TAAL === "nl" || !root) return;
  if (root.nodeType === 3){ tKnoop(root); return; }
  if (root.nodeType !== 1 && root.nodeType !== 11) return;
  if (root.nodeType === 1){ if (root.closest(T_SLA_OVER)) return; tAttr(root); }
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) tKnoop(n);
  if (root.querySelectorAll) root.querySelectorAll("[title],[aria-label],[placeholder],[alt]").forEach(tAttr);
}
let T_WACHTER = null;
function i18nStart(taal){
  i18nLaad(taal);
  if (T_WACHTER){ T_WACHTER.disconnect(); T_WACHTER = null; }
  if (TAAL === "nl") return;
  tBoom(document.body);
  document.title = t(document.title);
  T_WACHTER = new MutationObserver(lijst => {
    for (const m of lijst){
      if (m.type === "characterData") tKnoop(m.target);
      else if (m.type === "attributes") tAttr(m.target);
      else m.addedNodes.forEach(tBoom);
    }
  });
  T_WACHTER.observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["title", "aria-label", "placeholder", "alt"]});
}
