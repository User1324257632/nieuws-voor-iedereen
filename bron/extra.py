
# ==========================================================================
# Extra's: Teletekst, weerwaarschuwingen, meldingen, delen, updates
# ==========================================================================

# Zet hier het adres van een klein JSON-bestand om automatische updates aan te zetten, bijvoorbeeld:
# {"versie": "5.1", "url": "https://.../NieuwsVoorIedereen-setup.exe", "notities": "Nieuwe puzzels"}
# Leeg laten = geen update-controle.
UPDATE_URL = ""

# Of makkelijker: zet de app op GitHub en vul hier "gebruikersnaam/projectnaam" in, bijvoorbeeld
# UPDATE_GITHUB = "jansen/nieuws-voor-iedereen". De app kijkt dan bij de nieuwste 'Release' op GitHub.
# Zie GITHUB.txt voor de uitleg stap voor stap.
UPDATE_GITHUB = "User1324257632/nieuws-voor-iedereen"


def _github_release(repo):
    """Haalt de nieuwste release van GitHub op en zet die om naar hetzelfde formaat als UPDATE_URL."""
    # ook een volledige link is goed, bijvoorbeeld https://github.com/naam/project of …/project.git
    repo = re.sub(r"^\s*(https?://)?(www\.)?github\.com/", "", str(repo).strip(), flags=re.I)
    repo = re.sub(r"(\.git)?/*$", "", repo)
    repo = "/".join(repo.split("/")[:2])
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo):
        raise ValueError("Ongeldige GitHub-naam")
    koppen = {"Accept": "application/vnd.github+json", "Cache-Control": "no-cache", "Pragma": "no-cache"}
    rel = None
    try:
        # alle releases ophalen en zelf de hoogste versie kiezen (GitHub bewaart 'latest' soms nog even)
        data, _ = haal_op(f"https://api.github.com/repos/{repo}/releases?per_page=30&nocache={int(time.time())}",
                          timeout=10, extra_koppen=koppen)
        lijst = [r for r in json.loads(data.decode("utf-8")) if isinstance(r, dict) and not r.get("draft") and not r.get("prerelease")
                 and re.search(r"\d", str(r.get("tag_name", "")))]
        if lijst:
            rel = max(lijst, key=lambda r: versie_tuple(str(r.get("tag_name", "")).lstrip("vV")))
    except Exception:
        LOG.warning("Lijst met releases ophalen lukte niet, ik probeer 'latest'")
    if rel is None:
        data, _ = haal_op(f"https://api.github.com/repos/{repo}/releases/latest?nocache={int(time.time())}", timeout=10, extra_koppen=koppen)
        rel = json.loads(data.decode("utf-8"))
    bestanden = rel.get("assets") or []
    # Alleen een installatieprogramma (…setup.exe) wordt vanzelf geïnstalleerd; anders gaat de downloadpagina open.
    exe = next((a for a in bestanden if str(a.get("name", "")).lower().endswith("setup.exe")), None)
    return {"versie": str(rel.get("tag_name", "")).lstrip("vV").strip(),
            "url": exe.get("browser_download_url", "") if exe else "",
            "pagina": rel.get("html_url", ""),
            "notities": str(rel.get("body") or rel.get("name") or "")}



class _TeletekstSchoon(HTMLParser):
    """Laat van een Teletekst-pagina alleen gekleurde tekst en paginalinks over."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.uit = []
        self.open = []

    @staticmethod
    def _klassen(attrs):
        k = dict(attrs).get("class") or ""
        return " ".join(c for c in k.split() if re.fullmatch(r"[a-z\-]{1,20}", c))

    def handle_starttag(self, tag, attrs):
        if tag == "span":
            self.uit.append(f'<span class="{self._klassen(attrs)}">')
            self.open.append("span")
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            m = re.fullmatch(r"#?(\d{3}(?:-\d{1,2})?)", href.strip())
            if m:
                self.uit.append(f'<a class="{self._klassen(attrs)}" data-tt="{m.group(1)}">')
            else:
                self.uit.append(f'<a class="{self._klassen(attrs)}">')
            self.open.append("a")

    def handle_endtag(self, tag):
        if tag in ("span", "a") and tag in self.open:
            while self.open:
                t = self.open.pop()
                self.uit.append(f"</{t}>")
                if t == tag:
                    break

    def handle_data(self, data):
        self.uit.append(htmlmod.escape(data, quote=False))

    def resultaat(self):
        while self.open:
            self.uit.append(f"</{self.open.pop()}>")
        return "".join(self.uit)


def haal_teletekst(pagina):
    if not re.fullmatch(r"\d{3}(-\d{1,2})?", pagina or ""):
        raise ValueError("Ongeldig paginanummer")
    data, _ = haal_op(f"https://teletekst-data.nos.nl/json/{pagina}", timeout=10)
    j = json.loads(data.decode("utf-8"))
    p = _TeletekstSchoon()
    p.feed(j.get("content") or "")
    p.close()
    snel = [{"titel": str(x.get("title", ""))[:30], "pagina": str(x.get("page", ""))}
            for x in (j.get("fastTextLinks") or []) if re.fullmatch(r"\d{3}", str(x.get("page", "")))]
    nr = lambda x: x if re.fullmatch(r"\d{3}(-\d{1,2})?", str(x or "")) else ""
    return {"pagina": pagina, "vorige": nr(j.get("prevPage")), "volgende": nr(j.get("nextPage")),
            "vorigesub": nr(j.get("prevSubPage")), "volgendesub": nr(j.get("nextSubPage")),
            "snel": snel[:4], "inhoud": p.resultaat()}


# ---------------- Weerwaarschuwingen (MeteoAlarm / KNMI) ----------------

WAARSCHUWING_SOORT = {
    "wind": "harde wind", "thunderstorm": "onweer", "thunderstorms": "onweer", "rain": "veel regen",
    "snowice": "sneeuw en gladheid", "snow": "sneeuw", "ice": "gladheid", "fog": "dichte mist",
    "hightemperature": "hitte", "lowtemperature": "strenge kou", "coastalevent": "hoog water aan de kust",
    "flooding": "overstromingen", "rainflood": "wateroverlast", "forestfire": "natuurbrandgevaar",
}
GEBIED_NL = {
    "northholland": "Noord-Holland", "southholland": "Zuid-Holland", "northbrabant": "Noord-Brabant",
    "friesland": "Friesland", "fryslan": "Friesland", "groningen": "Groningen", "drenthe": "Drenthe",
    "overijssel": "Overijssel", "flevoland": "Flevoland", "gelderland": "Gelderland", "utrecht": "Utrecht",
    "zeeland": "Zeeland", "limburg": "Limburg", "flushing": "Vlissingen", "ijsselmeerarea": "IJsselmeergebied",
    "waddenislands": "Waddeneilanden", "waddensea": "Waddenzee",
}
NIVEAU = {"geel": 1, "oranje": 2, "rood": 3}

# Weerwaarschuwingen in de taal van de app (ook voor de meldingen van Windows, die de vertaler in het scherm niet ziet)
WSCH_TAAL = {
    "nl": {"niveau": {"geel": "Code geel", "oranje": "Code oranje", "rood": "Code rood"},
           "in": "{s} in {g}", "vanaf": ", vanaf {t}", "tot": ", tot {t}", "vandaag": "vandaag", "morgen": "morgen",
           "dagen": ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"], "soort": {}},
    "en": {"niveau": {"geel": "Code yellow", "oranje": "Code orange", "rood": "Code red"},
           "in": "{s} in {g}", "vanaf": ", from {t}", "tot": ", until {t}", "vandaag": "today", "morgen": "tomorrow",
           "dagen": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
           "soort": {"wind": "strong wind", "thunderstorm": "thunderstorms", "thunderstorms": "thunderstorms", "rain": "heavy rain",
                     "snowice": "snow and ice", "snow": "snow", "ice": "ice", "fog": "dense fog", "hightemperature": "heat",
                     "lowtemperature": "severe cold", "coastalevent": "high water on the coast", "flooding": "flooding",
                     "rainflood": "flooding from rain", "forestfire": "wildfire risk"}},
    "de": {"niveau": {"geel": "Warnstufe Gelb", "oranje": "Warnstufe Orange", "rood": "Warnstufe Rot"},
           "in": "{s} ({g})", "vanaf": ", ab {t}", "tot": ", bis {t}", "vandaag": "heute", "morgen": "morgen",
           "dagen": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
           "soort": {"wind": "Sturm", "thunderstorm": "Gewitter", "thunderstorms": "Gewitter", "rain": "Starkregen",
                     "snowice": "Schnee und Glätte", "snow": "Schnee", "ice": "Glätte", "fog": "dichter Nebel", "hightemperature": "Hitze",
                     "lowtemperature": "strenge Kälte", "coastalevent": "Sturmflut an der Küste", "flooding": "Hochwasser",
                     "rainflood": "Überschwemmung durch Regen", "forestfire": "Waldbrandgefahr"}},
    "fr": {"niveau": {"geel": "Vigilance jaune", "oranje": "Vigilance orange", "rood": "Vigilance rouge"},
           "sep": " : ", "in": "{s} ({g})", "vanaf": ", à partir de {t}", "tot": ", jusqu’à {t}", "vandaag": "aujourd’hui", "morgen": "demain",
           "dagen": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
           "soort": {"wind": "vent violent", "thunderstorm": "orages", "thunderstorms": "orages", "rain": "fortes pluies",
                     "snowice": "neige et verglas", "snow": "neige", "ice": "verglas", "fog": "brouillard dense", "hightemperature": "canicule",
                     "lowtemperature": "grand froid", "coastalevent": "vagues-submersion", "flooding": "inondations",
                     "rainflood": "pluie-inondation", "forestfire": "risque de feux de forêt"}},
}
MELD_TAAL = {
    "Weerwaarschuwing": {"en": "Weather warning", "de": "Wetterwarnung", "fr": "Alerte météo"},
    "Nieuws over {0}": {"en": "News about {0}", "de": "Nachrichten über {0}", "fr": "Actualités sur {0}"},
    "Nieuws voor u": {"en": "News for you", "de": "Nachrichten für Sie", "fr": "Actualités pour vous"},
    "Er is een nieuwe versie": {"en": "A new version is available", "de": "Eine neue Version ist da", "fr": "Une nouvelle version est disponible"},
    "Versie {0} staat klaar. Klik hier om bij te werken.": {"en": "Version {0} is ready. Click here to update.", "de": "Version {0} ist bereit. Klicken Sie hier zum Aktualisieren.", "fr": "La version {0} est prête. Cliquez ici pour mettre à jour."},
    "Even ontspannen": {"en": "Time to relax", "de": "Kurz entspannen", "fr": "Un moment de détente"},
    "Zin in een lekker potje schaken?": {"en": "Fancy a nice game of chess?", "de": "Lust auf eine schöne Partie Schach?", "fr": "Envie d’une bonne partie d’échecs ?"},
    "Tijd voor een potje dammen?": {"en": "Time for a game of draughts?", "de": "Zeit für eine Partie Dame?", "fr": "Et si on jouait aux dames ?"},
    "Een woordje leggen? Het woordspel staat klaar.": {"en": "Fancy placing a word? The word game is ready.", "de": "Lust, ein Wort zu legen? Das Wortspiel ist bereit.", "fr": "Envie de poser un mot ? Le jeu de mots est prêt."},
    "Even een rustig spelletje patience?": {"en": "A quiet game of patience?", "de": "Eine ruhige Runde Patience?", "fr": "Une petite réussite tranquille ?"},
    "Uw puzzel van de dag staat klaar.": {"en": "Your puzzle of the day is ready.", "de": "Ihr Rätsel des Tages ist bereit.", "fr": "Votre énigme du jour est prête."},
    "Uw partij {0} wacht nog op u. Zullen we verder spelen?": {"en": "Your game of {0} is still waiting for you. Shall we carry on?", "de": "Ihre Partie {0} wartet noch auf Sie. Wollen wir weiterspielen?", "fr": "Votre partie de {0} vous attend encore. On continue ?"},
    "Uw weekoverzicht staat klaar: {0} keer gespeeld, {1} keer gewonnen.": {"en": "Your weekly overview is ready: played {0} times, won {1} times.", "de": "Ihr Wochenüberblick ist da: {0}-mal gespielt, {1}-mal gewonnen.", "fr": "Votre bilan de la semaine est prêt : {0} parties, {1} victoires."},
    "schaken": {"en": "chess", "de": "Schach", "fr": "échecs"}, "dammen": {"en": "draughts", "de": "Dame", "fr": "dames"},
    "woordspel": {"en": "the word game", "de": "Wortspiel", "fr": "jeu de mots"},
}


def meld_tekst(nl, taal, *waarden):
    s = MELD_TAAL.get(nl, {}).get(taal, nl)
    for i, w in enumerate(waarden):
        s = s.replace("{%d}" % i, str(w))
    return s


def waarschuwing_tekst(w, taal="nl"):
    """Maakt de zin van een weerwaarschuwing in de gekozen taal, met 'vandaag'/'morgen' van dit moment."""
    T = WSCH_TAAL.get(taal) or WSCH_TAAL["nl"]
    soort = T["soort"].get(w.get("soort_sleutel", ""), w["soort"]) if taal != "nl" else w["soort"]

    def wanneer(iso):
        d = datetime.fromisoformat(iso)
        nu = datetime.now(d.tzinfo)
        dag = (T["vandaag"] if d.date() == nu.date() else T["morgen"] if d.date() == (nu + timedelta(days=1)).date()
               else T["dagen"][d.weekday()])
        return f"{dag} {d:%H:%M}"
    tekst = T["niveau"][w["niveau"]] + T.get("sep", ": ") + (T["in"].format(s=soort, g=w["gebied"]) if w.get("gebied") else soort)
    if w.get("begin"):
        tekst += T["vanaf"].format(t=wanneer(w["begin"]))
    if w.get("eind"):
        tekst += T["tot"].format(t=wanneer(w["eind"]))
    return tekst + "."


def _in_veelhoek(lat, lon, punten):
    binnen = False
    j = len(punten) - 1
    for i in range(len(punten)):
        yi, xi = punten[i]
        yj, xj = punten[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            binnen = not binnen
        j = i
    return binnen


def tijd_tekst(d):
    nu = datetime.now(d.tzinfo)
    if d.date() == nu.date():
        return f"vandaag {d:%H:%M}"
    if d.date() == (nu + timedelta(days=1)).date():
        return f"morgen {d:%H:%M}"
    return f"{DAGEN[d.weekday()]} {d:%H:%M}"


def haal_waarschuwingen(provincie="", lat=None, lon=None):
    data, _ = haal_op("https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-" + LAND.get("meteoalarm", "netherlands"), timeout=10)
    root = ET.fromstring(data)
    nu = datetime.now().astimezone()
    mijn = _sleutel(provincie)
    if mijn == "fryslan":
        mijn = "friesland"
    uit, gezien = [], set()
    for entry in root.iter():
        if _lokaal(entry.tag) != "entry":
            continue
        v = {}
        veelhoeken = []
        for k in entry.iter():
            naam = _lokaal(k.tag)
            if naam == "polygon" and k.text:
                veelhoeken.append(k.text)
            elif naam in ("title", "areaDesc", "event", "onset", "expires", "severity", "effective"):
                v.setdefault(naam, (k.text or "").strip())
        titel = v.get("title", "")
        m = re.search(r"\b(yellow|orange|red)\s+(.+?)\s+warning", titel, re.I)
        if m:
            niveau = {"yellow": "geel", "orange": "oranje", "red": "rood"}[m.group(1).lower()]
            soort_en = m.group(2)
        else:
            niveau = {"moderate": "geel", "severe": "oranje", "extreme": "rood"}.get(v.get("severity", "").lower())
            soort_en = re.sub(r"^(minor|moderate|severe|extreme)\s+", "", v.get("event", ""), flags=re.I)
        if not niveau:
            continue
        eind = lees_datum(v.get("expires"))
        begin = lees_datum(v.get("onset") or v.get("effective"))
        if eind and eind < nu:
            continue
        if begin and begin > nu + timedelta(hours=48):
            continue
        gebied_k = _sleutel(v.get("areaDesc", ""))
        gebied = GEBIED_NL.get(gebied_k, v.get("areaDesc", ""))
        relevant = True
        if lat is not None and lon is not None:
            relevant = gebied_k == mijn or (mijn and mijn in gebied_k)
            for tekst in veelhoeken:
                try:
                    punten = [tuple(float(x) for x in p.split(",")) for p in tekst.split()]
                    if len(punten) >= 3 and _in_veelhoek(lat, lon, punten):
                        relevant = True
                except ValueError:
                    pass
        if not relevant:
            continue
        soort = WAARSCHUWING_SOORT.get(_sleutel(soort_en), soort_en.lower())
        sleutel = (niveau, soort, gebied)
        if sleutel in gezien:
            continue
        gezien.add(sleutel)
        uit.append({"niveau": niveau, "soort": soort, "soort_sleutel": _sleutel(soort_en), "gebied": gebied,
                    "begin": begin.isoformat() if begin and begin > nu else "", "eind": eind.isoformat() if eind else "",
                    "sleutel": "|".join(sleutel)})
    uit.sort(key=lambda w: -NIVEAU[w["niveau"]])
    return uit[:8]


# ---------------- Meldingen in Windows ----------------

TOAST_SCRIPT = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
    "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
    "$x.LoadXml([System.IO.File]::ReadAllText('__PAD__', [System.Text.Encoding]::UTF8));"
    "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($t)"
)


TOAST_KLIK = (
    "$n = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe');"
    "Register-ObjectEvent -InputObject $t -EventName Activated -SourceIdentifier klik | Out-Null;"
    "$n.Show($t);"
    "$e = Wait-Event -SourceIdentifier klik -Timeout 1800;"
    "if ($e) { try { Invoke-WebRequest -UseBasicParsing -Method POST -Uri '__ADRES__' -Headers @{'X-Token'='__TOKEN__'}"
    " -ContentType 'application/json' -Body '__BODY__' | Out-Null } catch {} }"
)
KLIK = {}   # poort en sleutel van de eigen server, zodat een klik op een melding de app kan openen


def toon_windows_melding(titel, tekst, doel=None):
    """Toont een melding van Windows. Met `doel` opent een klik op de melding dat onderdeel van de app."""
    if not sys.platform.startswith("win"):
        return False
    vak = SYSTEEMVAK.get("vak")
    if vak is not None and vak.werkt:
        try:
            return vak.melding(titel, tekst, doel)
        except Exception:
            LOG.exception("Melding via het systeemvak lukte niet")
    xml = ("<toast><visual><binding template=\"ToastGeneric\">"
           f"<text>{htmlmod.escape(titel)}</text><text>{htmlmod.escape(tekst)}</text>"
           "</binding></visual></toast>")
    fd, pad = tempfile.mkstemp(suffix=".xml", prefix="nieuws_melding_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(xml)
    try:
        script = TOAST_SCRIPT.replace("__PAD__", pad.replace("'", "''"))
        if doel and KLIK.get("poort") and re.fullmatch(r"[a-z]{3,20}(:[^\s'\"<>\\]{1,400})?", doel):
            script = script.rsplit("[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier(", 1)[0] + TOAST_KLIK \
                .replace("__ADRES__", f"http://127.0.0.1:{KLIK['poort']}/api/meldingklik") \
                .replace("__TOKEN__", KLIK["token"]).replace("__BODY__", json.dumps({"doel": doel}))
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Timer(30, lambda: os.path.exists(pad) and os.remove(pad)).start()
        LOG.info("Melding getoond: %s", titel)
        return True
    except Exception as e:
        LOG.warning("Melding kon niet worden getoond: %s", e)
        return False


VENSTER = {}


def systeem_donker():
    """True als Windows op donkere modus staat, False bij licht, None als het onbekend is."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return None


def open_extern(adres):
    """Opent een mailto:-link of installatiebestand met het standaardprogramma."""
    if sys.platform.startswith("win"):
        os.startfile(adres)  # noqa: S606
    else:
        import webbrowser
        webbrowser.open(adres)


def versie_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4]) or (0,)


class ExtraMixin:
    """Extra functies van de dienst (wordt samengevoegd met Dienst)."""

    def _extra_init(self):
        self.tt_cache = {}
        self.waarsch = (0, [])
        self.gemeld = set()
        self.meld_tijden = []
        self.basis_gezet = False
        self.update_info = None
        threading.Thread(target=self.ruim_oude_bestanden_op, daemon=True).start()
        self.open_doel = None          # na een klik op een melding: welk spel moet open?
        self.uitnodiging = None        # laatste spelmelding, voor de kaart bovenaan de voorpagina
        self.laatst_gespeeld = 0
        threading.Thread(target=self._spel_lus, daemon=True).start()
        self.update_klaar = None
        threading.Thread(target=self._update_lus, daemon=True).start()

    # ---- Elk uur kijken of er een nieuwe versie is
    def _update_lus(self):
        time.sleep(180)
        while True:
            try:
                self.controleer_update()
            except Exception:
                LOG.exception("Fout bij de updatecontrole")
            time.sleep(3600)

    def controleer_update(self):
        if not (UPDATE_URL or UPDATE_GITHUB):
            return None
        d = self.api_update({}, None)
        if not d.get("nieuw"):
            return None
        nieuw = d["nieuwe_versie"]
        al = (self.update_klaar or {}).get("versie")
        self.update_klaar = {"versie": nieuw, "notities": d.get("notities", "")}
        # staat de app op de achtergrond, dan een melding; klikken opent de vraag om bij te werken
        if al != nieuw and VENSTER.get("leeg"):
            taal = self.inst.get("taal", "nl")
            toon_windows_melding(meld_tekst("Er is een nieuwe versie", taal),
                                 meld_tekst("Versie {0} staat klaar. Klik hier om bij te werken.", taal, nieuw), doel="update")
        return self.update_klaar

    # ---- Meldingen om te spelen
    SPEL_DOELEN = ("schaken", "dammen", "woordspel", "patience", "schaaktraining", "weekoverzicht", "puzzels", "update")

    def _spel_lus(self):
        time.sleep(90)
        while True:
            try:
                self.controleer_spelmeldingen()
            except Exception:
                LOG.exception("Fout bij de spelmeldingen")
            time.sleep(300)

    def controleer_spelmeldingen(self, nu=None):
        keuze = self.inst.get("spel_meldingen", "1")
        if keuze == "uit":
            return None
        nu = nu or datetime.now()
        if nu.hour < 9 or nu.hour >= 21:
            return None
        uren = {"ochtend": [10], "middag": [14], "avond": [19]}.get(self.inst.get("spel_moment", "middag"), [14]) if keuze == "1" else [10, 15]
        taal = self.inst.get("taal", "nl")
        gezien = self.archief.meta("spelmelding_gezien") or ""
        # maandag: het weekoverzicht
        if nu.weekday() == 0 and 9 <= nu.hour < 12 and gezien != nu.strftime("%Y-%m-%d") + "|week":
            w = self.weekoverzicht()
            if w["totaal"] and not w["gezien"]:
                self.archief.meta("spelmelding_gezien", nu.strftime("%Y-%m-%d") + "|week")
                return self._stuur_spelmelding("weekoverzicht", meld_tekst("Uw weekoverzicht staat klaar: {0} keer gespeeld, {1} keer gewonnen.", taal, w["gespeeld"], w["gewonnen"]))
        for uur in uren:
            sleutel = f"{nu:%Y-%m-%d}|{uur}"
            if not (uur <= nu.hour < uur + 2) or sleutel in gezien.split(","):
                continue
            if time.time() - self.laatst_gespeeld < 2 * 3600:     # net nog gespeeld: niet storen
                return None
            self.archief.meta("spelmelding_gezien", ",".join([x for x in gezien.split(",") if x.startswith(f"{nu:%Y-%m-%d}")] + [sleutel]))
            doel, tekst = self._kies_spelmelding(taal, nu)
            return self._stuur_spelmelding(doel, tekst)
        return None

    def _kies_spelmelding(self, taal, nu):
        for soort in ("schaken", "dammen", "woordspel"):
            if self.archief.meta("spel_" + soort):
                return soort, meld_tekst("Uw partij {0} wacht nog op u. Zullen we verder spelen?", taal, meld_tekst(soort, taal))
        try:
            klaar = json.loads(self.archief.meta("schaaktraining") or "[]")
        except Exception:
            klaar = []
        if "dag" + nu.strftime("%Y%m%d") not in klaar and random.random() < .35:
            return "schaaktraining", meld_tekst("Uw puzzel van de dag staat klaar.", taal)
        keuzes = [("schaken", "Zin in een lekker potje schaken?"), ("dammen", "Tijd voor een potje dammen?"),
                  ("woordspel", "Een woordje leggen? Het woordspel staat klaar."), ("patience", "Even een rustig spelletje patience?")]
        # vaker het spel dat iemand graag speelt
        tel = {}
        for d, s, u in self.speellog():
            tel[s] = tel.get(s, 0) + 1
        gewicht = [1 + 2 * tel.get(s, 0) for s, _ in keuzes]
        doel, nl = random.choices(keuzes, weights=gewicht)[0]
        return doel, meld_tekst(nl, taal)

    def _stuur_spelmelding(self, doel, tekst):
        titel = meld_tekst("Even ontspannen", self.inst.get("taal", "nl"))
        self.uitnodiging = {"doel": doel, "tekst": tekst, "tijd": time.time()}
        toon_windows_melding(titel, tekst, doel=doel)
        return self.uitnodiging

    @classmethod
    def doel_ok(cls, doel):
        return doel in cls.SPEL_DOELEN or doel == "weer" or bool(re.fullmatch(r"artikel:[^\s'\"<>\\]{1,400}", doel or ""))

    def api_meldingklik(self, q, b):
        doel = str((b or {}).get("doel", ""))
        if not self.doel_ok(doel):
            raise ValueError("Onbekend doel")
        self.uitnodiging = None
        toon_venster(doel)
        return {"ok": True}

    def api_toon(self, q, b):
        """Een tweede keer opgestart terwijl de app al op de achtergrond draait: dit venster tonen."""
        doel = str((b or {}).get("doel", ""))
        # meteen antwoorden; het tonen zelf gebeurt ernaast (anders denkt de tweede start dat er niets draait)
        threading.Thread(target=toon_venster, args=(doel if self.doel_ok(doel) else None,), daemon=True).start()
        return {"ok": True}

    def api_uitnodiging(self, q, b):
        if b and b.get("weg"):
            self.uitnodiging = None
        return {"ok": True}

    def status_spel(self):
        """Voor /api/status: moet er een spel open, of staat er een uitnodiging klaar?"""
        doel, self.open_doel = self.open_doel, None
        upd = (getattr(self, "update_klaar", None) or {}).get("versie", "")
        u = self.uitnodiging if self.uitnodiging and time.time() - self.uitnodiging["tijd"] < 3 * 3600 else None
        return {"doel": doel, "uitnodiging": u, "update": upd}

    # ---- Wat er gespeeld is (voor het weekoverzicht)
    def speellog(self):
        try:
            return json.loads(self.archief.meta("speellog") or "[]")
        except Exception:
            return []

    def log_spel(self, soort, uitslag=""):
        self.laatst_gespeeld = time.time()
        grens = (datetime.now() - timedelta(days=70)).strftime("%Y-%m-%d")
        log = [r for r in self.speellog() if r[0] >= grens]
        log.append([datetime.now().strftime("%Y-%m-%d"), soort, uitslag])
        self.archief.meta("speellog", json.dumps(log[-2000:]))

    def weekoverzicht(self):
        vandaag = datetime.now().date()
        begin = vandaag - timedelta(days=vandaag.weekday() + 7)
        eind = begin + timedelta(days=6)
        week = f"{begin.isocalendar()[0]}-W{begin.isocalendar()[1]:02d}"
        spellen, puzzels, lessen = {}, 0, 0
        for d, s, u in self.speellog():
            if not (begin.isoformat() <= d <= eind.isoformat()):
                continue
            if s == "puzzel":
                puzzels += 1
            elif s == "les":
                lessen += 1
            else:
                r = spellen.setdefault(s, {"gespeeld": 0, "gewonnen": 0})
                r["gespeeld"] += 1
                r["gewonnen"] += u == "w"
        gespeeld = sum(r["gespeeld"] for r in spellen.values())
        return {"week": week, "van": begin.isoformat(), "tot": eind.isoformat(), "spellen": spellen, "puzzels": puzzels, "lessen": lessen,
                "gespeeld": gespeeld, "gewonnen": sum(r["gewonnen"] for r in spellen.values()),
                "totaal": gespeeld + puzzels + lessen, "gezien": self.archief.meta("week_gezien") == week}

    def api_spellog(self, q, b):
        soort = str((b or {}).get("soort", ""))
        if soort not in ("patience", "sudoku", "woordzoeker"):
            raise ValueError("Onbekend spel")
        self.log_spel(soort, "w")
        return {"ok": True}

    def api_weekoverzicht(self, q, b):
        if b and b.get("gezien"):
            self.archief.meta("week_gezien", str(b["gezien"])[:10])
        return self.weekoverzicht()

    # ---- Gespeelde partijen bewaren om later terug te kijken
    def api_partijen(self, q, b):
        try:
            lijst = json.loads(self.archief.meta("partijen") or "[]")
        except Exception:
            lijst = []
        if b and b.get("partij"):
            p = b["partij"]
            if p.get("soort") not in ("schaken", "dammen"):
                raise ValueError("Onbekend spel")
            if len(json.dumps(p)) > 400_000:
                raise ValueError("Partij te groot")
            lijst = [x for x in lijst if x.get("id") != p.get("id")]
            lijst.insert(0, p)
            lijst = lijst[:30]
            self.archief.meta("partijen", json.dumps(lijst))
        elif b and b.get("wis"):
            lijst = [x for x in lijst if str(x.get("id")) != str(b["wis"])]
            self.archief.meta("partijen", json.dumps(lijst))
        if q.get("id"):
            return {"partij": next((x for x in lijst if str(x.get("id")) == q["id"]), None)}
        # de lijst zonder de zware standen
        return {"partijen": [{k: v for k, v in x.items() if k not in ("partij", "st")} for x in lijst]}

    # ---- Teletekst
    def api_teletekst(self, q, b):
        p = q.get("p", "101")
        c = self.tt_cache.get(p)
        if c and time.time() - c[0] < 60:
            return c[1]
        try:
            res = haal_teletekst(p)
            self.bron("teletekst", "Teletekst", True, f"pagina {p}")
        except ValueError:
            raise
        except Exception as e:
            if "404" not in str(e):
                self.bron("teletekst", "Teletekst", False, e)
            raise
        self.tt_cache[p] = (time.time(), res)
        if len(self.tt_cache) > 200:
            self.tt_cache.clear()
        return res

    # ---- Weerwaarschuwingen
    def waarschuwingen(self, vers=False):
        tijd, lijst = self.waarsch
        if vers or time.time() - tijd > 600:
            try:
                lijst = haal_waarschuwingen(self.inst.get("provincie", ""), self.inst.get("lat"), self.inst.get("lon"))
                self.waarsch = (time.time(), lijst)
                self.bron("waarsch", "Weerwaarschuwingen", True, f"{len(lijst)} waarschuwing(en)")
            except Exception as e:
                self.bron("waarsch", "Weerwaarschuwingen", False, e)
        taal = self.inst.get("taal", "nl")
        uit = []
        for w in lijst:
            try:
                uit.append({**w, "tekst": waarschuwing_tekst(w, taal)})
            except Exception:
                LOG.exception("Waarschuwing kon niet als tekst")
        return uit

    def api_radar(self, q, b):
        """Regenradar voor elk land (RainViewer): de beschikbare beelden van de afgelopen twee uur."""
        tijd, info = getattr(self, "radar_cache", (0, None))
        if not info or time.time() - tijd > 300:
            data, _ = haal_op("https://api.rainviewer.com/public/weather-maps.json", timeout=10)
            j = json.loads(data.decode("utf-8"))
            beelden = [{"tijd": datetime.fromtimestamp(int(f["time"])).strftime("%H:%M"), "pad": str(f["path"])}
                       for f in (j.get("radar") or {}).get("past") or [] if re.fullmatch(r"/v2/radar/[\w]+", str(f.get("path", "")))]
            info = {"host": "https://tilecache.rainviewer.com", "beelden": beelden}
            self.radar_cache = (time.time(), info)
        midden = {"NL": (52.2, 5.3), "GB": (54.0, -2.5), "DE": (51.1, 10.4), "FR": (46.6, 2.4)}.get(LAND["code"], (52.2, 5.3))
        lat, lon = self.inst.get("lat"), self.inst.get("lon")
        return {**info, "lat": lat if lat is not None else midden[0], "lon": lon if lon is not None else midden[1],
                "eigen_plek": lat is not None, "zoom": 7 if lat is not None else 6}

    def api_waarschuwingen(self, q, b):
        return {"waarschuwingen": self.waarschuwingen()}

    # ---- Ochtendoverzicht
    def api_ochtend(self, q, b):
        nu = datetime.now()
        vandaag = nu.date().isoformat()
        toon = (bool(self.inst.get("ochtendoverzicht", True)) and 5 <= nu.hour < 12
                and self.inst.get("ochtend_datum") != vandaag) or q.get("altijd") == "1"
        if not toon:
            return {"toon": False}
        koppen = self._items_voor("algemeen")[:5]
        regio = self._items_voor("regio", netwerk=False)[:1] if self.huidige_omroep() else []
        weer = None
        if self.inst.get("lat") is not None:
            if not self.weer:
                self.ververs_weer()
            w = self.weer or {}
            d = w.get("daily") or {}
            try:
                _, o = weer_omschrijving(d["weather_code"][0])
                weer = {"code": int(d["weather_code"][0] or 0), "omschr": o, "min": round(d["temperature_2m_min"][0]),
                        "max": round(d["temperature_2m_max"][0]),
                        "regen": (d.get("precipitation_probability_max") or [None])[0]}
            except Exception:
                weer = None
        return {"toon": True, "datum": datum_lang(nu), "weer": weer, "plaats": self.inst.get("woonplaats", ""),
                "waarschuwingen": self.waarschuwingen(), "koppen": self.lijst_json(koppen + regio)}

    def api_ochtendgezien(self, q, b):
        self.inst["ochtend_datum"] = datetime.now().date().isoformat()
        bewaar_instellingen(self.inst)
        return {"ok": True}

    # ---- Delen per e-mail
    def api_mail(self, q, b):
        it = self._artikel_of_fout(b.get("id", ""))
        onderwerp = it["titel"]
        tekst = (f"Hallo,\n\nDit bericht wilde ik met je delen:\n\n{it['titel']}\n\n"
                 f"{kort(it.get('tekst', ''), 600)}\n\n" + (f"Lees verder: {it['link']}\n\n" if it.get("link") else "")
                 + "Groetjes")
        adres = "mailto:" + urllib.parse.quote(str(b.get("aan", "")).strip()) + "?" + urllib.parse.urlencode(
            {"subject": onderwerp, "body": tekst}, quote_via=urllib.parse.quote)
        try:
            open_extern(adres)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "fout": str(e)}

    # ---- Meldingen
    def controleer_meldingen(self):
        if not self.inst.get("meldingen", True):
            return
        nieuw_lijst = self.archief.recent(6, 300)
        if not self.basis_gezet:
            self.gemeld.update(it["id"] for it in nieuw_lijst)
            self.gemeld.update("w:" + w["sleutel"] for w in self.waarschuwingen(vers=True))
            self.basis_gezet = True
            return
        nu = time.time()
        self.meld_tijden = [t for t in self.meld_tijden if nu - t < 3600]

        def meld(titel, tekst, doel=None):
            if len(self.meld_tijden) < 4 and toon_windows_melding(titel, tekst, doel=doel):
                self.meld_tijden.append(nu)

        for w in self.waarschuwingen(vers=True):
            k = "w:" + w["sleutel"]
            if k not in self.gemeld:
                self.gemeld.add(k)
                if w["niveau"] in ("oranje", "rood") or self.inst.get("lat") is not None:
                    meld(meld_tekst("Weerwaarschuwing", self.inst.get("taal", "nl")), w["tekst"], "weer")
        plaats = self._plaats()
        themas = self.aanbeveler.themas(self.inst)
        for it in nieuw_lijst:
            if it["id"] in self.gemeld:
                continue
            self.gemeld.add(it["id"])
            lokaal = plaats and (plaats[1].search(it["titel"]) or plaats[1].search((it.get("tekst") or "")[:600]))
            score, _ = self.aanbeveler.score(it, themas, None)
            if lokaal:
                meld(meld_tekst("Nieuws over {0}", self.inst.get("taal", "nl"), plaats[0]), it["titel"], "artikel:" + str(it["id"]))
            elif score >= 9:
                meld(meld_tekst("Nieuws voor u", self.inst.get("taal", "nl")), it["titel"], "artikel:" + str(it["id"]))

    def api_testmelding(self, q, b):
        return {"ok": toon_windows_melding(APP_NAAM, "Zo ziet een melding eruit.")}

    # ---- Alles terugzetten
    def api_reset(self, q, b):
        houden = {k: self.inst.get(k) for k in ("woonplaats", "provincie", "lat", "lon", "interesses", "eigen_woorden")}
        nieuw = json.loads(json.dumps(STANDAARD_INSTELLINGEN))
        nieuw.update(houden)
        nieuw["eerste_start"] = False
        self.inst = nieuw
        bewaar_instellingen(nieuw)
        self._wek.set()
        return self.api_start(q, b)

    # ---- Bronvermelding openen (alleen vaste adressen)
    def api_volledig(self, q, b):
        """Volledig scherm aan of uit (F11). Werkt in het eigen venster (pywebview)."""
        w = VENSTER.get("w")
        if w is None:
            return {"ok": False}
        if self.inst.get("tv_modus"):                # tv-stand: altijd volledig scherm
            if not VENSTER.get("vol"):
                zet_tv_scherm(True)
            return {"ok": True, "aan": True}
        try:
            w.toggle_fullscreen()
            VENSTER["vol"] = not VENSTER.get("vol", False)
            return {"ok": True, "aan": VENSTER["vol"]}
        except Exception as fout:
            LOG.warning("Volledig scherm lukte niet: %s", fout)
            return {"ok": False}

    def api_afsluiten(self, q, b):
        """Sluit het programma netjes af (na de vraag 'Weet u het zeker?' in het scherm).
        Staan meldingen op de achtergrond aan, dan gaat het venster dicht en blijft de app rechtsonder klaarstaan."""
        w, proces = VENSTER.get("w"), VENSTER.get("proces")
        if self.inst.get("tv_modus"):
            return {"ok": False, "tv": True}
        if (b or {}).get("uitgelegd"):
            self.archief.meta("achtergrond_uitgelegd", "1")
        if (b or {}).get("niet_achtergrond"):
            self.inst["achtergrond"] = False
            bewaar_instellingen(self.inst)
            zet_automatisch_starten(False)
        if not (b or {}).get("helemaal") and achtergrond_mogelijk(self):
            threading.Thread(target=naar_achtergrond, daemon=True).start()
            return {"ok": True, "eigen_venster": True, "achtergrond": True}
        LOG.info("Afsluiten via de knop")

        def later():
            time.sleep(0.4)
            try:
                if w is not None:
                    VENSTER["mag_dicht"] = True
                    w.confirm_close = False      # niet nog een keer vragen
                    w.destroy()
                    return
                if proces is not None:
                    proces.terminate()
                    return
            except Exception:
                LOG.exception("Afsluiten lukte niet netjes")
            os._exit(0)
        threading.Thread(target=later, daemon=True).start()
        return {"ok": True, "eigen_venster": w is not None or proces is not None}

    def api_open(self, q, b):
        toegestaan = {"https://www.buienradar.nl", "https://www.rainviewer.com"}
        url = str(b.get("url", ""))
        if url not in toegestaan:
            return {"ok": False}
        try:
            open_extern(url)
            return {"ok": True}
        except Exception:
            return {"ok": False}

    # ---- Updates
    def api_update(self, q, b):
        if not UPDATE_URL and not UPDATE_GITHUB:
            return {"ingesteld": False, "versie": VERSIE}
        try:
            if UPDATE_GITHUB:
                info = _github_release(UPDATE_GITHUB)
            else:
                data, _ = haal_op(UPDATE_URL, timeout=10)
                info = json.loads(data.decode("utf-8"))
        except Exception as e:
            LOG.warning("Updatecontrole lukte niet (%s): %s", UPDATE_GITHUB or UPDATE_URL, e)
            return {"ingesteld": True, "versie": VERSIE, "fout": True, "reden": str(e)[:160]}
        nieuwer = versie_tuple(info.get("versie")) > versie_tuple(VERSIE)
        if nieuwer:
            self.update_info = info
        return {"ingesteld": True, "versie": VERSIE, "nieuw": nieuwer, "nieuwe_versie": info.get("versie", ""),
                "notities": str(info.get("notities", ""))[:500]}

    def api_bijwerken(self, q, b):
        if UPDATE_GITHUB:
            try:
                vers = _github_release(UPDATE_GITHUB)
                if versie_tuple(vers.get("versie")) > versie_tuple(VERSIE):
                    self.update_info = vers
            except Exception:
                pass
        info = self.update_info
        if info and not info.get("url") and str(info.get("pagina", "")).startswith("https://github.com/"):
            open_extern(info["pagina"])          # geen installatiebestand: open de downloadpagina
            return {"ok": True, "pagina": True}
        if not info or not str(info.get("url", "")).startswith("https://"):
            return {"ok": False, "fout": "Geen update beschikbaar"}
        data, _ = haal_op(info["url"], timeout=120, max_bytes=300_000_000)
        pad = os.path.join(tempfile.gettempdir(), "NieuwsVoorIedereen-update.exe")
        with open(pad, "wb") as fh:
            fh.write(data)
        # eerst de instellingen veilig wegschrijven, en onthouden welke versie u had
        self.inst["vorige_versie"] = VERSIE
        bewaar_instellingen(self.inst)
        try:
            shutil.copyfile(os.path.join(data_map(), "instellingen.json"), os.path.join(data_map(), "instellingen-voor-update.json"))
        except OSError:
            pass
        subprocess.Popen([pad, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def netjes_stoppen():
            # netjes afsluiten, zodat ook de tijdelijke bestanden van deze versie worden opgeruimd
            time.sleep(1.5)
            w = VENSTER.get("w")
            try:
                if w is not None:
                    VENSTER["mag_dicht"] = True
                    w.confirm_close = False
                    w.destroy()
                    time.sleep(6)
            except Exception:
                pass
            os._exit(0)
        threading.Thread(target=netjes_stoppen, daemon=True).start()
        return {"ok": True}

    @staticmethod
    def ruim_oude_bestanden_op():
        """Na een update: het gedownloade installatiebestand en achtergebleven tijdelijke mappen van oude versies weg."""
        tmp = tempfile.gettempdir()
        try:
            oud = os.path.join(tmp, "NieuwsVoorIedereen-update.exe")
            if os.path.exists(oud) and time.time() - os.path.getmtime(oud) > 120:
                os.remove(oud)
        except OSError:
            pass
        eigen = os.path.normcase(os.path.abspath(getattr(sys, "_MEIPASS", "") or "#"))
        try:
            for naam in os.listdir(tmp):
                p = os.path.join(tmp, naam)
                if not naam.startswith("_MEI") or os.path.normcase(os.path.abspath(p)) == eigen or not os.path.isdir(p):
                    continue
                # alleen mappen die zeker van deze app zijn (webview én edge_tts erin) en ouder dan een uur
                if not (os.path.isdir(os.path.join(p, "webview")) and os.path.isdir(os.path.join(p, "edge_tts"))):
                    continue
                if time.time() - os.path.getmtime(p) < 3600:
                    continue
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass

