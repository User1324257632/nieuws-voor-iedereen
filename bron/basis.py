# ==========================================================================
# Nieuwsbronnen
# ==========================================================================

NOS = "https://feeds.nos.nl/"

RUBRIEKEN = [
    ("algemeen", "Laatste nieuws", [NOS + "nosnieuwsalgemeen"]),
    ("binnenland", "Binnenland", [NOS + "nosnieuwsbinnenland"]),
    ("buitenland", "Buitenland", [NOS + "nosnieuwsbuitenland"]),
    ("politiek", "Politiek", [NOS + "nosnieuwspolitiek"]),
    ("economie", "Economie", [NOS + "nosnieuwseconomie"]),
    ("sport", "Sport", [NOS + "nossportalgemeen"]),
    ("voetbal", "Voetbal", [NOS + "nosvoetbal"]),
    ("cultuur", "Cultuur & media", [NOS + "nosnieuwscultuurenmedia"]),
    ("koningshuis", "Koningshuis", [NOS + "nosnieuwskoningshuis"]),
    ("tech", "Technologie", [NOS + "nosnieuwstech"]),
    ("opmerkelijk", "Opmerkelijk", [NOS + "nosnieuwsopmerkelijk"]),
]
RUBRIEK_NAMEN = {r: n for r, n, _ in RUBRIEKEN}
RUBRIEK_NAMEN["regio"] = "Regio"

RUBRIEK_KLEUR = {
    "algemeen": "#0B4F8A", "binnenland": "#B3261E", "buitenland": "#1F6F8B",
    "politiek": "#6A3D9A", "economie": "#2E7D32", "sport": "#D84315",
    "voetbal": "#D84315", "cultuur": "#AD1457", "koningshuis": "#B26A00",
    "tech": "#455A64", "opmerkelijk": "#00796B", "regio": "#5D4037",
}

OMROEPEN = {
    "rtvnoord": ("RTV Noord", "Groningen", "rtvnoord.nl"),
    "omropfryslan": ("Omrop Fryslân", "Friesland", "omropfryslan.nl"),
    "rtvdrenthe": ("RTV Drenthe", "Drenthe", "rtvdrenthe.nl"),
    "rtvoost": ("RTV Oost", "Overijssel", "rtvoost.nl"),
    "omroepflevoland": ("Omroep Flevoland", "Flevoland", "omroepflevoland.nl"),
    "gld": ("Omroep Gelderland", "Gelderland", "gld.nl"),
    "rtvutrecht": ("RTV Utrecht", "Utrecht", "rtvutrecht.nl"),
    "nhnieuws": ("NH Nieuws", "Noord-Holland", "nhnieuws.nl"),
    "omroepwest": ("Omroep West", "Den Haag en Leiden", "omroepwest.nl"),
    "rijnmond": ("Rijnmond", "Rotterdam en omgeving", "rijnmond.nl"),
    "omroepzeeland": ("Omroep Zeeland", "Zeeland", "omroepzeeland.nl"),
    "omroepbrabant": ("Omroep Brabant", "Noord-Brabant", "omroepbrabant.nl"),
    "l1": ("L1 Nieuws", "Limburg", "l1.nl"),
}

PROVINCIE_NAAR_OMROEP = {
    "groningen": "rtvnoord", "friesland": "omropfryslan", "fryslan": "omropfryslan",
    "frisia": "omropfryslan", "drenthe": "rtvdrenthe", "overijssel": "rtvoost",
    "flevoland": "omroepflevoland", "gelderland": "gld", "utrecht": "rtvutrecht",
    "noordholland": "nhnieuws", "northholland": "nhnieuws", "zuidholland": "ZH",
    "southholland": "ZH", "zeeland": "omroepzeeland", "noordbrabant": "omroepbrabant",
    "northbrabant": "omroepbrabant", "brabant": "omroepbrabant", "limburg": "l1",
}


def omroep_urls(domein):
    """Mogelijke adressen van de nieuwsfeed; de eerste die werkt wordt onthouden."""
    if isinstance(domein, (list, tuple)):
        return list(domein)
    return [f"https://www.{domein}/rss/index.xml", f"https://www.{domein}/rss",
            f"https://www.{domein}/nl/rss.xml", f"https://www.{domein}/rss.xml",
            f"https://www.{domein}/feed"]


def _sleutel(tekst):
    tekst = unicodedata.normalize("NFKD", tekst or "")
    tekst = "".join(c for c in tekst if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", tekst.lower())


def omroep_voor_provincie(provincie, lat=None):
    oid = PROVINCIE_NAAR_OMROEP.get(_sleutel(provincie))
    if oid == "ZH":
        return "omroepwest" if (lat or 0) >= 52.0 else "rijnmond"
    return oid


# ==========================================================================
# Interesses (voor "Aanbevolen voor u")
#   woord*  = alles wat met dit woord begint  (voetbal* -> voetbalclub)
#   woord   = precies dit woord (of meervoud)
# ==========================================================================

INTERESSES = [
    ("zorg", "Gezondheid & zorg", ["zorg", "zorgverzeker*", "ouderenzorg", "thuiszorg", "gezondheid*",
                                   "ziekenhui*", "huisarts*", "artsen", "medicijn*", "dementie", "kanker",
                                   "vaccin*", "griep*", "patiënt*", "patient*", "verpleeg*", "mantelzorg*",
                                   "ggd", "rivm", "verzorgingshui*"]),
    ("geld", "Pensioen & geld", ["pensioen*", "aow", "belasting*", "inflatie", "koopkracht", "toeslag*",
                                 "spaarder*", "spaarrente", "hypothe*", "energierekening*", "energieprijs*",
                                 "boodschappen", "prijzen", "rente", "uitkering*", "bank", "banken"]),
    ("koningshuis", "Koningshuis", ["koning", "koningin", "koninklijk*", "prinses", "prins",
                                    "willem-alexander", "máxima", "maxima", "amalia", "beatrix", "koningsdag"]),
    ("voetbal", "Voetbal", ["voetbal*", "eredivisie", "ajax", "psv", "feyenoord", "nederlands elftal",
                            "oranjeleeuwinnen", "knvb",
                            "doelpunt*", "champions league", "wk", "ek"]),
    ("sport", "Wielrennen, schaatsen & meer", ["wielren*", "tour de france", "giro", "vuelta", "schaats*",
                                               "elfstedentocht", "tennis*", "formule 1", "verstappen",
                                               "olympisch*", "hockey*", "darts", "zwemmen", "atletiek"]),
    ("weer", "Weer & klimaat", ["knmi", "weerbericht", "weersverwachting", "storm*", "regen", "sneeuw",
                                "hitte*", "onweer", "klimaat*", "overstroming*", "droogte", "gladheid",
                                "code oranje", "code geel", "code rood"]),
    ("verkeer", "Verkeer & reizen", ["trein*", "ns", "prorail", "file*", "verkeer*", "snelweg*", "schiphol",
                                     "vlucht*", "ov", "bus", "rijbewijs", "wegwerkzaamheden"]),
    ("politiek", "Politiek", ["kabinet*", "tweede kamer", "eerste kamer", "minister*", "premier", "partij*",
                              "verkiezing*", "coalitie*", "gemeenteraad", "provinciale staten", "debat*"]),
    ("wonen", "Wonen", ["woning*", "huurwoning*", "huurder*", "huur", "huurprijs*", "huizenprijs*",
                        "huizenmarkt", "nieuwbouw", "ouderenwoning*", "woningnood"]),
    ("misdaad", "Misdaad & rechtspraak", ["politie", "rechter", "rechtbank", "verdachte*", "celstraf",
                                          "gevangenis*", "inbraak", "inbrekers", "oplichting", "oplichter*",
                                          "fraude", "moord", "overval*", "babbeltruc*"]),
    ("cultuur", "Cultuur & televisie", ["film*", "muziek*", "museum", "musea", "concert*", "theater*",
                                        "televisie", "tv", "boek", "boeken", "schrijver*", "zanger*",
                                        "zangeres", "artiest*", "tentoonstelling*", "orkest*"]),
    ("natuur", "Natuur & dieren", ["natuur*", "dieren", "dier", "vogel*", "bos", "bossen", "hond*", "kat",
                                   "katten", "dierentuin*", "wolf", "wolven", "strand*", "tuin*"]),
    ("wetenschap", "Wetenschap & techniek", ["onderzoek*", "wetenschap*", "ruimtevaart", "nasa", "esa",
                                             "kunstmatige intelligentie", "ai", "chatbot*", "technologie*",
                                             "computer*", "internet", "smartphone*", "hacker*", "phishing"]),
    ("wereld", "Wereldnieuws", ["oekraïne", "oekraine", "rusland", "russisch*", "verenigde staten",
                                "amerika*", "europese unie", "eu", "china", "chinees", "israël", "israel",
                                "gaza", "midden-oosten", "navo", "oorlog*"]),
]

INTERESSES_TAAL = {
    "en": {"zorg": ["nhs", "health*", "hospital*", "doctor*", "gp", "dementia", "cancer", "vaccin*", "flu", "patient*", "nurse*", "care home*", "carer*", "medicine*"],
           "geld": ["pension*", "tax*", "inflation", "cost of living", "energy bill*", "interest rate*", "mortgage*", "savings", "bank*", "benefit*", "prices", "budget"],
           "koningshuis": ["king", "queen", "royal*", "prince", "princess", "charles", "camilla", "william", "kate", "buckingham"],
           "voetbal": ["football", "premier league", "fa cup", "england", "goal*", "champions league", "world cup", "euros", "manager", "striker"],
           "sport": ["cycling", "tour de france", "tennis", "wimbledon", "formula 1", "f1", "olympic*", "cricket", "rugby", "golf", "snooker", "darts", "athletics"],
           "weer": ["met office", "weather", "storm*", "rain", "snow", "heatwave", "flood*", "climate", "drought", "wind*", "warning*"],
           "verkeer": ["train*", "rail*", "motorway*", "traffic", "airport*", "flight*", "bus*", "road*", "strike*", "heathrow"],
           "politiek": ["government", "parliament", "minister*", "prime minister", "labour", "conservative*", "election*", "mp", "mps", "downing street", "starmer"],
           "wonen": ["housing", "house price*", "rent*", "renter*", "tenant*", "landlord*", "homes", "home owner*"],
           "misdaad": ["police", "court", "judge", "jail*", "prison*", "burglar*", "fraud", "scam*", "murder", "arrest*", "sentenced"],
           "cultuur": ["film*", "music", "museum*", "concert*", "theatre", "television", "tv", "book*", "author*", "singer*", "artist*", "exhibition*"],
           "natuur": ["nature", "wildlife", "animal*", "bird*", "forest*", "dog*", "cat*", "zoo", "garden*", "beach*", "countryside"],
           "wetenschap": ["science", "research*", "space", "nasa", "artificial intelligence", "ai", "technology", "computer*", "internet", "smartphone*", "hacker*"],
           "wereld": ["ukraine", "russia*", "united states", "america*", "trump", "china", "israel", "gaza", "nato", "war", "europe*", "eu"]},
    "de": {"zorg": ["gesundheit*", "krankenhaus*", "klinik*", "arzt", "ärzte", "pflege*", "demenz", "krebs", "impf*", "grippe", "patient*", "krankenkasse*", "medikament*"],
           "geld": ["rente*", "steuer*", "inflation", "preise", "energiepreis*", "zins*", "sparer*", "bank*", "bürgergeld", "mieten", "haushalt"],
           "koningshuis": ["könig*", "royal*", "prinz*", "prinzessin*", "adel*", "königshaus"],
           "voetbal": ["fußball", "bundesliga", "dfb", "nationalmannschaft", "tor", "tore", "champions league", "wm", "em", "trainer", "bayern", "dortmund"],
           "sport": ["radsport", "tour de france", "tennis", "formel 1", "olympi*", "handball", "biathlon", "skispringen", "leichtathletik", "eishockey"],
           "weer": ["dwd", "wetter", "unwetter", "sturm*", "regen", "schnee", "hitze*", "hochwasser", "klima*", "dürre", "glätte", "gewitter"],
           "verkeer": ["bahn", "zug", "züge", "autobahn*", "stau*", "verkehr*", "flughafen*", "flug*", "streik*", "deutsche bahn", "öpnv"],
           "politiek": ["bundesregierung", "bundestag", "minister*", "kanzler*", "partei*", "wahl*", "koalition*", "cdu", "spd", "grüne", "afd", "fdp"],
           "wonen": ["wohnung*", "miete*", "mieter*", "wohnungsmarkt", "immobilien*", "neubau", "wohnungsnot"],
           "misdaad": ["polizei", "gericht*", "richter*", "verdächtig*", "haft*", "gefängnis*", "einbruch*", "betrug*", "mord*", "festnahme*", "prozess"],
           "cultuur": ["film*", "musik*", "museum", "museen", "konzert*", "theater*", "fernsehen", "buch", "bücher", "autor*", "sänger*", "ausstellung*"],
           "natuur": ["natur*", "tier*", "vogel*", "vögel", "wald", "wälder", "hund*", "katze*", "zoo", "garten*", "wolf", "wölfe"],
           "wetenschap": ["forschung*", "wissenschaft*", "raumfahrt", "künstliche intelligenz", "ki", "technik", "computer*", "internet", "smartphone*", "hacker*"],
           "wereld": ["ukraine", "russland", "russisch*", "usa", "vereinigte staaten", "trump", "china", "israel", "gaza", "nato", "krieg*", "eu"]},
    "fr": {"zorg": ["santé", "hôpita*", "médecin*", "soins", "démence", "alzheimer", "cancer", "vaccin*", "grippe", "patient*", "infirmi*", "ehpad", "médicament*"],
           "geld": ["retraite*", "impôt*", "inflation", "pouvoir d'achat", "prix", "énergie", "taux", "épargne", "livret a", "banque*", "allocation*"],
           "koningshuis": ["roi", "reine", "royal*", "prince*", "princesse*", "monarchie"],
           "voetbal": ["football", "ligue 1", "psg", "om", "équipe de france", "bleus", "but", "buts", "ligue des champions", "coupe du monde", "mbappé"],
           "sport": ["cyclisme", "tour de france", "tennis", "roland-garros", "formule 1", "olympi*", "rugby", "handball", "biathlon", "athlétisme", "ski"],
           "weer": ["météo", "météo-france", "tempête*", "pluie*", "neige", "canicule", "inondation*", "climat*", "sécheresse", "orage*", "vigilance"],
           "verkeer": ["sncf", "train*", "tgv", "autoroute*", "circulation", "bouchon*", "aéroport*", "vol", "vols", "grève*", "transports"],
           "politiek": ["gouvernement", "assemblée", "sénat", "ministre*", "premier ministre", "président", "macron", "parti*", "élection*", "député*"],
           "wonen": ["logement*", "loyer*", "locataire*", "immobilier", "maison*", "appartement*", "hlm"],
           "misdaad": ["police", "gendarmerie", "tribunal", "juge*", "suspect*", "prison", "cambriolage*", "escroquerie*", "fraude", "meurtre", "garde à vue"],
           "cultuur": ["film*", "cinéma", "musique", "musée*", "concert*", "théâtre", "télévision", "livre*", "écrivain*", "chanteu*", "artiste*", "exposition*"],
           "natuur": ["nature", "animal", "animaux", "oiseau*", "forêt*", "chien*", "chat", "chats", "zoo", "jardin*", "loup*", "plage*"],
           "wetenschap": ["recherche*", "science*", "espace", "nasa", "intelligence artificielle", "ia", "technologie*", "ordinateur*", "internet", "smartphone*", "pirate*"],
           "wereld": ["ukraine", "russie", "russe*", "états-unis", "trump", "chine", "israël", "gaza", "otan", "guerre*", "europe*", "ue"]},
}

STOPWOORDEN = set("""
aan aanbod achter af al alle alles als altijd andere anders ben bij binnen boven daar daarom dan dat de der
deze die dit doch doen door dus een eens eerste en er even geen gehad geweest gewoon haar had hadden heb hebben
heeft hem het hier hij hoe hun iets ik in is ja je jij jou kan kon kunnen laat later maar meer men met mij mijn
moet moeten na naar naast niet niets nog nooit nu of om omdat onder ons ook op over reeds rond samen sinds
sommige toch toen tot tussen uit uw van veel voor vooral wat wel welk welke werd werden wie wij wil wilde wilt
worden wordt zal ze zei zelf zich zij zijn zo zoals zonder zou zouden zullen zegt zeggen volgens jaar jaren
procent miljoen miljard euro week weken dag dagen vandaag gisteren morgen nieuw nieuwe eerder komende vorige
grote groot kleine klein goed slecht extra steeds weer echter waar waarom wanneer twee drie vier vijf zes
zeven acht negen tien honderd duizend mensen mens land landen gaat gaan komt komen krijgt krijgen staat staan
blijkt blijft heel hele helemaal minder meest eigen maken maakt gemaakt laten tegen tijdens vanaf vanwege
""".split())

# Ook veelvoorkomende woorden in het Engels, Duits en Frans, zodat "Lijkt op wat u eerder las" in elke taal werkt
STOPWOORDEN |= set("""
the and for that with from this have has had are was were will would could should their there they them what when
where which while about after before into over under than then also just more most some such only other very been
being says said year years week people today first last news says told live latest
der die das und für mit von dem den des ein eine einer eines nicht auch auf aus bei nach über unter wird werden
wurde wurden haben hatte sind war waren noch mehr wie wenn weil dass sich sie ihr ihre jahr jahre heute neue neuen
les des une pour dans avec sur par plus pas que qui est sont été être avoir fait mais comme aussi tout tous
leur leurs cette ces son ses aux après avant entre sans selon depuis encore année années ans jour aujourd'hui
""".split())

_WOORD = re.compile(r"[^\W\d_][\w\-']*", re.U)


def woorden(tekst):
    uit = []
    for m in _WOORD.findall((tekst or "").lower()):
        m = m.strip("-'")
        if len(m) >= 4 and m not in STOPWOORDEN:
            uit.append(m)
    return uit


def maak_regex(trefwoorden):
    delen = []
    for w in trefwoorden:
        w = (w or "").strip().lower()
        prefix = w.endswith("*")
        w = w.rstrip("*").strip()
        if len(w) < 2:
            continue
        e = re.escape(w).replace(r"\ ", r"\s+")
        delen.append(e + (r"\w*" if prefix else r"(?:s|en|e|'s)?"))
    if not delen:
        return None
    return re.compile(r"\b(?:" + "|".join(delen) + r")\b", re.I)


# ==========================================================================
# Bestanden en instellingen
# ==========================================================================

def data_map():
    basis = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    pad = os.path.join(basis, "NieuwsVoorIedereen")
    try:
        os.makedirs(pad, exist_ok=True)
    except OSError:
        pad = tempfile.gettempdir()
    return pad


STANDAARD_INSTELLINGEN = {
    "woonplaats": "", "provincie": "", "lat": None, "lon": None, "omroep": "auto",
    "tekstgrootte": 16, "hoog_contrast": False, "volledig_scherm": False,
    "rubrieken": ["algemeen", "regio", "binnenland", "buitenland", "economie", "sport",
                  "opmerkelijk", "weer"],
    "interesses": [], "eigen_woorden": "", "afbeeldingen": True,
    "verversen_minuten": 15, "voorleessnelheid": "normaal", "eerste_start": True,
    "startpagina": "home", "thema": "auto", "uitslagen": True, "regio_alleen_stad": False, "spel_meldingen": "1", "spel_moment": "middag", "gezien_versie": "", "vorige_versie": "", "achtergrond": True, "opstarten": True, "tv_modus": False, "tv_rand": "middel", "update_notities": {"versie": "", "tekst": ""},
    "geluiden": True, "geluid_volume": "normaal", "animaties": True,
    "ochtendoverzicht": True, "ochtend_datum": "", "meldingen": True, "stem": "nl-NL-FennaNeural",
    "hulp_email": "", "eenvoudig": False, "meescrollen": True, "taal": "en", "land": "GB", "taalgekozen": False, "inst_versie": 0,
    "lettertype": "standaard", "accent": "blauw", "regelafstand": "normaal", "letterafstand": "normaal",
    "grote_cursor": False, "klok12": False, "home_carrousel": True, "home_inhetkort": True,
    "home_interesses": True, "home_snel": True, "knoppen_groot": False,
}


def _lees_json(pad, pogingen=1):
    """Leest een JSON-bestand. Zit het bestand even vast (bijvoorbeeld door de virusscanner
    vlak na een update), dan wordt het een paar keer opnieuw geprobeerd."""
    for poging in range(pogingen):
        try:
            with open(pad, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict):
                return d
            return None
        except FileNotFoundError:
            return None
        except Exception:
            if poging < pogingen - 1:
                time.sleep(0.4)
    raise ValueError("onleesbaar")


INST_RESERVE = "instellingen.reserve.json"


def laad_instellingen():
    inst = json.loads(json.dumps(STANDAARD_INSTELLINGEN))
    map_ = data_map()
    pad, reserve = os.path.join(map_, "instellingen.json"), os.path.join(map_, INST_RESERVE)
    opgeslagen = None
    try:
        opgeslagen = _lees_json(pad, pogingen=8)
    except ValueError:
        # onleesbaar: niet overschrijven maar apart zetten, en de reservekopie gebruiken
        try:
            os.replace(pad, os.path.join(map_, f"instellingen.onleesbaar-{int(time.time())}.json"))
        except OSError:
            pass
    if opgeslagen is None:
        try:
            opgeslagen = _lees_json(reserve, pogingen=3)
        except ValueError:
            opgeslagen = None
    if isinstance(opgeslagen, dict):
        for k in inst:
            if k in opgeslagen:
                inst[k] = opgeslagen[k]
    inst["tekstgrootte"] = max(12, min(40, int(inst.get("tekstgrootte") or 16)))
    if int(inst.get("inst_versie") or 0) < 2:
        # versie 10.1: de standaard letters zijn iets kleiner, zodat de voorpagina op het scherm past
        if inst["tekstgrootte"] == 18:
            inst["tekstgrootte"] = 16
        inst["inst_versie"] = 2
    return inst


def _schrijf_json(pad, data):
    tekst = json.dumps(data, ensure_ascii=False, indent=2)
    for poging in range(6):
        try:
            with open(pad + ".tmp", "w", encoding="utf-8") as fh:
                fh.write(tekst)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(pad + ".tmp", pad)
            return True
        except Exception:
            time.sleep(0.25)
    return False


def bewaar_instellingen(inst):
    """Bewaart de instellingen, plus een reservekopie (zo raakt niemand zijn woonplaats kwijt)."""
    map_ = data_map()
    if _schrijf_json(os.path.join(map_, "instellingen.json"), inst):
        _schrijf_json(os.path.join(map_, INST_RESERVE), inst)


# ==========================================================================
# Internet en tekst
# ==========================================================================

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NieuwsVoorIedereen/" + VERSIE)


def _ssl_context():
    """Windows mist soms tussencertificaten (CERTIFICATE_VERIFY_FAILED). Daarom gebruiken we naast
    de certificaten van Windows ook de meegeleverde lijst van certifi."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


_SSL = None


def haal_op(url, timeout=15, max_bytes=8_000_000, extra_koppen=None):
    global _SSL
    if _SSL is None:
        _SSL = _ssl_context()
    taal = (globals().get("LAND") or {}).get("code", "NL")
    accept = {"GB": "en-GB,en;q=0.9", "DE": "de-DE,de;q=0.9", "FR": "fr-FR,fr;q=0.9"}.get(taal, "nl-NL,nl;q=0.9")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": accept, **(extra_koppen or {})})
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
        data = r.read(max_bytes)
        charset = r.headers.get_content_charset()
    return data, charset


def schoon(tekst):
    if not tekst:
        return ""
    return tekst.replace("​", "").replace("\xa0", " ")


class _HtmlNaarTekst(HTMLParser):
    BLOK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
            "tr", "section", "article", "blockquote", "figcaption", "table"}
    OVERSLAAN = {"script", "style", "noscript", "iframe", "figure", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.delen, self.overslaan = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.OVERSLAAN:
            self.overslaan += 1
        elif tag in self.BLOK and not self.overslaan:
            self.delen.append("\n")
            if tag == "li":
                self.delen.append("•  ")

    def handle_endtag(self, tag):
        if tag in self.OVERSLAAN:
            self.overslaan = max(0, self.overslaan - 1)
        elif tag in self.BLOK and not self.overslaan:
            self.delen.append("\n")

    def handle_data(self, data):
        if not self.overslaan:
            self.delen.append(data)


def html_naar_tekst(inhoud):
    if not inhoud:
        return ""
    p = _HtmlNaarTekst()
    try:
        p.feed(inhoud)
        p.close()
    except Exception:
        return schoon(re.sub(r"<[^>]+>", " ", inhoud))
    regels = [" ".join(r.split()) for r in "".join(p.delen).split("\n")]
    return schoon("\n\n".join(r for r in regels if r and r != "•"))


class _ArtikelParser(HTMLParser):
    """Haalt de lopende tekst (alinea's) uit een nieuwspagina."""
    OVERSLAAN = {"script", "style", "noscript", "nav", "footer", "aside", "form", "button", "svg", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.overslaan = self.in_artikel = 0
        self.in_p = self.p_in_artikel = False
        self.huidig, self.alle, self.artikel = [], [], []

    def _sluit_p(self):
        if self.in_p:
            t = " ".join("".join(self.huidig).split())
            if len(t) >= 30:
                self.alle.append(t)
                if self.p_in_artikel:
                    self.artikel.append(t)
        self.in_p, self.huidig = False, []

    def handle_starttag(self, tag, attrs):
        if tag in self.OVERSLAAN:
            self.overslaan += 1
        elif tag == "article":
            self.in_artikel += 1
        elif tag == "p" and not self.overslaan:
            self._sluit_p()
            self.in_p, self.p_in_artikel = True, self.in_artikel > 0
        elif tag == "br" and self.in_p:
            self.huidig.append(" ")

    def handle_endtag(self, tag):
        if tag in self.OVERSLAAN:
            self.overslaan = max(0, self.overslaan - 1)
        elif tag == "article":
            self.in_artikel = max(0, self.in_artikel - 1)
        elif tag == "p":
            self._sluit_p()

    def handle_data(self, data):
        if self.in_p and not self.overslaan:
            self.huidig.append(data)


def haal_artikeltekst(url):
    data, charset = haal_op(url, timeout=15)
    p = _ArtikelParser()
    p.feed(data.decode(charset or "utf-8", errors="replace"))
    p.close()
    alineas = p.artikel if len(p.artikel) >= 2 else p.alle
    gezien, uit = set(), []
    for a in alineas:
        if a in gezien or ("cookie" in a.lower() and len(a) < 250):
            continue
        gezien.add(a)
        uit.append(a)
    return schoon("\n\n".join(uit))


def lees_datum(tekst):
    if not tekst:
        return None
    try:
        d = parsedate_to_datetime(tekst.strip())
    except Exception:
        d = None
    if d is None:
        try:
            d = datetime.fromisoformat(tekst.strip().replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone()


def _lokaal(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def maak_id(link, bron, titel):
    return link or ("x:" + hashlib.sha1(f"{bron}|{titel}".encode("utf-8")).hexdigest())


def lees_feed(data, bron, rubriek=""):
    """Leest een RSS- of Atom-feed en geeft een lijst met berichten terug."""
    root = ET.fromstring(data)
    berichten = []
    for el in root.iter():
        if _lokaal(el.tag) not in ("item", "entry"):
            continue
        b = {"titel": "", "link": "", "html": "", "datum": None, "foto": "", "bron": bron,
             "rubriek": rubriek}
        for kind in el:
            k = _lokaal(kind.tag)
            media = "mrss" in str(kind.tag)
            tekst = (kind.text or "").strip()
            if k == "title" and not media:
                b["titel"] = tekst
            elif k == "link":
                href = kind.get("href")
                if href and kind.get("rel", "alternate") == "alternate":
                    b["link"] = href
                elif tekst and not b["link"]:
                    b["link"] = tekst
            elif k in ("description", "summary", "encoded", "content") and not media:
                if len(tekst) > len(b["html"]):
                    b["html"] = tekst
            elif k in ("pubDate", "published", "updated", "date"):
                b["datum"] = b["datum"] or lees_datum(tekst)
            elif k == "enclosure":
                if (kind.get("type") or "image").startswith("image") and kind.get("url"):
                    b["foto"] = b["foto"] or kind.get("url")
        if not b["foto"]:
            for sub in el.iter():
                u = sub.get("url")
                if sub is el or "mrss" not in str(sub.tag) or not u:
                    continue
                if ((sub.get("type") or "").startswith("image") or sub.get("medium") == "image"
                        or _lokaal(sub.tag) == "thumbnail" or re.search(r"\.(jpe?g|png|webp)", u, re.I)):
                    b["foto"] = u
                    break
        if not b["foto"] and b["html"]:
            m = re.search(r"<img[^>]+src=[\"']([^\"']+)", b["html"], re.I)
            if m:
                b["foto"] = htmlmod.unescape(m.group(1))
        if b["foto"].startswith("//"):
            b["foto"] = "https:" + b["foto"]
        b["titel"] = " ".join(schoon(htmlmod.unescape(b["titel"])).split())
        if not b["titel"]:
            continue
        b["tekst"] = html_naar_tekst(b.pop("html"))
        b["id"] = maak_id(b["link"], bron, b["titel"])
        berichten.append(b)
    berichten.sort(key=lambda x: x["datum"].timestamp() if x["datum"] else 0, reverse=True)
    return berichten


def haal_feed(urls, bron, rubriek=""):
    laatste_fout = None
    for u in urls:
        try:
            data, _ = haal_op(u)
            items = lees_feed(data, bron, rubriek)
            if items:
                return items, u
        except Exception as e:
            laatste_fout = e
    raise laatste_fout or RuntimeError("Geen berichten gevonden")


# ==========================================================================
# Datum en tijd in het Nederlands
# ==========================================================================

DAGEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MAANDEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli",
           "augustus", "september", "oktober", "november", "december"]


def datum_lang(d):
    return f"{DAGEN[d.weekday()]} {d.day} {MAANDEN[d.month - 1]} {d.year}"


def begroeting(uur):
    return ("Goedenacht" if uur < 6 else "Goedemorgen" if uur < 12
            else "Goedemiddag" if uur < 18 else "Goedenavond")


def wanneer(d):
    if not d:
        return ""
    nu = datetime.now(d.tzinfo)
    sec = (nu - d).total_seconds()
    if sec < 60:
        return "zojuist"
    if sec < 3600:
        m = int(sec // 60)
        return "1 minuut geleden" if m == 1 else f"{m} minuten geleden"
    if d.date() == nu.date():
        return f"{int(sec // 3600)} uur geleden"
    if d.date() == (nu - timedelta(days=1)).date():
        return f"gisteren om {d:%H:%M}"
    if d.year == nu.year:
        return f"{d.day} {MAANDEN[d.month - 1]} om {d:%H:%M}"
    return f"{d.day} {MAANDEN[d.month - 1]} {d.year}"


def kort(tekst, n=200):
    if not tekst:
        return ""
    eerste = tekst.split("\n")[0]
    return eerste if len(eerste) <= n else eerste[:n].rsplit(" ", 1)[0] + "…"


# ==========================================================================
# Het weer (Open-Meteo, gratis en zonder account)
# ==========================================================================

WEER_CODES = {
    0: ("☀", "Zonnig"), 1: ("☀", "Overwegend zonnig"), 2: ("⛅", "Half bewolkt"),
    3: ("☁", "Bewolkt"), 45: ("≡", "Mist"), 48: ("≡", "Mist met rijp"),
    51: ("☂", "Lichte motregen"), 53: ("☂", "Motregen"), 55: ("☂", "Dichte motregen"),
    56: ("☂", "Aanvriezende motregen, kans op gladheid"), 57: ("☂", "Aanvriezende motregen, kans op gladheid"),
    61: ("☂", "Lichte regen"), 63: ("☂", "Regen"), 65: ("☂", "Zware regen"),
    66: ("☂", "IJzel, kans op gladheid"), 67: ("☂", "IJzel, kans op gladheid"),
    71: ("❄", "Lichte sneeuw"), 73: ("❄", "Sneeuw"), 75: ("❄", "Zware sneeuw"), 77: ("❄", "Korrelsneeuw"),
    80: ("☂", "Lichte regenbuien"), 81: ("☂", "Regenbuien"), 82: ("☂", "Zware regenbuien"),
    85: ("❄", "Lichte sneeuwbuien"), 86: ("❄", "Zware sneeuwbuien"),
    95: ("⚡", "Onweer"), 96: ("⚡", "Onweer met hagel"), 99: ("⚡", "Zwaar onweer met hagel"),
}
WIND_RICHTING = ["noorden", "noordoosten", "oosten", "zuidoosten", "zuiden", "zuidwesten", "westen", "noordwesten"]


def weer_omschrijving(code, is_dag=True):
    code = int(code or 0)
    if not is_dag and code in (0, 1):
        return "☾", "Helder" if code == 0 else "Overwegend helder"
    return WEER_CODES.get(code, ("☁", "Bewolkt"))


def beaufort(kmh):
    return sum(1 for g in (1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118) if (kmh or 0) >= g)


def windrichting(graden):
    return WIND_RICHTING[int(((graden or 0) + 22.5) // 45) % 8]


_PLAATS_CACHE = {}


_ZOEK_TAAL = {"NL": "nl", "GB": "en", "DE": "de", "FR": "fr"}


def zoek_plaats(naam):
    """Zoekt plaatsen in Nederland. Werkt ook met een deel van de naam (vanaf 2 letters)."""
    naam = (naam or "").strip()
    sleutel = ((globals().get("LAND") or {}).get("code", "NL") + ":" + naam).lower()
    if len(naam) < 2:
        return []
    if sleutel in _PLAATS_CACHE:
        return _PLAATS_CACHE[sleutel]
    land = (globals().get("LAND") or {}).get("code", "NL")
    q = urllib.parse.urlencode({"name": naam, "count": 10, "language": _ZOEK_TAAL.get(land, "nl"), "countryCode": land, "format": "json"})
    data, _ = haal_op("https://geocoding-api.open-meteo.com/v1/search?" + q)
    uit = []
    for r in json.loads(data.decode("utf-8")).get("results") or []:
        if r.get("country_code", land).upper() != land:
            continue
        uit.append({"naam": r.get("name", naam), "provincie": r.get("admin1", ""), "gemeente": r.get("admin2", ""),
                    "lat": float(r["latitude"]), "lon": float(r["longitude"])})
    # Plaatsen die beginnen met wat er getypt is eerst, dubbele namen weg
    gezien, schoon = set(), []
    for r in sorted(uit, key=lambda r: not r["naam"].lower().startswith(naam.lower())):
        k = (r["naam"], r["provincie"])
        if k not in gezien:
            gezien.add(k)
            schoon.append(r)
    if len(_PLAATS_CACHE) > 500:
        _PLAATS_CACHE.clear()
    _PLAATS_CACHE[sleutel] = schoon[:8]
    return schoon[:8]


def haal_weer(lat, lon):
    q = urllib.parse.urlencode({
        "latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,"
                   "wind_direction_10m,precipitation,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "hourly": "temperature_2m,weather_code,precipitation_probability,is_day",
        "minutely_15": "precipitation",
        "timezone": (globals().get("LAND") or {}).get("tz", "Europe/Amsterdam"), "forecast_days": 6, "wind_speed_unit": "kmh"})
    data, _ = haal_op("https://api.open-meteo.com/v1/forecast?" + q)
    return json.loads(data.decode("utf-8"))


# ==========================================================================
# Archief: alle berichten, gelezen, bewaard en uw interesseprofiel
# ==========================================================================

class Archief:
    KOL = "a.id, a.titel, a.tekst, a.link, a.datum, a.bron, a.rubriek, a.foto"

    def __init__(self, pad):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(pad, check_same_thread=False, timeout=15)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS artikelen(id TEXT PRIMARY KEY, titel TEXT, tekst TEXT, link TEXT,
                datum REAL, bron TEXT, rubriek TEXT, foto TEXT, opgehaald REAL);
            CREATE INDEX IF NOT EXISTS idx_datum ON artikelen(datum);
            CREATE TABLE IF NOT EXISTS gelezen(id TEXT PRIMARY KEY, tijd REAL);
            CREATE TABLE IF NOT EXISTS bewaard(id TEXT PRIMARY KEY, tijd REAL);
            CREATE TABLE IF NOT EXISTS profiel(woord TEXT PRIMARY KEY, gewicht REAL);
            CREATE TABLE IF NOT EXISTS meta(sleutel TEXT PRIMARY KEY, waarde TEXT);
        """)
        self.fts = False
        for sql in ("CREATE VIRTUAL TABLE IF NOT EXISTS zoek USING fts5(titel, tekst, "
                    "tokenize='unicode61 remove_diacritics 2')",
                    "CREATE VIRTUAL TABLE IF NOT EXISTS zoek USING fts5(titel, tekst)"):
            try:
                self.db.execute(sql)
                self.fts = True
                break
            except sqlite3.OperationalError:
                continue
        self.db.commit()
        self.gelezen = {r[0] for r in self.db.execute("SELECT id FROM gelezen")}
        self.bewaard = {r[0] for r in self.db.execute("SELECT id FROM bewaard")}

    @staticmethod
    def _item(r):
        return {"id": r[0], "titel": r[1], "tekst": r[2] or "", "link": r[3] or "",
                "datum": datetime.fromtimestamp(r[4]).astimezone() if r[4] else None,
                "bron": r[5] or "", "rubriek": r[6] or "", "foto": r[7] or ""}

    def _alle(self, sql, args=()):
        with self.lock:
            return [self._item(r) for r in self.db.execute(sql, args)]

    # --- opslaan ---
    def bewaar_items(self, items):
        with self.lock:
            nu = time.time()
            cur = self.db.cursor()
            for it in items:
                ts = it["datum"].timestamp() if it.get("datum") else nu
                cur.execute("INSERT OR IGNORE INTO artikelen(id,titel,tekst,link,datum,bron,rubriek,foto,opgehaald)"
                            " VALUES(?,?,?,?,?,?,?,?,?)",
                            (it["id"], it["titel"], it.get("tekst", ""), it.get("link", ""), ts, it.get("bron", ""),
                             it.get("rubriek", ""), it.get("foto", ""), nu))
                if cur.rowcount == 1:
                    if self.fts:
                        cur.execute("INSERT INTO zoek(rowid, titel, tekst) VALUES(?,?,?)",
                                    (cur.lastrowid, it["titel"], it.get("tekst", "")))
                else:
                    r = it.get("rubriek", "")
                    if r and r != "algemeen":
                        cur.execute("UPDATE artikelen SET rubriek=? WHERE id=? AND rubriek='algemeen'", (r, it["id"]))
                    self._tekst_bij(cur, it["id"], it.get("tekst", ""))
            self.db.commit()

    def _tekst_bij(self, cur, aid, tekst):
        rij = cur.execute("SELECT rowid, length(tekst), titel FROM artikelen WHERE id=?", (aid,)).fetchone()
        if not rij or not tekst or len(tekst) <= (rij[1] or 0):
            return
        cur.execute("UPDATE artikelen SET tekst=? WHERE id=?", (tekst, aid))
        if self.fts:
            cur.execute("DELETE FROM zoek WHERE rowid=?", (rij[0],))
            cur.execute("INSERT INTO zoek(rowid, titel, tekst) VALUES(?,?,?)", (rij[0], rij[2], tekst))

    def werk_tekst_bij(self, aid, tekst):
        with self.lock:
            self._tekst_bij(self.db.cursor(), aid, tekst)
            self.db.commit()

    def markeer_gelezen(self, aid):
        with self.lock:
            self.gelezen.add(aid)
            self.db.execute("INSERT OR REPLACE INTO gelezen VALUES(?,?)", (aid, time.time()))
            self.db.commit()

    def zet_bewaard(self, item, aan):
        with self.lock:
            if aan:
                self.bewaar_items([item])
                self.db.execute("INSERT OR REPLACE INTO bewaard VALUES(?,?)", (item["id"], time.time()))
                self.bewaard.add(item["id"])
            else:
                self.db.execute("DELETE FROM bewaard WHERE id=?", (item["id"],))
                self.bewaard.discard(item["id"])
            self.db.commit()

    # --- opvragen ---
    def artikel(self, aid):
        r = self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE a.id=?", (aid,))
        return r[0] if r else None

    def per_rubriek(self, rubriek, limiet=60):
        return self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE a.rubriek=? ORDER BY a.datum DESC LIMIT ?",
                          (rubriek, limiet))

    def bewaarde(self):
        return self._alle(f"SELECT {self.KOL} FROM bewaard b JOIN artikelen a ON a.id=b.id ORDER BY b.tijd DESC")

    def recent(self, uren=72, limiet=1500):
        return self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE a.datum>? ORDER BY a.datum DESC LIMIT ?",
                          (time.time() - uren * 3600, limiet))

    def per_dag(self, dag):
        return self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE date(a.datum,'unixepoch','localtime')=? "
                          "ORDER BY a.datum DESC", (dag,))

    def tussen(self, van, tot, limiet=300):
        return self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE a.datum BETWEEN ? AND ? "
                          "ORDER BY a.datum DESC LIMIT ?", (van, tot, limiet))

    def zoek(self, term, limiet=150):
        termen = re.findall(r"\w+", (term or "").lower())
        if not termen:
            return []
        if self.fts:
            q = " ".join('"' + t.replace('"', "") + '"*' for t in termen)
            try:
                return self._alle(f"SELECT {self.KOL} FROM zoek JOIN artikelen a ON a.rowid=zoek.rowid "
                                  "WHERE zoek MATCH ? ORDER BY a.datum DESC LIMIT ?", (q, limiet))
            except sqlite3.OperationalError:
                pass
        voorw = " AND ".join("(lower(a.titel) LIKE ? OR lower(a.tekst) LIKE ?)" for _ in termen)
        args = []
        for t in termen:
            args += [f"%{t}%", f"%{t}%"]
        return self._alle(f"SELECT {self.KOL} FROM artikelen a WHERE {voorw} ORDER BY a.datum DESC LIMIT ?",
                          args + [limiet])

    def dagen(self, limiet=30):
        with self.lock:
            return list(self.db.execute(
                "SELECT date(datum,'unixepoch','localtime') d, count(*) FROM artikelen "
                "GROUP BY d ORDER BY d DESC LIMIT ?", (limiet,)))

    def statistiek(self):
        with self.lock:
            n, eerste = self.db.execute("SELECT count(*), min(datum) FROM artikelen").fetchone()
        return n or 0, (datetime.fromtimestamp(eerste) if eerste else None)

    def bewaarde_fotos(self):
        with self.lock:
            return {r[0] for r in self.db.execute(
                "SELECT a.foto FROM bewaard b JOIN artikelen a ON a.id=b.id WHERE a.foto<>''")}

    # --- profiel ---
    def profiel_laad(self):
        with self.lock:
            return {w: g for w, g in self.db.execute("SELECT woord, gewicht FROM profiel")}

    def profiel_opslaan(self, profiel):
        with self.lock:
            self.db.execute("DELETE FROM profiel")
            self.db.executemany("INSERT INTO profiel VALUES(?,?)", list(profiel.items()))
            self.db.commit()

    def meta(self, sleutel, waarde=None):
        with self.lock:
            if waarde is None:
                r = self.db.execute("SELECT waarde FROM meta WHERE sleutel=?", (sleutel,)).fetchone()
                return r[0] if r else None
            self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (sleutel, str(waarde)))
            self.db.commit()

    # --- onderhoud ---
    def opruimen(self, dagen=400):
        with self.lock:
            self.db.execute("DELETE FROM artikelen WHERE datum<? AND id NOT IN (SELECT id FROM bewaard)",
                            (time.time() - dagen * 86400,))
            if self.fts:
                self.db.execute("DELETE FROM zoek WHERE rowid NOT IN (SELECT rowid FROM artikelen)")
            self.db.commit()

    def wis_niet_bewaard(self):
        with self.lock:
            self.db.execute("DELETE FROM artikelen WHERE id NOT IN (SELECT id FROM bewaard)")
            if self.fts:
                self.db.execute("DELETE FROM zoek WHERE rowid NOT IN (SELECT rowid FROM artikelen)")
            self.db.commit()

    def wis_geschiedenis(self):
        with self.lock:
            self.db.execute("DELETE FROM gelezen")
            self.db.execute("DELETE FROM profiel")
            self.db.commit()
            self.gelezen.clear()

    def sluit(self):
        with self.lock:
            try:
                self.db.close()
            except Exception:
                pass


# ==========================================================================
# Aanbevelingen
# ==========================================================================

class Aanbeveler:
    def __init__(self, archief):
        self.archief = archief
        self.profiel = archief.profiel_laad()
        self.lock = threading.RLock()
        self._thema_cache = (None, [])
        self._verval()

    def _verval(self):
        """Oude interesses tellen langzaam minder mee."""
        nu = time.time()
        try:
            laatst = float(self.archief.meta("verval") or nu)
        except ValueError:
            laatst = nu
        dagen = (nu - laatst) / 86400
        if dagen >= 1:
            f = 0.95 ** dagen
            self.profiel = {w: g * f for w, g in self.profiel.items() if abs(g * f) >= 0.05}
            self.archief.profiel_opslaan(self.profiel)
            self.archief.meta("verval", nu)
        elif self.archief.meta("verval") is None:
            self.archief.meta("verval", nu)

    def leer(self, item, sterkte):
        with self.lock:
            self._leer(item, sterkte)

    def _leer(self, item, sterkte):
        for w in set(woorden(item.get("titel", ""))):
            self.profiel[w] = max(-10.0, min(10.0, self.profiel.get(w, 0.0) + sterkte))
        r = "#rub:" + (item.get("rubriek") or "")
        self.profiel[r] = max(-10.0, min(10.0, self.profiel.get(r, 0.0) + sterkte * 0.5))
        if len(self.profiel) > 2500:
            self.profiel = dict(sorted(self.profiel.items(), key=lambda kv: -abs(kv[1]))[:2000])
        self.archief.profiel_opslaan(self.profiel)

    def themas(self, inst):
        sleutel = (tuple(inst.get("interesses") or []), inst.get("eigen_woorden") or "", (globals().get("LAND") or {}).get("code", "NL"))
        if self._thema_cache[0] == sleutel:
            return self._thema_cache[1]
        lijst = []
        nieuwstaal = {"GB": "en", "DE": "de", "FR": "fr"}.get((globals().get("LAND") or {}).get("code", "NL"))
        for tid, naam, trefw in INTERESSES:
            if tid in sleutel[0]:
                # het nieuws komt in de taal van het gekozen land: zoek dus (ook) op woorden in die taal
                if nieuwstaal:
                    trefw = INTERESSES_TAAL[nieuwstaal].get(tid, []) + [w for w in trefw if " " not in w and len(w) > 4]
                rx = maak_regex(trefw)
                if rx:
                    lijst.append((naam, rx))
        for w in re.split(r"[,;\n]+", sleutel[1]):
            w = w.strip()
            rx = maak_regex([w + "*"]) if len(w) >= 2 else None
            if rx:
                lijst.append((w, rx))
        self._thema_cache = (sleutel, lijst)
        return lijst

    def score(self, it, themas, plaats):
        titel = it.get("titel", "")
        body = (it.get("tekst") or "")[:700]
        s, red = 0.0, []
        for naam, rx in themas:
            if plaats and naam.lower() == plaats[0].lower():
                continue  # de woonplaats telt hieronder al mee
            if rx.search(titel):
                s += 6
                red.append(naam)
            elif rx.search(body):
                s += 3
                red.append(naam)
        if plaats and (plaats[1].search(titel) or plaats[1].search(body)):
            s += 6
            red.insert(0, "Over " + plaats[0])
        elif it.get("rubriek") == "regio":
            s += 2
            red.append("Uit uw regio")
        leer = sum(self.profiel.get(w, 0.0) for w in set(woorden(titel)))
        leer = max(-8.0, min(8.0, leer))
        s += leer
        if leer >= 2:
            red.append("Lijkt op wat u eerder las")
        s += max(-3.0, min(3.0, 0.5 * self.profiel.get("#rub:" + (it.get("rubriek") or ""), 0.0)))
        return s, red

    def aanbevelingen(self, inst, plaats, limiet=40):
        themas = self.themas(inst)
        nu = time.time()
        persoonlijk, overig = [], []
        for it in self.archief.recent(72, 2000):
            if it["id"] in self.archief.gelezen:
                continue
            s, red = self.score(it, themas, plaats)
            leeftijd = (nu - it["datum"].timestamp()) / 3600 if it["datum"] else 48
            totaal = s + 3.0 * math.exp(-leeftijd / 24)
            if s >= 1.5:
                it["reden"] = ", ".join(dict.fromkeys(red[:3]))
                persoonlijk.append((totaal, it))
            elif it.get("rubriek") in ("algemeen", "binnenland", "regio") and s > -2:
                overig.append((totaal, it))
        persoonlijk.sort(key=lambda x: -x[0])
        uit = [it for _, it in persoonlijk[:limiet]]
        if len(uit) < 12:
            overig.sort(key=lambda x: -x[0])
            for _, it in overig[: 12 - len(uit)]:
                it["reden"] = "Belangrijk nieuws"
                uit.append(it)
        return uit

    def gerelateerd(self, item, limiet=4):
        doel = set(woorden(item.get("titel", "") + " " + (item.get("tekst") or "")[:500]))
        titel_w = set(woorden(item.get("titel", "")))
        if not doel:
            return []
        kand = []
        for k in self.archief.recent(24 * 21, 4000):
            if k["id"] == item.get("id") or k["titel"] == item.get("titel"):
                continue
            kw = set(woorden(k["titel"]))
            overlap = len(kw & doel) + len(kw & titel_w)
            if overlap >= 3:
                kand.append((overlap, k["datum"].timestamp() if k["datum"] else 0, k))
        kand.sort(key=lambda x: (-x[0], -x[1]))
        return [k for _, _, k in kand[:limiet]]


# ==========================================================================
# Voorlezen
# ==========================================================================

class Voorlezer:
    SNELHEID = {"langzaam": (-3, 140, 130), "normaal": (0, 175, 160), "snel": (3, 215, 200)}
    PS_SCRIPT = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and "
        "$_.VoiceInfo.Culture.Name -like '__TAAL__*' } | Select-Object -First 1;"
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) };"
        "$s.Rate = __RATE__;"
        "$t = [System.IO.File]::ReadAllText('__PAD__', [System.Text.Encoding]::UTF8);"
        "$s.Speak($t)")

    def __init__(self):
        self.proc = None
        self.bestand = None

    def bezig(self):
        return self.proc is not None and self.proc.poll() is None

    def lees(self, tekst, snelheid="normaal", taal="nl"):
        self.stop()
        tekst = (tekst or "").strip()
        if not tekst:
            return False
        rate, wpm, esp = self.SNELHEID.get(snelheid, self.SNELHEID["normaal"])
        fd, pad = tempfile.mkstemp(suffix=".txt", prefix="nieuws_voorlezen_")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(tekst)
        self.bestand = pad
        stil = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if sys.platform.startswith("win"):
                script = self.PS_SCRIPT.replace("__RATE__", str(rate)).replace("__PAD__", pad.replace("'", "''")).replace(
                    "__TAAL__", taal if taal in ("nl", "en", "de", "fr") else "nl")
                self.proc = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000), **stil)
            elif sys.platform == "darwin":
                self.proc = subprocess.Popen(["say", "-r", str(wpm), "-f", pad], **stil)
            else:
                exe = shutil.which("espeak-ng") or shutil.which("espeak")
                if exe:
                    self.proc = subprocess.Popen([exe, "-v", "nl", "-s", str(esp), "-f", pad], **stil)
                elif shutil.which("spd-say"):
                    self.proc = subprocess.Popen(["spd-say", "-w", "-l", "nl", tekst[:8000]], **stil)
                else:
                    return False
            return True
        except Exception:
            self.proc = None
            return False

    def stop(self):
        if self.bezig():
            try:
                self.proc.terminate()
            except Exception:
                pass
        self.proc = None
        if self.bestand:
            try:
                os.remove(self.bestand)
            except Exception:
                pass
            self.bestand = None


