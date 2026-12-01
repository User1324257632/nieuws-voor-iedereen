

# =====================================================================
#   Radio, televisie en live voetbal
# =====================================================================

# Radio-browser.info: een vrije, gratis lijst van radiozenders. Daaruit halen we de actuele
# streamadressen en logo's, zodat een zender blijft werken als het adres verandert.
RADIO_BROWSER = ["https://de1.api.radio-browser.info", "https://nl1.api.radio-browser.info",
                 "https://at1.api.radio-browser.info", "https://de2.api.radio-browser.info"]

ZENDER_GROEPEN = [("nieuws", "Nieuws, praat en sport"), ("hits", "Hits en popmuziek"),
                  ("vroeger", "Muziek van vroeger"), ("nl", "Nederlandstalige muziek"),
                  ("rustig", "Klassiek, jazz en rustige muziek")]
_NPO = "https://icecast.omroep.nl/"
_SWT = "https://playerservices.streamtheworld.com/api/livestream-redirect/"
RADIOZENDERS = [
    {"id": "radio1", "kort": "1", "naam": "NPO Radio 1", "sub": "Nieuws en sport, live voetbal in ‘Langs de Lijn’", "groep": "nieuws",
     "kleur": "#B3261E", "zoek": "NPO Radio 1", "url": _NPO + "radio1-bb-mp3"},
    {"id": "bnr", "kort": "BNR", "naam": "BNR Nieuwsradio", "sub": "Nieuws over economie en geld", "groep": "nieuws",
     "kleur": "#C8102E", "zoek": "BNR Nieuwsradio", "url": "https://stream.bnr.nl/bnr_mp3_128_20"},
    {"id": "radio2", "kort": "2", "naam": "NPO Radio 2", "sub": "De grootste hits en gezelligheid", "groep": "hits",
     "kleur": "#D84315", "zoek": "NPO Radio 2", "url": _NPO + "radio2-bb-mp3"},
    {"id": "3fm", "kort": "3FM", "naam": "NPO 3FM", "sub": "Pop en rock", "groep": "hits",
     "kleur": "#2E7D32", "zoek": "NPO 3FM", "url": _NPO + "3fm-bb-mp3"},
    {"id": "qmusic", "kort": "Q", "naam": "Qmusic", "sub": "Hits en vrolijke muziek", "groep": "hits",
     "kleur": "#D50000", "zoek": "Qmusic", "url": "https://icecast-qmusicnl-cdp.triple-it.nl/Qmusic_nl_live_96.mp3"},
    {"id": "538", "kort": "538", "naam": "Radio 538", "sub": "De hits van nu", "groep": "hits",
     "kleur": "#0D47A1", "zoek": "Radio 538", "url": _SWT + "RADIO538.mp3"},
    {"id": "sky", "kort": "SKY", "naam": "Sky Radio", "sub": "Non-stop muziek", "groep": "hits",
     "kleur": "#0288D1", "zoek": "Sky Radio", "url": _SWT + "SKYRADIO.mp3"},
    {"id": "radio5", "kort": "5", "naam": "NPO Radio 5", "sub": "Evergreens uit de jaren 60 en 70", "groep": "vroeger",
     "kleur": "#1565C0", "zoek": "NPO Radio 5", "url": _NPO + "radio5-bb-mp3"},
    {"id": "radio10", "kort": "10", "naam": "Radio 10", "sub": "De beste hits van vroeger", "groep": "vroeger",
     "kleur": "#C62828", "zoek": "Radio 10", "url": _SWT + "RADIO10.mp3"},
    {"id": "veronica", "kort": "V", "naam": "Radio Veronica", "sub": "Classic hits en rock", "groep": "vroeger",
     "kleur": "#EF6C00", "zoek": "Radio Veronica", "url": _SWT + "VERONICA.mp3"},
    {"id": "joe", "kort": "JOE", "naam": "Joe", "sub": "Muziek uit de jaren 80, 90 en nu", "groep": "vroeger",
     "kleur": "#0097A7", "zoek": "Joe", "url": "https://icecast-qmusicnl-cdp.triple-it.nl/JOE_nl_live_128.mp3"},
    {"id": "nostalgie", "kort": "N", "naam": "Nostalgie", "sub": "Hits uit de jaren 60, 70 en 80", "groep": "vroeger",
     "kleur": "#AD1457", "zoek": "Nostalgie", "url": ""},
    {"id": "arrow", "kort": "ARR", "naam": "Arrow Classic Rock", "sub": "Klassieke rock", "groep": "vroeger",
     "kleur": "#424242", "zoek": "Arrow Classic Rock", "url": ""},
    {"id": "100nl", "kort": "100%", "naam": "100% NL", "sub": "Alleen Nederlandstalige muziek", "groep": "nl",
     "kleur": "#F57C00", "zoek": "100% NL", "url": "https://stream.100p.nl/100pctnl.mp3"},
    {"id": "sterrennl", "kort": "NL", "naam": "NPO Sterren NL", "sub": "Nederlandse muziek van toen en nu", "groep": "nl",
     "kleur": "#F9A825", "zoek": "Sterren NL", "url": ""},
    {"id": "klassiek", "kort": "K", "naam": "NPO Klassiek", "sub": "Klassieke muziek", "groep": "rustig",
     "kleur": "#6A3D9A", "zoek": "NPO Klassiek", "url": _NPO + "radio4-bb-mp3"},
    {"id": "souljazz", "kort": "S&J", "naam": "NPO Soul & Jazz", "sub": "Soul en jazz", "groep": "rustig",
     "kleur": "#7B1FA2", "zoek": "NPO Soul & Jazz", "url": _NPO + "radio6-bb-mp3"},
    {"id": "sublime", "kort": "SUB", "naam": "Sublime", "sub": "Soul, funk en jazz", "groep": "rustig",
     "kleur": "#5D4037", "zoek": "Sublime", "url": _SWT + "SUBLIME.mp3"},
    {"id": "concertzender", "kort": "CZ", "naam": "Concertzender", "sub": "Klassiek, jazz en wereldmuziek", "groep": "rustig",
     "kleur": "#00695C", "zoek": "Concertzender", "url": ""},
]

# Televisie en sport: deze adressen openen in een eigen venster (Edge of Chrome, zonder tabbladen).
# Alleen adressen uit deze lijst kunnen worden geopend.
KIJK_ADRESSEN = {
    "npo1": ("NPO 1", "https://npo.nl/start/live/npo1"),
    "npo2": ("NPO 2", "https://npo.nl/start/live/npo2"),
    "npo3": ("NPO 3", "https://npo.nl/start/live/npo3"),
    "npolive": ("Alle zenders van NPO", "https://npo.nl/start/live"),
    "noslive": ("NOS Live", "https://nos.nl/live"),
    "nossport": ("NOS Sport", "https://nos.nl/sport"),
    "espn": ("ESPN", "https://www.espn.nl/watch/"),
    "ziggo": ("Ziggo GO", "https://www.ziggogo.tv/"),
    "viaplay": ("Viaplay", "https://viaplay.nl/"),
}

VOETBAL_COMPETITIES = [("ned.1", "Eredivisie"), ("ned.2", "Keuken Kampioen Divisie"), ("ned.cup", "KNVB Beker"),
                       ("uefa.champions", "Champions League"), ("uefa.europa", "Europa League"),
                       ("uefa.europa.conf", "Conference League"), ("uefa.nations", "Nations League"),
                       ("fifa.worldq.uefa", "WK-kwalificatie"), ("uefa.euroq", "EK-kwalificatie"),
                       ("fifa.friendly", "Oefenwedstrijd"), ("eng.1", "Premier League"), ("esp.1", "LaLiga"),
                       ("ger.1", "Bundesliga"), ("ita.1", "Serie A"), ("fra.1", "Ligue 1")]
NEDERLANDSE_COMPETITIES = {"Eredivisie", "Keuken Kampioen Divisie", "KNVB Beker"}
LANDEN_NL = {"Netherlands": "Nederland", "Germany": "Duitsland", "Belgium": "België", "England": "Engeland",
             "France": "Frankrijk", "Spain": "Spanje", "Italy": "Italië", "Poland": "Polen", "Denmark": "Denemarken",
             "Sweden": "Zweden", "Norway": "Noorwegen", "Scotland": "Schotland", "Wales": "Wales",
             "Croatia": "Kroatië", "Switzerland": "Zwitserland", "Austria": "Oostenrijk", "Turkey": "Turkije",
             "Türkiye": "Turkije", "Hungary": "Hongarije", "Czechia": "Tsjechië", "Greece": "Griekenland",
             "Ireland": "Ierland", "Republic of Ireland": "Ierland", "Iceland": "IJsland", "Finland": "Finland",
             "Romania": "Roemenië", "Serbia": "Servië", "Ukraine": "Oekraïne", "Lithuania": "Litouwen",
             "Malta": "Malta", "Gibraltar": "Gibraltar", "Bosnia-Herzegovina": "Bosnië", "Morocco": "Marokko",
             "Brazil": "Brazilië", "Argentina": "Argentinië", "United States": "Verenigde Staten", "Mexico": "Mexico",
             "Japan": "Japan", "Portugal": "Portugal"}


def radio_browser(pad, params):
    q = urllib.parse.urlencode(params)
    for server in RADIO_BROWSER:
        try:
            data, _ = haal_op(f"{server}{pad}?{q}", timeout=8, max_bytes=3_000_000)
            return json.loads(data.decode("utf-8"))
        except Exception:
            continue
    return None


def _norm(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower().replace("&", "en").replace("%", "procent"))


def zoek_stations(term, limiet=15, streng=True):
    """Zenders uit Nederland die bij de naam passen, meest beluisterd eerst."""
    lijst = radio_browser("/json/stations/search", {"name": term, "countrycode": LAND.get("radiocode", "NL"), "hidebroken": "true",
                                                    "order": "clickcount", "reverse": "true", "limit": 40}) or []
    n = _norm(term)
    goed = []
    for s in lijst:
        url = s.get("url_resolved") or s.get("url") or ""
        if not url.startswith("http") or ".m3u8" in url.lower():      # HLS speelt niet af als gewone radio
            continue
        if streng and n not in _norm(s.get("name")):
            continue
        goed.append(s)
    goed.sort(key=lambda s: (_norm(s.get("name")) != n, -int(s.get("clickcount") or 0)))
    return goed[:limiet]


def station_json(s, foto_url):
    tags = [t.strip() for t in (s.get("tags") or "").split(",") if t.strip()][:3]
    return {"id": "rb-" + (s.get("stationuuid") or secrets.token_hex(4)), "naam": (s.get("name") or "Zender").strip()[:60],
            "sub": ", ".join(tags) or (s.get("state") or "Radio"), "url": s.get("url_resolved") or s.get("url"),
            "alt": [], "logo": foto_url(s.get("favicon") or ""), "kleur": "#455A64", "groep": "gezocht"}


def open_kijkvenster(url):
    """Opent tv of sport in een eigen venster zonder tabbladen. Edge kan beveiligde video (zoals NPO) afspelen."""
    exe = vind_browser()
    if exe:
        profiel = os.path.join(data_map(), "kijkprofiel")
        try:
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profiel}", "--start-maximized",
                              "--no-first-run", "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required"],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
        except Exception:
            LOG.exception("Kijkvenster openen lukte niet")
    import webbrowser
    return webbrowser.open(url)


class MediaMixin:
    """Radiozenders (met actuele adressen), televisie en live voetbal."""

    def zenders_bijwerken(self, forceer=False):
        """Zoekt op de achtergrond de actuele streamadressen en logo's op. Wordt 3 dagen bewaard."""
        if getattr(self, "_zenders_bezig", False):
            return
        try:
            oud = json.loads(self.archief.meta("zenders") or "{}")
        except Exception:
            oud = {}
        if not forceer and oud and time.time() - oud.get("_tijd", 0) < 3 * 86400:
            self.zender_extra = oud
            return
        self.zender_extra = oud
        self._zenders_bezig = True

        def werk():
            nieuw = {"_tijd": time.time()}
            try:
                for z in RADIOZENDERS:
                    lijst = zoek_stations(z["zoek"], 4)
                    if lijst:
                        nieuw[z["id"]] = {"urls": [s.get("url_resolved") or s.get("url") for s in lijst],
                                          "logo": next((s.get("favicon") for s in lijst if s.get("favicon")), "")}
                oid = self.huidige_omroep()
                if oid:
                    lijst = zoek_stations(OMROEPEN[oid][0], 3, streng=False)
                    if lijst:
                        nieuw["regio"] = {"naam": OMROEPEN[oid][0], "omroep": oid,
                                          "urls": [s.get("url_resolved") or s.get("url") for s in lijst],
                                          "logo": next((s.get("favicon") for s in lijst if s.get("favicon")), "")}
                if len(nieuw) > 3:
                    self.zender_extra = nieuw
                    self.archief.meta("zenders", json.dumps(nieuw))
                    self.bron("radio", "Radiozenders", True, f"{len(nieuw) - 1} zenders bijgewerkt")
                else:
                    self.bron("radio", "Radiozenders", False, "Lijst met zenders niet bereikbaar, vaste adressen gebruikt")
            except Exception:
                LOG.exception("Zenders bijwerken")
            finally:
                self._zenders_bezig = False
        threading.Thread(target=werk, daemon=True).start()

    def zenderlijst(self):
        extra = getattr(self, "zender_extra", {}) or {}
        uit = []
        for z in RADIOZENDERS:
            e = extra.get(z["id"]) or {}
            urls = [u for u in e.get("urls", []) if u]
            if z["url"].startswith(_NPO) or not urls:
                alle = [z["url"]] + urls
            else:
                alle = urls + [z["url"]]
            alle = [u for i, u in enumerate(alle) if u and u not in alle[:i]]
            if not alle:
                continue
            uit.append({**{k: z[k] for k in ("id", "kort", "naam", "sub", "groep", "kleur")}, "url": alle[0], "alt": alle[1:4],
                        "logo": self.foto_url(e.get("logo") or "")})
        r = extra.get("regio")
        oid = self.huidige_omroep()
        if r and r.get("omroep") == oid and r.get("urls"):
            uit.insert(0, {"id": "regio", "naam": r["naam"] + " Radio", "sub": "Nieuws en muziek uit uw regio",
                           "groep": "regio", "kleur": "#00796B", "url": r["urls"][0], "alt": r["urls"][1:3],
                           "logo": self.foto_url(r.get("logo") or "")})
        return uit

    def api_zenders(self, q, b):
        if not getattr(self, "zender_extra", None) or (self.zender_extra.get("regio") or {}).get("omroep") not in (None, self.huidige_omroep()):
            self.zenders_bijwerken(forceer=bool(getattr(self, "zender_extra", None)))
        groepen = [{"id": "regio", "naam": "Uit uw regio"}] + [{"id": g, "naam": n} for g, n in ZENDER_GROEPEN]
        return {"zenders": self.zenderlijst(), "groepen": groepen}

    def api_radiozoek(self, q, b):
        term = (q.get("q") or "").strip()
        if len(term) < 2:
            return {"zenders": []}
        lijst = zoek_stations(term, 20, streng=False)
        if not lijst:      # ook zoeken op soort muziek, bijvoorbeeld "jazz" of "schlager"
            lijst = radio_browser("/json/stations/search", {"tag": term.lower(), "countrycode": LAND.get("radiocode", "NL"), "hidebroken": "true",
                                                            "order": "clickcount", "reverse": "true", "limit": 20}) or []
        return {"zenders": [station_json(s, self.foto_url) for s in lijst if (s.get("url_resolved") or s.get("url"))]}

    def api_kijk(self, q, b):
        sleutel = (b or {}).get("id") or q.get("id") or ""
        if sleutel not in KIJK_ADRESSEN:
            raise ValueError("Onbekende zender")
        naam, url = KIJK_ADRESSEN[sleutel]
        LOG.info("Kijken: %s", naam)
        threading.Thread(target=open_kijkvenster, args=(url,), daemon=True).start()
        return {"ok": True, "naam": naam}

    def api_voetbal(self, q, b):
        tijd, lijst, ttl = getattr(self, "voetbal_cache", (0, [], 0))
        if time.time() - tijd > ttl or q.get("vers"):
            basis = {"uefa.champions", "uefa.europa", "uefa.europa.conf", "uefa.nations", "fifa.worldq.uefa", "uefa.euroq",
                     "fifa.friendly", "eng.1", "esp.1", "ger.1", "ita.1", "fra.1", "ned.1"}
            comps = [c for c in VOETBAL_COMPETITIES if c[0] in basis or c[0] in LAND.get("voetbal_eigen", [])]
            lijst = haal_uitslagen(self.foto_url, comps, limiet=80, details=True)
            ttl = 25 if any(w["live"] for w in lijst) else 300
            self.voetbal_cache = (time.time(), lijst, ttl)
            self.bron("voetbal", "Live voetbal", True, f"{len(lijst)} wedstrijden")
        for w in lijst:
            w["nederlands"] = w["competitie"] in NEDERLANDSE_COMPETITIES or LAND.get("landnaam", "Nederland") in (w["thuis"]["naam"], w["uit"]["naam"])
        regio = next((z for z in self.zenderlijst() if z["id"] == "regio"), None)
        return {"wedstrijden": lijst, "regio_radio": regio, "bijgewerkt": datetime.now().strftime("%H:%M")}

    # ---------------------------------------------------------------- schaaklessen
    def api_training(self, q, b):
        """Welke schaaklessen al gedaan zijn."""
        try:
            klaar = json.loads(self.archief.meta("schaaktraining") or "[]")
        except Exception:
            klaar = []
        if b and b.get("les"):
            les = str(b["les"])
            if not re.fullmatch(r"[a-z]{2,20}|dag\d{8}", les):
                raise ValueError("Onbekende les")
            if les not in klaar:
                klaar.append(les)
                self.archief.meta("schaaktraining", json.dumps(klaar))
                self.log_spel("puzzel" if les.startswith("dag") else "les")
        return {"klaar": klaar}

    # ---------------------------------------------------------------- lopend spel bewaren
    def api_spelbewaar(self, q, b):
        """Een lopend spel bewaren, zodat u na het afsluiten verder kunt spelen."""
        soort = str((b or {}).get("soort") or q.get("soort") or "")
        if soort not in ("schaken", "dammen", "patience", "woordspel"):
            raise ValueError("Onbekend spel")
        sleutel = "spel_" + soort
        if b is not None and "spel" in b:
            spel = b.get("spel")
            tekst = json.dumps(spel) if spel else ""
            if len(tekst) > 3_000_000:
                raise ValueError("Spel te groot")
            self.archief.meta(sleutel, tekst)
            self.laatst_gespeeld = time.time()
            return {"ok": True}
        try:
            return {"spel": json.loads(self.archief.meta(sleutel) or "null")}
        except Exception:
            return {"spel": None}

    # ---------------------------------------------------------------- woordspel
    def api_woorden(self, q, b):
        """De woordenlijst voor het woordspel (eenmalig per spel opgehaald en in het geheugen bewaard)."""
        taal = q.get("taal", "nl")
        if taal not in ("nl", "en", "de", "fr"):
            raise ValueError("Onbekende taal")
        cache = getattr(self, "woorden_cache", None) or {}
        if taal not in cache:
            cache[taal] = {"woorden": woordenlijst(taal), "basis": woordenlijst(taal, "basis")}
            self.woorden_cache = cache
        return cache[taal]

    # ---------------------------------------------------------------- spelresultaten
    def api_spelstats(self, q, b):
        """Houdt per spelsoort, sterkte en klok bij hoe vaak er gewonnen en verloren is (voor advies)."""
        try:
            stats = json.loads(self.archief.meta("spelstats") or "{}")
        except Exception:
            stats = {}
        if b and b.get("sleutel"):
            sleutel, uitslag = str(b["sleutel"]), b.get("uitslag")
            if not re.fullmatch(r"(schaken|dammen|woordspel)\|(10|[1-9]|makkelijk|gemiddeld|moeilijk)\|(0|1|5|10|15|20)", sleutel) or uitslag not in ("w", "v", "r"):
                raise ValueError("Onbekende uitslag")
            r = stats.setdefault(sleutel, {"gespeeld": 0, "gewonnen": 0, "verloren": 0, "remise": 0, "reeks": 0})
            r["gespeeld"] += 1
            if uitslag == "w":
                r["gewonnen"] += 1
                r["reeks"] = r["reeks"] + 1 if r["reeks"] > 0 else 1
            elif uitslag == "v":
                r["verloren"] += 1
                r["reeks"] = r["reeks"] - 1 if r["reeks"] < 0 else -1
            else:
                r["remise"] += 1
                r["reeks"] = 0
            self.archief.meta("spelstats", json.dumps(stats))
            self.log_spel(sleutel.split("|")[0], uitslag)
            return {"stats": stats, "record": r}
        return {"stats": stats}

    # ---------------------------------------------------------------- één wedstrijd
    def api_wedstrijd(self, q, b):
        """Alles over één wedstrijd: doelpunten, kaarten, wissels, opstelling en statistieken."""
        code, wid = q.get("code", ""), q.get("id", "")
        if not re.fullmatch(r"[a-z0-9.]{3,24}", code) or not re.fullmatch(r"\d{3,12}", wid):
            raise ValueError("Onbekende wedstrijd")
        cache = getattr(self, "wedstrijd_cache", {})
        self.wedstrijd_cache = cache
        oud = cache.get(wid)
        if oud and time.time() - oud[0] < oud[2] and not q.get("vers"):
            return oud[1]
        data, _ = haal_op(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/summary?event={wid}",
                          timeout=10, max_bytes=8_000_000)
        uit = wedstrijd_json(json.loads(data.decode("utf-8")), self.foto_url, code)
        cache[wid] = (time.time(), uit, 25 if uit["live"] else 600)
        if len(cache) > 40:
            for k in sorted(cache, key=lambda k: cache[k][0])[:10]:
                cache.pop(k, None)
        return uit


STAT_NAMEN = [("possessionPct", "Balbezit", True), ("totalShots", "Schoten", False), ("shotsOnTarget", "Schoten op doel", False),
              ("wonCorners", "Hoekschoppen", False), ("foulsCommitted", "Overtredingen", False), ("offsides", "Buitenspel", False),
              ("yellowCards", "Gele kaarten", False), ("redCards", "Rode kaarten", False), ("saves", "Reddingen", False),
              ("totalPasses", "Passes", False), ("totalTackles", "Tackles", False)]
# Linies op het veld: 0 keeper, 1 verdediging, 2 verdedigend middenveld, 3 middenveld, 4 aanvallend middenveld, 5 aanval.
# De volgorde telt: "DM" moet eerder herkend worden dan "D".
POSITIE_LINIE = [("G", 0), ("DM", 2), ("AM", 4), ("CM", 3), ("LM", 3), ("RM", 3), ("M", 3),
                 ("CD", 1), ("CB", 1), ("LB", 1), ("RB", 1), ("LWB", 1), ("RWB", 1), ("WB", 1), ("SW", 1), ("D", 1),
                 ("CF", 5), ("ST", 5), ("LW", 5), ("RW", 5), ("F", 5), ("W", 5), ("S", 5)]


def _linie(afk):
    afk = (afk or "").upper()
    if afk.startswith("G"):
        return 0
    for sleutel, linie in POSITIE_LINIE:
        if afk.startswith(sleutel):
            return linie
    return 3


def _soort_gebeurtenis(typ, tekst):
    t, x = (typ.get("type") or "").lower(), (typ.get("text") or "").lower()
    if "own" in t or "own goal" in x:
        return "eigen"
    if ("penalty" in t or "penalty" in x) and ("scored" in t or "scored" in x):
        return "pen"
    if ("penalty" in t or "penalty" in x) and ("missed" in t or "saved" in t or "missed" in x or "saved" in x):
        return "penmis"
    if t.startswith("goal") or x.startswith("goal"):
        return "goal"
    if "yellow-red" in t or "second yellow" in x:
        return "tweedegeel"
    if "yellow" in t:
        return "geel"
    if "red" in t:
        return "rood"
    if "substitution" in t:
        return "wissel"
    if t == "halftime":
        return "rust"
    if t in ("end-regular-time", "full-time", "end-of-game", "end-game"):
        return "einde"
    if t == "kickoff":
        return "aftrap"
    if "var" in t:
        return "var"
    return None


def wedstrijd_json(d, foto_url, code):
    comp = ((d.get("header") or {}).get("competitions") or [{}])[0]
    st = (comp.get("status") or {}).get("type") or {}
    staat = st.get("state", "pre")
    teams = sorted(comp.get("competitors") or [], key=lambda c: c.get("homeAway") != "home")
    kant_van, ploegen = {}, {}
    for c, kant in zip(teams, ("thuis", "uit")):
        t = c.get("team") or {}
        kant_van[str(t.get("id", ""))] = kant
        naam = t.get("shortDisplayName") or t.get("displayName") or "?"
        logo = (t.get("logos") or [{}])[0].get("href") or t.get("logo") or ""
        ploegen[kant] = {"naam": LANDEN_NL.get(naam, naam), "logo": foto_url(logo), "score": str(c.get("score", "")) if staat != "pre" else "",
                         "kleur": "#" + (t.get("color") or "455A64"), "kleur2": "#" + (t.get("alternateColor") or "FFFFFF"),
                         "formatie": "", "spelers": []}
    # gebeurtenissen
    gebeurt = []
    for e in d.get("keyEvents") or []:
        soort = _soort_gebeurtenis(e.get("type") or {}, e.get("text") or "")
        if not soort:
            continue
        deel = [((p.get("athlete") or {}).get("displayName") or "") for p in e.get("participants") or []]
        tekst = e.get("text") or ""
        speler, extra = (deel[0] if deel else ""), (deel[1] if len(deel) > 1 else "")
        if soort == "wissel":
            m = re.search(r"\.\s*([^.]+?) replaces ([^.]+?)(?:\s+because|\.|$)", tekst)
            if m:
                speler, extra = m.group(1).strip(), m.group(2).strip()
        gebeurt.append({"minuut": ((e.get("clock") or {}).get("displayValue") or "").strip(), "soort": soort,
                        "kant": kant_van.get(str((e.get("team") or {}).get("id", ""))), "speler": speler, "extra": extra})
    # opstellingen
    for r in d.get("rosters") or []:
        kant = kant_van.get(str((r.get("team") or {}).get("id", ""))) or ("thuis" if r.get("homeAway") == "home" else "uit")
        if kant not in ploegen:
            continue
        ploegen[kant]["formatie"] = r.get("formation") or ""
        for s in r.get("roster") or []:
            a = s.get("athlete") or {}
            spel = s.get("plays") or []
            pos = (s.get("position") or {}).get("abbreviation") or ""
            ploegen[kant]["spelers"].append({
                "nr": str(s.get("jersey") or ""), "naam": a.get("displayName") or "", "kort": a.get("shortName") or a.get("displayName") or "",
                "pos": pos, "linie": _linie(pos), "plek": int(s.get("formationPlace") or 99) if str(s.get("formationPlace") or "").isdigit() else 99,
                "basis": bool(s.get("starter")), "erin": bool(s.get("subbedIn")), "eruit": bool(s.get("subbedOut")),
                "goals": sum(1 for p in spel if p.get("scoringPlay") and not p.get("ownGoal")),
                "geel": any(p.get("yellowCard") for p in spel), "rood": any(p.get("redCard") for p in spel)})
    # statistieken
    stats = []
    bt = {kant_van.get(str((t.get("team") or {}).get("id", ""))): {s.get("name"): s.get("displayValue") for s in t.get("statistics") or []}
          for t in (d.get("boxscore") or {}).get("teams") or []}
    if bt.get("thuis") and bt.get("uit"):
        for sleutel, naam, procent in STAT_NAMEN:
            a, b = bt["thuis"].get(sleutel), bt["uit"].get(sleutel)
            if a in (None, "") or b in (None, ""):
                continue
            try:
                fa, fb = float(a), float(b)
            except ValueError:
                continue
            stats.append({"naam": naam, "thuis": f"{round(fa)}%" if procent else a, "uit": f"{round(fb)}%" if procent else b, "a": fa, "b": fb})
    info = d.get("gameInfo") or {}
    venue = info.get("venue") or {}
    detail = st.get("shortDetail") or ""
    if staat == "in":
        status = STATUS_NL.get(detail, detail or "Bezig")
    elif staat == "post":
        status = STATUS_NL.get(detail, "Afgelopen")
    else:
        dt = lees_datum(comp.get("date"))
        status = f"{dt:%H:%M}" if dt else "Nog niet begonnen"
    naam_comp = next((n for c, n in VOETBAL_COMPETITIES if c == code), "")
    return {"thuis": ploegen.get("thuis"), "uit": ploegen.get("uit"), "gebeurtenissen": gebeurt, "stats": stats,
            "status": status, "live": staat == "in", "staat": staat, "competitie": naam_comp,
            "stadion": venue.get("fullName") or "", "plaats": (venue.get("address") or {}).get("city") or "",
            "toeschouwers": info.get("attendance") or 0, "bijgewerkt": datetime.now().strftime("%H:%M")}
