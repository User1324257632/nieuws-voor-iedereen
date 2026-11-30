const LOGO = `__LOGO__`;
/* ---------------- Eigen icoontjes ---------------- */
const IC = {
  menu:'<path d="M4 7h16M4 12h16M4 17h16"/>',
  zoek:'<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  instellingen:'<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
  home:'<path d="M3.5 10.5L12 4l8.5 6.5V20a1 1 0 0 1-1 1H15v-6H9v6H4.5a1 1 0 0 1-1-1z"/>',
  pin:'<path d="M12 21s-7-6.1-7-11.3A7 7 0 0 1 19 9.7C19 14.9 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
  weer:'<circle cx="8.5" cy="8.5" r="3"/><path d="M8.5 2.6v1.1M2.6 8.5h1.1M4.3 4.3l.8.8M12.7 4.3l-.8.8"/><path d="M9 20h8.5a3.5 3.5 0 0 0 .3-7 5 5 0 0 0-9.5.7A3.2 3.2 0 0 0 9 20z"/>',
  bladwijzer:'<path d="M6.5 3.5h11v17l-5.5-4-5.5 4z"/>',
  bladwijzervol:'<path d="M6.5 3.5h11v17l-5.5-4-5.5 4z" fill="currentColor"/>',
  hart:'<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.3a4.3 4.3 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z"/>',
  hartvol:'<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.3a4.3 4.3 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20z" fill="currentColor"/>',
  klok:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  luid:'<path d="M4 9.5v5h3.5l5 4v-13l-5 4z"/><path d="M16 9a4 4 0 0 1 0 6M18.6 6.4a7.6 7.6 0 0 1 0 11.2"/>',
  stop:'<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor"/>',
  terug:'<path d="M19 12H5M11 6l-6 6 6 6"/>',
  verder:'<path d="M9 5l7 7-7 7"/>',
  vorig:'<path d="M15 5l-7 7 7 7"/>',
  boven:'<path d="M5 15l7-7 7 7"/>',
  vernieuw:'<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4v4.5H15"/>',
  contrast:'<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
  hulp:'<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6"/><circle cx="12" cy="16.8" r=".7" fill="currentColor"/>',
  wind:'<path d="M3 8.5h10.5a2.5 2.5 0 1 0-2.5-2.5M3 12.5h15a2.5 2.5 0 1 1-2.5 2.5M3 16.5h7"/>',
  druppel:'<path d="M12 3.5s5.5 6 5.5 10a5.5 5.5 0 0 1-11 0c0-4 5.5-10 5.5-10z"/>',
  thermo:'<path d="M10 14.5V5a2 2 0 0 1 4 0v9.5a4 4 0 1 1-4 0z"/><path d="M12 9.5v6.5"/>',
  zonop:'<path d="M5.5 18a6.5 6.5 0 0 1 13 0M3 21h18M12 3.5v5M9.5 6L12 3.5 14.5 6M4.6 11.6l1.4 1.4M19.4 11.6L18 13"/>',
  zononder:'<path d="M5.5 18a6.5 6.5 0 0 1 13 0M3 21h18M12 3.5v5M9.5 6L12 8.5 14.5 6M4.6 11.6l1.4 1.4M19.4 11.6L18 13"/>',
  vink:'<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  kruis:'<path d="M6 6l12 12M18 6L6 18"/>',
  plus:'<circle cx="12" cy="12" r="8.5"/><path d="M12 8v8M8 12h8"/>',
  min:'<circle cx="12" cy="12" r="8.5"/><path d="M8 12h8"/>',
  bal:'<circle cx="12" cy="12" r="8.5"/><path d="M12 8.3l3.1 2.3-1.2 3.7h-3.8l-1.2-3.7zM12 8.3V3.6M15.1 10.6l4.4-1.4M13.9 14.3l2.7 3.7M10.1 14.3l-2.7 3.7M8.9 10.6L4.5 9.2"/>',
  tekst:'<path d="M4 19l5-14 5 14M5.8 14h6.4M16 19v-6M13 16h6"/>',
  krant:'<path d="M5 4.5h11.5v15H6.5A1.5 1.5 0 0 1 5 18z"/><path d="M16.5 8.5H19v9.5a1.5 1.5 0 0 1-3 0M8 8h5.5M8 11.5h5.5M8 15h3.5"/>',
  zorg:'<rect x="3.5" y="3.5" width="17" height="17" rx="4.5"/><path d="M12 8v8M8 12h8"/>',
  geld:'<circle cx="12" cy="12" r="8.5"/><path d="M15.3 8.6a4.4 4.4 0 1 0 0 6.8M7.3 10.6h6M7.3 13.4h6"/>',
  kroon:'<path d="M4.5 17L3.5 8l4.8 3.8L12 5.5l3.7 6.3L20.5 8l-1 9z"/><path d="M5 20.5h14"/>',
  fiets:'<circle cx="6" cy="16" r="3.5"/><circle cx="18" cy="16" r="3.5"/><path d="M6 16l3.5-7h6L18 16M9.5 9l3 7H6M14 5.5h2.5l-1 3.5"/>',
  trein:'<rect x="6" y="3.5" width="12" height="13" rx="3"/><path d="M6 10.5h12M9 20.5l1.5-3.5M15 20.5l-1.5-3.5"/><circle cx="9.5" cy="13.7" r=".9" fill="currentColor"/><circle cx="14.5" cy="13.7" r=".9" fill="currentColor"/>',
  gebouw:'<path d="M3 20.5h18M5.5 20.5v-9M9.8 20.5v-9M14.2 20.5v-9M18.5 20.5v-9M3 10l9-6 9 6z"/>',
  schild:'<path d="M12 3.5l7.5 3v5.5c0 4.6-3.2 7.6-7.5 8.5-4.3-.9-7.5-3.9-7.5-8.5V6.5z"/><path d="M8.8 12.2l2.2 2.2 4.2-4.4"/>',
  tv:'<rect x="3.5" y="6.5" width="17" height="12" rx="2"/><path d="M8.5 3.5l3.5 3 3.5-3M8 21h8"/>',
  blad:'<path d="M5 19c0-8.5 5.8-14 15-14 0 9.2-5.5 15-14 15z"/><path d="M5 19l8.5-8.5"/>',
  kolf:'<path d="M9.5 3.5h5M10.5 3.5V9L5.3 18a1.8 1.8 0 0 0 1.6 2.6h10.2a1.8 1.8 0 0 0 1.6-2.6L13.5 9V3.5M7.5 15h9"/>',
  teletekst:'<rect x="3" y="5" width="18" height="13" rx="2"/><path d="M7 9h4M9 9v6M13 9h4M15 9v6M8.5 21h7"/>',
  radio:'<rect x="3" y="8.5" width="18" height="12" rx="2.5"/><path d="M7 8.5l9.5-5"/><circle cx="15.5" cy="14.5" r="3"/><path d="M6.5 12.5h3M6.5 16h3"/>',
  puzzel:'<path d="M10 4.5a2 2 0 0 1 4 0V6h3.5a1 1 0 0 1 1 1v3.5H17a2 2 0 0 0 0 4h1.5V18a1 1 0 0 1-1 1H14v-1.5a2 2 0 0 0-4 0V19H6.5a1 1 0 0 1-1-1v-3.5H7a2 2 0 0 0 0-4H5.5V7a1 1 0 0 1 1-1H10z"/>',
  auto:'<path d="M5 16.5v2M19 16.5v2M4 16.5h16v-4l-2-5.5H6l-2 5.5z"/><path d="M4 12.5h16"/><circle cx="7.5" cy="14.5" r=".9" fill="currentColor"/><circle cx="16.5" cy="14.5" r=".9" fill="currentColor"/>',
  mail:'<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="M3.5 7l8.5 6 8.5-6"/>',
  bel:'<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 21h4"/>',
  play:'<path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/>',
  pauze:'<rect x="6.5" y="5.5" width="3.8" height="13" rx="1" fill="currentColor"/><rect x="13.7" y="5.5" width="3.8" height="13" rx="1" fill="currentColor"/>',
  volgende:'<path d="M6 5.5v13l9-6.5z" fill="currentColor"/><path d="M18 5.5v13"/>',
  vorige:'<path d="M18 5.5v13l-9-6.5z" fill="currentColor"/><path d="M6 5.5v13"/>',
  download:'<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>',
  reset:'<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3M4.5 4v4.5H9"/>',
  waarschuwing:'<path d="M12 4L2.8 19.5h18.4z"/><path d="M12 10v4.5"/><circle cx="12" cy="17" r=".8" fill="currentColor"/>',
  deel:'<circle cx="17.5" cy="6" r="2.5"/><circle cx="6.5" cy="12" r="2.5"/><circle cx="17.5" cy="18" r="2.5"/><path d="M8.7 10.8l6.6-3.6M8.7 13.2l6.6 3.6"/>',
  raster:'<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M9.3 4v16M14.7 4v16M4 9.3h16M4 14.7h16"/>',
  letters:'<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M7 15.5l2.5-7 2.5 7M7.8 13.3h3.4M14.5 8.5v7h3"/>',
  wereld:'<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c-2.6 2.4-3.8 5.2-3.8 8.5s1.2 6.1 3.8 8.5c2.6-2.4 3.8-5.2 3.8-8.5S14.6 5.9 12 3.5z"/>',
  vergroot:'<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  verklein:'<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>',
  zon:'<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/>',
  maan:'<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
  half:'<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
  ster:'<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
  kaarten:'<rect x="3.5" y="6" width="11" height="15" rx="1.6" transform="rotate(-10 9 13.5)"/><rect x="9.5" y="3" width="11" height="15" rx="1.6"/><path d="M15 8.2c-.9-1.2-2.8-.4-2.3 1 .4 1.1 2.3 2.4 2.3 2.4s1.9-1.3 2.3-2.4c.5-1.4-1.4-2.2-2.3-1z"/>',
  boek:'<path d="M12 6.5C10.3 5.2 7.8 4.5 4 4.5v13c3.8 0 6.3.7 8 2 1.7-1.3 4.2-2 8-2v-13c-3.8 0-6.3.7-8 2z"/><path d="M12 6.5v13"/>',
  lamp:'<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.4 1.1 2.2h5c0-.8.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
  schaak:'<path d="M12 2.5v3M10.5 4h3"/><path d="M9 21h6M7.5 18h9l-1.2-5.2c1.4-.9 1.9-2.4 1.2-3.5-.9-1.5-3-1.2-4.5.4-1.5-1.6-3.6-1.9-4.5-.4-.7 1.1-.2 2.6 1.2 3.5z"/>',
  dam:'<ellipse cx="12" cy="9.5" rx="8" ry="3.5"/><path d="M4 9.5v5c0 1.9 3.6 3.5 8 3.5s8-1.6 8-3.5v-5"/><path d="M4 12c0 1.9 3.6 3.5 8 3.5s8-1.6 8-3.5"/>',
  dobbel:'<rect x="3.5" y="3.5" width="17" height="17" rx="3.5"/><circle cx="8.5" cy="8.5" r="1.3" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="15.5" cy="8.5" r="1.3" fill="currentColor"/><circle cx="8.5" cy="15.5" r="1.3" fill="currentColor"/>',
  chat:'<path d="M5 18.5V6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v7a2.5 2.5 0 0 1-2.5 2.5H8.5z"/><path d="M9 9h6M9 12h4"/>',
  aanuit:'<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
  noot:'<path d="M9 18V5.5l11-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
};
function ic(naam, cls){
  return `<svg class="ic ${cls || ""}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[naam] || ""}</svg>`;
}
const INTERESSE_STIJL = {
  zorg:["zorg","#D64550"], geld:["geld","#2E7D32"], koningshuis:["kroon","#C27400"], voetbal:["bal","#1F7A3A"],
  sport:["fiets","#D84315"], weer:["weer","#1E88E5"], verkeer:["trein","#5E35B1"], politiek:["gebouw","#6A3D9A"],
  wonen:["home","#8D6E63"], misdaad:["schild","#455A64"], cultuur:["tv","#AD1457"], natuur:["blad","#3E8E41"],
  wetenschap:["kolf","#00838F"], wereld:["wereld","#1565C0"],
};

/* Weer-icoontjes in kleur, getekend op een vlak van 64 bij 64 */
function weerIcoon(code, dag, cls){
  code = +code || 0; if (dag === undefined) dag = true;
  const zon = (x, y, r) => {
    let s = `<circle cx="${x}" cy="${y}" r="${r}" fill="#FFC531"/>`;
    for (let a = 0; a < 360; a += 45){ const t = a * Math.PI / 180;
      s += `<line x1="${(x + Math.cos(t) * (r + 4)).toFixed(1)}" y1="${(y + Math.sin(t) * (r + 4)).toFixed(1)}" x2="${(x + Math.cos(t) * (r + 8.5)).toFixed(1)}" y2="${(y + Math.sin(t) * (r + 8.5)).toFixed(1)}" stroke="#FFC531" stroke-width="3.6" stroke-linecap="round"/>`; }
    return s;
  };
  const maan = (x, y, r) => `<path d="M${x + r * .25} ${y - r * .97} A${r} ${r} 0 1 0 ${x + r * .97} ${y + r * .25} A${r * .78} ${r * .78} 0 0 1 ${x + r * .25} ${y - r * .97}z" fill="#F4D86B"/>`;
  const wolk = (dx, dy, s, kleur, rand) => `<path transform="translate(${dx} ${dy}) scale(${s})" d="M17 50h29a9.5 9.5 0 0 0 .6-19A13.5 13.5 0 0 0 21 28.2 11 11 0 0 0 17 50z" fill="${kleur}" stroke="${rand || "#8796A8"}" stroke-width="2.2" stroke-linejoin="round"/>`;
  const regen = (n, y) => { let s = ""; for (let i = 0; i < n; i++){ const x = 22 + i * (n > 3 ? 7 : 9.5); s += `<line x1="${x}" y1="${y}" x2="${x - 3}" y2="${y + 8}" stroke="#3D8BFD" stroke-width="3.6" stroke-linecap="round"/>`; } return s; };
  const motregen = y => [20, 30, 40].map((x, i) => `<circle cx="${x + (i % 2) * 2}" cy="${y + (i % 2) * 5}" r="2.4" fill="#3D8BFD"/>`).join("");
  const sneeuw = y => [21, 32, 43].map((x, i) => { const yy = y + (i % 2) * 5;
    return `<g stroke="#6FB2FF" stroke-width="2.4" stroke-linecap="round"><line x1="${x - 3.5}" y1="${yy}" x2="${x + 3.5}" y2="${yy}"/><line x1="${x - 1.8}" y1="${yy - 3}" x2="${x + 1.8}" y2="${yy + 3}"/><line x1="${x + 1.8}" y1="${yy - 3}" x2="${x - 1.8}" y2="${yy + 3}"/></g>`; }).join("");
  const bliksem = `<path d="M33 41l-8 11h6.5l-4 10 12-13.5h-6.5l4-7.5z" fill="#FFC531" stroke="#D99A00" stroke-width="1.6" stroke-linejoin="round"/>`;
  const licht = "#E9EEF4", donker = "#B9C3CF", storm = "#8F9BAA";
  let s;
  if (code === 0) s = dag ? zon(32, 32, 12) : maan(32, 32, 17);
  else if (code === 1) s = (dag ? zon(27, 27, 11) : maan(28, 26, 14)) + wolk(16, 10, .72, licht);
  else if (code === 2) s = (dag ? zon(22, 22, 9.5) : maan(22, 21, 12)) + wolk(4, 4, .92, licht);
  else if (code === 3) s = wolk(10, -6, .8, donker) + wolk(0, 4, .95, licht);
  else if (code === 45 || code === 48) s = wolk(4, -8, .9, licht) + [46, 53, 60].map((y, i) => `<line x1="${12 + i * 3}" y1="${y}" x2="${52 - i * 2}" y2="${y}" stroke="#9AA7B6" stroke-width="3.6" stroke-linecap="round"/>`).join("");
  else if (code >= 51 && code <= 57) s = wolk(2, -10, .95, licht) + motregen(48);
  else if (code >= 61 && code <= 67) s = wolk(2, -11, .95, donker) + regen(code >= 65 ? 4 : 3, 46);
  else if (code >= 80 && code <= 82) s = (dag ? zon(20, 17, 8.5) : maan(20, 16, 10)) + wolk(6, -6, .88, licht) + regen(code === 82 ? 4 : 3, 47);
  else if ((code >= 71 && code <= 77) || code === 85 || code === 86) s = wolk(2, -10, .95, licht) + sneeuw(50);
  else if (code >= 95) s = wolk(2, -11, .95, storm, "#6B7786") + bliksem;
  else s = wolk(0, 0, .95, licht);
  return `<svg class="wic ${cls || ""}" viewBox="0 0 64 64" aria-hidden="true">${s}</svg>`;
}
