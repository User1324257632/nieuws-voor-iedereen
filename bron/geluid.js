/* ======================================================================
   Geluidjes. Ze worden ter plekke gemaakt met de Web Audio API,
   er zijn dus geen geluidsbestanden nodig. Zacht en kort, zodat ze
   helpen zonder te storen. Aan/uit en volume: Instellingen > Geluiden.
   ====================================================================== */
const GELUID = (() => {
  let ctx = null, meester = null, laatst = 0;
  const VOLUME = {zacht: .35, normaal: .7, luid: 1};
  const aan = () => !!(S.start && S.start.inst && S.start.inst.geluiden);

  function context(volume){
    if (!ctx){
      const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return null;
      ctx = new AC();
      const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -20; comp.ratio.value = 4;
      meester = ctx.createGain(); meester.connect(comp); comp.connect(ctx.destination);
    }
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    meester.gain.value = VOLUME[volume || (S.start && S.start.inst.geluid_volume)] || .7;
    return ctx;
  }
  /* Eén toon met een zachte aanslag die rustig uitklinkt */
  function toon(c, t0, freq, duur, sterkte, vorm, naar){
    const o = c.createOscillator(), g = c.createGain();
    o.type = vorm || "sine"; o.frequency.setValueAtTime(freq, t0);
    if (naar) o.frequency.exponentialRampToValueAtTime(naar, t0 + duur * .8);
    g.gain.setValueAtTime(.0001, t0);
    g.gain.exponentialRampToValueAtTime(sterkte, t0 + .008);
    g.gain.exponentialRampToValueAtTime(.0001, t0 + duur);
    o.connect(g); g.connect(meester); o.start(t0); o.stop(t0 + duur + .03);
  }
  /* Een belletje: grondtoon met een paar zachte boventonen */
  function bel(c, t0, freq, duur, sterkte){
    toon(c, t0, freq, duur, sterkte);
    toon(c, t0, freq * 2.01, duur * .55, sterkte * .22);
    toon(c, t0, freq * 3.03, duur * .3, sterkte * .07);
  }
  /* Een zacht "zwiep": ruis door een filter dat omhoog of omlaag schuift */
  let ruisBuf = null;
  function zwiep(c, t0, duur, sterkte, van, tot){
    if (!ruisBuf){ ruisBuf = c.createBuffer(1, c.sampleRate, c.sampleRate); const d = ruisBuf.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; }
    const s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    s.buffer = ruisBuf; f.type = "bandpass"; f.Q.value = 1.2;
    f.frequency.setValueAtTime(van, t0); f.frequency.exponentialRampToValueAtTime(tot, t0 + duur);
    g.gain.setValueAtTime(.0001, t0); g.gain.exponentialRampToValueAtTime(sterkte, t0 + duur * .35); g.gain.exponentialRampToValueAtTime(.0001, t0 + duur);
    s.connect(f); f.connect(g); g.connect(meester); s.start(t0); s.stop(t0 + duur + .05);
  }
  /* Een warm akkoord voor de welkomstrondleiding */
  function akkoord(c, t0){
    const lp = c.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 2200; lp.connect(meester);
    [261.63, 329.63, 392.0, 523.25, 659.25].forEach((f, i) => [-3, 3].forEach(cent => {
      const o = c.createOscillator(), g = c.createGain();
      o.type = i < 2 ? "triangle" : "sine"; o.frequency.value = f; o.detune.value = cent;
      g.gain.setValueAtTime(.0001, t0); g.gain.exponentialRampToValueAtTime(.035, t0 + .08 + i * .02);
      g.gain.exponentialRampToValueAtTime(.0001, t0 + 3.2);
      o.connect(g); g.connect(lp); o.start(t0); o.stop(t0 + 3.3);
    }));
  }
  const KLANKEN = {
    tik:    (c, t) => toon(c, t, 1150, .055, .06, "sine", 820),
    open:   (c, t) => { toon(c, t, 520, .12, .07, "sine", 700); toon(c, t + .05, 780, .18, .05, "sine", 920); },
    aan:    (c, t) => toon(c, t, 760, .09, .08, "triangle", 1140),
    uit:    (c, t) => toon(c, t, 760, .09, .07, "triangle", 500),
    bewaar: (c, t) => { bel(c, t, 659.25, .35, .08); bel(c, t + .09, 987.77, .55, .08); },
    weg:    (c, t) => { bel(c, t, 880, .25, .05); bel(c, t + .08, 587.33, .35, .05); },
    lade:   (c, t) => zwiep(c, t, .24, .05, 500, 1900),
    dicht:  (c, t) => zwiep(c, t, .2, .04, 1700, 500),
    veeg:   (c, t) => zwiep(c, t, .18, .03, 900, 2600),
    nieuws: (c, t) => { bel(c, t, 783.99, .4, .07); bel(c, t + .13, 1046.5, .4, .07); bel(c, t + .26, 1318.5, .8, .07); },
    fout:   (c, t) => { toon(c, t, 330, .16, .07, "triangle"); toon(c, t + .17, 262, .26, .07, "triangle"); },
    klaar:  (c, t) => [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => bel(c, t + i * .09, f, .8 - i * .05, .07)),
    welkom: (c, t) => akkoord(c, t),
  };
  /* speel("tik") of speel("klaar", {altijd:true, volume:"luid"}) */
  function speel(naam, opties){
    opties = opties || {};
    if (!opties.altijd && !aan()) return;
    const c = context(opties.volume); if (!c || !KLANKEN[naam]) return;
    laatst = performance.now();
    try { KLANKEN[naam](c, c.currentTime + .01); } catch(e){}
  }
  return {speel, recent: ms => performance.now() - laatst < (ms || 120)};
})();

/* Elke klik op een knop geeft een zacht tikje; schakelaars klinken aan/uit; een bericht openen klinkt anders */
document.addEventListener("click", e => {
  const el = e.target.closest("button, a, [data-ga], [data-lijst], [role=button], .kaart, li[tabindex]");
  if (!el || el.disabled) return;
  if (el.closest(".keuzes")) return GELUID.speel("aan");
  if (el.matches(".schakel, .tegel, .stemkies, .su-optie") && el.hasAttribute("aria-pressed"))
    return GELUID.speel(el.getAttribute("aria-pressed") === "true" ? "uit" : "aan");
  if (el.matches("[data-lijst], .kaart, .volgendkaart, #tktitel") && !e.target.closest(".pijl, .stip, [data-verwijder]")) return GELUID.speel("open");
  if (el.matches("#menuknop, #ladedicht")) return;   /* de lade maakt zelf geluid */
  GELUID.speel("tik");
}, true);
