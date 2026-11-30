#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nieuws voor Iedereen  -  versie 6
=================================
Een rustige, overzichtelijke nieuws-app met grote letters, speciaal gemaakt
voor ouderen. De app opent in een eigen venster: geen browser, geen tabbladen.

Wat kan het?
  * Nederlands nieuws van de NOS en van uw eigen regionale omroep, met foto's
  * "Aanbevolen voor u": berichten die passen bij uw interesses en bij wat u
    eerder las (de app leert wat u leuk vindt)
  * Artikelen bewaren, ook zonder internet terug te lezen
  * Zoeken in oud nieuws: de app bewaart al het nieuws in een archief
  * Het weer voor uw woonplaats, voorlezen, grote letters, hoog contrast

Hoe werkt het?
  Python haalt het nieuws op en bewaart het. Het scherm is een webpagina
  (HTML) die in een eigen programmavenster wordt getoond.

Starten:
    pip install pywebview        (voor het eigen venster, aanbevolen)
    python nieuws_app.py

  Zonder pywebview opent de app in een los Edge- of Chrome-venster zonder
  tabbladen.

Een .exe maken (Windows): dubbelklik op maak_exe.bat, of:
    pip install pyinstaller pywebview
    pyinstaller --onefile --windowed --collect-all webview --name NieuwsVoorIedereen nieuws_app.py
"""

import hashlib
import html as htmlmod
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_NAAM = "Nieuws voor Iedereen"
VERSIE = "10.1"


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
    "startpagina": "home", "thema": "auto", "uitslagen": True, "regio_alleen_stad": False,
    "geluiden": True, "geluid_volume": "normaal", "animaties": True,
    "ochtendoverzicht": True, "ochtend_datum": "", "meldingen": True, "stem": "nl-NL-FennaNeural",
    "hulp_email": "", "eenvoudig": False, "meescrollen": True, "taal": "en", "land": "GB", "taalgekozen": False, "inst_versie": 0,
    "lettertype": "standaard", "accent": "blauw", "regelafstand": "normaal", "letterafstand": "normaal",
    "grote_cursor": False, "klok12": False, "home_carrousel": True, "home_inhetkort": True,
    "home_interesses": True, "home_snel": True, "knoppen_groot": False,
}


def laad_instellingen():
    inst = json.loads(json.dumps(STANDAARD_INSTELLINGEN))
    try:
        with open(os.path.join(data_map(), "instellingen.json"), "r", encoding="utf-8") as fh:
            opgeslagen = json.load(fh)
        if isinstance(opgeslagen, dict):
            for k in inst:
                if k in opgeslagen:
                    inst[k] = opgeslagen[k]
    except Exception:
        pass
    inst["tekstgrootte"] = max(12, min(40, int(inst.get("tekstgrootte") or 16)))
    if int(inst.get("inst_versie") or 0) < 2:
        # versie 10.1: de standaard letters zijn iets kleiner, zodat de voorpagina op het scherm past
        if inst["tekstgrootte"] == 18:
            inst["tekstgrootte"] = 16
        inst["inst_versie"] = 2
    return inst


def bewaar_instellingen(inst):
    pad = os.path.join(data_map(), "instellingen.json")
    try:
        with open(pad + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(inst, fh, ensure_ascii=False, indent=2)
        os.replace(pad + ".tmp", pad)
    except Exception:
        pass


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


def haal_op(url, timeout=15, max_bytes=8_000_000):
    global _SSL
    if _SSL is None:
        _SSL = _ssl_context()
    taal = (globals().get("LAND") or {}).get("code", "NL")
    accept = {"GB": "en-GB,en;q=0.9", "DE": "de-DE,de;q=0.9", "FR": "fr-FR,fr;q=0.9"}.get(taal, "nl-NL,nl;q=0.9")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": accept})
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



# ==========================================================================
# Het scherm (HTML, CSS en JavaScript)
# ==========================================================================

PAGINA = r'''<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nieuws voor Iedereen</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%20512%20512%22%20role%3D%22img%22%20aria-label%3D%22Nieuws%20voor%20Iedereen%22%3E%3Ctitle%3ENieuws%20voor%20Iedereen%3C/title%3E%3Crect%20width%3D%22512%22%20height%3D%22512%22%20rx%3D%22116%22%20fill%3D%22%23FFC917%22/%3E%3Cg%20transform%3D%22translate%28-26%206%29%22%3E%3Cpath%20d%3D%22M104%20408V172h66l90%20148V172h60v236h-66L164%20260v148z%22%20fill%3D%22%2317212F%22/%3E%3Cg%20fill%3D%22none%22%20stroke%3D%22%2317212F%22%20stroke-width%3D%2230%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M352%20150a54%2054%200%200%201%2054%2054%22/%3E%3Cpath%20d%3D%22M352%2090a114%20114%200%200%201%20114%20114%22/%3E%3C/g%3E%3C/g%3E%3C/svg%3E">
<style>
:root{
  --dauw:#EDF1EE; --wit:#FFFFFF; --inkt:#17212F; --grijs:#4A5463; --lijn:#CBD5D0;
  --polder:#1D4A87; --polder2:#153A6C; --polderlicht:#DFE8F4; --sein:#FFC917; --seininkt:#17212F;
  --opaccent:#FFFFFF; --groen:#1D6A38; --rood:#A3261C;
  --balk:#1D4A87; --balktekst:#FFFFFF; --pil:#FFFFFF; --piltekst:#17212F; --pilrand:#CBD5D0;
  --onder:#FFFFFF; --ondertekst:#17212F; --lade:#1D4A87;
  --kop:"Bahnschrift","DIN Alternate","Segoe UI",system-ui,sans-serif;
  --lees:"Sitka Text","Georgia","Cambria",serif;
  --fs:21px;
}
body.donker{
  --dauw:#17181B; --wit:#232428; --inkt:#F2F3F5; --grijs:#B4B9C2; --lijn:#383A40;
  --polder:#FFC917; --polder2:#E8B400; --polderlicht:#3A3424; --opaccent:#17212F; --groen:#7BD88F; --rood:#FF8A80;
  --balk:#0F1012; --pil:#2C2E33; --piltekst:#FFFFFF; --pilrand:#2C2E33; --onder:#0F1012; --ondertekst:#E9EAEC; --lade:#0F1012;
}
body.contrast{
  --dauw:#000; --wit:#000; --inkt:#FFF; --grijs:#EAEAEA; --lijn:#FFF; --polder:#FFE500; --polder2:#FFE500;
  --polderlicht:#262626; --sein:#FFE500; --opaccent:#000; --groen:#8CFFA8; --rood:#FFA79B;
  --balk:#000; --pil:#000; --piltekst:#FFE500; --pilrand:#FFE500; --onder:#000; --ondertekst:#FFF; --lade:#000;
}
*{box-sizing:border-box}
html{font-size:var(--fs)}
body{margin:0;height:100vh;overflow:hidden;background:var(--dauw);color:var(--inkt);font-family:var(--kop);line-height:1.45;-webkit-font-smoothing:antialiased}
button,input,select{font:inherit;color:inherit}
:focus-visible{outline:4px solid var(--sein);outline-offset:3px;border-radius:.4rem}
.ic{width:1.35em;height:1.35em;flex:none;vertical-align:-.3em}
.wic{width:2.4em;height:2.4em;flex:none}
#app{display:grid;grid-template-rows:auto minmax(0,1fr) auto;grid-template-columns:minmax(0,1fr);height:100vh}
#bovenkant{min-width:0}
main,#topbalk,#pilrij,#onderbalk{min-width:0}

/* ---------- Bovenbalk ---------- */
#topbalk{display:flex;align-items:center;gap:.5rem;padding:.55rem 1.2rem;background:var(--balk);color:var(--balktekst)}
body.contrast #topbalk{border-bottom:2px solid #fff}
.balkknop{display:inline-flex;align-items:center;gap:.5rem;background:transparent;border:0;color:inherit;padding:.45rem .75rem;border-radius:.75rem;min-height:2.9rem;cursor:pointer;font-weight:600;font-size:1rem}
.balkknop:hover{background:rgba(255,255,255,.12)}
.balkknop .ic{width:1.6rem;height:1.6rem}
.merk{display:flex;align-items:center;gap:.65rem;font-weight:700;font-size:1.15rem;background:none;border:0;color:inherit;cursor:pointer;padding:.2rem .4rem;margin-right:auto}
.logoicoon{width:2.7rem;height:2.7rem;flex:none;display:block}
.merktekst{display:flex;flex-direction:column;align-items:flex-start;line-height:1.02}
.merktekst b{font-size:1.3rem;font-weight:700;letter-spacing:-.01em}
.merktekst span{font-size:.86rem;font-weight:400;opacity:.85}
.topklok{font-variant-numeric:tabular-nums;font-weight:600;font-size:1.25rem;padding:0 .6rem}
.weerchip{display:inline-flex;align-items:center;gap:.4rem;background:rgba(255,255,255,.12);border:0;color:inherit;border-radius:2rem;padding:.25rem .9rem .25rem .45rem;min-height:2.7rem;cursor:pointer;font-weight:600;font-size:1rem}
.weerchip .wic{width:2.1rem;height:2.1rem}
.weerchip:hover{background:rgba(255,255,255,.2)}

/* ---------- Onderwerpen ---------- */
#pilrij{display:flex;align-items:center;gap:.4rem;padding:.65rem 1rem;background:var(--dauw);border-bottom:1px solid var(--lijn)}
#pillen{display:flex;gap:.55rem;overflow-x:auto;scrollbar-width:none;scroll-behavior:smooth;flex:1;padding:.15rem}
#pillen::-webkit-scrollbar{display:none}
.pil{flex:none;border-radius:999px;padding:.45rem 1.15rem;background:var(--pil);color:var(--piltekst);border:2px solid var(--pilrand);font-weight:700;font-size:1rem;cursor:pointer;min-height:2.75rem;white-space:nowrap}
.pil:hover{border-color:var(--sein)}
.pil[aria-current="page"]{background:var(--sein);color:#17212F;border-color:var(--sein)}
.pilpijl{flex:none;width:2.6rem;height:2.6rem;border-radius:50%;border:2px solid var(--pilrand);background:var(--pil);color:var(--piltekst);cursor:pointer;display:flex;align-items:center;justify-content:center}
.pilpijl[hidden]{display:none}

/* ---------- Onderbalk ---------- */
#onderbalk{display:flex;justify-content:center;gap:.4rem;background:var(--onder);border-top:1px solid var(--lijn);padding:.35rem 1rem .45rem}
body.contrast #onderbalk{border-top:2px solid #fff}
.tab{display:flex;flex-direction:column;align-items:center;gap:.1rem;min-width:7.5rem;padding:.3rem .8rem;background:transparent;border:0;color:var(--ondertekst);cursor:pointer;font-size:.85rem;font-weight:600;border-radius:.8rem}
.tab .tabic{display:flex;align-items:center;justify-content:center;width:3.6rem;height:2.1rem;border-radius:1.05rem}
.tab .ic{width:1.6rem;height:1.6rem}
.tab:hover .tabic{background:var(--polderlicht)}
.tab[aria-current="page"] .tabic{background:var(--sein);color:#17212F}
.tab .logoicoon{width:2.1rem;height:2.1rem}
.tab[aria-current="page"] .tabic:has(.logoicoon){background:transparent}
.tab[aria-current="page"] .tabic:has(.logoicoon) .logoicoon{outline:3px solid var(--sein);outline-offset:3px;border-radius:.55rem}

/* ---------- Menu-lade ---------- */
#ladescherm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:40}
#ladescherm[hidden]{display:none}
#lade{position:fixed;top:0;bottom:0;left:0;width:21rem;max-width:90vw;background:var(--lade);color:#fff;z-index:41;overflow-y:auto;overscroll-behavior:contain;padding:1rem .9rem;transform:translateX(-105%);transition:transform .2s ease-out;display:flex;flex-direction:column}
#lade.open{transform:none}
body.contrast #lade{border-right:3px solid #fff}
@media (prefers-reduced-motion:reduce){#lade{transition:none}}
.ladekop{display:flex;align-items:flex-start;justify-content:space-between;padding:0 .4rem 1rem}
.groet{font-size:1.1rem}
.klok{font-size:3.2rem;font-weight:600;line-height:1;font-variant-numeric:tabular-nums;margin-top:.15rem}
.datum{font-size:.92rem;opacity:.9;margin-top:.35rem}
#lade h2{font-size:.8rem;font-weight:400;opacity:.78;margin:1.1rem .7rem .3rem}
.navknop{display:flex;align-items:center;gap:.75rem;width:100%;text-align:left;background:transparent;color:#fff;border:0;border-radius:.65rem;padding:.55rem .7rem;font-size:1rem;cursor:pointer;min-height:2.8rem}
.navknop:hover{background:rgba(255,255,255,.13)}
.navknop[aria-current="page"]{background:var(--sein);color:var(--seininkt);font-weight:600}
.navknop .ic{width:1.3rem;height:1.3rem}
.blok{width:.8rem;height:.8rem;border-radius:.18rem;background:var(--c);flex:none;box-shadow:0 0 0 2px rgba(255,255,255,.75);margin:0 .25rem}
.aantal{margin-left:auto;background:rgba(255,255,255,.22);border-radius:1rem;padding:0 .55rem;font-size:.82rem}
.ladeweergave{display:flex;gap:.45rem;padding:1rem .3rem .6rem;margin-top:auto}
.ladeweergave button{flex:1 1 auto;min-height:2.9rem;background:transparent;border:2px solid rgba(255,255,255,.6);color:#fff;border-radius:.65rem;font-weight:600;cursor:pointer;font-size:.95rem;padding:0 .5rem;display:inline-flex;align-items:center;justify-content:center;gap:.35rem}
.ladeweergave button:hover{background:rgba(255,255,255,.14)}
.ladeweergave button[aria-pressed="true"]{background:#fff;color:#17212F}

/* ---------- Hoofdvlak ---------- */
main{overflow-y:auto;position:relative;overscroll-behavior:contain}
#kopbalk{position:sticky;top:0;z-index:5;background:var(--dauw);border-bottom:2px solid var(--lijn)}
#kopbalk[hidden]{display:none}
.kopbinnen{display:flex;flex-wrap:wrap;align-items:center;gap:.8rem 1rem;padding:.9rem 2rem .8rem;max-width:80rem;margin:0 auto}
.kopruimte{flex:1 1 16rem;min-width:0}
#titel{font-size:1.85rem;margin:0;font-weight:700;line-height:1.15}
#sub{margin:.15rem 0 0;color:var(--grijs);font-size:.85rem}
#sub:empty{display:none}
#acties{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center}
#inhoud{padding:1.5rem 2rem 4rem;max-width:80rem;margin:0 auto}
.knop{font-size:.95rem;min-height:2.9rem;padding:.45rem 1.05rem;border-radius:.7rem;border:2px solid var(--polder);background:var(--wit);color:var(--polder);cursor:pointer;font-weight:600;display:inline-flex;align-items:center;gap:.5rem;white-space:nowrap}
.knop:hover{background:var(--polderlicht)}
.knop.hoofd{background:var(--polder);color:var(--opaccent)}
.knop.hoofd:hover{background:var(--polder2)}
.knop.klein{min-height:2.3rem;font-size:.82rem;padding:.25rem .8rem}
.knop .ic{width:1.25rem;height:1.25rem}

/* ---------- Voorpagina ---------- */
.groetregel{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:1rem}
.groetregel h1{font-size:1.6rem;margin:0;font-weight:700}
.groetregel p{margin:.1rem 0 0;color:var(--grijs);font-size:.92rem}
.uitslagen{display:flex;align-items:stretch;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;overflow:hidden;margin-bottom:1.2rem}
.uitslagen[hidden]{display:none}
.uitlabel{writing-mode:vertical-rl;transform:rotate(180deg);background:var(--sein);color:#17212F;font-weight:800;font-size:.8rem;padding:.6rem .3rem;text-align:center;letter-spacing:.02em}
.uitlabel.live{background:#D93025;color:#fff}
.uitstrip{display:flex;gap:.6rem;overflow-x:auto;padding:.6rem;scrollbar-width:thin;flex:1}
.wedstrijd{flex:none;display:grid;grid-template-columns:auto 1fr auto;column-gap:.55rem;row-gap:.15rem;align-items:center;background:var(--dauw);border-radius:.75rem;padding:.45rem .8rem;min-width:13.5rem}
.wedstrijd .status{grid-column:1 / -1;font-size:.75rem;color:var(--grijs);font-weight:600;display:flex;justify-content:space-between;gap:.6rem}
.wedstrijd .status b{color:#D93025}
body.donker .wedstrijd .status b,body.contrast .wedstrijd .status b{color:#FF6B5E}
.wedstrijd img{width:1.5rem;height:1.5rem;object-fit:contain}
.wedstrijd .ploeg{font-weight:600;font-size:.95rem;white-space:nowrap}
.wedstrijd .score{font-weight:800;font-size:1.15rem;font-variant-numeric:tabular-nums;text-align:right;min-width:1.2rem}

.carrousel{position:relative;border-radius:1.2rem;overflow:hidden;aspect-ratio:16/8;max-height:36rem;background:#111;margin-bottom:.4rem}
.dia{position:absolute;inset:0;opacity:0;visibility:hidden;transition:opacity .45s,visibility .45s;cursor:pointer}
.dia.actief{opacity:1;visibility:visible;z-index:1}
@media (prefers-reduced-motion:reduce){.dia{transition:none}}
.dia img{width:100%;height:100%;object-fit:cover;display:block}
.verloop{position:absolute;inset:0;background:linear-gradient(to top,rgba(0,0,0,.88) 0%,rgba(0,0,0,.45) 38%,rgba(0,0,0,0) 65%)}
.diatekst{position:absolute;left:0;right:0;bottom:0;padding:1.6rem 5rem 3.2rem 2rem;color:#fff}
.diatekst h2{font-size:2.25rem;line-height:1.1;margin:.55rem 0 0;font-weight:700;max-width:52rem;text-shadow:0 2px 10px rgba(0,0,0,.35)}
.diatekst .tijd{color:rgba(255,255,255,.85)}
.pijl{position:absolute;top:50%;transform:translateY(-50%);z-index:3;width:3.4rem;height:3.4rem;border-radius:50%;border:2px solid rgba(255,255,255,.7);background:rgba(0,0,0,.5);color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center}
.pijl:hover{background:rgba(0,0,0,.75)}
.pijl .ic{width:1.7rem;height:1.7rem}
.pijl.links{left:1rem}.pijl.rechts{right:1rem}
.stippen{position:absolute;bottom:1rem;left:0;right:0;display:flex;justify-content:center;gap:.3rem;z-index:3}
.stip{width:1.6rem;height:1.6rem;border:0;background:transparent;cursor:pointer;padding:0;display:flex;align-items:center;justify-content:center}
.stip::before{content:"";width:.7rem;height:.7rem;border-radius:.35rem;background:rgba(255,255,255,.55);transition:width .2s}
.stip.actief::before{background:#fff;width:1.4rem}

.homerij{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(0,1fr);gap:1.4rem;margin-top:1.4rem}
.vak{background:var(--wit);border:1px solid var(--lijn);border-radius:1.1rem;padding:1.2rem 1.4rem}
.vakkop{display:flex;align-items:baseline;justify-content:space-between;gap:1rem;margin-bottom:.2rem}
.vakkop h2{margin:0;font-size:1.4rem;font-weight:700}
.linkknop{background:none;border:0;color:var(--polder);font-weight:700;cursor:pointer;font-size:.95rem;display:inline-flex;align-items:center;gap:.2rem;padding:.3rem .2rem}
body.contrast .linkknop{color:var(--sein)}
.vaksub{color:var(--grijs);font-size:.88rem;margin:0 0 1rem}
.tijdlijn{list-style:none;margin:0;padding:0}
.tijdlijn li{position:relative;padding:0 0 1.1rem 1.7rem;margin-left:.45rem;border-left:2px solid var(--lijn);cursor:pointer}
.tijdlijn li:last-child{padding-bottom:.2rem}
.tijdlijn li::before{content:"";position:absolute;left:-.52rem;top:.3rem;width:.8rem;height:.8rem;border-radius:50%;background:var(--wit);border:2px solid var(--grijs)}
.tijdlijn li.nieuw::before{background:var(--sein);border-color:var(--sein)}
.tijdlijn li:hover .tl-titel{text-decoration:underline}
.tl-boven{display:flex;align-items:center;gap:.6rem;font-size:.85rem;color:var(--grijs);font-weight:600}
.nieuwtag{background:var(--sein);color:#17212F;border-radius:.35rem;padding:0 .45rem;font-size:.75rem;font-weight:800}
.tl-titel{font-weight:700;font-size:1.08rem;line-height:1.3;margin-top:.15rem}
.tijdlijn li.gelezen .tl-titel{color:var(--grijs);font-weight:500}
.weermini{cursor:pointer}
.weermini .nu{display:flex;align-items:center;gap:.8rem}
.weermini .wic{width:4.6rem;height:4.6rem}
.weermini .temp{font-size:3rem;font-weight:700;line-height:1}
.miniuren{display:grid;grid-template-columns:repeat(5,1fr);gap:.3rem;margin-top:.9rem;text-align:center;font-size:.85rem}
.miniuren .wic{width:2.4rem;height:2.4rem;display:block;margin:0 auto}
.miniuren b{font-size:1rem}
.zijkolom{display:flex;flex-direction:column;gap:1.4rem}
.sectie{margin-top:2rem}
.tegelrij{display:grid;grid-template-columns:repeat(auto-fill,minmax(15.5rem,1fr));gap:1rem}
.minikaart{background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;overflow:hidden;cursor:pointer;display:flex;flex-direction:column}
.minikaart:hover{border-color:var(--polder)}
.minikaart .mfoto{aspect-ratio:16/9;background:var(--polderlicht);position:relative}
.minikaart .mfoto img{width:100%;height:100%;object-fit:cover;display:block}
.minikaart .mtekst{padding:.8rem 1rem 1rem;display:flex;flex-direction:column;gap:.35rem}
.minikaart h3{margin:0;font-size:1.08rem;line-height:1.28;font-weight:700}
.minikaart.gelezen h3{color:var(--grijs);font-weight:500}

/* ---------- Berichtenlijst ---------- */
.top{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);background:var(--wit);border:1px solid var(--lijn);border-radius:1.2rem;overflow:hidden;cursor:pointer;margin-bottom:1.5rem}
.top:hover{border-color:var(--polder)}
.topfoto{min-height:21rem;background:var(--polderlicht);position:relative}
.topfoto img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.toptekst{padding:1.7rem 1.9rem;display:flex;flex-direction:column;gap:.75rem;justify-content:center}
.top h2{font-size:1.95rem;line-height:1.13;margin:0;font-weight:700}
.top p{font-family:var(--lees);font-size:1.02rem;color:var(--grijs);margin:0;line-height:1.62}
.lijst{display:grid;gap:1rem}
.kaart{display:grid;grid-template-columns:12.5rem minmax(0,1fr);gap:1.25rem;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:1rem;cursor:pointer;align-items:start}
.kaart:hover{border-color:var(--polder)}
.kaartfoto{aspect-ratio:16/10;border-radius:.65rem;overflow:hidden;background:var(--polderlicht);position:relative}
.kaartfoto img{width:100%;height:100%;object-fit:cover;display:block}
.bronnaam{display:none}
.geenfoto .bronnaam{display:flex;position:absolute;inset:0;align-items:center;justify-content:center;color:var(--polder);font-weight:700;font-size:.9rem;text-align:center;padding:.5rem}
.kaart h3{font-size:1.22rem;line-height:1.25;margin:.45rem 0 .35rem;font-weight:700}
.kaart p{margin:0;color:var(--grijs);font-size:.95rem;font-family:var(--lees);line-height:1.55}
.kaart.gelezen h3{color:var(--grijs);font-weight:500}
.meta{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap}
.chip{display:inline-block;background:var(--c,#1D4A87);color:#fff;border-radius:.4rem;padding:.06rem .55rem;font-size:.78rem;font-weight:700}
body.contrast .chip{background:var(--sein);color:#000}
.tijd{color:var(--grijs);font-size:.85rem}
.voet{display:flex;gap:.9rem;align-items:center;flex-wrap:wrap;margin-top:.55rem;font-size:.85rem}
.voet:empty{display:none}
.voet .ic{width:1.1rem;height:1.1rem}
.reden{color:var(--rood);font-weight:700;display:inline-flex;align-items:center;gap:.3rem}
.tag{color:var(--groen);font-weight:700;display:inline-flex;align-items:center;gap:.25rem}
.voet .knop{margin-left:auto}
.banner{display:flex;gap:1.2rem;align-items:center;background:var(--wit);border:2px solid var(--sein);border-radius:1rem;padding:1rem 1.3rem;margin-bottom:1.4rem}
.banner p{margin:0;flex:1}
.leeg{background:var(--wit);border:2px dashed var(--lijn);border-radius:1rem;padding:2rem;font-size:1.05rem;max-width:46rem}
.leeg h2{margin:0 0 .5rem;font-size:1.35rem}
.leeg p{margin:0 0 1rem;color:var(--grijs)}
.laden{color:var(--grijs);font-size:1.1rem;padding:2rem 0}

/* ---------- Artikel ---------- */
.artikel{max-width:44rem;margin:0 auto}
.artikel .meta{color:var(--grijs);font-size:.9rem}
.arttitel{font-size:2.35rem;line-height:1.1;margin:.7rem 0 1.2rem;font-weight:700}
.artfoto{margin:0 0 1.5rem;border-radius:1rem;overflow:hidden;background:var(--polderlicht)}
.artfoto img{width:100%;display:block}
.arttekst{font-family:var(--lees);font-size:1.12rem;line-height:1.78}
.arttekst p{margin:0 0 1.05em}
.nog{color:var(--grijs);font-style:italic}
.blok2{margin-top:2.4rem;padding-top:1.4rem;border-top:2px solid var(--lijn)}
.blok2 h2{font-size:1.3rem;margin:0 0 .9rem;font-weight:700}
.rij{display:flex;gap:.7rem;flex-wrap:wrap;align-items:center}
.leesook .kaart{grid-template-columns:8.5rem minmax(0,1fr)}
.leesook .kaart h3{font-size:1.05rem}
.vorvolg{display:flex;justify-content:space-between;gap:1rem;margin-top:2.4rem}
@media (prefers-reduced-motion:no-preference){.verschijn{animation:verschijn .2s ease-out}}
@keyframes verschijn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}

/* ---------- Weer ---------- */
.weernu{display:grid;grid-template-columns:auto auto 1fr;gap:1.4rem 2rem;align-items:center;background:linear-gradient(135deg,#2B67B8,#1D4A87);color:#fff;border-radius:1.3rem;padding:1.6rem 2.2rem}
body.donker .weernu{background:linear-gradient(135deg,#2A3B55,#1C2535)}
body.contrast .weernu{background:#000;border:3px solid #fff}
.weernu .wic{width:8rem;height:8rem}
.weertemp{font-size:5.6rem;font-weight:700;line-height:1}
.weeromschr{font-size:1.55rem;font-weight:700;margin:0 0 .5rem}
.weerdetails{display:grid;grid-template-columns:repeat(2,minmax(0,auto));gap:.45rem 1.6rem;justify-content:start}
.weerdetails span{display:inline-flex;align-items:center;gap:.45rem}
.weerdetails .ic{width:1.35rem;height:1.35rem;opacity:.9}
h2.tussen{font-size:1.35rem;margin:2rem 0 .7rem;font-weight:700}
.urenrij{position:relative}
.uren{display:flex;gap:.5rem;overflow-x:auto;padding:.2rem .1rem .8rem;scroll-behavior:smooth}
.uur{flex:none;width:5.6rem;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:.7rem .3rem;text-align:center;display:flex;flex-direction:column;align-items:center;gap:.2rem}
.uur.eerste{border:2px solid var(--polder)}
.uur .u{font-weight:700;font-size:.95rem}
.uur .wic{width:3.2rem;height:3.2rem}
.uur .t{font-size:1.3rem;font-weight:700}
.uur .r{font-size:.8rem;color:#2F7BEA;font-weight:700;min-height:1.2em;display:inline-flex;align-items:center;gap:.1rem}
body.donker .uur .r,body.contrast .uur .r{color:#7FB5FF}
.uur .r .ic{width:.95rem;height:.95rem}
.dagscheiding{flex:none;display:flex;align-items:center;writing-mode:vertical-rl;transform:rotate(180deg);font-weight:700;font-size:.8rem;color:var(--grijs);padding:0 .1rem;border-right:2px dashed var(--lijn)}
.weerdagen{display:grid;gap:.6rem}
.weerdag{display:grid;grid-template-columns:11rem 3.6rem 1fr auto auto;gap:1rem;align-items:center;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:.6rem 1.2rem}
.weerdag .naam b{display:block}
.weerdag .naam span{font-size:.85rem;color:var(--grijs)}
.weerdag .wic{width:3.4rem;height:3.4rem}
.weerdag .tmp{font-weight:700;font-size:1.15rem;white-space:nowrap}
.weerdag .tmp span{color:var(--grijs);font-weight:500}
.weerdag .rg{color:#2F7BEA;min-width:6rem;text-align:right;font-weight:700;display:inline-flex;align-items:center;justify-content:flex-end;gap:.25rem}
body.donker .weerdag .rg,body.contrast .weerdag .rg{color:#7FB5FF}

/* ---------- Zoeken ---------- */
.zoekbalk{display:flex;gap:.7rem;max-width:52rem}
.zoekbalk input{flex:1;font-size:1.25rem;padding:.7rem 1rem;border:3px solid var(--polder);border-radius:.8rem;background:var(--wit);min-width:0}
.snel{display:flex;gap:.5rem;flex-wrap:wrap;margin:1rem 0 1.6rem}
.dagen{display:grid;grid-template-columns:repeat(auto-fill,minmax(13rem,1fr));gap:.7rem}
.dagknop{text-align:left;background:var(--wit);border:1px solid var(--lijn);border-radius:.9rem;padding:.8rem 1rem;cursor:pointer}
.dagknop:hover{border-color:var(--polder)}
.dagknop b{display:block;font-size:1.05rem}
.dagknop span{color:var(--grijs);font-size:.88rem}
.uitleg{color:var(--grijs);font-size:.9rem;max-width:46rem;margin-top:1.6rem}

/* ---------- Instellingen, interesses, welkom ---------- */
.paneel{background:var(--wit);border:1px solid var(--lijn);border-radius:1.1rem;padding:1.4rem 1.6rem;margin-bottom:1.2rem;max-width:56rem}
.paneel h2{margin:0 0 .3rem;font-size:1.35rem;font-weight:700}
.paneel > p{margin:0 0 1rem;color:var(--grijs);font-size:.92rem}
.veld{font-size:1.1rem;padding:.6rem .9rem;border:2px solid var(--polder);border-radius:.7rem;background:var(--wit);min-width:0}
select.veld{max-width:100%}
.schakels{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:.6rem}
.schakel{display:flex;align-items:center;gap:.7rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:.8rem;padding:.65rem .9rem;cursor:pointer;min-height:3.1rem;font-size:1rem}
.schakel::before{content:"";width:1.35rem;height:1.35rem;border-radius:.35rem;border:2px solid var(--grijs);flex:none}
.schakel[aria-pressed="true"]{border-color:var(--polder);background:var(--polderlicht);font-weight:600}
.schakel[aria-pressed="true"]::before{content:"✓";background:var(--polder);border-color:var(--polder);color:var(--opaccent);display:flex;align-items:center;justify-content:center;font-size:.95rem;font-weight:800}
.keuzes{display:inline-flex;border:2px solid var(--polder);border-radius:.8rem;overflow:hidden;flex-wrap:wrap}
.keuzes button{border:0;background:var(--wit);padding:.6rem 1.1rem;cursor:pointer;min-height:2.9rem;font-size:.98rem}
.keuzes button + button{border-left:2px solid var(--polder)}
.keuzes button[aria-pressed="true"]{background:var(--polder);color:var(--opaccent);font-weight:700}
.tegels{display:grid;grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));gap:.8rem}
.tegel{display:flex;align-items:center;gap:.9rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1rem;padding:.9rem 1rem;cursor:pointer;min-height:5rem;position:relative;font-weight:700;font-size:1.02rem}
.tegel .rond{width:3.1rem;height:3.1rem;border-radius:50%;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;flex:none}
.tegel .rond .ic{width:1.7rem;height:1.7rem}
.tegel[aria-pressed="true"]{border:3px solid var(--polder);background:var(--polderlicht)}
.tegel[aria-pressed="true"]::after{content:"✓";position:absolute;top:.45rem;right:.55rem;width:1.6rem;height:1.6rem;border-radius:50%;background:var(--polder);color:var(--opaccent);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.9rem}
.resultaten{display:grid;gap:.5rem;margin-top:.8rem}
.melding{margin:.6rem 0 0;font-size:.95rem}
.melding.goed{color:var(--groen);font-weight:700}
.stap{display:flex;gap:1rem;align-items:baseline}
.stap > div{min-width:0;flex:1}
.stapnr{flex:none;width:2.4rem;height:2.4rem;border-radius:50%;background:var(--sein);color:var(--seininkt);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:1.1rem}
.welkomtitel{font-size:2.6rem;margin:.2rem 0 .4rem;font-weight:700;line-height:1.1}
.onderaan{display:flex;gap:.8rem;margin-top:1.4rem;max-width:56rem;justify-content:flex-end}
.hulp li{margin-bottom:.8rem;max-width:44rem}

/* ---------- Zwevend ---------- */
#spraakbalk{position:fixed;left:50%;bottom:6.2rem;transform:translateX(-50%);background:var(--sein);color:var(--seininkt);border-radius:1rem;padding:.6rem .7rem .6rem 1.1rem;display:flex;gap:1rem;align-items:center;font-weight:700;z-index:20;border:2px solid var(--seininkt)}
#spraakbalk[hidden]{display:none}
#spraakbalk .knop{border-color:var(--seininkt);color:var(--seininkt);background:#fff}
#toast{position:fixed;left:50%;bottom:7rem;transform:translateX(-50%);background:var(--inkt);color:var(--dauw);padding:.85rem 1.4rem;border-radius:.9rem;font-size:1.02rem;z-index:30;opacity:0;pointer-events:none;transition:opacity .2s}
#toast.zichtbaar{opacity:1}
#naarboven{position:fixed;right:1.6rem;bottom:6.4rem;z-index:15}
#naarboven[hidden]{display:none}

@media (max-width:1150px){
  .top,.homerij{grid-template-columns:1fr}
  .kaart{grid-template-columns:9rem minmax(0,1fr)}
  .topklok{display:none}
  .tab{min-width:5.5rem}
  .weerdag{grid-template-columns:8rem 3rem 1fr auto}
  .weerdag .rg{display:none}
}
@media (min-width:1900px){.lijst.breed{grid-template-columns:1fr 1fr}}
/* ---------- Extra's ---------- */
.knop.groot{min-height:3.6rem;font-size:1.1rem;padding:.6rem 1.5rem}
.waarschuwingen{display:grid;gap:.5rem;margin-bottom:1.2rem}
.wsch{display:flex;align-items:center;gap:.8rem;border-radius:.9rem;padding:.8rem 1.1rem;font-weight:700;font-size:1.05rem}
.wsch .ic{width:1.8rem;height:1.8rem}
.wsch-geel{background:#FFD400;color:#1B1B1B}
.wsch-oranje{background:#FF8A00;color:#1B1B1B}
.wsch-rood{background:#C62828;color:#FFFFFF}
body.contrast .wsch{border:3px solid #fff}

#spraakbalk{flex-wrap:wrap;justify-content:center;max-width:calc(100vw - 2rem)}
#spraakbalk > span{display:inline-flex;align-items:center;gap:.5rem}
#spraakbalk .knop{min-height:2.6rem;padding:.3rem .8rem}

.luisterkaart{max-width:60rem}
.lk-kop{display:flex;gap:1rem;align-items:flex-start;margin-bottom:.6rem}
.lk-ic{width:3.4rem;height:3.4rem;border-radius:50%;background:var(--sein);color:#17212F;display:flex;align-items:center;justify-content:center;flex:none}
.lk-ic .ic{width:1.8rem;height:1.8rem}
.lk-kop h2{margin:0;font-size:1.4rem}
.zenders{display:grid;grid-template-columns:repeat(auto-fill,minmax(20rem,1fr));gap:.8rem;max-width:72rem}
.zender{display:flex;align-items:center;gap:1rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1rem;padding:.9rem 1rem;cursor:pointer;min-height:5.2rem}
.zender:hover{border-color:var(--polder)}
.zender.aan{border:3px solid var(--sein);background:var(--polderlicht)}
.zlogo{width:3.2rem;height:3.2rem;border-radius:.8rem;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;flex:none}
.zlogo .ic{width:1.8rem;height:1.8rem}
.ztekst{flex:1;min-width:0}
.ztekst b{display:block;font-size:1.1rem}
.ztekst span{color:var(--grijs);font-size:.88rem}
.zplay{width:3rem;height:3rem;border-radius:50%;background:var(--polder);color:var(--opaccent);display:flex;align-items:center;justify-content:center;flex:none}
.zender.aan .zplay{background:#C62828;color:#fff}

.ttwrap{display:grid;grid-template-columns:minmax(0,1fr) 19rem;gap:1.4rem;align-items:start}
.ttscherm{background:#000;border-radius:1rem;padding:1.2rem 1.25rem;min-height:24rem;border:3px solid #333;overflow:hidden}
pre.tt{margin:0;color:#fff;font-family:"Consolas","Lucida Console","Courier New",monospace;line-height:1.22;white-space:pre;letter-spacing:0}
.tt .red{color:#FF5A4E}.tt .green{color:#5BE35B}.tt .yellow{color:#FFF14A}.tt .blue{color:#7C9BFF}
.tt .magenta{color:#FF6BFF}.tt .cyan{color:#4FF2F2}.tt .white{color:#fff}
.tt .bg-red{background:#C81E1E}.tt .bg-green{background:#159B15}.tt .bg-yellow{background:#C8B400}
.tt .bg-blue{background:#1E3CC8}.tt .bg-magenta{background:#B01EB0}.tt .bg-cyan{background:#109B9B}.tt .bg-white{background:#ddd;color:#000}
.tt a[data-tt]{cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.tt a[data-tt]:hover{background:#333}
.afstand{background:var(--wit);border:1px solid var(--lijn);border-radius:1.4rem;padding:1rem;display:flex;flex-direction:column;gap:.8rem}
.ttnummer{background:#000;color:#FFF14A;font-family:"Consolas",monospace;font-size:2.6rem;text-align:center;border-radius:.8rem;padding:.3rem 0;letter-spacing:.2em}
.toetsen{display:grid;grid-template-columns:repeat(3,1fr);gap:.45rem}
.toetsen button{min-height:3.3rem;font-size:1.45rem;font-weight:700;border-radius:.8rem;border:2px solid var(--lijn);background:var(--dauw);cursor:pointer}
.toetsen button:hover{border-color:var(--polder)}
.toetsen .ok{background:var(--polder);color:var(--opaccent);border-color:var(--polder);font-size:1.1rem}
.toetsen .ic{width:1.4rem;height:1.4rem}
.ttnav{display:grid;grid-template-columns:1fr 1fr;gap:.45rem}
.ttnav[hidden]{display:none}
.ttnav .knop{justify-content:center}
.knop:disabled{opacity:.4;cursor:default}
.ttsnel{display:grid;grid-template-columns:1fr 1fr;gap:.45rem}
.ttkleur{border:0;border-radius:.7rem;min-height:2.8rem;font-weight:700;cursor:pointer;color:#fff;font-size:.9rem;padding:.2rem .4rem}
.ttkleur.rood{background:#C62828}.ttkleur.groen{background:#2E7D32}.ttkleur.geel{background:#F9D71C;color:#17212F}.ttkleur.blauw{background:#1565C0}
.ttfav{display:grid;grid-template-columns:1fr 1fr;gap:.4rem}
.ttfav .knop{justify-content:flex-start}

.dialoogscherm{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:50;display:flex;align-items:center;justify-content:center;padding:1.5rem}
.dialoogkaart{background:var(--wit);color:var(--inkt);border-radius:1.3rem;padding:1.6rem 1.8rem;max-width:40rem;width:100%;max-height:92vh;overflow-y:auto;border:2px solid var(--lijn)}
.dialoogkaart h2{margin:0 0 .6rem;font-size:1.5rem}
.dialoogknoppen{justify-content:flex-end;margin-top:1.2rem}
.veldlabel{display:block;font-weight:600;margin:.8rem 0 .3rem}
.ochtendkaart{max-width:48rem}
.ochtendkaart h1{font-size:2.6rem;margin:.1rem 0 1rem}
.ochtendweer{display:flex;align-items:center;gap:1rem;background:var(--dauw);border-radius:1rem;padding:.8rem 1.1rem;margin-bottom:1rem}
.ochtendweer .wic{width:4.2rem;height:4.2rem}
.ochtendweer b{display:block;font-size:1.25rem}
.ochtendlijst{list-style:none;margin:0;padding:0;display:grid;gap:.4rem}
.ochtendlijst button{display:flex;align-items:center;gap:.7rem;width:100%;text-align:left;background:var(--dauw);border:1px solid var(--lijn);border-radius:.8rem;padding:.65rem .9rem;cursor:pointer;font-weight:600;font-size:1.02rem}
.ochtendlijst button:hover{border-color:var(--polder)}

.snelrij{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem;margin-top:1.4rem}
.sneltegel{display:flex;align-items:center;gap:.9rem;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:1rem 1.1rem;cursor:pointer;text-align:left;font-weight:700;font-size:1.05rem}
.sneltegel:hover{border-color:var(--polder)}
.sneltegel .pz-ic{width:3rem;height:3rem}
.sneltegel small{display:block;font-weight:400;color:var(--grijs);font-size:.82rem}

.regen2u{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.4rem;align-items:stretch}
.regenvak p.groot{font-size:1.25rem;font-weight:700;margin:0 0 1rem}
.regenbalken{display:flex;align-items:flex-end;gap:.4rem;height:9rem;border-bottom:2px solid var(--lijn)}
.regenbalk{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%}
.regenbalk i{display:block;width:100%;background:#3D8BFD;border-radius:.35rem .35rem 0 0;min-height:3px}
.regentijden{display:flex;gap:.4rem;margin-top:.3rem}
.regentijden span{flex:1;text-align:center;font-size:.75rem;color:var(--grijs)}
.radar{background:var(--wit);border:1px solid var(--lijn);border-radius:1.1rem;padding:1rem;text-align:center}
.radar img{max-width:100%;border-radius:.6rem;display:block;margin:0 auto}
.bron{font-size:.8rem;color:var(--grijs);margin-top:.5rem}
.bron button{background:none;border:0;color:var(--polder);text-decoration:underline;cursor:pointer;font-size:inherit;padding:0}

.puzzelkeuze{display:grid;grid-template-columns:repeat(auto-fill,minmax(22rem,1fr));gap:1rem;max-width:64rem}
.puzzeltegel{display:flex;gap:1.1rem;align-items:flex-start;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1.2rem;padding:1.3rem;cursor:pointer}
.puzzeltegel:hover{border-color:var(--polder)}
.puzzeltegel b{display:block;font-size:1.35rem;margin-bottom:.3rem}
.puzzeltegel span span{color:var(--grijs)}
.pz-ic{width:3.6rem;height:3.6rem;border-radius:.9rem;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;flex:none}
.pz-ic .ic{width:2rem;height:2rem}
.sudokuwrap{display:grid;grid-template-columns:auto minmax(16rem,22rem);gap:2.4rem;align-items:start;justify-content:start}
.sudoku{display:grid;grid-template-columns:repeat(9,1fr);width:min(34rem,56vh);aspect-ratio:1;border:3px solid var(--inkt);background:var(--inkt);gap:1px}
.cel{border:0;background:var(--wit);font-size:1.6rem;font-weight:500;color:#1F5FBF;cursor:pointer;padding:0;font-family:var(--kop)}
body.donker .cel,body.contrast .cel{color:#8FC1FF}
.cel.vast,body.donker .cel.vast,body.contrast .cel.vast{color:var(--inkt);font-weight:800;cursor:default}
.cel.rr{box-shadow:inset -2px 0 0 var(--inkt)}
.cel.ro{box-shadow:inset 0 -2px 0 var(--inkt)}
.cel.rr.ro{box-shadow:inset -2px 0 0 var(--inkt),inset 0 -2px 0 var(--inkt)}
.cel.buur{background:var(--polderlicht)}
.cel.zelfde{background:#FFE9A8;color:#17212F}
.cel.sel{background:var(--sein);color:#17212F}
.cel.fout{background:#F8B4B4;color:#8B0000}
.puzzelpaneel{display:flex;flex-direction:column;gap:.9rem}
.cijferpad{display:grid;grid-template-columns:repeat(3,1fr);gap:.45rem}
.cijferpad button{min-height:3.4rem;font-size:1.5rem;font-weight:700;border-radius:.8rem;border:2px solid var(--lijn);background:var(--wit);cursor:pointer}
.cijferpad button:hover{border-color:var(--polder)}
.cijferpad .breed{grid-column:1 / -1;font-size:1rem;display:flex;align-items:center;justify-content:center;gap:.4rem}
.woordrooster{display:grid;grid-template-columns:repeat(var(--n),1fr);width:min(36rem,56vh);aspect-ratio:1;gap:3px}
.wzcel{border:1px solid var(--lijn);background:var(--wit);border-radius:.35rem;font-size:1.3rem;font-weight:700;cursor:pointer;padding:0;font-family:var(--kop)}
.wzcel:hover{border-color:var(--polder)}
.wzcel.start{background:var(--sein);color:#17212F;border-color:var(--sein)}
@keyframes knipper{50%{background:var(--sein);color:#17212F}}
.wzcel.hint{animation:knipper 1s steps(1) infinite}
@media (prefers-reduced-motion:reduce){.wzcel.hint{animation:none;outline:4px solid var(--sein)}}
.woordlijst{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:.35rem .8rem;font-size:1.1rem;font-weight:700;letter-spacing:.04em}
.woordlijst li{display:flex;align-items:center;gap:.3rem}
.woordlijst li.gevonden{color:var(--groen);text-decoration:line-through}

@media (max-width:1150px){
  .ttwrap,.sudokuwrap,.regen2u{grid-template-columns:1fr}
  .snelrij{grid-template-columns:1fr 1fr}
}
#spraakbalk:not([hidden]) ~ #toast{bottom:13rem}

.stemmen{display:grid;grid-template-columns:repeat(auto-fill,minmax(16rem,1fr));gap:.6rem}
.stemkaart{display:flex;align-items:center;gap:.5rem;background:var(--wit);border:2px solid var(--lijn);border-radius:.9rem;padding:.4rem .5rem .4rem .4rem}
.stemkaart:has([aria-pressed="true"]){border-color:var(--polder);background:var(--polderlicht)}
.stemkies{flex:1;text-align:left;background:none;border:0;cursor:pointer;padding:.4rem .5rem;display:flex;flex-direction:column}
.stemkies b{font-size:1.05rem}
.stemkies span{font-size:.82rem;color:var(--grijs)}
.stemkies[aria-pressed="true"] b::before{content:"✓ ";color:var(--polder)}

/* ---------- Geen internet ---------- */
#offlinebalk{display:flex;align-items:center;gap:.8rem;padding:.6rem 1.4rem;background:#FFF1C2;color:#3B2F00;font-size:.95rem;border-bottom:2px solid #E8C860}
#offlinebalk[hidden]{display:none}
#offlinebalk span{flex:1}
#offlinebalk .ic{width:1.5rem;height:1.5rem}
#offlinebalk .knop{border-color:#3B2F00;color:#3B2F00;background:#fff}
body.contrast #offlinebalk{background:#000;color:#FFE500;border-bottom-color:#FFE500}

/* ---------- Knoppen links in de kopbalk ---------- */
#koplinks{display:flex;gap:.6rem}
#koplinks:empty{display:none}
#acties{gap:.7rem}
.vorvolg{margin-top:3rem;padding-top:1.4rem;border-top:2px solid var(--lijn)}
.vorvolg .knop{min-height:3.4rem;padding:.5rem 1.4rem}

/* ---------- Meescrollen tijdens voorlezen ---------- */
.arttekst p.leest,.arttitel.leest{background:rgba(255,201,23,.24);box-shadow:0 0 0 .45rem rgba(255,201,23,.24);border-radius:.3rem}
body.contrast .arttekst p.leest,body.contrast .arttitel.leest{background:#333;box-shadow:0 0 0 .45rem #333;outline:2px solid #FFE500}

/* Onderwerpen staan altijd op één rij en schuiven opzij (muiswiel of pijltjes) */

/* ---------- Eenvoudige weergave ---------- */
body.eenvoudig #pilrij,body.eenvoudig #onderbalk,body.eenvoudig #menuknop,body.eenvoudig #topbalk [data-ga="zoeken"]{display:none !important}
.eenvoudigkop h1{font-size:2.6rem;margin:0}
.eenvoudigkop p{font-size:1.2rem;color:var(--grijs);margin:.2rem 0 1.2rem}
.voorleesknop{margin-bottom:1.4rem;font-size:1.3rem;min-height:4.2rem}
.voorleesknop .ic{width:1.8rem;height:1.8rem}
.grotetegels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1.2rem}
.grotetegel{display:flex;flex-direction:column;align-items:flex-start;gap:.5rem;background:var(--wit);border:3px solid var(--lijn);border-radius:1.4rem;padding:1.6rem;cursor:pointer;text-align:left;min-height:12rem}
.grotetegel:hover{border-color:var(--polder)}
.grotetegel b{font-size:1.7rem}
.grotetegel > span:last-child{color:var(--grijs);font-size:1.05rem}
.gt-ic{width:4.6rem;height:4.6rem;border-radius:1.1rem;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center}
.gt-ic .ic{width:2.6rem;height:2.6rem}
@media (max-width:1150px){.grotetegels{grid-template-columns:1fr 1fr}}

/* ---------- Controle ---------- */
.ctrlsamen{display:flex;align-items:center;gap:.8rem;border-radius:1rem;padding:1rem 1.3rem;font-size:1.2rem;font-weight:700;margin-bottom:1rem;max-width:56rem}
.ctrlsamen.goed{background:#DFF3E4;color:#14532D}.ctrlsamen.fout{background:#FDE2E1;color:#7F1D1D}
.ctrlsamen .ic{width:1.8rem;height:1.8rem}
.controle{display:grid;gap:.5rem;max-width:56rem}
.ctrl{display:flex;align-items:center;gap:1rem;background:var(--wit);border:1px solid var(--lijn);border-radius:.9rem;padding:.75rem 1.1rem}
.ctrl-ic{width:2.4rem;height:2.4rem;border-radius:50%;display:flex;align-items:center;justify-content:center;flex:none;color:#fff}
.ctrl.goed .ctrl-ic{background:#2E7D32}.ctrl.fout .ctrl-ic{background:#C62828}.ctrl.nvt .ctrl-ic{background:#8A8F98}
.ctrl-tekst{flex:1;min-width:0}
.ctrl-tekst b{display:block}
.ctrl-tekst span{color:var(--grijs);font-size:.88rem;word-break:break-word}
textarea.veld{font-family:var(--kop);line-height:1.4}

/* ---------- Merk en opstartscherm ---------- */
#opstart{position:fixed;inset:0;z-index:100;background:#1D4A87;display:flex;align-items:center;justify-content:center;transition:opacity .4s}
#opstart.weg{opacity:0}
@media (prefers-reduced-motion:reduce){#opstart{transition:none}}
.opstartbinnen{display:flex;flex-direction:column;align-items:center;gap:.8rem;color:#fff;text-align:center}
.opstartbinnen .logoicoon{width:8rem;height:8rem;border-radius:1.8rem;box-shadow:0 10px 40px rgba(0,0,0,.25)}
.opstartbinnen b{font-size:2.2rem;margin-top:.6rem}
.opstartbinnen span{font-size:1.05rem;opacity:.85}

/* ---------- Net binnen-balk ---------- */
#tickerbalk{display:flex;align-items:center;gap:1rem;padding:.45rem 1.4rem;background:var(--wit);border-bottom:1px solid var(--lijn)}
#tickerbalk[hidden]{display:none}
.tk-label{display:inline-flex;align-items:center;gap:.45rem;background:#D93025;color:#fff;font-weight:800;font-size:.85rem;border-radius:.45rem;padding:.2rem .7rem;flex:none}
.tk-label i{width:.55rem;height:.55rem;border-radius:50%;background:#fff}
@media (prefers-reduced-motion:no-preference){.tk-label i{animation:puls 1.6s ease-in-out infinite}}
@keyframes puls{50%{opacity:.25}}
.tk-titel{flex:1;min-width:0;text-align:left;background:none;border:0;cursor:pointer;font-weight:700;font-size:1.02rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:.3rem 0}
.tk-titel:hover{text-decoration:underline}
.tk-tijd{color:var(--grijs);font-weight:600;font-size:.9rem;flex:none}

/* ---------- LIVE en tellers ---------- */
.livechip{display:inline-flex;align-items:center;gap:.35rem;background:#D93025;color:#fff;border-radius:.4rem;padding:.06rem .5rem;font-size:.78rem;font-weight:800}
.livechip i{width:.45rem;height:.45rem;border-radius:50%;background:#fff}
.pil{position:relative}
.pilteller{display:inline-flex;align-items:center;justify-content:center;min-width:1.45rem;height:1.45rem;border-radius:.75rem;background:#D93025;color:#fff;font-size:.75rem;font-weight:800;margin-left:.45rem;padding:0 .35rem;vertical-align:.1rem}
.pilteller[hidden]{display:none}
.pil[aria-current="page"] .pilteller{background:#17212F}

/* ---------- Sectiekleur ---------- */
#kopbalk.sectie{border-bottom:4px solid var(--sectie)}
#kopbalk.sectie #titel::before{content:"";display:inline-block;width:.45rem;height:1.35rem;background:var(--sectie);border-radius:.2rem;margin-right:.65rem;vertical-align:-.12rem}
body.contrast #kopbalk.sectie{border-bottom-color:#FFE500}

/* ---------- Artikel als in een nieuws-app ---------- */
.byline{display:flex;flex-wrap:wrap;gap:.4rem 1.4rem;align-items:center;color:var(--grijs);font-size:.9rem;margin:-.4rem 0 1.4rem;padding-bottom:1rem;border-bottom:1px solid var(--lijn)}
.byline span{display:inline-flex;align-items:center;gap:.35rem}
.byline .ic{width:1.05rem;height:1.05rem}
.bylinebron{color:var(--inkt);font-weight:700}
.artfoto figcaption{font-size:.8rem;color:var(--grijs);padding:.45rem .2rem 0;background:var(--dauw)}
.arttekst p.intro{font-family:var(--kop);font-weight:600;font-size:1.22rem;line-height:1.55;margin-bottom:1.2em}
.volgendkaart{display:flex;align-items:stretch;gap:0;width:100%;margin-top:2.6rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1.1rem;overflow:hidden;cursor:pointer;padding:0}
.volgendkaart:hover{border-color:var(--polder)}
.volgendkaart img{width:13rem;object-fit:cover;flex:none}
.vk-tekst{display:flex;flex-direction:column;gap:.4rem;padding:1.1rem 1.3rem;justify-content:center}
.vk-label{color:var(--polder);font-weight:700;font-size:.9rem;display:inline-flex;align-items:center;gap:.2rem}
body.contrast .vk-label{color:#FFE500}
.vk-tekst b{font-size:1.2rem;line-height:1.3}

/* ---------- In het kort ---------- */
.inhetkort{list-style:none;margin:0;padding:0;display:grid;gap:.15rem}
.inhetkort li{display:flex;gap:.8rem;align-items:baseline;padding:.5rem .3rem;border-bottom:1px solid var(--lijn);cursor:pointer;font-weight:600;line-height:1.3}
.inhetkort li:last-child{border-bottom:0}
.inhetkort li:hover span:last-child{text-decoration:underline}
.ihk-nr{flex:none;font-size:1.5rem;font-weight:800;color:var(--sein);width:1.4rem;line-height:1}
body:not(.donker):not(.contrast) .ihk-nr{color:#1D4A87}

/* ---------- Laad-skeletten ---------- */
.skelet{display:grid;gap:1rem}
.sk{background:var(--lijn);border-radius:.7rem;opacity:.55}
@media (prefers-reduced-motion:no-preference){.sk{animation:sklaad 1.4s ease-in-out infinite}}
@keyframes sklaad{50%{opacity:.25}}
.sk-top{height:20rem;border-radius:1.2rem}
.sk-kaart{display:flex;gap:1.2rem;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:1rem}
.sk-foto{width:12.5rem;height:7.8rem;flex:none}
.sk-regels{flex:1;display:flex;flex-direction:column;gap:.7rem;padding-top:.3rem}
.sk-r1{height:1rem;width:30%}.sk-r2{height:1.5rem;width:85%}.sk-r3{height:1.1rem;width:65%}
.skelet .laden{padding:.2rem 0}

/* ---------- Teletekst over het hele scherm ---------- */
.ttvolbalk{display:none}
body.ttvol .ttscherm{position:fixed;inset:0 0 5.6rem 0;z-index:70;border-radius:0;border:0;min-height:0;display:flex;align-items:center;justify-content:center;padding:1.2rem}
body.ttvol .ttvolbalk{display:flex;position:fixed;left:0;right:0;bottom:0;height:5.6rem;z-index:71;background:#111;border-top:2px solid #333;align-items:center;gap:1rem;padding:0 1.6rem;color:#fff}
body.ttvol #spraakbalk{z-index:72}
body.anim.ttvol .ttscherm{animation:inFade .35s var(--zacht)}
body.anim.ttvol .ttvolbalk{animation:balkOp .4s var(--zacht)}
@keyframes balkOp{from{transform:translateY(100%)}to{transform:none}}
.ttvolnr{font-family:"Consolas","Lucida Console",monospace;font-size:2.2rem;font-weight:700;background:#000;border:2px solid #FFC917;color:#FFC917;border-radius:.6rem;padding:0 .9rem;letter-spacing:.15em;min-width:6.5rem;text-align:center}
.ttvolhint{flex:1;color:#BBB;font-size:.95rem;line-height:1.35}
.ttvolbalk .knop{background:#222;color:#fff;border-color:#555}
.ttvolbalk .knop.hoofd{background:#FFC917;color:#17212F;border-color:#FFC917}
.ttvolbalk .knop:disabled{opacity:.4}
.afsluitknop{margin-top:.6rem;border-top:1px solid rgba(255,255,255,.15)!important;padding-top:.9rem!important}
/* ===== Eigen stijl ===== */
body[data-accent="groen"]:not(.donker):not(.contrast){--polder:#1E6B45;--polder2:#17553A;--polderlicht:#DDEFE5;--balk:#1E6B45;--lade:#1E6B45}
body[data-accent="paars"]:not(.donker):not(.contrast){--polder:#5B3A8E;--polder2:#472D70;--polderlicht:#ECE5F5;--balk:#5B3A8E;--lade:#5B3A8E}
body[data-accent="rood"]:not(.donker):not(.contrast){--polder:#A3352A;--polder2:#82291F;--polderlicht:#F7E3E0;--balk:#A3352A;--lade:#A3352A}
body[data-accent="grijs"]:not(.donker):not(.contrast){--polder:#37424F;--polder2:#2A333E;--polderlicht:#E3E7EB;--balk:#37424F;--lade:#37424F}
body.donker[data-accent="groen"]{--polder:#7BD88F;--polder2:#5FC476;--polderlicht:#23382A}
body.donker[data-accent="paars"]{--polder:#C3A6F2;--polder2:#A988E6;--polderlicht:#2F2840}
body.donker[data-accent="rood"]{--polder:#FF9C8F;--polder2:#F47D6E;--polderlicht:#3B2624}
body.donker[data-accent="grijs"]{--polder:#C9D1DA;--polder2:#AEB8C3;--polderlicht:#2B2F35}
.keuzes[data-sleutel="accent"] button::before{content:"";display:inline-block;width:.95em;height:.95em;border-radius:50%;margin-right:.45em;vertical-align:-.1em;background:var(--stip);box-shadow:0 0 0 2px rgba(255,255,255,.7)}
.keuzes[data-sleutel="accent"] [data-waarde='"blauw"']{--stip:#1D4A87}.keuzes[data-sleutel="accent"] [data-waarde='"groen"']{--stip:#1E6B45}
.keuzes[data-sleutel="accent"] [data-waarde='"paars"']{--stip:#5B3A8E}.keuzes[data-sleutel="accent"] [data-waarde='"rood"']{--stip:#A3352A}
.keuzes[data-sleutel="accent"] [data-waarde='"grijs"']{--stip:#37424F}
body[data-font="duidelijk"]{--kop:"Verdana","Segoe UI",system-ui,sans-serif;--lees:"Verdana","Segoe UI",system-ui,sans-serif}
body[data-font="klassiek"]{--kop:"Georgia","Cambria",serif;--lees:"Georgia","Cambria",serif}
body[data-regel="ruim"] :is(p,li,.arttekst,.tijdlijn,.lesuitleg){line-height:1.9 !important}
body[data-regel="extra"] :is(p,li,.arttekst,.tijdlijn,.lesuitleg){line-height:2.25 !important}
body[data-spatie="ruim"]{letter-spacing:.03em;word-spacing:.12em}
body.knopgroot .knop{font-size:1.12em;min-height:3.5rem;padding-left:1.4rem;padding-right:1.4rem}
body.knopgroot .pil{font-size:1.1em;padding:.7rem 1.3rem}
body.knopgroot .tab{font-size:1.08em}
body.knopgroot .tab .tabic svg{width:2rem;height:2rem}
body.grootcursor,body.grootcursor *{cursor:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='48' height='48' viewBox='0 0 24 24'%3E%3Cpath d='M4 2l15 11-6.5 1 3.8 7.2-2.7 1.4-3.8-7.3L5 20z' fill='%23000' stroke='%23fff' stroke-width='1.5' stroke-linejoin='round'/%3E%3C/svg%3E") 6 3, auto !important}
body.zonder-carrousel .carrousel{display:none}
body.zonder-inhetkort .vak:has(.inhetkort){display:none}
body.zonder-interesses .zijkolom .vak:has([data-ga="interesses"]){display:none}
body.zonder-snel .snelrij{display:none}
.instlabel{margin:1rem 0 .45rem;font-weight:700;font-size:.95rem;color:var(--grijs)}
#stijlpaneel .keuzes{display:flex;flex-wrap:wrap;width:fit-content;max-width:100%}
/* ===== Regenradar ===== */
.radarnieuw{min-width:0}
.radarkaart{border-radius:1rem;overflow:hidden;background:var(--wit);border:1px solid var(--lijn)}
.radarkaart.leeg,.radarkaart.laden{padding:1.4rem;color:var(--grijs)}
.radarvlak{position:relative;width:100%;aspect-ratio:calc(var(--b) / var(--h));overflow:hidden;background:#dfe3e6;container-type:inline-size}
.radarvlak img{position:absolute;width:calc(256 / var(--b) * 100%);height:calc(256 / var(--h) * 100%);user-select:none;pointer-events:none}
.radarlaag img{opacity:.85}
.radarpunt{position:absolute;left:50%;top:50%;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;background:#D32F2F;box-shadow:0 0 0 3px #fff,0 2px 8px rgba(0,0,0,.4);z-index:3}
body.anim .radarpunt{animation:radarpols 2s ease-out infinite}
@keyframes radarpols{0%{box-shadow:0 0 0 3px #fff,0 0 0 3px rgba(211,47,47,.5)}100%{box-shadow:0 0 0 3px #fff,0 0 0 22px rgba(211,47,47,0)}}
.radarbalk{display:flex;align-items:center;gap:.8rem;padding:.7rem .9rem}
.radarbalk input{flex:1;accent-color:var(--polder)}
.radarbalk b{min-width:6.5rem;text-align:right;font-variant-numeric:tabular-nums}
.radarkaart .bron{margin:0;padding:0 .9rem .7rem;font-size:.85rem;color:var(--grijs)}
.radarkaart .bron a{color:inherit}
.chip.thuischip{display:inline-flex;align-items:center;gap:.3em}
.chip.thuischip svg{width:1em;height:1em}
.keuzes + .instlabel{margin-top:1.4rem}
.tvnr svg{width:60%;height:60%}

/* ======================================================================
   Beweging en afwerking. Animaties staan alleen aan als <body> de klasse
   "anim" heeft (Instellingen > Geluiden en beweging) en Windows niet op
   "minder animaties" staat.
   ====================================================================== */
:root{--veer:cubic-bezier(.2,.9,.25,1.12);--zacht:cubic-bezier(.2,.8,.2,1)}

/* ---------- Eigen schuifbalk: breed genoeg om goed te pakken ---------- */
::-webkit-scrollbar{width:16px;height:14px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--lijn);border-radius:10px;border:4px solid var(--dauw);min-height:3rem}
::-webkit-scrollbar-thumb:hover{background:var(--grijs)}
::-webkit-scrollbar-thumb:active{background:var(--sein)}
::-webkit-scrollbar-corner{background:transparent}
.uitstrip::-webkit-scrollbar-thumb,#pillen::-webkit-scrollbar-thumb,.uren::-webkit-scrollbar-thumb{border-color:var(--wit)}
#lade::-webkit-scrollbar-thumb{background:rgba(255,255,255,.3);border-color:var(--lade)}
body.contrast ::-webkit-scrollbar-thumb{background:#FFE500;border-color:#000}

/* ---------- Laadbalk bovenaan ---------- */
#laadlijn{position:fixed;top:0;left:0;right:0;height:4px;z-index:60;pointer-events:none}
#laadlijn i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--sein),#FFE27A);box-shadow:0 0 10px var(--sein);border-radius:0 3px 3px 0;opacity:0}
#laadlijn.bezig i{opacity:1;width:82%;transition:width 6s cubic-bezier(.1,.7,.2,1)}
#laadlijn.klaar i{opacity:0;width:100%;transition:width .25s ease-out,opacity .4s .25s}

/* ---------- Overgang tussen schermen ---------- */
body.anim #inhoud.in-rechts{animation:inRechts .38s var(--zacht)}
body.anim #inhoud.in-links{animation:inLinks .38s var(--zacht)}
body.anim #inhoud.in-fade{animation:inFade .34s var(--zacht)}
body.anim #inhoud.in-zacht{animation:inZacht .3s ease-out}
@keyframes inRechts{from{opacity:0;transform:translateX(42px)}to{opacity:1;transform:none}}
@keyframes inLinks{from{opacity:0;transform:translateX(-42px)}to{opacity:1;transform:none}}
@keyframes inFade{from{opacity:0;transform:scale(.985)}to{opacity:1;transform:none}}
@keyframes inZacht{from{opacity:.25}to{opacity:1}}
body.anim .opkomen{animation:opkomen .5s var(--zacht) both;animation-delay:calc(var(--i, 0) * 40ms)}
@keyframes opkomen{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
body.anim .verschijn{animation:none}

/* Thema wisselen: rustig in elkaar overvloeien */
::view-transition-old(root),::view-transition-new(root){animation-duration:.5s;animation-timing-function:ease-in-out}

/* ---------- Knoppen en kaarten reageren op aanraken ---------- */
body.anim :is(.knop,.pil,.tab,.kaart,.tegel,.schakel,.navknop,.balkknop,.sneltegel,.grotetegel,.puzzeltegel,.zender,.stemkies,.keuzes button,.volgendkaart,.wedstrijd,.inhetkort li){
  transition:background-color .2s,border-color .2s,color .2s,box-shadow .25s,transform .22s var(--veer)}
body.anim :is(.knop,.pil,.tab,.tegel,.schakel,.navknop,.balkknop,.sneltegel,.grotetegel,.puzzeltegel,.zender,.stemkies,.keuzes button):active{transform:scale(.95)}
body.anim :is(.kaart,.sneltegel,.grotetegel,.puzzeltegel,.zender,.volgendkaart):hover{transform:translateY(-3px);box-shadow:0 10px 28px rgba(0,0,0,.14)}
body.anim.donker :is(.kaart,.volgendkaart):hover{box-shadow:0 10px 28px rgba(0,0,0,.45)}
body.anim .kaart:active{transform:scale(.985)}
body.anim .kaart img,body.anim .dia img{transition:transform .6s var(--zacht)}
body.anim .kaart:hover img{transform:scale(1.04)}
body.anim .inhetkort li:hover{transform:translateX(4px)}
body.anim .tab[aria-current="page"] .tabic{animation:tabPop .45s var(--veer)}
@keyframes tabPop{0%{transform:scale(.7)}60%{transform:scale(1.12)}100%{transform:none}}
body.anim .pil[aria-current="page"]{animation:pilPop .35s var(--veer)}
@keyframes pilPop{0%{transform:scale(.92)}100%{transform:none}}
body.anim .pop{animation:pop .45s var(--veer)}
@keyframes pop{0%{transform:scale(.6)}55%{transform:scale(1.25)}100%{transform:none}}

/* ---------- Menu-lade, dialogen, meldingen ---------- */
body.anim #lade{transition:transform .38s var(--zacht);box-shadow:0 0 50px rgba(0,0,0,.35)}
body.anim #ladescherm:not([hidden]){animation:inZacht .3s ease-out;backdrop-filter:blur(3px)}
body.anim .dialoogscherm{animation:fadeIn .25s ease-out;backdrop-filter:blur(4px)}
body.anim .dialoogkaart{animation:dialoogIn .42s var(--veer)}
body.anim .dialoogscherm.dicht{animation:fadeUit .2s ease-in forwards}
body.anim .dialoogscherm.dicht .dialoogkaart{animation:dialoogUit .2s ease-in forwards}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
@keyframes fadeUit{to{opacity:0}}
@keyframes dialoogIn{from{opacity:0;transform:translateY(18px) scale(.95)}to{opacity:1;transform:none}}
@keyframes dialoogUit{to{opacity:0;transform:translateY(10px) scale(.97)}}
body.anim #toast{transform:translate(-50%,18px);transition:opacity .25s,transform .4s var(--veer)}
body.anim #toast.zichtbaar{transform:translate(-50%,0)}
body.anim #naarboven:not([hidden]){animation:dialoogIn .4s var(--veer)}
body.anim #spraakbalk:not([hidden]){animation:balkIn .45s var(--veer)}
@keyframes balkIn{from{opacity:0;transform:translate(-50%,24px)}to{opacity:1;transform:translateX(-50%)}}

/* ---------- Grote foto's op de voorpagina ---------- */
body.anim .dia.actief img{animation:kenburns 10s ease-out both}
@keyframes kenburns{from{transform:scale(1)}to{transform:scale(1.07)}}
body.anim .dia.actief .diatekst > *{animation:opkomen .7s var(--zacht) both}
body.anim .dia.actief .diatekst > :nth-child(2){animation-delay:.12s}
.stip.actief::before{width:2.6rem;transition:width .3s var(--zacht)}
body.anim .carrousel:not(.handmatig) .stip.actief::before{background:linear-gradient(90deg,#fff 50%,rgba(255,255,255,.4) 50%);background-size:200% 100%;background-position:100% 0;animation:stipVul var(--duur, 8s) linear forwards}
body.anim .carrousel:not(.handmatig):hover .stip.actief::before{animation-play-state:paused}
@keyframes stipVul{to{background-position:0 0}}

/* ---------- Voetbaluitslagen lopen rustig door ---------- */
.uitstrip.loopt{overflow:hidden;-webkit-mask-image:linear-gradient(90deg,transparent,#000 2.5rem,#000 calc(100% - 2.5rem),transparent)}
.looprij{display:flex;gap:.6rem;width:max-content;animation:doorlopen 40s linear infinite}
.uitstrip.loopt:hover .looprij,.uitstrip.loopt:focus-within .looprij{animation-play-state:paused}
@keyframes doorlopen{to{transform:translateX(var(--afstand))}}

/* ---------- Net binnen, tellers, live ---------- */
body.anim .tk-titel.wissel{animation:tickerIn .5s var(--zacht)}
@keyframes tickerIn{from{opacity:0;transform:translateY(60%)}to{opacity:1;transform:none}}
body.anim #tickerbalk:not([hidden]){animation:inZacht .4s ease-out}
body.anim .pilteller:not([hidden]){animation:pop .45s var(--veer)}
body.anim .livechip i{animation:puls 1.6s ease-in-out infinite}

/* ---------- Laadschermen: glanzende vlakken ---------- */
body.anim .sk{position:relative;overflow:hidden;animation:none;opacity:.6}
body.anim .sk::after{content:"";position:absolute;inset:0;transform:translateX(-100%);background:linear-gradient(90deg,transparent,rgba(255,255,255,.35),transparent);animation:glans 1.4s ease-in-out infinite}
body.donker.anim .sk::after{background:linear-gradient(90deg,transparent,rgba(255,255,255,.09),transparent)}
@keyframes glans{to{transform:translateX(100%)}}
.laadstip{display:inline-flex;gap:.35rem;vertical-align:middle;margin-right:.6rem}
.laadstip i{width:.6rem;height:.6rem;border-radius:50%;background:var(--polder);opacity:.35}
body.anim .laadstip i{animation:stipSpring 1.1s ease-in-out infinite}
body.anim .laadstip i:nth-child(2){animation-delay:.15s}
body.anim .laadstip i:nth-child(3){animation-delay:.3s}
@keyframes stipSpring{0%,80%,100%{transform:translateY(0);opacity:.35}40%{transform:translateY(-.45rem);opacity:1}}
.sk-artikel{max-width:46rem;margin:0 auto;display:grid;gap:1rem}
.sk-artikel .sk-titel{height:2.6rem;width:90%}
.sk-artikel .sk-titel2{height:2.6rem;width:60%}
.sk-artikel .sk-beeld{height:24rem;border-radius:1.1rem;margin-top:.6rem}
.sk-artikel .sk-regel{height:1.05rem}

/* ---------- Opstartscherm ---------- */
#opstart .logoicoon g g path{stroke-dasharray:200;stroke-dashoffset:0}
@media (prefers-reduced-motion:no-preference){
  body.anim #opstart .logoicoon{animation:logoIn .8s var(--veer) both}
  body.anim #opstart .logoicoon g g path{animation:golf 1s .45s ease-out both}
  body.anim #opstart .logoicoon g g path:last-child{animation-delay:.65s}
  body.anim #opstart b{animation:opkomen .7s .5s var(--zacht) both}
  body.anim #opstart span{animation:opkomen .7s .7s var(--zacht) both}
  body.anim #opstart .opstartlaad{animation:opkomen .6s .9s var(--zacht) both}
  body.anim #opstart.weg{opacity:0;transform:scale(1.06);transition:opacity .55s ease-in,transform .6s ease-in}
}
@keyframes logoIn{from{opacity:0;transform:scale(.55) rotate(-8deg)}to{opacity:1;transform:none}}
@keyframes golf{from{stroke-dashoffset:200;opacity:0}20%{opacity:1}to{stroke-dashoffset:0;opacity:1}}
.opstartlaad{width:14rem;height:.4rem;border-radius:.2rem;background:rgba(255,255,255,.2);overflow:hidden;margin-top:1.4rem}
.opstartlaad i{display:block;height:100%;width:40%;background:var(--sein);border-radius:.2rem;animation:heenweer 1.3s ease-in-out infinite}
@keyframes heenweer{0%{transform:translateX(-100%)}100%{transform:translateX(250%)}}

/* ---------- Voorlezen: voortgang en laden ---------- */
#spraakbalk{flex-wrap:wrap;overflow:hidden;padding-bottom:.9rem}
.sb-voortgang{position:absolute;left:0;right:0;bottom:0;height:.4rem;background:rgba(23,33,47,.15)}
.sb-voortgang i{display:block;height:100%;background:var(--seininkt);transition:width .5s var(--zacht)}
.sb-voortgang.laden i{width:35%!important;animation:heenweer 1.2s ease-in-out infinite}
.sb-laden{display:inline-flex;align-items:center;gap:.6rem}
.sb-laden .draai{width:1.3rem;height:1.3rem;border-radius:50%;border:3px solid rgba(23,33,47,.25);border-top-color:var(--seininkt);animation:draai .8s linear infinite}
@keyframes draai{to{transform:rotate(360deg)}}

/* ---------- Woonplaats: suggesties terwijl u typt ---------- */
.plaatsveld{position:relative;flex:1;max-width:28rem}
.plaatsveld .veld{width:100%}
.suggesties{position:absolute;left:0;right:0;top:calc(100% + .35rem);background:var(--wit);border:2px solid var(--polder);border-radius:1rem;box-shadow:0 16px 40px rgba(0,0,0,.2);z-index:15;overflow:hidden;padding:.3rem}
.suggesties[hidden]{display:none}
body.anim .suggesties:not([hidden]){animation:dialoogIn .3s var(--veer)}
.suggestie{display:flex;align-items:center;gap:.8rem;width:100%;text-align:left;background:none;border:0;border-radius:.7rem;padding:.65rem .8rem;cursor:pointer;font-size:1.02rem;color:var(--inkt)}
.suggestie .ic{color:var(--polder)}
.suggestie span{color:var(--grijs);font-size:.88rem;margin-left:auto}
.suggestie:hover,.suggestie.actief{background:var(--polderlicht)}
.suggestie b{font-weight:800}
.suggestie-leeg{padding:.7rem .9rem;color:var(--grijs)}
.zoekdraai{position:absolute;right:.9rem;top:50%;width:1.2rem;height:1.2rem;margin-top:-.6rem;border-radius:50%;border:3px solid var(--lijn);border-top-color:var(--polder);animation:draai .8s linear infinite}
.zoekdraai[hidden]{display:none}

/* ---------- Weer: icoon zweeft een beetje ---------- */
body.anim .weernu .wic,body.anim .weernu svg:first-child{animation:zweef 6s ease-in-out infinite}
@keyframes zweef{50%{transform:translateY(-5px)}}

/* ---------- Kleuren-keuze met voorbeeldjes ---------- */
.themakeuze{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:1rem;max-width:44rem}
.themaoptie{display:flex;flex-direction:column;align-items:center;gap:.6rem;background:none;border:3px solid transparent;border-radius:1.2rem;padding:.7rem;cursor:pointer;font-weight:700;font-size:1.02rem;color:var(--inkt)}
.themaoptie[aria-pressed="true"]{border-color:var(--polder);background:var(--polderlicht)}
.themaoptie .tuitleg{font-weight:400;font-size:.85rem;color:var(--grijs);text-align:center}
.minischerm{width:100%;aspect-ratio:16/10;border-radius:.8rem;overflow:hidden;border:1px solid rgba(0,0,0,.15);display:grid;grid-template-rows:18% 1fr;position:relative;box-shadow:0 6px 18px rgba(0,0,0,.15)}
.minischerm .mb{background:#1D4A87;display:flex;align-items:center;padding:0 7%;gap:5%}
.minischerm .mb i{width:9%;aspect-ratio:1;border-radius:22%;background:#FFC917}
.minischerm .mb u{height:28%;width:30%;border-radius:4px;background:rgba(255,255,255,.75)}
.minischerm .mi{background:#EDF1EE;padding:7%;display:grid;grid-template-columns:1fr 1fr;gap:7%}
.minischerm .mi s{border-radius:6px;background:#fff;border:1px solid #CBD5D0;display:block}
.minischerm .mi s::after{content:"";display:block;margin:12% 10%;height:14%;width:55%;border-radius:3px;background:#17212F;opacity:.6}
.minischerm.donker .mb{background:#0F1012}
.minischerm.donker .mi{background:#17181B}
.minischerm.donker .mi s{background:#232428;border-color:#383A40}
.minischerm.donker .mi s::after{background:#F2F3F5}
.minischerm.auto .helft{position:absolute;inset:0;border:0;border-radius:0;box-shadow:none;aspect-ratio:auto;clip-path:polygon(100% 0,100% 100%,0 100%);display:grid;grid-template-rows:18% 1fr}

/* ---------- Afsluitvraag ---------- */
.afsluitvraag .dialoogkaart{text-align:center;max-width:34rem}
.afsluitvraag .dialoogkaart h2{font-size:1.6rem}
.afsluitvraag .dialoogknoppen{justify-content:center}
.afsluitvraag .dialoogknoppen .knop{min-height:3.4rem;padding:.5rem 1.6rem;font-size:1.05rem}
.afsluitvraag .dialoogknoppen .knop.hoofd{background:#C62828;border-color:#C62828;color:#fff}
.afsluitbeeld{position:relative;width:5.5rem;height:5.5rem;margin:.2rem auto 1rem}
.afsluitbeeld .logoicoon{width:100%;height:100%;border-radius:1.3rem;box-shadow:0 10px 26px rgba(0,0,0,.2)}
.afsluitic{position:absolute;right:-.7rem;bottom:-.7rem;width:2.4rem;height:2.4rem;border-radius:50%;background:#C62828;color:#fff;display:flex;align-items:center;justify-content:center;border:3px solid var(--wit)}
.afsluitic .ic{width:1.3rem;height:1.3rem}
body.anim .afsluitvraag .afsluitbeeld .logoicoon{animation:logoIn .6s var(--veer) both}
body.anim .afsluitvraag .afsluitic{animation:pop .5s .3s var(--veer) both}
body.anim .schud{animation:schud .45s ease-in-out}
@keyframes schud{20%,60%{transform:translateX(-10px)}40%,80%{transform:translateX(10px)}}

/* ======================================================================
   Welkomstrondleiding. Dezelfde kleuren als de app: polderblauw met het
   gele logo; de kaart in het midden volgt licht of donker.
   ====================================================================== */
#setup{position:fixed;inset:0;z-index:90;display:flex;align-items:center;justify-content:center;overflow:hidden;background:#143766;color:#fff;transition:opacity .6s ease}
body.donker #setup{background:#0C1B33}
body.contrast #setup{background:#000}
#setup.weg{opacity:0;pointer-events:none}
body.anim #setup.weg .su-kaart{transform:scale(1.05);transition:transform .6s ease-in}
body:has(#setup) #spraakbalk{z-index:95}
body:has(#setup) #toast{z-index:96}

/* Zachte kleurvlekken die heel langzaam bewegen */
.su-achter{position:absolute;inset:0;overflow:hidden}
.su-achter i{position:absolute;border-radius:50%;filter:blur(90px)}
.su-achter .b1{width:55vmax;height:55vmax;left:-12vmax;top:-18vmax;background:#2F6FD0;opacity:.75}
.su-achter .b2{width:42vmax;height:42vmax;right:-10vmax;bottom:-16vmax;background:#FFC917;opacity:.38}
.su-achter .b3{width:36vmax;height:36vmax;right:18vmax;top:-14vmax;background:#6A48C9;opacity:.45}
body.donker .su-achter .b1{background:#1D4A87;opacity:.7}
body.contrast .su-achter{display:none}
body.anim .su-achter .b1{animation:drijf1 22s ease-in-out infinite alternate}
body.anim .su-achter .b2{animation:drijf2 26s ease-in-out infinite alternate}
body.anim .su-achter .b3{animation:drijf3 30s ease-in-out infinite alternate}
@keyframes drijf1{to{transform:translate(14vmax,10vmax) scale(1.15)}}
@keyframes drijf2{to{transform:translate(-16vmax,-8vmax) scale(.9)}}
@keyframes drijf3{to{transform:translate(-10vmax,14vmax) scale(1.2)}}

/* ---------- Hallo ---------- */
.su-hallo{position:relative;display:flex;flex-direction:column;align-items:center;text-align:center;padding:2rem;max-width:56rem;transition:opacity .45s ease,transform .5s ease}
.su-hallo.weg{opacity:0;transform:scale(.92);pointer-events:none}
.su-hallo[hidden]{display:none}
.su-hallo .logoicoon{width:6.5rem;height:6.5rem;border-radius:1.5rem;box-shadow:0 14px 40px rgba(0,0,0,.3)}
.su-schrift{width:min(44rem,80vw);height:auto;margin:.4rem 0 -.6rem;overflow:visible}
.su-schrift text{font-family:"Segoe Script","Brush Script MT","Snell Roundhand","Apple Chancery",cursive;font-size:190px;fill:#fff;stroke:#fff;stroke-width:0}
.su-welkom{font-size:2.3rem;margin:.2rem 0 .6rem;font-weight:700;letter-spacing:-.01em}
.su-intro{font-size:1.15rem;max-width:38rem;margin:0 0 2rem;color:rgba(255,255,255,.85);line-height:1.5}
.su-start{display:inline-flex;align-items:center;gap:.7rem;background:#FFC917;color:#17212F;border:0;border-radius:999px;padding:1rem 2.2rem;font-size:1.25rem;font-weight:800;cursor:pointer;box-shadow:0 10px 30px rgba(0,0,0,.25)}
.su-start:hover{background:#FFD54A}
.su-start .ic{width:1.5rem;height:1.5rem}
.su-later{margin-top:1.1rem;background:none;border:0;color:rgba(255,255,255,.8);font-size:1rem;text-decoration:underline;text-underline-offset:.2em;cursor:pointer;padding:.5rem 1rem}
.su-later:hover{color:#fff}
body.anim .su-hallo .logoicoon{animation:logoIn .9s var(--veer) both}
body.anim .su-schrift text{fill-opacity:0;stroke-width:3;stroke-dasharray:1600;stroke-dashoffset:1600;animation:teken 2.2s .6s ease-in-out forwards,vul .9s 2.2s ease-out forwards}
@keyframes teken{to{stroke-dashoffset:0}}
@keyframes vul{to{fill-opacity:1;stroke-width:0}}
body.anim .su-welkom{animation:opkomen .8s 2.3s var(--zacht) both}
body.anim .su-intro{animation:opkomen .8s 2.5s var(--zacht) both}
body.anim .su-start{animation:opkomen .8s 2.7s var(--zacht) both,golfring 2.4s 3.6s ease-out infinite}
body.anim .su-later{animation:opkomen .8s 2.9s var(--zacht) both}
@keyframes golfring{0%{box-shadow:0 10px 30px rgba(0,0,0,.25),0 0 0 0 rgba(255,201,23,.55)}70%,100%{box-shadow:0 10px 30px rgba(0,0,0,.25),0 0 0 22px rgba(255,201,23,0)}}

/* ---------- De kaart met de stappen ---------- */
.su-kaart{position:relative;width:min(62rem,94vw);height:min(48rem,92vh);background:var(--wit);color:var(--inkt);border-radius:2rem;box-shadow:0 40px 120px rgba(0,0,0,.45);display:grid;grid-template-rows:auto minmax(0,1fr) auto;overflow:hidden}
.su-kaart[hidden]{display:none}
body.contrast .su-kaart{border:3px solid #FFE500}
body.anim .su-kaart.in{animation:kaartIn .75s var(--veer)}
@keyframes kaartIn{from{opacity:0;transform:translateY(40px) scale(.92)}to{opacity:1;transform:none}}
.su-voortgang{display:flex;align-items:center;gap:1.2rem;padding:1.3rem 2.2rem .3rem}
.su-balk{flex:1;height:.5rem;border-radius:.25rem;background:var(--lijn);overflow:hidden}
.su-balk i{display:block;height:100%;width:0;background:var(--sein);border-radius:.25rem;transition:width .6s var(--zacht)}
#suStapTekst{color:var(--grijs);font-size:.92rem;font-weight:600;white-space:nowrap}
.su-podium{position:relative;overflow:hidden}
.su-stap{position:absolute;inset:0;overflow-y:auto;padding:1rem 3rem 1.6rem;display:flex;flex-direction:column;align-items:center;text-align:center;
  opacity:0;visibility:hidden;transform:translateX(80px);transition:opacity .35s ease,transform .55s var(--zacht),visibility 0s .55s}
.su-stap.links{transform:translateX(-80px)}
.su-stap.actief{opacity:1;visibility:visible;transform:none;transition:opacity .45s .08s ease,transform .55s var(--zacht),visibility 0s}
body:not(.anim) .su-stap{transition:none}
.su-stap h2{font-size:2rem;margin:0 0 .4rem;outline:none}
.su-sub{color:var(--grijs);max-width:40rem;margin:0 0 1.3rem;font-size:1.05rem}
.su-inhoud{width:100%;display:flex;flex-direction:column;align-items:center}
.su-icoon{width:4.6rem;height:4.6rem;border-radius:1.3rem;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;margin:.5rem 0 .9rem;flex:none;box-shadow:0 12px 28px rgba(0,0,0,.2)}
.su-icoon .ic{width:2.6rem;height:2.6rem}
body.anim .su-stap.actief .su-icoon{animation:pop .65s .12s var(--veer) both}
body.anim .su-stap.actief .su-inhoud{animation:opkomen .6s .18s var(--zacht) both}
.su-knoppen{display:flex;justify-content:space-between;align-items:center;padding:1rem 2.2rem 1.4rem;border-top:1px solid var(--lijn)}
.su-knoppen .knop{min-height:3.5rem;padding:.5rem 1.7rem;font-size:1.08rem}
.su-knoppen .knop.laatste{background:#2E9E5B;border-color:#2E9E5B;color:#fff}
.su-label{font-weight:700;margin:1.3rem 0 .6rem}
.su-midden{justify-content:center}
.su-stap .rij{justify-content:center}
.su-stap .tegels{width:100%;text-align:left}
.su-stap .melding{text-align:center}
.su-stap .plaatsveld{text-align:left}
.su-stemmen{width:100%;text-align:left}
.su-stap .resultaten{justify-content:center}
.draai{display:inline-block;width:1.1rem;height:1.1rem;border-radius:50%;border:3px solid currentColor;border-top-color:transparent;opacity:.8;animation:draai .8s linear infinite;vertical-align:-.15rem}

/* Letters */
.su-letters{display:flex;align-items:center;gap:1.5rem;justify-content:center;width:100%;margin-bottom:1.4rem}
.su-rondknop{width:4.6rem;height:4.6rem;border-radius:50%;border:2px solid var(--polder);background:var(--wit);color:var(--polder);font-weight:800;font-size:1.15rem;cursor:pointer;flex:none}
.su-rondknop.groot{font-size:1.65rem}
.su-rondknop:hover{background:var(--polderlicht)}
.su-voorbeeld{flex:1;max-width:32rem;text-align:left;background:var(--dauw);border-radius:1.2rem;padding:1.2rem 1.4rem;border:1px solid var(--lijn)}
.su-voorbeeld b{font-size:1.2rem}
.su-voorbeeld p{font-family:var(--lees);margin:.45rem 0 0;line-height:1.55}

/* Geluid en beweging */
.su-opties{display:grid;grid-template-columns:1fr 1fr;gap:1rem;width:min(36rem,100%)}
.su-optie{display:flex;flex-direction:column;align-items:center;gap:.35rem;padding:1.4rem 1rem 1.1rem;border:3px solid var(--lijn);border-radius:1.4rem;background:var(--wit);cursor:pointer;color:var(--inkt);font-size:1rem}
.su-optie b{font-size:1.15rem}
.su-optie > span:not(.su-optie-ic){color:var(--grijs);font-size:.9rem}
.su-optie[aria-pressed="true"]{border-color:var(--polder);background:var(--polderlicht)}
.su-optie-ic{width:3.6rem;height:3.6rem;border-radius:50%;background:var(--lijn);color:var(--grijs);display:flex;align-items:center;justify-content:center;margin-bottom:.3rem;transition:background-color .25s,color .25s}
.su-optie-ic .ic{width:1.8rem;height:1.8rem}
.su-optie[aria-pressed="true"] .su-optie-ic{background:var(--polder);color:var(--opaccent)}
.su-aanuit{font-style:normal;font-weight:800;font-size:.85rem;margin-top:.3rem;padding:.15rem .8rem;border-radius:999px;background:var(--lijn);color:var(--grijs)}
.su-aanuit::after{content:"Uit"}
.su-optie[aria-pressed="true"] .su-aanuit{background:var(--polder);color:var(--opaccent)}
.su-optie[aria-pressed="true"] .su-aanuit::after{content:"Aan"}
body.anim .su-optie[aria-pressed="true"] .su-optie-ic{animation:pop .45s var(--veer)}

/* Klaar */
.su-vink{width:7rem;height:7rem;margin:.6rem 0 1rem;flex:none}
.su-vink circle{fill:none;stroke:#2E9E5B;stroke-width:7}
.su-vink path{fill:none;stroke:#2E9E5B;stroke-width:9;stroke-linecap:round;stroke-linejoin:round}
body.anim .su-stap .su-vink circle{stroke-dasharray:330;stroke-dashoffset:330}
body.anim .su-stap .su-vink path{stroke-dasharray:80;stroke-dashoffset:80}
body.anim .su-stap.actief .su-vink circle{animation:vinkTeken .8s .15s ease-out forwards}
body.anim .su-stap.actief .su-vink path{animation:vinkTeken .45s .8s ease-out forwards}
@keyframes vinkTeken{to{stroke-dashoffset:0}}
.su-overzicht{list-style:none;padding:0;margin:0 auto;display:grid;gap:.6rem;width:min(32rem,100%);text-align:left}
.su-overzicht li{display:flex;gap:.8rem;align-items:center;background:var(--dauw);border:1px solid var(--lijn);border-radius:.9rem;padding:.75rem 1.1rem}
.su-overzicht li .ic{color:var(--polder)}
.su-overzicht li span{margin-left:auto;color:var(--grijs);text-align:right}
body.anim .su-stap.actief .su-overzicht li{animation:opkomen .5s var(--zacht) both}
body.anim .su-stap.actief .su-overzicht li:nth-child(2){animation-delay:.08s}
body.anim .su-stap.actief .su-overzicht li:nth-child(3){animation-delay:.16s}
body.anim .su-stap.actief .su-overzicht li:nth-child(4){animation-delay:.24s}
body.anim .su-stap.actief .su-overzicht li:nth-child(5){animation-delay:.32s}

@media (max-width:900px){.su-stap{padding:1rem 1.4rem}.su-opties{grid-template-columns:1fr}.su-letters{gap:.8rem}}

/* Taal en land */
.vlag{width:1.6em;height:1.05em;border-radius:3px;box-shadow:0 0 0 1px rgba(0,0,0,.18);flex:none}
.taalblok .keuzes{display:flex;flex-wrap:wrap;gap:0;margin-bottom:.4rem}
.taalblok .keuzes button{display:inline-flex;align-items:center;gap:.55rem;font-size:1.05rem;padding:.65rem 1.1rem;color:var(--inkt)}
.taalblok .keuzes button[aria-pressed="true"]{color:var(--opaccent)}
.instlabel{margin:1rem 0 .45rem;font-weight:700;font-size:.95rem;color:var(--grijs)}
.taalblok .instlabel:first-child{margin-top:0}
body.taalwissel{cursor:progress;opacity:.6;transition:opacity .2s}
/* Welkomstscherm: taalknop rechtsboven */
.su-taalhoek{position:absolute;top:1.2rem;right:1.4rem;z-index:5;display:flex;flex-direction:column;align-items:flex-end}
.su-taalknop{display:inline-flex;align-items:center;gap:.6rem;font:inherit;font-size:1.05rem;font-weight:600;color:#fff;background:rgba(255,255,255,.14);border:2px solid rgba(255,255,255,.4);border-radius:999px;padding:.55rem 1rem;cursor:pointer;backdrop-filter:blur(6px)}
.su-taalknop:hover{background:rgba(255,255,255,.24)}
.su-taalknop svg:last-child{width:1.1rem;height:1.1rem;transform:rotate(90deg);transition:transform .2s}
.su-taalknop[aria-expanded="true"] svg:last-child{transform:rotate(-90deg)}
.su-taalpaneel{margin-top:.6rem;background:#fff;color:#17212F;border-radius:1.2rem;padding:1.2rem 1.3rem;box-shadow:0 20px 50px rgba(0,0,0,.35);max-width:min(36rem,92vw);
  --wit:#fff;--inkt:#17212F;--polder:#1D4A87;--opaccent:#fff;--grijs:#4A5463}
body.anim .su-taalpaneel:not([hidden]){animation:pop .25s var(--veer)}
.su-taalpaneel .keuzes{display:grid;grid-template-columns:1fr 1fr;width:100%}
.su-taalpaneel .keuzes button{justify-content:flex-start}

/* ======================================================================
   Radio, tv kijken en live voetbal
   ====================================================================== */
.zgroep{font-size:1.15rem;margin:1.6rem 0 .7rem;color:var(--inkt)}
.zlogo{position:relative;overflow:hidden}
.zlogo img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:.25rem}
.zinit{font-weight:800;font-size:1.25rem;letter-spacing:-.02em}
.zinit.lang{font-size:.82rem}
.zender.verbinden .zplay{background:var(--sein);color:#17212F}
.zoekzender{margin-top:2rem}
.zoekzender .voetbalveld{flex:1;max-width:32rem}
#uitslagen[data-ga]{cursor:pointer}

/* Tv kijken */
.tvtegels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1.2rem}
.tvtegel{position:relative;display:flex;flex-direction:column;align-items:flex-start;gap:.9rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1.4rem;padding:1.4rem;cursor:pointer;color:var(--inkt);overflow:hidden;min-height:15rem}
.tvtegel::before{content:"";position:absolute;inset:0 0 auto 0;height:.5rem;background:var(--c)}
.tvtegel:hover{border-color:var(--c)}
.tvnr{width:4.6rem;height:4.6rem;border-radius:1.1rem;background:var(--c);color:#fff;font-size:2.6rem;font-weight:800;display:flex;align-items:center;justify-content:center;margin-top:.4rem;box-shadow:0 10px 24px rgba(0,0,0,.15)}
.tvtekst b{display:block;font-size:1.45rem}
.tvtekst span{color:var(--grijs)}
.tvplay{margin-top:auto;display:inline-flex;align-items:center;gap:.5rem;background:var(--c);color:#fff;border-radius:999px;padding:.55rem 1.2rem;font-weight:700}
.kijkrij{display:flex;flex-wrap:wrap;gap:.7rem}
@media (max-width:1000px){.tvtegels{grid-template-columns:1fr}}

/* Voetbal live */
.vbfilter{justify-content:space-between;margin-bottom:1rem}
.vbbij{color:var(--grijs);font-size:.9rem}
.vbmedia{margin-bottom:.6rem}
.vbraster{display:grid;grid-template-columns:repeat(auto-fill,minmax(25rem,1fr));gap:1rem}
.vbkaart{background:var(--wit);border:1px solid var(--lijn);border-radius:1.1rem;padding:1rem 1.2rem}
.vbkaart.live{border:2px solid #D93025}
.vbkop{display:flex;justify-content:space-between;color:var(--grijs);font-size:.88rem;font-weight:600;margin-bottom:.7rem}
.vblive{display:inline-flex;align-items:center;gap:.4rem;color:#fff;background:#D93025;border-radius:.4rem;padding:.05rem .55rem;font-weight:800}
.vblive i{width:.5rem;height:.5rem;border-radius:50%;background:#fff}
body.anim .vblive i{animation:puls 1.6s ease-in-out infinite}
.vbmidden{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:.8rem}
.vbploeg{display:flex;flex-direction:column;align-items:center;gap:.4rem;text-align:center;min-width:0}
.vbploeg img,.vbgeen{width:3.2rem;height:3.2rem;object-fit:contain}
.vbploeg b{font-size:1.05rem;line-height:1.2;overflow-wrap:anywhere}
.vbscore{font-size:2.4rem;font-weight:800;font-variant-numeric:tabular-nums;display:flex;align-items:center;gap:.4rem;padding:0 .4rem}
.vbscore i{font-style:normal;color:var(--grijs);font-weight:400}
.vbtijd{font-size:1.5rem;color:var(--polder)}
body.donker .vbtijd{color:var(--sein)}
.vbgoals{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin-top:.8rem;padding-top:.7rem;border-top:1px solid var(--lijn);font-size:.88rem}
.vbgoals ul{list-style:none;margin:0;padding:0;display:grid;gap:.25rem}
.vbgoals ul.uit{text-align:right}
.vbgoals .ic{width:.95rem;height:.95rem;vertical-align:-.12rem;color:var(--grijs)}
body.anim .vbkaart.goal{animation:goalFlits 1.6s ease-out}
@keyframes goalFlits{0%{box-shadow:0 0 0 0 rgba(255,201,23,.9);transform:scale(1.02)}100%{box-shadow:0 0 0 22px rgba(255,201,23,0);transform:none}}

/* ---------- Eén wedstrijd ---------- */
.vbkaart[data-wedstrijd]{cursor:pointer;position:relative}
.vbkaart[data-wedstrijd]:hover{border-color:var(--polder);box-shadow:0 8px 24px rgba(0,0,0,.12)}
.vbmeer{display:flex;align-items:center;justify-content:flex-end;gap:.2rem;margin-top:.7rem;font-size:.85rem;font-weight:700;color:var(--polder)}
body.donker .vbmeer{color:var(--sein)}
.vbmeer .ic{width:1rem;height:1rem}
.wedstrijd[data-wedstrijd]{cursor:pointer}
.wedstrijd[data-wedstrijd]:hover{outline:2px solid var(--polder)}
.wdkop{background:var(--wit);border:1px solid var(--lijn);border-radius:1.4rem;padding:.9rem 1.4rem .8rem;margin-bottom:.9rem}
.wdkop.live{border:2px solid #D93025}
body.anim .wdkop.goal{animation:goalFlits 1.6s ease-out}
.wdmeta{display:flex;justify-content:space-between;align-items:center;color:var(--grijs);font-weight:700}
.wdstatus{background:var(--dauw);border-radius:.5rem;padding:.15rem .6rem}
.wdmidden{display:grid;grid-template-columns:1fr auto 1fr;align-items:start;gap:1.5rem;margin-top:.2rem}
.wdploeg{display:grid;grid-template-columns:auto 1fr;align-items:center;column-gap:.9rem;text-align:left}
.wdploeg img{width:3.6rem;height:3.6rem;object-fit:contain;grid-row:span 2}
.wdmidden > .wdploeg:last-child{grid-template-columns:1fr auto;text-align:right}
.wdmidden > .wdploeg:last-child img{grid-column:2;grid-row:1 / span 2}
.wdmidden > .wdploeg:last-child b,.wdmidden > .wdploeg:last-child .wdscorers{grid-column:1}
.wdploeg b{font-size:1.35rem;align-self:end}
.wdscorers{list-style:none;margin:0;padding:0;font-size:.92rem;color:var(--grijs);display:grid;gap:.15rem}
.wdscorers .ic{width:.9rem;height:.9rem;vertical-align:-.1rem}
.wdscore{font-size:3.4rem;font-weight:800;font-variant-numeric:tabular-nums;display:flex;align-items:center;gap:.6rem;line-height:1.1}
.wdscore i{font-style:normal;color:var(--grijs);font-weight:400}
.wdplek{text-align:center;color:var(--grijs);margin:.5rem 0 0;display:flex;justify-content:center;align-items:center;gap:.4rem}
.wdplek .ic{width:1.1rem;height:1.1rem}
.wdtabs{justify-content:space-between;margin-bottom:1.1rem}
.kaartje{display:inline-block;width:.65rem;height:.9rem;border-radius:.12rem;vertical-align:-.12rem;box-shadow:0 1px 2px rgba(0,0,0,.3)}
.kaartje.geel{background:#FFD400}.kaartje.rood{background:#E53935}
.kaartje + .kaartje{margin-left:-.25rem;transform:rotate(12deg)}

/* tijdlijn */
.tijdlijnwd{list-style:none;margin:0 auto;padding:.5rem 0;max-width:58rem;position:relative}
.tijdlijnwd::before{content:"";position:absolute;left:50%;top:0;bottom:0;width:3px;margin-left:-1.5px;background:var(--lijn);border-radius:2px}
.tl{position:relative;display:grid;grid-template-columns:1fr 4.2rem 1fr;align-items:center;margin:.45rem 0}
.tlmin{grid-column:2;grid-row:1;justify-self:center;z-index:1;background:var(--wit);border:3px solid var(--lijn);border-radius:999px;min-width:3.6rem;text-align:center;font-weight:800;padding:.2rem .4rem;font-variant-numeric:tabular-nums}
.tl.thuis .tlkaart{grid-column:1;grid-row:1;justify-self:end;flex-direction:row-reverse;text-align:right}
.tl.uit .tlkaart,.tl.midden .tlkaart{grid-column:3;grid-row:1;justify-self:start}
.tlkaart{display:flex;align-items:center;gap:.8rem;background:var(--wit);border:1px solid var(--lijn);border-radius:1rem;padding:.6rem 1rem;max-width:100%}
.tl.goal .tlkaart,.tl.pen .tlkaart,.tl.eigen .tlkaart{border:2px solid #2E9E5B;background:linear-gradient(0deg,rgba(46,158,91,.08),rgba(46,158,91,.08)),var(--wit)}
.tl.goal .tlmin,.tl.pen .tlmin,.tl.eigen .tlmin{border-color:#2E9E5B;color:#1B7F3B}
body.donker .tl.goal .tlmin,body.donker .tl.pen .tlmin{color:#7BD69E}
.tltekst{display:flex;flex-direction:column;line-height:1.3}
.tlsoort{font-size:.8rem;color:var(--grijs);font-weight:700}
.tltekst b{font-size:1.05rem}
.tltekst span:not(.tlsoort){font-size:.9rem;color:var(--grijs)}
.tltekst .erin::before{content:"↑ ";color:#2E9E5B}
.tltekst .eruit::before{content:"↓ ";color:#D93025}
.gbic{width:2.3rem;height:2.3rem;border-radius:50%;display:flex;align-items:center;justify-content:center;flex:none;background:var(--dauw)}
.gbic .ic{width:1.3rem;height:1.3rem}
.gbic.goal,.gbic.pen{background:#2E9E5B;color:#fff}
.gbic.eigen{background:#D93025;color:#fff}
.gbic.kaart .kaartje{width:.85rem;height:1.2rem}
.gbic.wissel{font-weight:800;gap:.05rem}
.gbic.wissel b{color:#2E9E5B}.gbic.wissel i{color:#D93025;font-style:normal}
.tlscheid{text-align:center;margin:1rem 0;position:relative;z-index:1}
.tlscheid span{background:var(--polder);color:var(--opaccent);border-radius:999px;padding:.3rem 1rem;font-weight:800;font-size:.9rem}
body.anim .tl{animation:opkomen .45s var(--zacht) both}

/* opstelling: liggend veld, thuis links en uit rechts */
.opstelling{display:grid;gap:1.2rem}
.voetbalveld{position:relative;background:repeating-linear-gradient(90deg,#2F8F46 0 6.25%,#2A8240 6.25% 12.5%);border-radius:1.2rem;padding:2.8rem 1rem 1rem;border:4px solid #fff;box-shadow:inset 0 0 0 2px rgba(255,255,255,.35),0 12px 30px rgba(0,0,0,.2);width:100%;aspect-ratio:105/52;min-height:24rem;display:flex;flex-direction:row;overflow:hidden}
.voetbalveld::before,.voetbalveld::after{content:"";position:absolute;top:28%;bottom:28%;width:12%;border:2px solid rgba(255,255,255,.55)}
.voetbalveld::before{left:-2px;border-left:0}.voetbalveld::after{right:-2px;border-right:0}
.middenlijn{align-self:stretch;width:2px;background:rgba(255,255,255,.6);position:relative;flex:none;margin-top:-2.8rem;margin-bottom:-1rem}
.middenlijn::after{content:"";position:absolute;left:50%;top:50%;height:24%;aspect-ratio:1;border:2px solid rgba(255,255,255,.55);border-radius:50%;transform:translate(-50%,-50%)}
.veldhelft{flex:1;align-self:stretch;display:flex;flex-direction:row;justify-content:space-around;align-items:stretch;padding:0 .3rem}
.voetbalveld .linie{display:flex;flex-direction:column;justify-content:space-evenly;align-items:center;align-self:stretch;height:auto}
.speler{display:flex;flex-direction:column;align-items:center;gap:.2rem;width:5.6rem;text-align:center;position:relative;z-index:1}
.shirt{position:relative;width:2.7rem;height:2.7rem;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:800;border:2px solid rgba(255,255,255,.85);box-shadow:0 3px 8px rgba(0,0,0,.35)}
.shirt i{position:absolute;font-style:normal;display:flex;align-items:center}
.sp-goal{left:-.6rem;bottom:-.3rem;background:#fff;color:#111;border-radius:999px;padding:.05rem .2rem;font-size:.65rem;font-weight:800}
.sp-goal .ic{width:.75rem;height:.75rem}
.sp-kaart{right:-.35rem;top:-.35rem}
.sp-wissel{left:-.5rem;top:-.4rem;background:#D93025;color:#fff;border-radius:50%;width:1.05rem;height:1.05rem;justify-content:center;font-size:.7rem;font-weight:800}
.spnaamwd{font-size:.8rem;font-weight:700;color:#fff;text-shadow:0 1px 3px rgba(0,0,0,.8);line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.veldnaam{position:absolute;top:.7rem;color:#fff;font-weight:800;font-size:1rem;text-shadow:0 1px 3px rgba(0,0,0,.6);z-index:1}
.veldnaam.links{left:1.2rem}.veldnaam.rechts{right:1.2rem}
.wissels{display:grid;grid-template-columns:1fr 1fr;gap:1rem}
.wissellijst{background:var(--wit);border:1px solid var(--lijn);border-radius:1.1rem;padding:1rem 1.2rem}
.wissellijst h3{margin:0;font-size:1.2rem}.wissellijst h3 span{color:var(--grijs);font-weight:600;font-size:.95rem}
.wdklein{margin:.2rem 0 .5rem;color:var(--grijs);font-size:.88rem;font-weight:700}
.wissellijst ul{list-style:none;margin:0;padding:0;display:grid;gap:.3rem}
.wissellijst li{display:flex;align-items:center;gap:.5rem}
.wissellijst li.erin b{color:#1B7F3B;font-size:.85rem}
body.donker .wissellijst li.erin b{color:#7BD69E}
.wissellijst .ic{width:1rem;height:1rem}
.wnr{min-width:1.8rem;height:1.8rem;border-radius:50%;background:var(--dauw);display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem}
@media (max-width:1100px){.wissels{grid-template-columns:1fr}.speler{width:5rem}}

/* statistieken */
.wdstats{max-width:46rem;margin:0 auto;background:var(--wit);border:1px solid var(--lijn);border-radius:1.2rem;padding:1.2rem 1.5rem;display:grid;gap:1rem}
.wdstatkop{display:flex;justify-content:space-between;font-size:1.1rem}
.statrij{display:grid;grid-template-columns:4rem 1fr 4rem;align-items:center;text-align:center;margin-bottom:.35rem}
.statrij b{font-size:1.15rem;font-variant-numeric:tabular-nums}
.statrij b:first-child{text-align:left}.statrij b:last-child{text-align:right}
.statrij b.meer{color:var(--polder)}
body.donker .statrij b.meer{color:var(--sein)}
.statrij span{color:var(--grijs);font-weight:600}
.statbalk{display:flex;gap:4px;height:.6rem}
.statbalk i{display:block;height:100%;border-radius:.3rem}
.statbalk .t{background:var(--polder)}.statbalk .u{background:#E0A800}
body.anim .statbalk i{animation:balkGroei .8s var(--zacht) both}
@keyframes balkGroei{from{transform:scaleX(0)}}
.statbalk .t{transform-origin:right}.statbalk .u{transform-origin:left}
.wdscorers{align-self:start}

/* ======================================================================
   Schaken en dammen
   ====================================================================== */
.bordwrap{--bord:40rem}
.schaakbord,.dambord{display:grid;width:var(--bord);height:var(--bord);border-radius:.6rem;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.45);border:8px solid #5B3A22}
.schaakbord{grid-template-columns:repeat(8,1fr);grid-template-rows:repeat(8,1fr)}
.dambord{grid-template-columns:repeat(10,1fr);grid-template-rows:repeat(10,1fr)}
.schaakbord.bezig,.dambord.bezig{cursor:progress}
.veld{position:relative;border:0!important;border-radius:0!important;padding:0;margin:0;min-height:0;min-width:0;box-shadow:none;display:flex;align-items:center;justify-content:center;cursor:pointer;font:inherit}
span.veld{cursor:default}
.veld.licht{background:#EED9B6}
.veld.donker{background:#A97A50}
.dambord .veld.donker{background:#7A5232}
.veld:focus-visible{outline:4px solid #1E88E5;outline-offset:-4px;z-index:2}
.veld.vorige{box-shadow:inset 0 0 0 999px rgba(255,214,0,.35)}
.veld.gekozen{box-shadow:inset 0 0 0 999px rgba(30,136,229,.45)}
.veld.hint{box-shadow:inset 0 0 0 999px rgba(46,158,91,.55)}
.veld.schaak{box-shadow:inset 0 0 0 999px rgba(217,48,37,.55)}
.veld.doel::after{content:"";position:absolute;width:30%;height:30%;border-radius:50%;background:rgba(20,30,40,.4)}
.veld.doel.slaan::after{width:86%;height:86%;background:transparent;border:5px solid rgba(20,30,40,.45)}
.dambord .veld.doel::after{background:rgba(255,214,0,.85);box-shadow:0 0 0 3px rgba(0,0,0,.25)}
.coord{position:absolute;font-size:.72rem;font-weight:800;opacity:.75;pointer-events:none}
.coord.rij{left:.25rem;top:.15rem}.coord.lijn{right:.3rem;bottom:.1rem}
.veld.licht .coord{color:#8A5D38}.veld.donker .coord{color:#F3E2C7}
.stuk{font-size:calc(var(--bord) / 8 * .78);line-height:1;pointer-events:none;font-family:"Segoe UI Symbol","DejaVu Sans","Arial Unicode MS",sans-serif;user-select:none}
.stuk.wit{color:#FFFDF7;-webkit-text-stroke:1.6px #2A1E14;text-shadow:0 2px 3px rgba(0,0,0,.35)}
.stuk.zwart{color:#1E1A17;-webkit-text-stroke:1px #000;text-shadow:0 2px 3px rgba(0,0,0,.35)}
body.anim .veld.vorige .stuk,body.anim .veld.vorige .schijf{animation:pop .35s var(--veer)}
.dmnr{position:absolute;left:.2rem;top:.1rem;font-size:.6rem;color:rgba(255,255,255,.45);pointer-events:none}
.schijf{width:80%;height:80%;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:calc(var(--bord) / 10 * .42);pointer-events:none;
  box-shadow:0 3px 0 rgba(0,0,0,.35),inset 0 -4px 0 rgba(0,0,0,.18),inset 0 0 0 4px rgba(255,255,255,.08)}
.schijf.wit{background:radial-gradient(circle at 35% 30%,#FFFFFF,#E8E0D2);color:#B8860B;border:2px solid #CDBFA8}
.schijf.zwart{background:radial-gradient(circle at 35% 30%,#4A4440,#1B1714);color:#FFC917;border:2px solid #000}
.veld.moet .schijf{outline:4px solid #E53935;outline-offset:2px}
.veld.weggeslagen::after{content:"";position:absolute;width:60%;height:60%;border-radius:50%;border:3px dashed rgba(255,255,255,.55)}
body.anim .veld.weggeslagen::after{animation:inZacht .6s ease-out}

.spelstatus{font-size:1.3rem;font-weight:800;padding:.8rem 1rem;border-radius:.9rem;background:var(--dauw);display:flex;align-items:center;gap:.4rem;min-height:3.6rem}
.spelstatus.schaak{background:#FDECEA;color:#B3261E}
.spelstatus.gewonnen{background:#E3F4EA;color:#1B7F3B}
.spelstatus.verloren{background:#FDECEA;color:#B3261E}
.spelstatus.denkt{color:var(--grijs)}
body.donker .spelstatus.schaak,body.donker .spelstatus.verloren{background:#3A1F1E;color:#FFB4AB}
body.donker .spelstatus.gewonnen{background:#1E3527;color:#A8E6BC}
.zettenlijst{margin:0;padding-left:1.6rem;columns:2;font-variant-numeric:tabular-nums;color:var(--grijs);font-size:.95rem}
.regels{margin:0;padding-left:1.2rem;display:grid;gap:.5rem;line-height:1.5}

/* ---------- Menu voor een spel ---------- */
.spelmenu{max-width:62rem;margin:0 auto;display:grid;gap:1.4rem}
.smkop{display:flex;gap:1.2rem;align-items:center;background:var(--wit);border:1px solid var(--lijn);border-radius:1.4rem;padding:1.4rem 1.6rem}
.smkop h2{margin:0;font-size:1.8rem}.smkop p{margin:.3rem 0 0;color:var(--grijs)}
.smicoon{width:4rem;height:4rem;border-radius:1.1rem;background:var(--c);color:#fff;display:flex;align-items:center;justify-content:center;flex:none}
.smicoon .ic{width:2.2rem;height:2.2rem}
.smgroep h3{margin:0 0 .3rem;font-size:1.2rem}.smgroep p{margin:0 0 .7rem;color:var(--grijs);font-size:.95rem}
.smopties{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));gap:.8rem}
.smoptie{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.25rem;min-height:5.6rem;padding:.9rem .7rem;border:3px solid var(--lijn);border-radius:1.1rem;background:var(--wit);color:var(--inkt);cursor:pointer;font-size:1rem;text-align:center}
.smoptie b{font-size:1.15rem}.smoptie span{color:var(--grijs);font-size:.85rem}
.smoptie:hover{border-color:var(--polder)}
.smoptie[aria-pressed="true"]{border-color:var(--polder);background:var(--polderlicht);box-shadow:0 0 0 3px var(--polderlicht)}
body.anim .smoptie[aria-pressed="true"]{animation:pilPop .3s var(--veer)}
.smstuk{font-size:2.2rem;line-height:1;--bord:20rem}
.smschijf{width:2.2rem;height:2.2rem;flex:none}
.smdobbel .ic{width:2.1rem;height:2.1rem;color:var(--polder)}
.smstart{display:flex;justify-content:flex-end;gap:1rem;flex-wrap:wrap;padding-top:.4rem}
.smbegin{min-width:14rem;font-size:1.3rem!important;min-height:4rem}

/* ---------- Het spel over het hele scherm ---------- */
#spelvol{position:fixed;inset:0;z-index:45;background:radial-gradient(ellipse at center,#24303F 0%,#141A22 75%);color:#F2F3F5;display:flex}
body.anim #spelvol{animation:inFade .4s var(--zacht)}
body.spelvol-aan #toast{z-index:56}
body.spelvol-aan #spraakbalk,body.spelvol-aan #naarboven{display:none!important}
.spvol-binnen{flex:1;display:grid;grid-template-columns:minmax(14rem,18rem) auto minmax(19rem,25rem);gap:2rem;align-items:center;justify-content:center;padding:1.5rem}
.spvol-links,.spvol-rechts{align-self:stretch;display:flex;flex-direction:column;gap:1rem;padding:.5rem 0}
.spvol-titel{display:flex;align-items:center;gap:.8rem;font-size:1.5rem}
.spvol-titel .smicoon{width:3rem;height:3rem;border-radius:.8rem}.spvol-titel .smicoon .ic{width:1.7rem;height:1.7rem}
#spelvol .spelstatus{background:rgba(255,255,255,.08);color:#fff;font-size:1.35rem}
#spelvol .spelstatus.jij{background:rgba(255,201,23,.16);color:#FFD54A}
#spelvol .spelstatus.schaak,#spelvol .spelstatus.verloren{background:rgba(217,48,37,.25);color:#FFB4AB}
#spelvol .spelstatus.gewonnen{background:rgba(46,158,91,.25);color:#A8E6BC}
.spvol-knoppen{display:flex;flex-direction:column;gap:.7rem}
#spelvol .knop{background:rgba(255,255,255,.08);color:#fff;border-color:rgba(255,255,255,.25);justify-content:center}
#spelvol .knop:hover:not(:disabled){background:rgba(255,255,255,.16)}
#spelvol .knop.hoofd{background:#FFC917;color:#17212F;border-color:#FFC917}
#spelvol .knop:disabled{opacity:.4}
#spelvol .zettenlijst{flex:1;overflow:auto;color:rgba(255,255,255,.6);margin:0}
.spstop{margin-top:auto}
.spvol-bord{display:flex;align-items:center;justify-content:center}
.spvol-ruimte{flex:1}
.spelspeler{display:grid;grid-template-columns:auto 1fr;grid-template-rows:auto auto;gap:.5rem 1rem;align-items:center;background:rgba(255,255,255,.06);border:2px solid rgba(255,255,255,.12);border-radius:1.2rem;padding:1rem 1.2rem;transition:border-color .3s,background-color .3s}
.spelspeler.actief{border-color:#FFC917;background:rgba(255,201,23,.1)}
.spkleur{width:2.4rem;height:2.4rem;border-radius:50%;border:3px solid rgba(255,255,255,.4)}
.spkleur.wit{background:#FFFDF7}.spkleur.zwart{background:#1E1A17}
.spnaam b{display:block;font-size:1.25rem}.spnaam span{color:rgba(255,255,255,.6);font-size:.9rem}
.kltijd{grid-column:1 / -1;font-size:3.2rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:.02em;text-align:center;background:#0B0F14;border-radius:.8rem;padding:.2rem 0}
.spelspeler.actief .kltijd{color:#FFD54A}
.spelspeler.weinig .kltijd{color:#FF6B5E}
body.anim .spelspeler.weinig.actief .kltijd{animation:puls 1s ease-in-out infinite}
.spdenkt{grid-column:1 / -1;display:flex;align-items:center;gap:.3rem;color:#FFD54A;font-weight:700}
.spdenkt[hidden]{display:none}
.spdenkt .laadstip i{background:#FFD54A}
@media (max-width:1250px){.spvol-binnen{grid-template-columns:minmax(12rem,15rem) auto minmax(16rem,19rem);gap:1rem}.kltijd{font-size:2.4rem}}
.smoptie .smstuk{font-size:2.8rem!important;line-height:1;margin-bottom:.1rem}

/* ---------- Wat de computer denkt ---------- */
.spchatwrap{flex:1;min-height:0;display:flex;flex-direction:column;background:rgba(0,0,0,.22);border:1px solid rgba(255,255,255,.1);border-radius:1.1rem;overflow:hidden}
.spchatkop{display:flex;align-items:center;gap:.5rem;padding:.7rem 1rem;font-weight:700;color:rgba(255,255,255,.75);border-bottom:1px solid rgba(255,255,255,.08);font-size:.95rem}
.spchatkop .ic{width:1.15rem;height:1.15rem}
.spchat{flex:1;overflow-y:auto;padding:.9rem;display:flex;flex-direction:column;gap:.55rem;scroll-behavior:smooth}
.cb{max-width:92%;padding:.6rem .85rem;border-radius:1rem;line-height:1.4;font-size:1.02rem}
.cb.c{align-self:flex-start;background:rgba(255,255,255,.11);color:#fff;border-bottom-left-radius:.3rem}
.cb.c.denk{background:transparent;border:1.5px dashed rgba(255,255,255,.25);color:rgba(255,255,255,.72);font-style:italic}
.cb.c.tip{background:rgba(46,158,91,.28);color:#C8F0D6}
.cb.u{align-self:flex-end;background:rgba(255,201,23,.16);color:#FFE08A;font-size:.92rem;border-bottom-right-radius:.3rem}
.cb.typt{padding:.7rem .9rem}
.cb.typt .laadstip i{background:#fff}
body.anim .cb{animation:cbIn .35s var(--veer)}
@keyframes cbIn{from{opacity:0;transform:translateY(8px) scale(.96)}to{opacity:1;transform:none}}
.spvol-rechts{min-height:0}
.spchat.stil .cb{animation:none!important}
.cb.c.opening{background:rgba(94,53,177,.35);color:#E6DCFF;border-left:4px solid #B39DDB}
.cb.c.advies{background:rgba(255,201,23,.2);color:#FFE08A;border-left:4px solid #FFC917}
.spreeks{font-weight:700;color:var(--polder)}
body.donker .spreeks{color:var(--sein)}
.spadvies{margin:1rem 0 .2rem;padding:1rem 1.1rem;border-radius:1rem;background:var(--polderlicht);border:2px solid var(--polder)}
.spadvies p{margin:0 0 .8rem;font-weight:600}
.spadvies.rustiger{background:var(--dauw);border-color:var(--lijn)}
.spadvies .rij{flex-wrap:wrap;gap:.6rem}
.smstats{margin:0;color:var(--grijs);font-weight:600;display:flex;align-items:center;gap:.5rem;min-height:1.5rem}
.smstats .ic{color:#E0A800}

/* ---------- Leren schaken: knop in het menu ---------- */
.smtraining{display:flex;align-items:center;gap:1.1rem;text-align:left;background:var(--wit);border:2px solid #2E7D32;border-radius:1.3rem;padding:1.1rem 1.3rem;cursor:pointer;color:var(--inkt)}
.smtraining:hover{background:rgba(46,125,50,.08)}
.smtraining b{display:block;font-size:1.25rem}.smtraining span span{color:var(--grijs)}
.smtraining > .ic{margin-left:auto;flex:none;color:#2E7D32}

/* ---------- Partij terugkijken ---------- */
.spvol-binnen.review .spvol-links{max-height:calc(100vh - 3rem)}
.anlaad{grid-column:1 / -1;align-self:center;justify-self:center;text-align:center;display:flex;flex-direction:column;align-items:center;gap:.6rem;width:min(32rem,90vw)}
.anlaad .smicoon{--c:#37474F;width:4.5rem;height:4.5rem}
.anlaad h2{margin:.4rem 0 0}.anlaad p{margin:0;color:rgba(255,255,255,.7)}
.anbalk{width:100%;height:.7rem;border-radius:.35rem;background:rgba(127,127,127,.25);overflow:hidden}
.anbalk i{display:block;height:100%;width:0;background:#FFC917;border-radius:.35rem;transition:width .25s}
.ansomrij{display:grid;grid-template-columns:1fr 1fr;gap:.6rem}
.ansom{background:rgba(255,255,255,.06);border-radius:1rem;padding:.7rem .8rem;display:flex;flex-direction:column}
.ansom b{font-size:1rem}.annauw{font-size:2rem;font-weight:800;color:#FFD54A;line-height:1.1}.ansub{color:rgba(255,255,255,.55);font-size:.8rem}
.ansom ul{list-style:none;margin:.4rem 0 0;padding:0;font-size:.82rem;display:grid;gap:.15rem}
.ansom li i{font-style:normal;font-weight:800;display:inline-block;min-width:1.5rem}
.anzetten{list-style:none;margin:0;padding:0;overflow-y:auto;flex:1;min-height:0;display:grid;gap:.2rem;align-content:start}
.anzetten li{display:grid;grid-template-columns:2rem 1fr 1fr;gap:.3rem;align-items:center}
.annr{color:rgba(255,255,255,.5);font-size:.85rem}
.anzet{display:flex;align-items:center;gap:.35rem;background:transparent;border:0;border-radius:.5rem;color:#fff;cursor:pointer;padding:.3rem .45rem;font:inherit;font-size:.92rem;text-align:left}
.anzet:hover{background:rgba(255,255,255,.08)}
.anzet.nu{background:rgba(255,201,23,.22);outline:2px solid #FFC917}
.anzet i{font-style:normal;font-weight:800;min-width:1.3rem;font-size:.8rem}
.beste i,.anlabel.beste i,.anmerk.beste{color:#7BD69E}
.uitstekend i,.anmerk.uitstekend{color:#4FC3F7}
.goed i,.anmerk.goed{color:#A5D6A7}
.boek i,.anmerk.boek{color:#BCAAA4}
.onnauwkeurig i,.anmerk.onnauwkeurig{color:#FFD54A}
.fout i,.anmerk.fout{color:#FFA726}
.gemist i,.anmerk.gemist{color:#F48FB1}
.blunder i,.anmerk.blunder{color:#FF5252}
.anlabel{display:inline-flex;align-items:center;gap:.5rem;font-size:1.35rem;font-weight:800;padding:.35rem .9rem;border-radius:.8rem;background:rgba(255,255,255,.08);align-self:flex-start}
.anlabel i{font-style:normal}
.anlabel.blunder{background:rgba(255,82,82,.2);color:#FF8A80}.anlabel.fout{background:rgba(255,167,38,.2);color:#FFCC80}
.anlabel.onnauwkeurig{background:rgba(255,213,74,.15);color:#FFE082}.anlabel.gemist{background:rgba(244,143,177,.2);color:#F8BBD0}
.anlabel.beste,.anlabel.uitstekend,.anlabel.goed{background:rgba(46,158,91,.22);color:#A8E6BC}
.anuitleg{background:rgba(0,0,0,.25);border:1px solid rgba(255,255,255,.1);border-radius:1.1rem;padding:1rem 1.1rem;display:flex;flex-direction:column;gap:.6rem}
.anwie{margin:0;color:rgba(255,255,255,.6);font-weight:700}
.anwat{margin:0;font-size:1.08rem;line-height:1.5}
.anbeter{margin:0;font-size:1.05rem;line-height:1.5;background:rgba(46,158,91,.18);border-left:4px solid #2E9E5B;padding:.6rem .8rem;border-radius:.6rem;color:#C8F0D6}
.anbeter .ic{width:1.1rem;height:1.1rem;vertical-align:-.18rem}
.anstand p{margin:0 0 .4rem;font-weight:700}
.anevbalk{height:1rem;border-radius:.5rem;background:#1E1A17;overflow:hidden;border:2px solid rgba(255,255,255,.3)}
.anevbalk i{display:block;height:100%;background:#FFFDF7;transition:width .4s var(--zacht)}
.anevlabels{display:flex;justify-content:space-between;font-size:.8rem;color:rgba(255,255,255,.55);margin-top:.2rem}
.annav{display:grid;grid-template-columns:repeat(4,1fr);gap:.5rem}
.annav .knop{min-height:3.4rem;font-size:1.3rem}
.schaakbord.review,.dambord.review{position:relative}
.schaakbord.review .veld,.dambord.review .veld{cursor:default;position:relative}
.dambord.review .anmerk{font-size:calc(var(--bord) / 10 * .26)}
.veld.vorige.blunder,.veld.vorige.fout{box-shadow:inset 0 0 0 999px rgba(255,82,82,.38)}
.veld.vorige.onnauwkeurig,.veld.vorige.gemist{box-shadow:inset 0 0 0 999px rgba(255,193,7,.4)}
.veld.vorige.beste,.veld.vorige.uitstekend,.veld.vorige.goed{box-shadow:inset 0 0 0 999px rgba(46,158,91,.38)}
.anmerk{position:absolute;right:4%;top:4%;background:#14171C;border-radius:999px;min-width:1.6em;height:1.6em;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:calc(var(--bord) / 8 * .22);box-shadow:0 2px 6px rgba(0,0,0,.5);padding:0 .25em}
.skpijl{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3}

/* ---------- Leren schaken ---------- */
.lesvoortgang{max-width:40rem;display:grid;gap:.5rem;margin-bottom:.5rem}
.lesvoortgang .anbalk{background:var(--lijn)}
.lessen{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:1rem}
.les{display:flex;align-items:center;gap:1rem;text-align:left;background:var(--wit);border:2px solid var(--lijn);border-radius:1.2rem;padding:1rem 1.1rem;cursor:pointer;color:var(--inkt);position:relative}
.les:hover{border-color:var(--polder)}
.les.klaar{border-color:#2E9E5B}
.lesstuk{width:3.4rem;height:3.4rem;border-radius:.9rem;background:#EED9B6;color:#2A1E14;display:flex;align-items:center;justify-content:center;font-size:2.3rem;flex:none;font-family:"Segoe UI Symbol","DejaVu Sans",sans-serif}
.lestekst b{display:block;font-size:1.12rem}.lestekst span{color:var(--grijs);font-size:.9rem}
.lesvink{margin-left:auto;width:2rem;height:2rem;border-radius:50%;background:#2E9E5B;color:#fff;display:flex;align-items:center;justify-content:center;flex:none}
.lesvink .ic{width:1.2rem;height:1.2rem}
.lesicoon{--c:#EED9B6!important;background:#EED9B6!important;color:#2A1E14!important;font-size:2rem;font-family:"Segoe UI Symbol","DejaVu Sans",sans-serif}
.lesuitleg{font-size:1.12rem;line-height:1.55;margin:0;color:rgba(255,255,255,.9)}
.lestaken{display:flex;gap:.4rem}
.lestaken span{flex:1;height:.55rem;border-radius:.3rem;background:rgba(255,255,255,.15)}
.lestaken span.nu{background:rgba(255,201,23,.5)}.lestaken span.af{background:#2E9E5B}
.lesteller{margin:0;color:rgba(255,255,255,.6);font-weight:700}
.lesopdracht{background:rgba(255,201,23,.12);border:2px solid rgba(255,201,23,.5);border-radius:1.2rem;padding:1.2rem 1.3rem;display:flex;gap:.8rem;align-items:flex-start}
.lesopdracht p{margin:0;font-size:1.3rem;line-height:1.45;font-weight:700}
.lesopdracht.goed{background:rgba(46,158,91,.2);border-color:#2E9E5B}
.lesopdracht.fout{background:rgba(255,82,82,.15);border-color:rgba(255,82,82,.6)}
.lesopdracht.tip{background:rgba(79,195,247,.15);border-color:rgba(79,195,247,.6)}
.lesgoed{width:2.4rem;height:2.4rem;border-radius:50%;background:#2E9E5B;display:flex;align-items:center;justify-content:center;flex:none}
body.anim .lesopdracht.goed .lesgoed{animation:pop .5s var(--veer)}
body.anim .lesopdracht.fout{animation:schud .45s ease-in-out}
.lesster{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:calc(var(--bord) / 8 * .6);color:#FFC917;text-shadow:0 2px 6px rgba(0,0,0,.4);pointer-events:none}
body.anim .lesster{animation:zweef 2.2s ease-in-out infinite}

/* Meespeel-lessen */
.lesteksten{display:flex;flex-direction:column;gap:.75rem;min-width:0}
.lesteksten p:not(:last-child){font-weight:500;font-size:1.12rem;opacity:.85}
.lesgespeeld{background:rgba(255,255,255,.06);border-radius:1rem;padding:.8rem 1rem;margin-top:.9rem}
.lesgespeeld span{display:block;font-size:.85rem;font-weight:700;color:rgba(255,255,255,.55);margin-bottom:.3rem}
.lesgespeeld p{margin:0;font-size:1.05rem;line-height:1.7;word-spacing:.15rem}
.lesgespeeld b{color:rgba(255,255,255,.55);font-weight:700}
.lesgespeeld i{font-style:normal;white-space:nowrap}
.lesgesch{background:rgba(255,255,255,.06);border-left:4px solid #C9A227;border-radius:.4rem 1rem 1rem .4rem;padding:.85rem 1rem}
.lesgesch span{display:flex;align-items:center;gap:.45rem;font-size:.92rem;font-weight:700;color:#E2C56A;margin-bottom:.35rem}
.lesgesch span svg{width:1.15rem;height:1.15rem}
.lesgesch p{margin:0;font-size:1.05rem;line-height:1.55;color:rgba(255,255,255,.85)}
.lesteksten p.lesweet{display:flex;gap:.6rem;align-items:flex-start;background:rgba(201,162,39,.14);border-radius:.8rem;padding:.7rem .85rem;font-size:1.08rem;font-weight:500;opacity:1;line-height:1.5}
.lesweet svg{flex:none;width:1.35rem;height:1.35rem;margin-top:.1rem;color:#E2C56A}
.lesweet b{color:#E2C56A}
/* Lesscherm: tekstvakken scrollen zelf, knoppen blijven altijd zichtbaar */
.spvol-binnen.lesmodus .spvol-links,.spvol-binnen.lesmodus .spvol-rechts{max-height:calc(100vh - 3rem);min-height:0}
.spvol-binnen.lesmodus .spvol-links>*,.spvol-binnen.lesmodus .spvol-rechts>*{flex-shrink:0}
.spvol-binnen.lesmodus .lesgesch,.spvol-binnen.lesmodus .lesopdracht{flex:0 1 auto;min-height:5rem;overflow-y:auto;scroll-behavior:smooth}
@media (max-height:850px){
  .lesuitleg{font-size:1rem;line-height:1.45}
  .lesgesch p{font-size:.95rem}
  .lesopdracht p{font-size:1.12rem}
  .lesteksten p:not(:last-child),.lesteksten p.lesweet{font-size:.98rem}
  .lesgespeeld{display:none}
  .spvol-binnen.lesmodus .spvol-titel b{font-size:1.25rem}
}
/* Damlessen en puzzel van de dag */
.lesschijf{display:inline-block;width:1.9rem;height:1.9rem;position:relative}
.lesicoon .lesschijf{width:2.1rem;height:2.1rem}
.dambord .lesster{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:calc(var(--bord) / 10 * .55);color:#FFD54A;pointer-events:none;z-index:2}
.dambord .veld{position:relative}
.lesdagrij{margin-bottom:.5rem}
.les.dagpuzzel{border:2px solid #E2C56A;background:linear-gradient(135deg, rgba(226,197,106,.18), transparent)}
.les.dagpuzzel .lesstuk{color:#B8860B}
/* ===================== Patience ===================== */
.patience{--kw:110px;--kh:calc(var(--kw) * 1.42);--sprong:calc(var(--kw) * .34);--dichtsprong:calc(var(--kw) * .13)}
.ptvol{position:absolute;inset:0;display:flex;flex-direction:column;padding:1rem 1.5rem;overflow:auto;background:radial-gradient(ellipse at top, #2F7D4F, #1A4F31)}
.ptvol .ptbalk{color:#fff}
.pttitel{display:inline-flex;align-items:center;gap:.5rem;font-size:1.4rem;margin-right:.5rem}.pttitel svg{width:1.6rem;height:1.6rem}
.ptvol .ptinfo{background:rgba(0,0,0,.25);color:#fff;box-shadow:none}
.ptvol .pttafel{background:none;box-shadow:none;padding:0;flex:1;width:calc(var(--kw) * 7 + 6 * 14px);margin:0 auto;max-width:100%}
.ptvol .ptboven,.ptvol .ptkolommen{gap:14px}
.ptuitleg{list-style:none;padding:0;margin:0 0 1.2rem;display:grid;gap:.6rem;font-size:1.15rem}.ptuitleg li{display:flex;gap:.6rem;align-items:center}.ptuitleg svg{width:1.3rem;height:1.3rem;color:#2E9E5B;flex:none}
.ptbalk{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin-bottom:1rem}
.ptinfo{display:inline-flex;align-items:center;gap:.4rem;font-size:1.15rem;background:var(--kaart, #fff);border-radius:999px;padding:.45rem .9rem;box-shadow:0 1px 3px rgba(0,0,0,.12)}
.ptinfo svg{width:1.2rem;height:1.2rem}
.ptruimte{flex:1}
.pttafel{background:radial-gradient(ellipse at top, #2F7D4F, #1E5A37);border-radius:1.4rem;padding:calc(var(--kw) * .16);box-shadow:inset 0 2px 18px rgba(0,0,0,.35)}
.ptboven,.ptkolommen{display:grid;grid-template-columns:repeat(7, var(--kw));justify-content:space-between;gap:.5rem}
.ptboven{margin-bottom:calc(var(--kw) * .22)}
.ptkolommen{align-items:start;min-height:calc(var(--kh) * 2.6)}
.ptplek{width:var(--kw);height:var(--kh);border-radius:calc(var(--kw) * .09);border:2px dashed rgba(255,255,255,.28);position:relative;display:flex;align-items:center;justify-content:center;padding:0;background:none}
.ptpot{cursor:pointer}
.ptleeg{color:rgba(255,255,255,.35);font-size:calc(var(--kw) * .34);font-weight:800}
.ptleeg svg{width:calc(var(--kw) * .4);height:calc(var(--kw) * .4)}
.pttel{position:absolute;bottom:-.2rem;right:-.2rem;background:#14171C;color:#fff;border-radius:999px;font-size:.85rem;font-weight:700;padding:.1rem .45rem}
.ptkolom{position:relative;width:var(--kw);height:calc(var(--kh) + (var(--n) - 1) * var(--sprong));min-height:var(--kh);border-radius:calc(var(--kw) * .09)}
.ptkolom:empty,.ptkolom:has(.ptleeg){border:2px dashed rgba(255,255,255,.28);display:flex;align-items:center;justify-content:center}
.ptlaag{position:absolute;left:0;top:calc(var(--dicht) * var(--dichtsprong) + (var(--i) - var(--dicht)) * var(--sprong))}
.ptkaart{width:var(--kw);height:var(--kh);border-radius:calc(var(--kw) * .09);background:#FFFDF8;border:1px solid rgba(0,0,0,.25);box-shadow:0 2px 5px rgba(0,0,0,.3);position:relative;padding:0;font:inherit;cursor:pointer;display:block;text-align:left}
.ptkaart.dicht{cursor:default;background:repeating-linear-gradient(45deg,#1F4E8C 0 6px,#28609F 6px 12px);border:calc(var(--kw) * .05) solid #FFFDF8}
.ptkaart.rood{color:#C62828}.ptkaart.zwart{color:#1B1B1B}
.pthoek{position:absolute;left:calc(var(--kw) * .07);top:calc(var(--kw) * .03);display:flex;align-items:baseline;gap:.15em;line-height:1;font-size:calc(var(--kw) * .27)}
.pthoek b{font-weight:800}.pthoek i{font-style:normal}
.ptmidden{position:absolute;inset:28% 0 0 0;display:flex;align-items:center;justify-content:center;gap:.05em;font-size:calc(var(--kw) * .5);line-height:1}
.ptmidden b{font-size:.8em}
.ptkaart:hover{filter:brightness(.97)}
.ptkaart:focus-visible{outline:4px solid #FFC917;outline-offset:2px}
.ptkaart.pttip,.pttipdoel{box-shadow:0 0 0 5px #FFC917,0 2px 5px rgba(0,0,0,.3)}
.ptplek.pttipdoel,.ptkolom.pttipdoel{border-color:#FFC917}
.pthulp{display:flex;gap:.5rem;align-items:center;color:var(--zacht, #555);font-size:1.05rem;margin-top:1rem}
.pthulp svg{flex:none;width:1.3rem;height:1.3rem}
body.anim .ptfeest .ptbasis .ptkaart{animation:pop .6s var(--veer) infinite alternate}
@media (max-width:760px){.ptboven,.ptkolommen{gap:.25rem}}
.ansom li{display:flex;align-items:baseline;gap:.35rem}.ansom li .antal{margin-left:auto;padding-left:.4rem}

</style>
</head>
<body class="__BODYKLASSE__">
<div id="laadlijn" aria-hidden="true"><i></i></div>
<div id="app">
  <div id="bovenkant">
  <header id="topbalk">
    <button class="balkknop" id="menuknop" type="button" aria-label="Menu openen">__IC_menu__<span>Menu</span></button>
    <button class="merk" type="button" data-ga="home" aria-label="Nieuws voor Iedereen, naar de voorpagina"><svg class="logoicoon" aria-hidden="true" viewBox="0 0 512 512"><rect width="512" height="512" rx="116" fill="#FFC917"/><g transform="translate(-26 6)"><path d="M104 408V172h66l90 148V172h60v236h-66L164 260v148z" fill="#17212F"/><g fill="none" stroke="#17212F" stroke-width="30" stroke-linecap="round"><path d="M352 150a54 54 0 0 1 54 54"/><path d="M352 90a114 114 0 0 1 114 114"/></g></g></svg><span class="merktekst"><b>Nieuws</b><span>voor Iedereen</span></span></button>
    <span class="topklok" id="topklok"></span>
    <button class="weerchip" id="weerknop" type="button"></button>
    <button class="balkknop" type="button" data-ga="zoeken" title="Zoeken in oud nieuws">__IC_zoek__<span>Zoeken</span></button>
    <button class="balkknop" type="button" data-ga="instellingen" title="Instellingen">__IC_instellingen__<span>Instellingen</span></button>
  </header>
  <div id="pilrij">
    <button class="pilpijl" id="pilLinks" type="button" aria-label="Naar links" hidden>__IC_vorig__</button>
    <nav id="pillen" aria-label="Onderwerpen"></nav>
    <button class="pilpijl" id="pilRechts" type="button" aria-label="Naar rechts" hidden>__IC_verder__</button>
  </div>
  <div id="tickerbalk" hidden><span class="tk-label"><i aria-hidden="true"></i>Net binnen</span><button type="button" class="tk-titel" id="tktitel"></button><span class="tk-tijd" id="tktijd"></span></div>
  <div id="offlinebalk" role="status" hidden></div>
  </div>
  <main id="hoofd">
    <header id="kopbalk"><div class="kopbinnen"><div id="koplinks"></div><div class="kopruimte"><h1 id="titel"></h1><p id="sub"></p></div><div id="acties"></div></div></header>
    <div id="inhoud"></div>
  </main>
  <nav id="onderbalk" aria-label="Snel naar"></nav>
</div>
<div id="opstart" aria-hidden="true"><div class="opstartbinnen"><svg class="logoicoon" aria-hidden="true" viewBox="0 0 512 512"><rect width="512" height="512" rx="116" fill="#FFC917"/><g transform="translate(-26 6)"><path d="M104 408V172h66l90 148V172h60v236h-66L164 260v148z" fill="#17212F"/><g fill="none" stroke="#17212F" stroke-width="30" stroke-linecap="round"><path d="M352 150a54 54 0 0 1 54 54"/><path d="M352 90a114 114 0 0 1 114 114"/></g></g></svg><b>Nieuws voor Iedereen</b><span>Het nieuws wordt klaargezet…</span><div class="opstartlaad"><i></i></div></div></div>
<div id="ladescherm" hidden></div>
<aside id="lade" aria-label="Menu" aria-hidden="true">
  <div class="ladekop">
    <div><div class="groet" id="groet"></div><div class="klok" id="klok"></div><div class="datum" id="datum"></div></div>
    <button class="balkknop" id="ladedicht" type="button" aria-label="Menu sluiten">__IC_kruis__</button>
  </div>
  <div id="menu"></div>
  <div class="ladeweergave" role="group" aria-label="Letters en weergave">
    <button id="kleiner" type="button" title="Letters kleiner">A−</button>
    <button id="groter" type="button" title="Letters groter">A+</button>
    <button id="contrastknop" type="button" title="Gele letters op zwart">__IC_contrast__ Contrast</button>
  </div>
  <button class="navknop" type="button" id="volledigknop"></button>
  <button class="navknop" type="button" data-ga="instellingen">__IC_instellingen__Instellingen</button>
  <button class="navknop" type="button" data-ga="hulp">__IC_hulp__Hulp</button>
  <button class="navknop afsluitknop" type="button" id="afsluitknop">__IC_aanuit__Afsluiten</button>
</aside>
<div id="spraakbalk" hidden></div>
<div id="toast" role="status" aria-live="polite"></div>
<button class="knop hoofd" id="naarboven" type="button" hidden>__IC_boven__ Naar boven</button>

<script>
"use strict";
const LOGO = `<svg class="logoicoon" aria-hidden="true" viewBox="0 0 512 512"><rect width="512" height="512" rx="116" fill="#FFC917"/><g transform="translate(-26 6)"><path d="M104 408V172h66l90 148V172h60v236h-66L164 260v148z" fill="#17212F"/><g fill="none" stroke="#17212F" stroke-width="30" stroke-linecap="round"><path d="M352 150a54 54 0 0 1 54 54"/><path d="M352 90a114 114 0 0 1 114 114"/></g></g></svg>`;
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

const TOKEN = "__TOKEN__";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const DAGEN = ["zondag","maandag","dinsdag","woensdag","donderdag","vrijdag","zaterdag"];
const MAANDEN = ["januari","februari","maart","april","mei","juni","juli","augustus","september","oktober","november","december"];
const S = {start:null, view:{soort:"leeg"}, lijsten:{}, vorige:null, spraak:null, versie:-1};
["#topbalk", "#pilrij", "#lade", "#naarboven"].forEach(s => { const el = $(s); el.innerHTML = el.innerHTML.replace(/__IC_([a-z]+)__/g, (_, n) => ic(n)); });

async function api(pad, data){
  const opt = {headers:{"X-Token":TOKEN}};
  if (data !== undefined){ opt.method = "POST"; opt.body = JSON.stringify(data); opt.headers["Content-Type"] = "application/json"; }
  const telt = typeof laadStart === "function" && laadStart(pad);
  try {
    const r = await fetch(pad, opt);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.fout || ("Fout " + r.status));
    return j;
  } finally { if (telt) laadStop(); }
}

/* Fouten in het scherm komen in het logboek */
let jsFouten = 0;
window.addEventListener("error", e => { if (jsFouten++ < 20) api("/api/jsfout", {bericht: e.message, bron: e.filename, regel: e.lineno}).catch(() => {}); });
window.addEventListener("unhandledrejection", e => { if (jsFouten++ < 20) api("/api/jsfout", {bericht: String((e.reason && e.reason.message) || e.reason), bron: "promise", regel: 0}).catch(() => {}); });

/* ---------------- Hulpjes ---------------- */
function toast(t){ const el = $("#toast"); el.textContent = t; el.classList.add("zichtbaar"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("zichtbaar"), 3000); }
function zetKop(titel, sub, acties){
  $("#kopbalk").hidden = false; $("#kopbalk").classList.remove("sectie");
  $("#titel").textContent = titel || ""; $("#sub").textContent = sub || "";
  acties = (acties || []).slice();
  if (document.body.classList.contains("eenvoudig") && !["home", "artikel", "welkom"].includes(S.view.soort))
    acties.unshift({t:"Naar het begin", ic:"home", f:() => gaNaar("home"), hoofd:true, links:true});
  const a = $("#acties"), l = $("#koplinks"); a.innerHTML = ""; l.innerHTML = "";
  acties.forEach(x => { const b = document.createElement("button"); b.type = "button"; b.className = "knop" + (x.hoofd ? " hoofd" : ""); b.innerHTML = (x.ic ? ic(x.ic) : "") + `<span>${esc(x.t)}</span>`; b.onclick = x.f; if (x.id) b.id = x.id; (x.links ? l : a).appendChild(b); });
}
const geenKop = () => { $("#kopbalk").hidden = true; };
const inhoud = h => { $("#inhoud").innerHTML = h; animeerInhoud(); };
const laden = (t, skelet) => inhoud(skelet
  ? `<div class="skelet" aria-busy="true"><div class="sk sk-top"></div>${[1, 2, 3].map(() => `<div class="sk-kaart"><div class="sk sk-foto"></div><div class="sk-regels"><div class="sk sk-r1"></div><div class="sk sk-r2"></div><div class="sk sk-r3"></div></div></div>`).join("")}<p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>${esc(t || "Even geduld…")}</p></div>`
  : `<div class="laden"><span class="laadstip"><i></i><i></i><i></i></span>${esc(t || "Even geduld…")}</div>`);
function fout(titel, tekst, opnieuw){
  GELUID.speel("fout");
  inhoud(`<div class="leeg"><h2>${esc(titel)}</h2><p>${esc(tekst)}</p>${opnieuw ? `<button class="knop hoofd" id="opnieuw" type="button">${ic("vernieuw")} Opnieuw proberen</button>` : ""}</div>`);
  if (opnieuw) $("#opnieuw").onclick = opnieuw;
}
function leegMet(titel, tekst, knop){
  return `<div class="leeg"><h2>${esc(titel)}</h2><p>${esc(tekst)}</p>${knop ? `<button class="knop hoofd" type="button" data-ga="${knop[1]}">${esc(knop[0])}</button>` : ""}</div>`;
}
function horizontaalWiel(el){
  el.addEventListener("wheel", e => { if (el.scrollWidth > el.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)){ el.scrollLeft += e.deltaY; e.preventDefault(); } }, {passive:false});
}

/* ---------------- Klok ---------------- */
function klok(){
  const n = new Date(), u = n.getHours(), mm = String(n.getMinutes()).padStart(2,"0");
  const tijd = S.start && S.start.inst.klok12 ? `${u % 12 || 12}:${mm} ${u < 12 ? "AM" : "PM"}` : String(u).padStart(2,"0") + ":" + mm;
  S.groet = u < 6 ? "Goedenacht" : u < 12 ? "Goedemorgen" : u < 18 ? "Goedemiddag" : "Goedenavond";
  S.datum = `${DAGEN[n.getDay()]} ${n.getDate()} ${MAANDEN[n.getMonth()]}`;
  $("#groet").textContent = S.groet; $("#klok").textContent = tijd; $("#topklok").textContent = tijd; $("#datum").textContent = S.datum;
}

/* ---------------- Instellingen toepassen ---------------- */
function pasToe(){
  const I = S.start.inst;
  document.documentElement.style.setProperty("--fs", Math.round(I.tekstgrootte * 1.17) + "px");
  zetThema(I, S.themaKlaar); S.themaKlaar = true;
  document.body.classList.toggle("anim", animatiesAan());
  document.body.classList.toggle("contrast", !!I.hoog_contrast);
  document.body.classList.toggle("eenvoudig", !!I.eenvoudig);
  pasStijlToe(I);
  $("#contrastknop").setAttribute("aria-pressed", I.hoog_contrast ? "true" : "false");
  zetWeerknop();
  renderMenu();
}
/* Eigen stijl: kleur, letters, ruimte, knoppen, muisaanwijzer en voorpagina-onderdelen */
function pasStijlToe(I){
  const b = document.body.dataset;
  b.accent = I.accent || "blauw"; b.font = I.lettertype || "standaard"; b.regel = I.regelafstand || "normaal"; b.spatie = I.letterafstand || "normaal";
  document.body.classList.toggle("knopgroot", !!I.knoppen_groot);
  document.body.classList.toggle("grootcursor", !!I.grote_cursor);
  [["home_carrousel", "zonder-carrousel"], ["home_inhetkort", "zonder-inhetkort"], ["home_interesses", "zonder-interesses"], ["home_snel", "zonder-snel"]]
    .forEach(([k, kl]) => document.body.classList.toggle(kl, I[k] === false));
  if (typeof klok === "function") try { klok(); } catch(e){}
}
function zetWeerknop(){
  const w = S.start.weer_kort;
  $("#weerknop").innerHTML = w.code !== undefined ? `${weerIcoon(w.code, w.dag)}<span>${esc(w.tekst)}</span>` : `${ic("pin")}<span>${esc(w.tekst)}</span>`;
}
async function bewaarInst(delen){ S.start = await api("/api/instellingen", delen); pasToe(); return S.start; }

function nieuwsItems(){ const s = S.start.menu.find(x => x.kop === "Nieuws"); return s ? s.items : []; }
function renderMenu(){
  let h = "";
  for (const sec of S.start.menu){
    h += `<h2>${esc(sec.kop)}</h2>`;
    for (const it of sec.items){
      const voor = it.kleur ? `<span class="blok" style="--c:${esc(it.kleur)}"></span>` : ic(it.icoon);
      h += `<button class="navknop" type="button" data-ga="${esc(it.id)}">${voor}<span>${esc(it.naam)}</span>${it.aantal ? `<span class="aantal">${it.aantal}</span>` : ""}</button>`;
    }
  }
  $("#menu").innerHTML = h;
  // Onderwerpen-rij
  const pillen = [{id:"home", naam:"Voorpagina"}, {id:"netbinnen", naam:"Net binnen"}, {id:"aanbevolen", naam:"Voor u"}]
    .concat(nieuwsItems().map(x => ({id:x.id, naam:x.naam})));
  if ((S.start.inst.rubrieken || []).includes("weer")) pillen.push({id:"weer", naam:"Weer"});
  pillen.push({id:"voetbal", naam:"Voetbal live"}, {id:"kijken", naam:"Tv kijken"}, {id:"luisteren", naam:"Radio"}, ...(S.start.land.teletekst || S.start.land.teletekst_extern ? [{id:"teletekst", naam:"Teletekst"}] : []), {id:"puzzels", naam:"Spellen"}, ...(S.start.land.verkeer ? [{id:"verkeer", naam:"Verkeer"}] : []));
  $("#pillen").innerHTML = pillen.map(p => `<button class="pil" type="button" data-ga="${esc(p.id)}">${esc(p.naam)}<span class="pilteller" data-teller="${esc(p.id)}" hidden></span></button>`).join("");
  zetTellers(S.tellers);
  // Onderbalk
  const heeftRegio = nieuwsItems().some(x => x.id === "regio");
  const tabs = [["home", ic("home"), "Voorpagina"],
    [heeftRegio ? "regio" : "instellingen", ic("pin"), S.start.woonplaats || "Mijn regio"],
    ["kijken", ic("tv"), "Tv kijken"], ["luisteren", ic("radio"), "Radio"], ["voetbal", ic("bal"), "Voetbal live"],
    ...(S.start.land.teletekst || S.start.land.teletekst_extern ? [["teletekst", ic("teletekst"), "Teletekst"]] : []), ["puzzels", ic("puzzel"), "Spellen"]];
  $("#onderbalk").innerHTML = tabs.map(t => `<button class="tab" type="button" data-ga="${t[0]}"><span class="tabic">${t[1]}</span><span>${esc(t[2])}</span></button>`).join("");
  markeerMenu(); pijltjes();
}
function pijltjes(){ const p = $("#pillen"); const over = p.scrollWidth > p.clientWidth + 4;
  $("#pilLinks").hidden = !over || p.scrollLeft < 5; $("#pilRechts").hidden = !over || p.scrollLeft + p.clientWidth > p.scrollWidth - 5; }
function actiefId(){
  const v = S.view.soort === "artikel" ? (S.vorige ? S.vorige.view : {}) : S.view;
  if (["sudoku", "woordzoeker", "schaken", "dammen", "schaaktraining", "damtraining", "patience"].includes(v.soort)) return "puzzels";
  if (v.soort === "controle") return "instellingen";
  if (v.soort === "wedstrijd") return "voetbal";
  return v.soort === "rubriek" ? v.id : v.soort;
}
function markeerMenu(){
  const id = actiefId();
  $$(".navknop,.pil,.tab").forEach(b => b.dataset.ga === id ? b.setAttribute("aria-current","page") : b.removeAttribute("aria-current"));
  const p = $(`.pil[data-ga="${id}"]`); if (p) p.scrollIntoView({inline:"nearest", block:"nearest"});
}
function naamVan(id){
  for (const s of S.start.menu) for (const it of s.items) if (it.id === id) return it.naam;
  const r = S.start.rubrieken.find(x => x.id === id); return r ? r.naam : "Nieuws";
}

/* ---------------- Menu-lade ---------------- */
function lade(open){
  if ($("#lade").classList.contains("open") !== open) GELUID.speel(open ? "lade" : "dicht");
  $("#lade").classList.toggle("open", open); $("#lade").setAttribute("aria-hidden", open ? "false" : "true");
  $("#ladescherm").hidden = !open;
  if (open) setTimeout(() => $("#ladedicht").focus(), 50);
}

/* ---------------- Navigatie ---------------- */
const VIEWS = {};
function ga(view, scroll){
  if (document.body.classList.contains("ttvol")) ttVolledig(false);
  if (!RM.aan) stopSpraak(); clearTimeout(S.leerTimer); clearInterval(S.carTimer); lade(false);
  if (S.view && S.view.opruimen){ try { S.view.opruimen(); } catch(e){} }
  nieuweView(S.view, view);
  S.view = view; markeerMenu();
  $("#hoofd").scrollTop = 0;
  Promise.resolve(VIEWS[view.soort](view)).then(() => { if (scroll && S.view === view) requestAnimationFrame(() => { $("#hoofd").scrollTop = scroll; }); });
}
function gaNaar(id){
  if (["home","netbinnen","aanbevolen","bewaard","zoeken","weer","instellingen","hulp","interesses","welkom",
       "teletekst","luisteren","puzzels","verkeer","sudoku","woordzoeker","controle","schaken","dammen","voetbal","kijken","schaaktraining","damtraining","patience"].includes(id)) ga({soort:id});
  else ga({soort:"rubriek", id});
}
function terug(){
  if (S.view.soort !== "artikel") return;
  const v = S.vorige || {view:{soort:"home"}, scroll:0};
  S.vorige = null; ga(v.view, v.scroll);
}

/* ---------------- Berichten ---------------- */
function foto(it, cls){
  return `<div class="${cls} ${it.foto ? "" : "geenfoto"}">${it.foto ? `<img src="${esc(it.foto)}" alt="" loading="lazy" onerror="this.parentNode.classList.add('geenfoto');this.remove()">` : ""}<span class="bronnaam">${esc(it.bron)}</span></div>`;
}
const chip = it => (it.live ? `<span class="livechip"><i aria-hidden="true"></i>LIVE</span>` : "") + `<span class="chip${it.thuis ? " thuischip" : ""}" style="--c:${esc(it.kleur)}">${it.thuis ? ic("home") : ""}${esc(it.rubriek_naam)}</span>`;
function voet(it, verwijder, i){
  let h = "";
  if (it.reden) h += `<span class="reden">${ic("hartvol")}${esc(it.reden)}</span>`;
  if (it.gelezen) h += `<span class="tag">${ic("vink")}Gelezen</span>`;
  if (it.bewaard) h += `<span class="tag">${ic("bladwijzervol")}Bewaard</span>`;
  if (verwijder) h += `<button class="knop klein" type="button" data-verwijder="${i}">${ic("kruis")} Verwijderen</button>`;
  return `<div class="voet">${h}</div>`;
}
function kaart(it, i, lijst, verwijder){
  return `<article class="kaart${it.gelezen ? " gelezen" : ""}" data-lijst="${lijst || "hoofd"}" data-i="${i}" tabindex="0">
    ${foto(it, "kaartfoto")}
    <div><div class="meta">${chip(it)}<span class="tijd">${esc(it.wanneer)}</span></div>
    <h3>${esc(it.titel)}</h3>${it.samenvatting ? `<p>${esc(it.samenvatting)}</p>` : ""}${voet(it, verwijder, i)}</div></article>`;
}
function minikaart(it, i, lijst){
  return `<article class="minikaart${it.gelezen ? " gelezen" : ""}" data-lijst="${lijst}" data-i="${i}" tabindex="0">${foto(it, "mfoto")}
    <div class="mtekst"><div class="meta">${chip(it)}<span class="tijd">${esc(it.wanneer)}</span></div><h3>${esc(it.titel)}</h3></div></article>`;
}
function topverhaal(it){
  return `<article class="top" data-lijst="hoofd" data-i="0" tabindex="0">${foto(it, "topfoto")}
    <div class="toptekst"><div class="meta">${chip(it)}<span class="tijd">${esc(it.wanneer)}</span></div>
    <h2>${esc(it.titel)}</h2>${it.samenvatting ? `<p>${esc(it.samenvatting)}</p>` : ""}${voet(it)}</div></article>`;
}
function toonLijst(items, o = {}){
  S.lijsten = {hoofd: items};
  let h = o.banner || "";
  if (!items.length) h += o.leeg || leegMet("Hier staat nog niets", "Kijk straks nog eens.");
  else {
    let start = 0;
    if (o.top && items[0].foto){ h += topverhaal(items[0]); start = 1; }
    h += `<div class="lijst breed">` + items.slice(start).map((it, j) => kaart(it, j + start, "hoofd", o.verwijder)).join("") + `</div>`;
  }
  inhoud(h);
}
function tijdlijn(items, lijst){
  return `<ol class="tijdlijn">${items.map((it, i) => `<li class="${it.nieuw ? "nieuw" : ""}${it.gelezen ? " gelezen" : ""}" data-lijst="${lijst}" data-i="${i}" tabindex="0">
    <div class="tl-boven"><span>${esc(it.tijd)}</span>${chip(it)}${it.nieuw && !it.gelezen ? '<span class="nieuwtag">Nieuw</span>' : ""}</div>
    <div class="tl-titel">${esc(it.titel)}</div></li>`).join("")}</ol>`;
}

/* ---------------- Voorpagina ---------------- */
VIEWS.home = async v => {
  geenKop();
  if (S.start.inst.eenvoudig) return eenvoudigeHome(v);
  if (!v.data){
    laden("De voorpagina wordt klaargezet…", true);
    try { v.data = await minstens(api("/api/home"), 800); }
    catch(e){ if (S.view === v) fout("De voorpagina kon niet worden geladen", "Controleer of de computer verbonden is met internet.", () => ga({soort:"home"})); return; }
    if (S.view !== v) return;
  }
  const d = v.data;
  S.lijsten = {carrousel: d.carrousel, netbinnen: d.net_binnen};
  d.secties.forEach(s => { S.lijsten["sectie-" + s.id] = s.items; });
  v.dia = v.dia || 0;
  let h = `<div class="groetregel"><div><h1>${esc(S.groet)}${S.start.woonplaats ? "" : ""}</h1><p>Het is ${esc(S.datum)}.${d.aantal_nieuw ? ` Er ${d.aantal_nieuw === 1 ? "is 1 nieuw bericht" : `zijn ${d.aantal_nieuw} nieuwe berichten`} sinds uw vorige bezoek.` : ""}</p></div>
    <button class="knop" type="button" id="koppenvoor">${ic("luid")} De belangrijkste koppen voorlezen</button></div>
    ${waarschuwingBanner(d.waarschuwingen)}
    <section class="uitslagen" id="uitslagen" hidden aria-label="Voetbaluitslagen, klik voor alle wedstrijden" data-ga="voetbal" title="Klik voor alle wedstrijden en live meeluisteren"></section>`;
  if (d.carrousel.length){
    h += `<section class="carrousel" aria-label="Belangrijkste nieuws" id="carrousel">
      ${d.carrousel.map((it, i) => `<article class="dia${i === v.dia ? " actief" : ""}" data-lijst="carrousel" data-i="${i}" ${i === v.dia ? "" : 'aria-hidden="true"'}>
        ${it.foto ? `<img src="${esc(it.foto)}" alt="" ${i > 1 ? 'loading="lazy"' : ""}>` : ""}<div class="verloop"></div>
        <div class="diatekst"><div class="meta">${chip(it)}<span class="tijd">${esc(it.wanneer)}</span></div><h2>${esc(it.titel)}</h2></div></article>`).join("")}
      <button class="pijl links" type="button" id="diaVorig" aria-label="Vorig bericht">${ic("vorig")}</button>
      <button class="pijl rechts" type="button" id="diaVolgend" aria-label="Volgend bericht">${ic("verder")}</button>
      <div class="stippen">${d.carrousel.map((_, i) => `<button class="stip${i === v.dia ? " actief" : ""}" type="button" data-stip="${i}" aria-label="Bericht ${i + 1}"></button>`).join("")}</div></section>`;
  }
  const w = S.start.weer_kort;
  h += `<div class="homerij"><section class="vak"><div class="vakkop"><h2>Net binnen</h2><button class="linkknop" type="button" data-ga="netbinnen">Alles bekijken ${ic("verder")}</button></div>
      <p class="vaksub">Nieuwe artikelen sinds uw vorige bezoek</p>${d.net_binnen.length ? tijdlijn(d.net_binnen, "netbinnen") : '<p class="tijd">Het nieuws wordt verzameld…</p>'}</section>
    <div class="zijkolom">
    ${d.carrousel.length >= 3 ? `<section class="vak"><div class="vakkop"><h2>In het kort</h2></div><p class="vaksub">Het belangrijkste nieuws van dit moment</p>
      <ol class="inhetkort">${d.carrousel.slice(0, 5).map((it, i) => `<li data-lijst="carrousel" data-i="${i}" tabindex="0"><span class="ihk-nr">${i + 1}</span><span>${esc(it.titel)}</span></li>`).join("")}</ol></section>` : ""}
    <section class="vak weermini" data-ga="${w.heeft ? "weer" : "instellingen"}" id="weermini">
      ${w.code !== undefined ? `<div class="vakkop"><h2>Het weer</h2><span class="linkknop">${ic("verder")}</span></div><div class="nu">${weerIcoon(w.code, w.dag)}<span class="temp">${w.temp}°</span><span>${esc(S.start.woonplaats)}</span></div><div class="miniuren" id="miniuren"></div>`
        : `<div class="vakkop"><h2>Het weer</h2></div><p class="vaksub">Vul uw woonplaats in om hier het weer te zien.</p><span class="knop">${ic("pin")} Woonplaats instellen</span>`}</section>
    <section class="vak"><div class="vakkop"><h2>Uw interesses</h2></div><p class="vaksub">${(S.start.inst.interesses || []).length ? "Bij ‘Voor u’ ziet u berichten die hierbij passen." : "Kies wat u interessant vindt. Dan ziet u bij ‘Voor u’ berichten die bij u passen."}</p>
      <button class="knop" type="button" data-ga="interesses">${ic("hart")} Interesses kiezen</button></section></div></div>
    <div class="snelrij">${[["voetbal","bal","Voetbal live","Uitslagen en meeluisteren","#1B7F3B"],["kijken","tv","Tv kijken","NPO 1, 2 en 3 live","#3E5BA9"],
      ["luisteren","radio","Radio","Muziek en nieuws","#B3261E"],["puzzels","puzzel","Spellen","Schaken, dammen, sudoku","#6A3D9A"],
      ["teletekst","teletekst","Teletekst","Pagina 101 en verder","#2E3B4E"],["verkeer","auto","Verkeer","Files van de ANWB","#C27400"]].filter(t => (t[0] !== "teletekst" || S.start.land.teletekst || S.start.land.teletekst_extern) && (t[0] !== "verkeer" || S.start.land.verkeer)).map(t =>
      `<button class="sneltegel" type="button" data-ga="${t[0]}"><span class="pz-ic" style="--c:${t[4]}">${ic(t[1])}</span><span>${t[2]}<small>${t[3]}</small></span></button>`).join("")}</div>`;
  for (const s of d.secties){
    h += `<section class="sectie"><div class="vakkop"><div><h2 style="font-size:1.5rem">${esc(s.titel)}</h2>${s.sub ? `<p class="vaksub" style="margin:0">${esc(s.sub)}</p>` : ""}</div>
      <button class="linkknop" type="button" data-ga="${esc(s.id)}">Meer ${esc(s.titel.toLowerCase())} ${ic("verder")}</button></div>
      <div class="tegelrij" style="margin-top:.8rem">${s.items.map((it, i) => minikaart(it, i, "sectie-" + s.id)).join("")}</div></section>`;
  }
  inhoud(h);
  $("#koppenvoor").onclick = () => leesVoor("Het belangrijkste nieuws. " + d.carrousel.slice(0, 8).map((it, i) => `Bericht ${i + 1}. ${it.titel}.`).join("\n"));
  carrousel(v);
  laadUitslagen(v);
  if (w.code !== undefined) laadMiniUren(v);
};
function carrousel(v){
  const c = $("#carrousel"); if (!c) return;
  const n = v.data.carrousel.length;
  const toon = i => {
    v.dia = (i + n) % n;
    $$(".dia").forEach((el, k) => { el.classList.toggle("actief", k === v.dia); k === v.dia ? el.removeAttribute("aria-hidden") : el.setAttribute("aria-hidden", "true"); });
    $$(".stip").forEach((el, k) => el.classList.toggle("actief", k === v.dia));
  };
  const DUUR = 8000;
  c.style.setProperty("--duur", DUUR / 1000 + "s");
  const stopAuto = () => { clearInterval(S.carTimer); c.classList.add("handmatig"); };
  $("#diaVorig").onclick = e => { e.stopPropagation(); stopAuto(); toon(v.dia - 1); };
  $("#diaVolgend").onclick = e => { e.stopPropagation(); stopAuto(); toon(v.dia + 1); };
  $$(".stip").forEach(b => b.onclick = e => { e.stopPropagation(); stopAuto(); toon(+b.dataset.stip); });
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches){
    clearInterval(S.carTimer); let verstreken = 0;
    S.carTimer = setInterval(() => {
      if (c.matches(":hover") || c.contains(document.activeElement) || document.hidden) return;
      verstreken += 200; if (verstreken >= DUUR){ verstreken = 0; toon(v.dia + 1); }
    }, 200);
  }
}
async function laadUitslagen(v){
  try {
    const d = v.uitslagen || await api("/api/uitslagen");
    v.uitslagen = d;
    const el = $("#uitslagen"); if (S.view !== v || !el || !d.wedstrijden.length) return;
    const live = d.wedstrijden.some(w => w.live);
    el.innerHTML = `<div class="uitlabel${live ? " live" : ""}">${live ? "LIVE" : "Voetbal"}</div><div class="uitstrip">${d.wedstrijden.map(w => `<div class="wedstrijd" data-wedstrijd="${esc(w.code)}|${esc(w.id)}" title="Klik voor goals, kaarten en opstelling">
      <div class="status"><span>${esc(w.competitie)}</span>${w.live ? `<b>${esc(w.status)}</b>` : `<span>${esc(w.status)}</span>`}</div>
      ${["thuis","uit"].map(k => `${w[k].logo ? `<img src="${esc(w[k].logo)}" alt="" onerror="this.style.visibility='hidden'">` : "<span></span>"}<span class="ploeg">${esc(w[k].naam)}</span><span class="score">${esc(w[k].score)}</span>`).join("")}</div>`).join("")}</div>`;
    el.hidden = false;
    horizontaalWiel(el.querySelector(".uitstrip"));
    uitslagenLoop(el.querySelector(".uitstrip"));
  } catch(e){}
}
async function laadMiniUren(v){
  try {
    const d = v.weer || await api("/api/weer"); v.weer = d;
    const el = $("#miniuren"); if (S.view !== v || !el || !d.uren) return;
    el.innerHTML = d.uren.filter((_, i) => i % 3 === 0).slice(0, 5).map(u => `<div><div>${esc(u.tijd)}</div>${weerIcoon(u.code, u.dag)}<b>${u.temp}°</b></div>`).join("");
  } catch(e){}
}

/* ---------------- Net binnen ---------------- */
VIEWS.netbinnen = async v => {
  zetKop("Net binnen", "", [{t:"Koppen voorlezen", ic:"luid", f:() => leesVoor("Net binnen. " + (S.lijsten.netbinnen || []).slice(0, 12).map(it => `Om ${it.tijd}. ${it.titel}.`).join("\n"))}]);
  laden();
  const d = await api("/api/netbinnen");
  if (S.view !== v) return;
  $("#sub").textContent = d.sub;
  S.lijsten = {netbinnen: d.items};
  inhoud(`<section class="vak" style="max-width:56rem">${d.items.length ? tijdlijn(d.items, "netbinnen") : '<p class="tijd">Het nieuws wordt verzameld…</p>'}</section>`);
};

/* ---------------- Rubriek ---------------- */
VIEWS.rubriek = async v => {
  zetKop(naamVan(v.id), "", [{t:"Koppen voorlezen", ic:"luid", f:() => leesVoor(koppenTekst())}, {t:"Vernieuwen", ic:"vernieuw", f:() => laadRubriek(v, true)}]);
  const m = nieuwsItems().find(x => x.id === v.id);
  if (m && m.kleur){ $("#kopbalk").classList.add("sectie"); $("#kopbalk").style.setProperty("--sectie", m.kleur); }
  if (S.tellers){ S.tellers[v.id] = 0; zetTellers(S.tellers); }
  laden("Het nieuws wordt opgehaald…", true);
  await laadRubriek(v, false);
};
async function laadRubriek(v, vers, stil){
  const scroll = $("#hoofd").scrollTop;
  try {
    const p = api(`/api/rubriek?id=${encodeURIComponent(v.id)}${vers ? "&vers=1" : ""}`);
    const d = stil ? await p : await minstens(p, 650);
    if (S.view !== v) return;
    if (d.geen_woonplaats){ zetKop(d.naam, ""); inhoud(leegMet("Vul eerst uw woonplaats in", "Dan ziet u hier het nieuws van uw eigen regionale omroep.", ["Woonplaats instellen","instellingen"])); return; }
    $("#titel").textContent = d.naam; $("#sub").textContent = d.sub;
    toonLijst(d.items, {top:true});
    if (stil) $("#hoofd").scrollTop = scroll;
    if (vers && !d.offline) toast("Het nieuws is bijgewerkt");
    if (d.offline) statusNu();
  } catch(e){
    if (S.view !== v || stil) return;
    statusNu();
    fout("Het nieuws kon niet worden opgehaald", "Controleer of de computer verbonden is met internet. Uw bewaarde artikelen en oud nieuws kunt u wel bekijken.", () => ga(v));
  }
}
function koppenTekst(){ return `${$("#titel").textContent}. ` + (S.lijsten.hoofd || []).slice(0, 12).map((it, i) => `Bericht ${i + 1}. ${it.titel}.`).join("\n"); }

/* ---------------- Aanbevolen ---------------- */
VIEWS.aanbevolen = async v => {
  zetKop("Voor u", "Gekozen op basis van uw interesses en wat u eerder las", [{t:"Interesses kiezen", ic:"hart", f:() => gaNaar("interesses")}]);
  if (v.items){ toonAanbevolen(v); return; }
  laden("Uw persoonlijke selectie wordt gemaakt…", true);
  try {
    const d = await minstens(api("/api/aanbevolen"), 650);
    if (S.view !== v) return;
    if (d.wacht){ laden("Het nieuws wordt voor het eerst verzameld. Dit duurt een halve minuut…"); setTimeout(() => { if (S.view === v) VIEWS.aanbevolen(v); }, 4000); return; }
    v.items = d.items; v.interesses = d.interesses; toonAanbevolen(v);
  } catch(e){ if (S.view === v) fout("De selectie kon niet worden gemaakt", e.message, () => ga({soort:"aanbevolen"})); }
};
function toonAanbevolen(v){
  const tekst = v.interesses.length ? `Uw interesses: ${v.interesses.join(", ")}. De app leert ook van wat u leest.`
    : "U heeft nog geen interesses gekozen. Kies wat u leuk vindt, dan passen de berichten beter bij u.";
  toonLijst(v.items, {banner:`<div class="banner"><p>${esc(tekst)}</p><button class="knop" type="button" data-ga="interesses">${ic("hart")} ${v.interesses.length ? "Interesses aanpassen" : "Interesses kiezen"}</button></div>`,
    leeg: leegMet("Alles gelezen", "Er zijn op dit moment geen nieuwe berichten voor u. Kijk straks nog eens.")});
}

/* ---------------- Bewaard ---------------- */
VIEWS.bewaard = async v => {
  zetKop("Bewaard", "Deze artikelen blijven bewaard. U kunt ze ook zonder internet lezen.");
  laden();
  const d = await api("/api/bewaard");
  if (S.view !== v) return;
  toonLijst(d.items, {verwijder:true, leeg: leegMet("U heeft nog niets bewaard", "Open een artikel en klik bovenaan op ‘Bewaren’. Dan vindt u het hier terug.")});
};

/* ---------------- Zoeken ---------------- */
VIEWS.zoeken = async v => {
  zetKop("Oud nieuws zoeken", "");
  const chips = [["Vandaag", {dag: dagStr(0)}], ["Gisteren", {dag: dagStr(-1)}], ["Afgelopen week", {periode: 7}]];
  const mijn = S.start.interesses.filter(x => (S.start.inst.interesses || []).includes(x.id));
  inhoud(`<form class="zoekbalk" id="zoekform"><input id="zoekterm" type="search" aria-label="Zoekwoord" placeholder="Typ een woord, bijvoorbeeld een plaatsnaam" value="${esc(v.q || "")}"><button class="knop hoofd" type="submit">${ic("zoek")} Zoeken</button></form>
    <div class="snel">${chips.map((c, i) => `<button class="knop klein" type="button" data-snel="${i}">${ic("klok")} ${c[0]}</button>`).join("")}
    ${mijn.map(x => `<button class="knop klein" type="button" data-thema="${esc(x.id)}">${ic(INTERESSE_STIJL[x.id] ? INTERESSE_STIJL[x.id][0] : "hart")} ${esc(x.naam)}</button>`).join("")}</div><div id="zoekres"><div class="laden">Even geduld…</div></div>`);
  $("#zoekform").onsubmit = e => { e.preventDefault(); const q = $("#zoekterm").value.trim(); if (q) ga({soort:"zoeken", q}); };
  $$("[data-snel]").forEach(b => b.onclick = () => ga(Object.assign({soort:"zoeken"}, chips[+b.dataset.snel][1])));
  $$("[data-thema]").forEach(b => b.onclick = () => ga({soort:"zoeken", thema:b.dataset.thema}));
  if (!v.q && !v.dag && !v.periode && !v.thema) $("#zoekterm").focus();
  const res = $("#zoekres");
  if (v.q || v.dag || v.periode || v.thema){
    const p = new URLSearchParams(); for (const k of ["q","dag","periode","thema"]) if (v[k]) p.set(k, v[k]);
    const d = await api("/api/zoek?" + p);
    if (S.view !== v) return;
    $("#sub").textContent = d.titel;
    S.lijsten = {hoofd: d.items};
    res.innerHTML = d.items.length ? `<div class="lijst">${d.items.map((it, i) => kaart(it, i, "hoofd")).join("")}</div>`
      : leegMet("Niets gevonden", "Probeer een ander of korter woord. Het archief bevat alleen nieuws sinds u de app gebruikt.");
  } else {
    const d = await api("/api/archief");
    if (S.view !== v) return;
    $("#sub").textContent = d.tekst;
    res.innerHTML = `<h2 class="tussen">Of kies een dag</h2>
      <div class="dagen">${d.dagen.map(x => `<button class="dagknop" type="button" data-dag="${esc(x.dag)}"><b>${esc(x.naam)} ${esc(x.datum)}</b><span>${esc(x.aantal)}</span></button>`).join("")}</div>
      <p class="uitleg">De app bewaart automatisch al het nieuws dat hij ophaalt. Hoe langer u de app gebruikt, hoe meer u hier terugvindt.</p>`;
    res.querySelectorAll("[data-dag]").forEach(b => b.onclick = () => ga({soort:"zoeken", dag:b.dataset.dag}));
  }
};
function dagStr(plus){ const d = new Date(); d.setDate(d.getDate() + plus); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`; }

/* ---------------- Artikel ---------------- */
VIEWS.artikel = () => {};
async function openArtikel(i, lijst){
  if (!lijst || !lijst[i]) return;
  if (S.view.soort !== "artikel") S.vorige = {view:S.view, scroll:$("#hoofd").scrollTop};
  if (!RM.aan) stopSpraak(); clearTimeout(S.leerTimer); clearInterval(S.carTimer);
  const it = lijst[i];
  const v = {soort:"artikel", lijst, i};
  nieuweView(S.view, v);
  S.view = v; markeerMenu();
  zetKop("", "", [{t:"Terug", ic:"terug", f:terug, hoofd:true, links:true}]);
  $("#hoofd").scrollTop = 0;
  inhoud(`<div class="sk-artikel skelet" aria-busy="true"><h1 class="arttitel">${esc(it.titel)}</h1><div class="sk sk-regel" style="width:40%"></div><div class="sk sk-beeld"></div>
    <div class="sk sk-regel"></div><div class="sk sk-regel"></div><div class="sk sk-regel" style="width:70%"></div><p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>Het artikel wordt geopend…</p></div>`);
  let d;
  try { d = await minstens(api("/api/artikel?id=" + encodeURIComponent(it.id)), 450); }
  catch(e){ if (S.view === v) fout("Dit artikel kon niet worden geopend", e.message, () => openArtikel(i, lijst)); return; }
  if (S.view !== v) return;
  it.gelezen = true; v.item = d.item;
  toonArtikel(v, d);
  S.leerTimer = setTimeout(() => api("/api/leer", {id: it.id}).catch(() => {}), 12000);
  if (d.item.meer_laden){
    api("/api/artikeltekst?id=" + encodeURIComponent(it.id)).then(x => {
      if (S.view !== v) return;
      if (x.alineas.length && x.alineas.join("").length > d.item.alineas.join("").length) d.item.alineas = x.alineas;
      d.item.meer_laden = false; vulTekst(d.item);
    }).catch(() => { if (S.view === v){ d.item.meer_laden = false; vulTekst(d.item); } });
  }
}
function toonArtikel(v, d){
  const it = d.item, lijst = v.lijst, i = v.i;
  zetKop("", "", [{t:"Terug", ic:"terug", f:terug, hoofd:true, links:true}, {t: it.bewaard ? "Bewaard" : "Bewaren", ic: it.bewaard ? "bladwijzervol" : "bladwijzer", f:() => wisselBewaren(v), id:"bewaarknop"},
                  {t:"Voorlezen", ic:"luid", f:() => leesVoor([it.titel + "."].concat(it.alineas), {bijDeel: markeerAlinea})},
                  {t:"Delen", ic:"mail", f:() => deelArtikel(it)}]);
  const verwant = d.verwant || [];
  S.lijsten.verwant = verwant;
  const volgende = i < lijst.length - 1 ? lijst[i + 1] : null;
  inhoud(`<article class="artikel verschijn">
    <div class="meta">${chip(it)}${it.reden ? `<span class="reden">${ic("hartvol")}${esc(it.reden)}</span>` : ""}</div>
    <h1 class="arttitel">${esc(it.titel)}</h1>
    <div class="byline"><span class="bylinebron">${esc(it.bron === "NOS" ? "NOS Nieuws" : it.bron)}</span><span>${ic("klok")} ${esc(it.moment || it.wanneer)}</span><span id="leestijd"></span></div>
    ${it.foto ? `<figure class="artfoto"><img src="${esc(it.foto)}" alt="" onerror="this.parentNode.remove()"><figcaption>Foto: ${esc(it.bron)}</figcaption></figure>` : ""}
    <div class="arttekst" id="arttekst"></div>
    <section class="blok2"><h2>Wilt u meer van dit soort nieuws zien?</h2><div class="rij">
      <button class="knop" type="button" id="meer">${ic("plus")} Ja, meer van dit soort</button><button class="knop" type="button" id="minder">${ic("min")} Nee, minder van dit soort</button></div></section>
    ${verwant.length ? `<section class="blok2 leesook"><h2>Lees ook</h2><div class="lijst">${verwant.map((x, j) => kaart(x, j, "verwant")).join("")}</div></section>` : ""}
    ${volgende ? `<button class="volgendkaart" type="button" id="volgend">${volgende.foto ? `<img src="${esc(volgende.foto)}" alt="" onerror="this.remove()">` : ""}<span class="vk-tekst"><span class="vk-label">Volgend bericht ${ic("verder")}</span><b>${esc(volgende.titel)}</b></span></button>` : ""}
    <nav class="vorvolg">${i > 0 ? `<button class="knop" type="button" id="vorig">${ic("vorig")} Vorig bericht</button>` : "<span></span>"}<span></span></nav>
  </article>`);
  vulTekst(it);
  $("#meer").onclick = () => beoordeel(it, true);
  $("#minder").onclick = () => beoordeel(it, false);
  if ($("#vorig")) $("#vorig").onclick = () => openArtikel(i - 1, lijst);
  if ($("#volgend")) $("#volgend").onclick = () => openArtikel(i + 1, lijst);
}
function vulTekst(it){
  const el = $("#arttekst"); if (!el) return;
  let h = it.alineas.map((a, k) => `<p${k === 0 && it.alineas.length > 1 ? ' class="intro"' : ""}>${esc(a)}</p>`).join("");
  const woorden = it.alineas.join(" ").split(/\s+/).filter(Boolean).length;
  if ($("#leestijd")) $("#leestijd").innerHTML = woorden > 40 ? `${ic("krant")} ${Math.max(1, Math.round(woorden / 190))} min lezen` : "";
  if (!it.alineas.length) h = it.meer_laden ? `<p class="nog">De tekst wordt opgehaald…</p>` : `<p class="nog">Bij dit bericht is helaas geen tekst beschikbaar.</p>`;
  else if (it.meer_laden) h += `<p class="nog">De rest van het artikel wordt opgehaald…</p>`;
  h += `<p class="tijd">Bron: ${esc(it.bron)}</p>`;
  el.innerHTML = h;
}
async function wisselBewaren(v){
  const it = v.item, aan = !it.bewaard;
  const d = await api("/api/bewaar", {id: it.id, aan});
  it.bewaard = d.bewaard; S.start.menu = d.menu; renderMenu();
  const src = v.lijst[v.i]; if (src) src.bewaard = d.bewaard;
  $("#bewaarknop").innerHTML = ic(it.bewaard ? "bladwijzervol" : "bladwijzer") + `<span>${it.bewaard ? "Bewaard" : "Bewaren"}</span>`;
  GELUID.speel(it.bewaard ? "bewaar" : "weg"); herstart($("#bewaarknop svg"), "pop");
  toast(it.bewaard ? "Bewaard. U vindt het terug onder ‘Bewaard’." : "Niet meer bewaard");
}
async function beoordeel(it, goed){
  await api("/api/beoordeel", {id: it.id, goed});
  if (S.vorige && S.vorige.view.soort === "aanbevolen") delete S.vorige.view.items;
  toast(goed ? "Bedankt. U krijgt meer berichten zoals dit." : "Bedankt. U krijgt minder berichten zoals dit.");
}

/* ---------------- Weer ---------------- */
VIEWS.weer = async v => {
  zetKop("Het weer", "", [{t:"Weerbericht voorlezen", ic:"luid", f:() => v.spraak && leesVoor(v.spraak)}]);
  laden("Het weer wordt opgehaald…");
  try {
    const d = await api("/api/weer");
    if (S.view !== v) return;
    if (d.geen_woonplaats){ inhoud(leegMet("Vul eerst uw woonplaats in", "Dan ziet u hier het weer voor uw eigen plaats.", ["Woonplaats instellen","instellingen"])); return; }
    v.spraak = d.spraak;
    $("#titel").textContent = `Het weer in ${d.plaats}`;
    const n = d.nu;
    let uren = "";
    d.uren.forEach((u, i) => {
      if (u.dagwissel) uren += `<div class="dagscheiding">${esc(u.dagwissel)}</div>`;
      uren += `<div class="uur${i === 0 ? " eerste" : ""}"><span class="u">${esc(u.tijd)}</span>${weerIcoon(u.code, u.dag)}<span class="t">${u.temp}°</span><span class="r">${u.regen ? ic("druppel") + u.regen + "%" : ""}</span></div>`;
    });
    const r2 = d.regen2u;
    const regenHtml = r2 ? `<div class="vak regenvak"><div class="vakkop"><h2>Regen in de komende twee uur</h2></div><p class="groot">${esc(r2.tekst)}</p>
      <div class="regenbalken" aria-hidden="true">${r2.reeks.map(x => `<div class="regenbalk"><i style="height:${Math.min(100, x.mm / Math.max(1, r2.max) * 100)}%"></i></div>`).join("")}</div>
      <div class="regentijden">${r2.reeks.map((x, i) => `<span>${i % 2 === 0 ? esc(x.tijd) : ""}</span>`).join("")}</div></div>` : "";
    inhoud(`${waarschuwingBanner(d.waarschuwingen)}<section class="weernu">${weerIcoon(n.code, n.dag)}<div class="weertemp">${n.temp}°</div>
      <div><p class="weeromschr">${esc(n.omschr)}</p><div class="weerdetails">
        <span>${ic("thermo")} Voelt als ${n.gevoel}°</span><span>${ic("wind")} Windkracht ${n.bft} uit het ${esc(n.richting)}</span>
        ${n.zon_op ? `<span>${ic("zonop")} Zon op om ${esc(n.zon_op)}</span><span>${ic("zononder")} Zon onder om ${esc(n.zon_onder)}</span>` : ""}</div></div></section>
      <h2 class="tussen">De komende 24 uur</h2><div class="urenrij"><div class="uren" id="uren">${uren}</div></div>
      <div class="regen2u" style="margin-top:1.6rem">${regenHtml}<div class="radar radarnieuw"><div class="vakkop"><h2>Regenradar</h2>${S.start.land.radar ? `<button class="linkknop" type="button" id="buienlink">Buienradar.nl ${ic("verder")}</button>` : ""}</div><div id="radarplek"></div></div>${false ? `<div class="radar"><div class="vakkop"><h2>Regenradar</h2></div>
        <img src="https://image.buienradar.nl/2.0/image/animation/RadarMapRainNL?height=440&width=380&renderBackground=True&renderBranding=False&renderText=True" alt="Regenradar van Nederland" width="380" height="440" onerror="this.closest('.radar').remove()">
        <p class="bron">Regenradar: <button type="button" id="buienlink">Buienradar.nl</button></p></div>` : ""}</div>
      <h2 class="tussen">De komende dagen</h2><div class="weerdagen">${d.dagen.map(x => `<div class="weerdag"><span class="naam"><b>${esc(x.naam)}</b><span>${esc(x.datum)}</span></span>${weerIcoon(x.code, true)}<span>${esc(x.omschr)}</span>
        <span class="tmp">${x.max}° <span>/ ${x.min}°</span></span><span class="rg">${x.regen == null ? "" : ic("druppel") + x.regen + "%"}</span></div>`).join("")}</div>`);
    horizontaalWiel($("#uren"));
    const bl = $("#buienlink"); if (bl) bl.onclick = () => api("/api/open", {url:"https://www.buienradar.nl"}).catch(() => {});
    radarTonen("#radarplek");
  } catch(e){ if (S.view === v) fout("Het weer kon niet worden opgehaald", "Controleer of de computer verbonden is met internet.", () => ga({soort:"weer"})); }
};

/* ---------------- Woonplaats en interesses (gedeeld) ---------------- */
function plaatsBlok(I){
  return `<div class="rij"><div class="plaatsveld"><input class="veld" id="plaats" autocomplete="off" spellcheck="false" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="plaatssug" aria-label="Woonplaats" placeholder="Begin met typen, bijvoorbeeld Zwolle" value="${esc(I.woonplaats || "")}">
      <span class="zoekdraai" id="plaatsdraai" hidden></span><div class="suggesties" id="plaatssug" role="listbox" hidden></div></div>
    <button class="knop hoofd" type="button" id="zoekplaats">${ic("zoek")} Zoeken</button></div>
    <p class="melding" id="plaatsinfo">${I.lat != null ? `Ingesteld: ${esc(I.woonplaats)} (${esc(I.provincie)}).` : "Typ de eerste letters van uw woonplaats en kies hem uit de lijst."}</p><div class="resultaten" id="plaatsres"></div>`;
}
function bindPlaats(I){
  const veld = $("#plaats"), sug = $("#plaatssug"), draai = $("#plaatsdraai");
  let volg = 0, timer = null, lijst = [], actief = -1;
  const omschr = r => (r.gemeente && r.gemeente !== r.naam ? r.gemeente + ", " : "") + r.provincie;
  const vet = (naam, q) => naam.toLowerCase().startsWith(q.toLowerCase()) ? `<b>${esc(naam.slice(0, q.length))}</b>${esc(naam.slice(q.length))}` : esc(naam);
  const sluitSug = () => { sug.hidden = true; veld.setAttribute("aria-expanded", "false"); actief = -1; };
  const markeer = () => sug.querySelectorAll(".suggestie").forEach((b, k) => { b.classList.toggle("actief", k === actief); if (k === actief) b.scrollIntoView({block:"nearest"}); });
  const toonSug = (res, q) => {
    lijst = res; actief = -1;
    if (!res.length){ if (q.length < 3){ sluitSug(); return; } sug.innerHTML = `<div class="suggestie-leeg">Geen plaats gevonden die zo begint. Controleer de spelling.</div>`; }
    else sug.innerHTML = res.map((r, k) => `<button type="button" class="suggestie" role="option" data-s="${k}">${ic("pin")}<span style="margin:0;color:inherit;font-size:inherit">${vet(r.naam, q)}</span><span>${esc(omschr(r))}</span></button>`).join("");
    sug.hidden = false; veld.setAttribute("aria-expanded", "true");
  };
  const zoek = async () => {
    const q = veld.value.trim(); if (!q) return;
    sluitSug();
    $("#plaatsinfo").className = "melding"; $("#plaatsinfo").innerHTML = `<span class="laadstip"><i></i><i></i><i></i></span>Bezig met zoeken…`; $("#plaatsres").innerHTML = "";
    try {
      const d = await api("/api/plaats?q=" + encodeURIComponent(q));
      if (!d.resultaten.length){ $("#plaatsinfo").textContent = "Geen plaats gevonden. Controleer de spelling of probeer een grotere plaats in de buurt."; return; }
      if (d.resultaten.length === 1 || d.resultaten[0].naam.toLowerCase() === q.toLowerCase() && d.resultaten.filter(r => r.naam.toLowerCase() === q.toLowerCase()).length === 1){ kies(d.resultaten[0]); return; }
      $("#plaatsinfo").textContent = "Klik op uw woonplaats:";
      $("#plaatsres").innerHTML = d.resultaten.map((r, i) => `<button class="schakel" type="button" data-r="${i}">${esc(r.naam)} (${esc(omschr(r))})</button>`).join("");
      $("#plaatsres").querySelectorAll("[data-r]").forEach(b => b.onclick = () => kies(d.resultaten[+b.dataset.r]));
    } catch(e){ $("#plaatsinfo").textContent = "Zoeken lukte niet. Controleer de internetverbinding."; }
  };
  const kies = r => {
    Object.assign(I, {woonplaats:r.naam, provincie:r.provincie, lat:r.lat, lon:r.lon});
    veld.value = r.naam; $("#plaatsres").innerHTML = ""; sluitSug();
    $("#plaatsinfo").className = "melding goed";
    $("#plaatsinfo").textContent = `✓ ${r.naam} (${r.provincie}) gekozen.` + (r.omroep ? ` Regionaal nieuws van ${r.omroep}.` : "");
    GELUID.speel("bewaar");
  };
  veld.addEventListener("input", () => {
    clearTimeout(timer);
    const q = veld.value.trim();
    if (q.length < 2){ sluitSug(); draai.hidden = true; return; }
    draai.hidden = false;
    timer = setTimeout(async () => {
      const mijn = ++volg;
      try { const d = await api("/api/plaats?q=" + encodeURIComponent(q)); if (mijn === volg && veld.value.trim() === q) toonSug(d.resultaten, q); }
      catch(e){ if (mijn === volg){ sug.innerHTML = `<div class="suggestie-leeg">Zoeken lukte niet. Is de computer verbonden met internet?</div>`; sug.hidden = false; } }
      finally { if (mijn === volg) draai.hidden = true; }
    }, 200);
  });
  veld.addEventListener("keydown", e => {
    const open = !sug.hidden && lijst.length;
    if (e.key === "ArrowDown" && open){ e.preventDefault(); actief = Math.min(lijst.length - 1, actief + 1); markeer(); }
    else if (e.key === "ArrowUp" && open){ e.preventDefault(); actief = Math.max(0, actief - 1); markeer(); }
    else if (e.key === "Enter"){ e.preventDefault(); e.stopPropagation(); if (open && actief >= 0) kies(lijst[actief]); else if (open && lijst.length === 1) kies(lijst[0]); else zoek(); }
    else if (e.key === "Escape" && !sug.hidden){ e.stopPropagation(); sluitSug(); }
  });
  sug.addEventListener("mousedown", e => { const b = e.target.closest("[data-s]"); if (b){ e.preventDefault(); kies(lijst[+b.dataset.s]); } });
  veld.addEventListener("blur", () => setTimeout(sluitSug, 150));
  $("#zoekplaats").onclick = zoek;
  return () => { const t = veld.value.trim(); if (t && t.toLowerCase() !== (I.woonplaats || "").toLowerCase()){ zoek(); return false; } if (!t) Object.assign(I, {woonplaats:"", provincie:"", lat:null, lon:null}); return true; };
}
function tegels(gekozen){
  return `<div class="tegels">${S.start.interesses.map(x => { const st = INTERESSE_STIJL[x.id] || ["hart", "#1D4A87"];
    return `<button class="tegel" type="button" data-int="${esc(x.id)}" aria-pressed="${gekozen.includes(x.id)}"><span class="rond" style="--c:${st[1]}">${ic(st[0])}</span><span>${esc(x.naam)}</span></button>`; }).join("")}</div>`;
}
function bindDrukknoppen(root){
  root.querySelectorAll("[aria-pressed]").forEach(b => { if (!b.closest(".keuzes")) b.addEventListener("click", () => b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") === "true" ? "false" : "true")); });
  root.querySelectorAll(".keuzes").forEach(g => g.querySelectorAll("button").forEach(b => b.addEventListener("click", () => g.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false")))));
}
const gekozenInt = () => $$("[data-int]").filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.dataset.int);

VIEWS.interesses = v => {
  const I = S.start.inst;
  zetKop("Wat vindt u interessant?", "Klik op alles wat u leuk vindt. U kunt het later altijd veranderen.", [{t:"Opslaan", ic:"vink", f:opslaan, hoofd:true}]);
  inhoud(`${tegels(I.interesses || [])}
    <div class="paneel" style="margin-top:1.4rem"><h2>Eigen onderwerpen</h2><p>Typ zelf woorden, gescheiden door een komma. Bijvoorbeeld: Elfstedentocht, PEC Zwolle, tuinieren</p>
    <input class="veld" id="eigen" style="width:100%" value="${esc(I.eigen_woorden || "")}"></div>
    <div class="onderaan"><button class="knop hoofd" type="button" id="opslaan2">${ic("vink")} Opslaan</button></div>`);
  bindDrukknoppen($("#inhoud"));
  $("#opslaan2").onclick = opslaan;
  async function opslaan(){ await bewaarInst({interesses: gekozenInt(), eigen_woorden: $("#eigen").value.trim()}); toast("Uw interesses zijn opgeslagen"); ga({soort:"aanbevolen"}); }
};

VIEWS.welkom = v => { ga({soort:"home"}); openSetup(); };

/* ---------------- Instellingen ---------------- */
VIEWS.instellingen = v => {
  const I = JSON.parse(JSON.stringify(S.start.inst));
  zetKop("Instellingen", "Pas de app aan zoals u het prettig vindt.", [{t:"Opslaan", ic:"vink", f:() => opslaan(), hoofd:true}]);
  const schakel = (sleutel, tekst) => `<button class="schakel" type="button" data-sleutel="${sleutel}" aria-pressed="${!!I[sleutel]}">${esc(tekst)}</button>`;
  const keuzes = (sleutel, opties) => `<div class="keuzes" data-sleutel="${sleutel}">${opties.map(o => `<button type="button" data-waarde='${JSON.stringify(o[0])}' aria-pressed="${I[sleutel] === o[0]}">${esc(o[1])}</button>`).join("")}</div>`;
  inhoud(`
    <div class="paneel" id="taalpaneel"><h2>Taal en land</h2><p>De taal van de app, en uit welk land het nieuws, de radio en de tv komen.</p>${taalLandHTML(I)}</div>
    <div class="paneel"><h2>Uw woonplaats</h2><p>Voor het nieuws dichtbij huis en het weer. Nieuws uit uw eigen stad staat altijd bovenaan.</p>${plaatsBlok(I)}
      <div class="schakels" style="margin-top:1rem">${schakel("regio_alleen_stad", "Alleen nieuws uit mijn eigen stad (niet uit de rest van de regio)")}</div></div>
    <div class="paneel"><h2>Licht of donker</h2><p>Kies wat voor u het prettigst leest. U ziet het meteen. ‘Automatisch’ volgt de instelling van Windows.</p>${themaKeuzeHTML(I.thema || "auto")}
      <div class="schakels" style="margin-top:1rem">${schakel("hoog_contrast", "Hoog contrast: gele letters op zwart")}${schakel("afbeeldingen", "Foto's tonen")}${schakel("uitslagen", "Voetbaluitslagen op de voorpagina")}${schakel("eenvoudig", "Eenvoudige weergave: alleen grote knoppen")}</div></div>
    <div class="paneel" id="stijlpaneel"><h2>Uw eigen stijl</h2><p>Maak de app zoals u hem het prettigst vindt. U ziet het meteen.</p>
      <p class="instlabel">Kleur</p>${keuzes("accent", [["blauw", "Blauw"], ["groen", "Groen"], ["paars", "Paars"], ["rood", "Rood"], ["grijs", "Grijs"]])}
      <p class="instlabel">Lettertype</p>${keuzes("lettertype", [["standaard", "Standaard"], ["duidelijk", "Extra duidelijk"], ["klassiek", "Klassiek"]])}
      <p class="instlabel">Ruimte tussen de regels</p>${keuzes("regelafstand", [["normaal", "Normaal"], ["ruim", "Ruim"], ["extra", "Extra ruim"]])}
      <p class="instlabel">Ruimte tussen de letters</p>${keuzes("letterafstand", [["normaal", "Normaal"], ["ruim", "Ruim"]])}
      <div class="schakels" style="margin-top:1.1rem">${schakel("knoppen_groot", "Grotere knoppen")}${schakel("grote_cursor", "Grote muisaanwijzer")}${schakel("klok12", "Klok met AM en PM (12 uur)")}</div></div>
    <div class="paneel"><h2>Op de voorpagina</h2><p>Kies wat u op de voorpagina wilt zien.</p>
      <div class="schakels">${schakel("home_carrousel", "Grote foto’s bovenaan")}${schakel("home_inhetkort", "‘In het kort’")}${schakel("home_interesses", "‘Uw interesses’")}${schakel("home_snel", "Snelknoppen (voetbal, radio, spellen)")}</div></div>
    <div class="paneel"><h2>Geluiden en beweging</h2><p>Zachte geluidjes als u ergens op klikt, en vloeiende overgangen tussen de schermen.</p>
      <div class="schakels">${schakel("geluiden", "Geluidjes laten horen")}${schakel("animaties", "Bewegingen en vloeiende overgangen")}</div>
      <p style="margin:1.1rem 0 .5rem;font-weight:600">Hoe hard?</p><div class="rij">${keuzes("geluid_volume", [["zacht", "Zacht"], ["normaal", "Normaal"], ["luid", "Luid"]])}
      <button class="knop" type="button" id="geluidproef">${ic("noot")} Laat horen</button></div></div>
    <div class="paneel"><h2>Grootte van de letters</h2><p>U kunt dit ook altijd in het menu veranderen met A− en A+.</p>
      <div class="rij"><button class="knop" type="button" id="fsmin">A− Kleiner</button><button class="knop" type="button" id="fsplus">A+ Groter</button>
      <span id="voorbeeld" style="font-family:var(--lees)">Zo ziet de tekst eruit.</span></div></div>
    <div class="paneel"><h2>Regionale omroep</h2><p>Meestal kiest de app deze vanzelf.</p>
      <select class="veld" id="omroep">${S.start.omroepen.map(o => `<option value="${esc(o.id)}"${o.id === I.omroep ? " selected" : ""}>${esc(o.naam)}</option>`).join("")}</select></div>
    <div class="paneel"><h2>Onderwerpen</h2><p>Kies welke onderwerpen bovenaan en in het menu staan.</p>
      <div class="schakels">${S.start.rubrieken.map(r => `<button class="schakel" type="button" data-rub="${esc(r.id)}" aria-pressed="${(I.rubrieken || []).includes(r.id)}">${esc(r.naam)}</button>`).join("")}</div></div>
    <div class="paneel"><h2>Uw interesses</h2><p>Hiermee kiest de app de berichten bij ‘Voor u’.</p><button class="knop" type="button" data-ga="interesses">${ic("hart")} Interesses kiezen</button></div>
    <div class="paneel"><h2>Ochtendoverzicht en meldingen</h2><p>‘s Ochtends ziet u eerst een kort overzicht. Bij weeralarm of nieuws over uw woonplaats krijgt u een melding op het scherm.</p>
      <div class="schakels">${schakel("ochtendoverzicht", "Ochtendoverzicht laten zien")}${schakel("meldingen", "Meldingen bij belangrijk nieuws")}</div>
      <div class="rij" style="margin-top:.8rem"><button class="knop" type="button" id="ochtendnu">${ic("klok")} Ochtendoverzicht nu bekijken</button>${S.start.windows ? `<button class="knop" type="button" id="proefmelding">${ic("bel")} Proefmelding sturen</button>` : ""}</div></div>
    <div class="paneel"><h2>Nieuws vanzelf bijwerken</h2>${keuzes("verversen_minuten", [[10, "Elke 10 minuten"], [15, "Elke 15 minuten"], [30, "Elke 30 minuten"], [0, "Niet"]])}</div>
    <div class="paneel"><h2>Voorlezen</h2><p>Kies de stem die u het prettigst vindt. Klik op ‘Luister’ om de stem te horen.</p>
      ${S.start.edge ? "" : `<p class="melding">De natuurlijke stemmen zijn op deze computer nog niet geïnstalleerd. Ze komen er vanzelf bij als het programma opnieuw gemaakt wordt met maak_exe.bat (of: pip install edge-tts).</p>`}
      <div class="stemmen">${S.start.stemmen.filter(s => S.start.edge || s.id === "windows").map(s => `<div class="stemkaart"><button class="stemkies" type="button" data-stem="${esc(s.id)}" aria-pressed="${s.id === I.stem || (!S.start.edge && s.id === "windows")}"><b>${esc(s.naam)}</b><span>${esc(s.sub)}</span></button>
        <button class="knop klein" type="button" data-proefstem="${esc(s.id)}">${ic("play")} Luister</button></div>`).join("")}</div>
      <p style="margin:1.1rem 0 .5rem;font-weight:600">Snelheid</p>${keuzes("voorleessnelheid", [["langzaam", "Langzaam"], ["normaal", "Normaal"], ["snel", "Snel"]])}
      <div class="schakels" style="margin-top:1rem">${schakel("meescrollen", "Meescrollen en de alinea laten oplichten tijdens het voorlezen")}</div></div>
    <div class="paneel"><h2>Privacy</h2><p>Wat u leest en bewaart, blijft alleen op deze computer.</p><button class="knop" type="button" id="wis">Leesgeschiedenis en aanbevelingen wissen</button></div>
    <div class="paneel"><h2>Hulp en problemen</h2><p>Werkt er iets niet? Test alle onderdelen, of maak een rapport voor een helper.</p>
      <label class="veldlabel" for="hulpmail">E-mailadres van een helper, bijvoorbeeld een kind of kleinkind</label>
      <input class="veld" id="hulpmail" type="email" style="width:100%;max-width:30rem" value="${esc(I.hulp_email || "")}" placeholder="naam@voorbeeld.nl">
      <div class="rij" style="margin-top:1rem"><button class="knop" type="button" data-ga="controle">${ic("vink")} Alle onderdelen testen</button>
      <button class="knop" type="button" id="meldprobleem">${ic("waarschuwing")} Probleem melden</button>
      <button class="knop" type="button" id="logmap">Map met het logboek openen</button></div></div>
    <div class="paneel"><h2>Alles terugzetten</h2><p>Is er per ongeluk iets vreemds ingesteld? Hiermee zet u de weergave en instellingen terug zoals ze eerst waren. Uw woonplaats, interesses en bewaarde artikelen blijven bewaard.</p>
      <button class="knop" type="button" id="reset">${ic("reset")} Instellingen terugzetten</button></div>
    <div class="paneel"><h2>Over deze app</h2><p>Nieuws voor Iedereen, versie ${esc(S.start.versie_app)}. Nieuws van de NOS en de regionale omroepen, het weer van Open-Meteo, weerwaarschuwingen van MeteoAlarm.</p>
      <div class="rij"><button class="knop" type="button" id="welkomopnieuw">${ic("ster")} Welkomstrondleiding opnieuw doen</button>
      ${S.start.update_ingesteld ? `<button class="knop" type="button" id="updatenu">${ic("download")} Controleren op een nieuwe versie</button>` : ""}</div></div>
    <div class="onderaan"><button class="knop hoofd" type="button" id="opslaan2">${ic("vink")} Opslaan</button></div>`);
  bindTaalLand($("#taalpaneel"));
  /* eigen stijl meteen laten zien */
  const stijlNu = () => {
    const druk = s => { const e = document.querySelector(`.schakel[data-sleutel="${s}"]`); return e ? e.getAttribute("aria-pressed") === "true" : I[s]; };
    pasStijlToe({...I, accent:waarde("accent"), lettertype:waarde("lettertype"), regelafstand:waarde("regelafstand"), letterafstand:waarde("letterafstand"),
      knoppen_groot:druk("knoppen_groot"), grote_cursor:druk("grote_cursor"), klok12:druk("klok12")});
  };
  $("#stijlpaneel").addEventListener("click", () => setTimeout(stijlNu, 0));
  v.opruimen = () => pasStijlToe(S.start.inst);   /* niet opgeslagen? dan weer zoals het was */
  const plaatsOk = bindPlaats(I);
  bindDrukknoppen($("#inhoud"));
  bindThemaKeuze($("#inhoud"), I, true);
  $("#geluidproef").onclick = () => GELUID.speel("nieuws", {altijd:true, volume:waarde("geluid_volume")});
  $("#welkomopnieuw").onclick = () => openSetup();
  const fs = () => { $("#voorbeeld").style.fontSize = Math.round(I.tekstgrootte * 1.17) + "px"; };
  fs();
  $("#fsmin").onclick = () => { I.tekstgrootte = Math.max(12, I.tekstgrootte - 2); fs(); };
  $("#fsplus").onclick = () => { I.tekstgrootte = Math.min(40, I.tekstgrootte + 2); fs(); };
  const proefTekst = "Goedemorgen! Het is nu 09:45. Vandaag wordt het 8°, met 40% kans op regen. Feyenoord won gisteren met 2-1.";
  $$("[data-stem]").forEach(b => b.addEventListener("click", () => { I.stem = b.dataset.stem; $$("[data-stem]").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false")); }));
  $$("[data-proefstem]").forEach(b => b.onclick = () => { const st = b.dataset.proefstem; S.start.inst.voorleessnelheid = waarde("voorleessnelheid"); leesVoor(proefTekst, {stem: st, snelheid: waarde("voorleessnelheid")}); });
  let wisZeker = false;
  $("#wis").onclick = async () => {
    if (!wisZeker){ wisZeker = true; $("#wis").textContent = "Weet u het zeker? Klik nog een keer om te wissen"; return; }
    await api("/api/wis", {}); $("#wis").textContent = "✓ Gewist"; wisZeker = false;
  };
  $("#opslaan2").onclick = () => opslaan();
  $("#ochtendnu").onclick = () => ochtendCheck(true);
  $("#meldprobleem").onclick = () => { S.start.inst.hulp_email = $("#hulpmail").value.trim(); probleemMelden(); };
  $("#logmap").onclick = async () => { const r = await api("/api/logmap", {}).catch(() => ({ok:false})); if (!r.ok) toast("De map kon niet worden geopend"); };
  if ($("#proefmelding")) $("#proefmelding").onclick = async () => { const r = await api("/api/testmelding", {}).catch(() => ({ok:false})); toast(r.ok ? "Er is een proefmelding gestuurd" : "Meldingen werken niet op deze computer"); };
  if ($("#updatenu")) $("#updatenu").onclick = () => updateCheck(true);
  $("#reset").onclick = () => dialoog("Instellingen terugzetten?", "<p>De letters, kleuren, onderwerpen en andere instellingen worden teruggezet. Uw woonplaats, interesses en bewaarde artikelen blijven bewaard.</p>",
    [{t:"Annuleren"}, {t:"Ja, terugzetten", ic:"reset", hoofd:true, f: async () => { S.start = await api("/api/reset", {}); pasToe(); toast("De instellingen zijn teruggezet"); gaNaar("home"); }}]);
  function waarde(sleutel){ const b = document.querySelector(`.keuzes[data-sleutel="${sleutel}"] [aria-pressed="true"]`); return b ? JSON.parse(b.dataset.waarde) : I[sleutel]; }
  async function opslaan(){
    if (!plaatsOk()){ toast("Kies eerst uw woonplaats uit de lijst"); $("#hoofd").scrollTop = 0; return; }
    const druk = s => document.querySelector(`.schakel[data-sleutel="${s}"]`).getAttribute("aria-pressed") === "true";
    await bewaarInst({woonplaats:I.woonplaats, provincie:I.provincie, lat:I.lat, lon:I.lon, omroep:$("#omroep").value,
      tekstgrootte:I.tekstgrootte, afbeeldingen:druk("afbeeldingen"), hoog_contrast:druk("hoog_contrast"), uitslagen:druk("uitslagen"), ochtendoverzicht:druk("ochtendoverzicht"), meldingen:druk("meldingen"),
      eenvoudig:druk("eenvoudig"), meescrollen:druk("meescrollen"), hulp_email:$("#hulpmail").value.trim(),
      geluiden:druk("geluiden"), animaties:druk("animaties"), geluid_volume:waarde("geluid_volume"),
      thema:I.thema, stem:I.stem, verversen_minuten:waarde("verversen_minuten"), voorleessnelheid:waarde("voorleessnelheid"),
      accent:waarde("accent"), lettertype:waarde("lettertype"), regelafstand:waarde("regelafstand"), letterafstand:waarde("letterafstand"),
      knoppen_groot:druk("knoppen_groot"), grote_cursor:druk("grote_cursor"), klok12:druk("klok12"),
      regio_alleen_stad:druk("regio_alleen_stad"), home_carrousel:druk("home_carrousel"), home_inhetkort:druk("home_inhetkort"), home_interesses:druk("home_interesses"), home_snel:druk("home_snel"),
      rubrieken:$$("[data-rub]").filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.dataset.rub)});
    GELUID.speel("bewaar"); toast("De instellingen zijn opgeslagen");
    gaNaar("home");
  }
};

VIEWS.hulp = v => {
  zetKop("Hulp", "Zo werkt de app");
  inhoud(`<div class="paneel hulp"><ul>
    <li><b>Voorpagina.</b> Bovenaan ziet u het belangrijkste nieuws met een grote foto. Met de pijlen bladert u verder. Klik op de foto om het bericht te lezen.</li>
    <li><b>Onderwerpen.</b> Klik op een knop in de rij bovenaan, bijvoorbeeld Sport. Met ‘Menu’ linksboven ziet u alles op een rij.</li>
    <li><b>Voor u.</b> Berichten die bij uw interesses passen. Onder elk artikel kunt u aangeven of u meer of minder van dat soort nieuws wilt.</li>
    <li><b>Bewaren.</b> Klik in een artikel op ‘Bewaren’. U vindt het terug onder ‘Bewaard’, ook zonder internet.</li>
    <li><b>Oud nieuws zoeken.</b> Klik bovenaan op ‘Zoeken’. Typ een woord, of kies een dag.</li>
    <li><b>Voorlezen.</b> Klik op ‘Voorlezen’. Met ‘Stoppen’ onderaan stopt het voorlezen.</li>
    <li><b>Grotere letters.</b> Open het menu en klik op A+. Bij Instellingen kiest u een lichte of donkere weergave, of de eenvoudige weergave met alleen grote knoppen.</li>
    <li><b>Teletekst.</b> Typ een paginanummer met de grote cijfertoetsen, net als met de afstandsbediening.</li>
    <li><b>Luisteren.</b> Luister live naar de radio, of laat de app het nieuws één voor één voorlezen.</li>
    <li><b>Puzzels.</b> Elke dag een nieuwe sudoku en woordzoeker.</li>
    <li><b>Delen.</b> Klik in een artikel op ‘Delen’ om het per e-mail naar familie of vrienden te sturen.</li>
    <li><b>Terug.</b> Met de knop ‘Terug’ of de Esc-toets gaat u terug.</li>
  </ul><p class="tijd">Nieuws van de NOS en de regionale omroepen. Het weer komt van Open-Meteo.</p></div>
  <div class="paneel"><h2>Werkt er iets niet?</h2><p>Test alle onderdelen, of maak een rapport dat u naar een helper kunt sturen.</p>
    <div class="rij"><button class="knop" type="button" data-ga="controle">${ic("vink")} Alle onderdelen testen</button><button class="knop hoofd" type="button" id="hulpprobleem">${ic("waarschuwing")} Probleem melden</button></div></div>`);
  $("#hulpprobleem").onclick = probleemMelden;
};

/* ======================================================================
   Extra's: voorlezen, radio, Teletekst, puzzels, ochtendoverzicht, delen
   ====================================================================== */

/* ---------------- Voorlezen (ook voor de radio-modus) ---------------- */
let stemmen = [];
function laadStemmen(){ if (window.speechSynthesis) stemmen = speechSynthesis.getVoices(); }
if (window.speechSynthesis){ laadStemmen(); speechSynthesis.onvoiceschanged = laadStemmen; }
function nlStem(){ const nl = stemmen.filter(s => /^nl/i.test(s.lang)); return nl.find(s => /natural|online/i.test(s.name)) || nl[0]; }
const RM = {aan:false, pauze:false, items:[], i:0, bron:"algemeen"};

const spraakAudio = new Audio();
function delenVan(tekst){
  const alineas = String(tekst).split(/\n\s*\n/).map(a => a.replace(/\s+/g, " ").trim()).filter(Boolean);
  const uit = []; let buf = "";
  for (const a of alineas){
    const stukken = a.length > 650 ? (a.match(/[^.!?]+[.!?]*/g) || [a]) : [a];
    for (const s of stukken){ if ((buf + " " + s).length > 650 && buf){ uit.push(buf); buf = ""; } buf = buf ? buf + " " + s : s.trim(); }
    if (buf.length > 220){ uit.push(buf); buf = ""; }
  }
  if (buf) uit.push(buf);
  return uit.length ? uit : [String(tekst)];
}
/* Leest een tekst voor. Eerst met een natuurlijke stem (via het programma), anders met de stem van de computer. */
function spreek(tekst, klaar, opties){
  if (typeof tSpraak === "function") tekst = tSpraak(tekst);
  S.spraakId = (S.spraakId || 0) + 1; const mijn = S.spraakId;
  stilLokaal();
  opties = opties || {};
  /* Een lijst met stukken (bijv. titel + alinea's) houdt bij welk stuk wordt voorgelezen, voor het meescrollen */
  const lijst = Array.isArray(tekst) ? tekst.flatMap((p, idx) => delenVan(p).map(x => ({x, idx}))) : delenVan(tekst).map(x => ({x, idx:-1}));
  const delen = lijst.map(d => d.x); let i = 0;
  const haal = k => api("/api/spraak", {tekst: delen[k], stem: opties.stem, snelheid: opties.snelheid}).catch(() => ({soort:"tekst", tekst: delen[k]}));
  let volgende = haal(0), binnen = false;
  volgende.then(() => { binnen = true; });
  const verder = async () => {
    if (S.spraakId !== mijn) return;
    if (i >= delen.length){ S.spraakDeel = null; if (klaar) klaar(); return; }
    S.spraakDeel = {i, n: delen.length, laden: !binnen};
    if (!binnen) werkBalkenBij();
    const r = await volgende;
    if (S.spraakId !== mijn) return;
    S.spraakDeel = {i: i + 1, n: delen.length, laden: false}; werkBalkenBij();
    if (opties.bijDeel) opties.bijDeel(lijst[i].idx);
    i++; if (i < delen.length){ binnen = false; volgende = haal(i); volgende.then(() => { binnen = true; }); }
    if (r.soort === "audio"){
      S.spraak = "audio";
      spraakAudio.src = r.url;
      spraakAudio.onended = verder;
      spraakAudio.onerror = () => { if (S.spraakId === mijn) lokaalSpreken(r.tekst, verder, mijn); };
      spraakAudio.play().catch(() => { if (S.spraakId === mijn) lokaalSpreken(r.tekst, verder, mijn); });
    } else lokaalSpreken(r.tekst, verder, mijn);
  };
  verder();
}
function lokaalSpreken(tekst, klaar, mijn){
  const af = () => { if (S.spraakId === mijn) klaar(); };
  const snel = {langzaam:.85, normaal:.95, snel:1.15}[S.start.inst.voorleessnelheid] || .95;
  const stem = window.speechSynthesis && nlStem();
  if (stem){
    S.spraak = "browser";
    const zinnen = tekst.match(/[^.!?]+[.!?]*/g) || [tekst];
    zinnen.forEach((z, k) => { const u = new SpeechSynthesisUtterance(z); u.voice = stem; u.lang = stem.lang; u.rate = snel;
      if (k === zinnen.length - 1) u.onend = af;
      speechSynthesis.speak(u); });
  } else {
    S.spraak = "server";
    api("/api/voorlezen", {tekst}).then(r => {
      if (S.spraakId !== mijn) return;
      if (!r.ok){ S.spraak = null; RM.aan = false; S.voorlezen = false; werkBalkenBij(); toast("Voorlezen is op deze computer helaas niet beschikbaar"); return; }
      S.spraakTimer = setInterval(async () => {
        if (S.spraakId !== mijn){ clearInterval(S.spraakTimer); return; }
        const s = await api("/api/spraakstatus").catch(() => ({bezig:false}));
        if (!s.bezig && S.spraakId === mijn){ clearInterval(S.spraakTimer); af(); }
      }, 1000);
    }).catch(() => {});
  }
}
function stilLokaal(){
  if (window.speechSynthesis) speechSynthesis.cancel();
  spraakAudio.onended = null; spraakAudio.onerror = null; spraakAudio.pause();
  clearInterval(S.spraakTimer);
  if (S.spraak === "server") api("/api/stop", {}).catch(() => {});
  S.spraak = null;
}
function stilte(){ S.spraakId = (S.spraakId || 0) + 1; stilLokaal(); }
function leesVoor(tekst, opties){
  stopRadio(); RM.aan = false; S.voorlezen = true; werkBalkenBij();
  spreek(tekst, () => { S.voorlezen = false; S.spraak = null; werkBalkenBij(); markeerAlinea(-1); }, opties);
}
/* Laat de alinea oplichten die wordt voorgelezen, en scrolt mee */
function markeerAlinea(idx){
  $$(".arttekst .leest, .arttitel.leest").forEach(e => e.classList.remove("leest"));
  if (idx < 0 || S.start.inst.meescrollen === false) return;
  const el = idx === 0 ? $(".arttitel") : $$("#arttekst p")[idx - 1];
  if (!el) return;
  el.classList.add("leest");
  el.scrollIntoView({block:"center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"});
}
function stopSpraak(){ S.spraakDeel = null; stilte(); RM.aan = false; S.voorlezen = false; werkBalkenBij(); markeerAlinea(-1); }

/* ---------------- Radio-modus: het nieuws achter elkaar voorgelezen ---------------- */
async function startRadiomodus(bron){
  stopRadio(); stopSpraak();
  toast("Het nieuws wordt klaargezet…");
  let items = [];
  try { items = bron === "aanbevolen" ? (await api("/api/aanbevolen")).items : (await api("/api/rubriek?id=" + encodeURIComponent(bron))).items; }
  catch(e){ toast("Het nieuws kon niet worden opgehaald"); return; }
  if (!items || !items.length){ toast("Er zijn nu geen berichten om voor te lezen"); return; }
  Object.assign(RM, {aan:true, pauze:false, items:items.slice(0, 15), i:0, bron});
  rmSpreek();
}
function rmSpreek(){
  if (!RM.aan) return;
  if (RM.i >= RM.items.length){ RM.aan = false; werkBalkenBij(); toast("Dat was het nieuws."); return; }
  RM.pauze = false; werkBalkenBij();
  const it = RM.items[RM.i];
  const tekst = (RM.i === 0 ? "Hier is het nieuws. " : "") + `Bericht ${RM.i + 1}. ${it.titel}. ${it.samenvatting || ""}`;
  spreek(tekst, () => { if (RM.aan && !RM.pauze){ RM.i++; setTimeout(rmSpreek, 700); } });
}
function rmStap(n){ RM.i = Math.max(0, Math.min(RM.items.length - 1, RM.i + n)); rmSpreek(); }
function rmPauze(){ if (RM.pauze) rmSpreek(); else { RM.pauze = true; stilte(); werkBalkenBij(); } }

/* ---------------- Live radio ---------------- */
const speler = new Audio(); speler.preload = "none";
function volume(stap){ S.volume = Math.max(.1, Math.min(1, (S.volume ?? .8) + stap)); speler.volume = S.volume; toast(`Volume ${Math.round(S.volume * 100)}%`); }

/* De balk onderin: wat er nu te horen is */
function werkBalkenBij(){
  const b = $("#spraakbalk"); if (!b) return;
  let h = "";
  if (RM.aan){
    h = `<span>${ic("luid")} Bericht ${RM.i + 1} van ${RM.items.length}</span>
      <button class="knop" type="button" data-rm="-1" aria-label="Vorig bericht">${ic("vorige")}</button>
      <button class="knop" type="button" data-rm="p">${ic(RM.pauze ? "play" : "pauze")} ${RM.pauze ? "Verder" : "Pauze"}</button>
      <button class="knop" type="button" data-rm="1" aria-label="Volgend bericht">${ic("volgende")}</button>
      <button class="knop" type="button" data-rm="lees">Lees dit bericht</button>
      <button class="knop" type="button" data-rm="stop">${ic("stop")} Stoppen</button>`;
  } else if (S.voorlezen){
    const dl = S.spraakDeel;
    h = dl && dl.laden ? `<span class="sb-laden"><i class="draai" aria-hidden="true"></i>${dl.i === 0 ? "Even geduld, de stem wordt klaargemaakt…" : "Het volgende stuk wordt klaargemaakt…"}</span>`
                       : `<span>${ic("luid")} Bezig met voorlezen${dl && dl.n > 1 ? ` (deel ${Math.min(dl.i, dl.n)} van ${dl.n})` : ""}</span>`;
    h += `<button class="knop" type="button" data-rm="stop">${ic("stop")} Stoppen</button>`;
  } else if (S.radio){
    h = S.radioLaden ? `<span class="sb-laden"><i class="draai" aria-hidden="true"></i>Verbinden met ${esc(S.radio.naam)}…</span>` : `<span>${ic("radio")} Nu aan: ${esc(S.radio.naam)}</span>`;
    h += `<button class="knop" type="button" data-rm="zachter">Zachter</button>
      <button class="knop" type="button" data-rm="harder">Harder</button><button class="knop" type="button" data-rm="radiostop">${ic("stop")} Stoppen</button>`;
  }
  const dl = S.spraakDeel;
  if (h && (S.voorlezen || RM.aan) && dl) h += `<div class="sb-voortgang${dl.laden ? " laden" : ""}" aria-hidden="true"><i style="width:${Math.round(100 * dl.i / dl.n)}%"></i></div>`;
  b.innerHTML = h; b.hidden = !h;
}
document.addEventListener("click", e => {
  const k = e.target.closest("[data-rm]"); if (!k) return;
  const a = k.dataset.rm;
  if (a === "stop") stopSpraak();
  else if (a === "p") rmPauze();
  else if (a === "lees"){ const it = RM.items[RM.i]; stopSpraak(); openArtikel(RM.items.indexOf(it), RM.items); }
  else if (a === "zachter") volume(-.15);
  else if (a === "harder") volume(.15);
  else if (a === "radiostop") stopRadio();
  else rmStap(+a);
});

/* ---------------- Teletekst ---------------- */
VIEWS.teletekst = v => {
  const L = S.start.land;
  if (!L.teletekst && L.teletekst_extern){
    zetKop("Teletekst", "De teletekst van de ARD opent in een eigen, groot venster.");
    inhoud(`<div class="tvtegels"><button class="tvtegel" type="button" data-kijk="${esc(L.teletekst_extern)}" style="--c:#1D4A87">
      <span class="tvnr">${ic("teletekst")}</span><span class="tvtekst"><b>ARD Text</b><span>Nieuws, sport, weer en tv-gids, net als op de televisie</span></span><span class="tvplay">${ic("play")} Openen</span></button></div>
      <p class="uitleg">Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app.</p>`);
    $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
    return;
  }
  if (!L.teletekst){ ga({soort:"home"}); return; }
  toonTeletekst(v, "Teletekst", v.p || S.ttLaatste || "101", "Typ een paginanummer met de cijfers, of klik op een nummer in de pagina.");
};
VIEWS.verkeer = v => toonTeletekst(v, "Files en verkeer", v.p || "730", "Bron: ANWB, via NOS Teletekst. Met ‘Volgend deel’ ziet u meer files.");
function toonTeletekst(v, titel, pagina, sub){
  zetKop(titel, sub, [{t:"Volledig scherm", ic:"vergroot", f:() => ttVolledig(true), hoofd:true},
                      {t:"Pagina voorlezen", ic:"luid", f:() => { const el = $("#ttscherm pre"); if (el) leesVoor(el.innerText.replace(/[^\S\n]+/g, " ")); }}]);
  const fav = [["101","Nieuws"],["102","Binnenland"],["103","Buitenland"],["601","Sport"],["702","Weer"],["730","Verkeer"]];
  inhoud(`<div class="ttwrap"><div class="ttscherm" id="ttscherm"><div class="laden" style="color:#bbb">Even geduld…</div></div>
    <div class="ttvolbalk" aria-label="Teletekst bediening">
      <span class="ttvolnr" id="ttnummer2" aria-live="polite">${esc(pagina)}</span>
      <button class="knop" type="button" id="ttvolvorige">${ic("vorig")} Vorige</button><button class="knop" type="button" id="ttvolvolgende">Volgende ${ic("verder")}</button>
      <span class="ttvolhint">Typ een paginanummer met de cijfertoetsen. Pijltjes: vorige en volgende pagina. Esc: terug.</span>
      <button class="knop hoofd" type="button" id="ttvoldicht">${ic("verklein")} Klein scherm</button>
    </div>
    <aside class="afstand" aria-label="Afstandsbediening">
      <div class="ttnummer" id="ttnummer" aria-live="polite">${esc(pagina)}</div>
      <div class="toetsen">${[1,2,3,4,5,6,7,8,9].map(n => `<button type="button" data-cijfer="${n}">${n}</button>`).join("")}
        <button type="button" data-cijfer="wis" aria-label="Wissen">${ic("kruis")}</button><button type="button" data-cijfer="0">0</button><button type="button" data-cijfer="ok" class="ok">OK</button></div>
      <div class="ttnav"><button class="knop" type="button" id="ttvorige">${ic("vorig")} Vorige</button><button class="knop" type="button" id="ttvolgende">Volgende ${ic("verder")}</button></div>
      <div class="ttnav" id="ttsubnav" hidden><button class="knop klein" type="button" id="ttsubvorige">${ic("vorig")} Vorig deel</button><button class="knop klein" type="button" id="ttsubvolgende">Volgend deel ${ic("verder")}</button></div>
      <div class="ttsnel" id="ttsnel"></div>
      <div class="ttfav">${fav.map(([p, n]) => `<button class="knop klein" type="button" data-ttp="${p}"><b>${p}</b> ${n}</button>`).join("")}</div>
    </aside></div>`);
  S.ttInvoer = "";
  $("#ttvoldicht").onclick = () => ttVolledig(false);
  $("#ttvolvorige").onclick = () => $("#ttvorige").click();
  $("#ttvolvolgende").onclick = () => $("#ttvolgende").click();
  $$("[data-cijfer]").forEach(b => b.onclick = () => ttToets(b.dataset.cijfer, v));
  $$("[data-ttp]").forEach(b => b.onclick = () => laadTT(b.dataset.ttp, v));
  $("#ttscherm").addEventListener("click", e => { const a = e.target.closest("[data-tt]"); if (a) laadTT(a.dataset.tt, v); });
  return laadTT(pagina, v);
}
function ttToets(t, v){
  if (t === "wis"){ S.ttInvoer = S.ttInvoer.slice(0, -1); }
  else if (t === "ok"){ if (S.ttInvoer.length === 3) laadTT(S.ttInvoer, v); return; }
  else if (S.ttInvoer.length < 3) S.ttInvoer += t;
  ttNummer((S.ttInvoer + "___").slice(0, 3));
  if (S.ttInvoer.length === 3){ const p = S.ttInvoer; setTimeout(() => laadTT(p, v), 250); }
}
async function laadTT(p, v){
  S.ttInvoer = "";
  ttNummer(p);
  let d;
  try { d = await api("/api/teletekst?p=" + encodeURIComponent(p)); }
  catch(e){ if (S.view === v && $("#ttscherm")) $("#ttscherm").innerHTML = `<pre class="tt"><span class="red">Pagina ${esc(p)} is niet beschikbaar.</span>\n\nKies een ander nummer.</pre>`; ttPas(); return; }
  if (S.view !== v || !$("#ttscherm")) return;
  v.p = p; if (v.soort === "teletekst") S.ttLaatste = p;
  $("#ttscherm").innerHTML = `<pre class="tt">${d.inhoud}</pre>`;
  const zet = (id, doel) => { const b = $(id); b.disabled = !doel; b.onclick = () => doel && laadTT(doel, v); };
  zet("#ttvorige", d.vorige); zet("#ttvolgende", d.volgende);
  if ($("#ttvolvorige")){ $("#ttvolvorige").disabled = !d.vorige; $("#ttvolvolgende").disabled = !d.volgende; }
  $("#ttsubnav").hidden = !d.vorigesub && !d.volgendesub;
  zet("#ttsubvorige", d.vorigesub); zet("#ttsubvolgende", d.volgendesub);
  const kleuren = ["rood", "groen", "geel", "blauw"];
  $("#ttsnel").innerHTML = d.snel.map((s, i) => `<button type="button" class="ttkleur ${kleuren[i]}" data-ttp="${esc(s.pagina)}">${esc(s.titel || s.pagina)}</button>`).join("");
  $$("#ttsnel [data-ttp]").forEach(b => b.onclick = () => laadTT(b.dataset.ttp, v));
  ttPas();
}
function ttPas(){
  const s = $("#ttscherm"), pre = $("#ttscherm pre"); if (!s || !pre) return;
  const breedte = s.clientWidth - 40;
  if (document.body.classList.contains("ttvol")){
    const regels = Math.max(24, pre.textContent.split("\n").length), hoogte = s.clientHeight - 40;
    pre.style.fontSize = Math.max(14, Math.min(breedte / (40 * 0.62), hoogte / (regels * 1.22))) + "px";
  } else pre.style.fontSize = Math.max(14, Math.min(36, breedte / (40 * 0.62))) + "px";
}
function ttNummer(t){ ["#ttnummer", "#ttnummer2"].forEach(id => { const el = $(id); if (el) el.textContent = t; }); herstart($("#ttnummer2"), "pop"); }
/* Teletekst over het hele scherm, zoals op de televisie */
async function ttVolledig(aan){
  if (document.body.classList.contains("ttvol") === aan) return;
  document.body.classList.toggle("ttvol", aan);
  if (aan && !S.volledig){ S.ttZetteVol = true; await volledigScherm(false, true); }
  else if (!aan && S.ttZetteVol){ S.ttZetteVol = false; if (S.volledig) await volledigScherm(false, true); }
  [50, 300, 700].forEach(ms => setTimeout(ttPas, ms));
}
window.addEventListener("resize", ttPas);
document.addEventListener("keydown", e => {
  if (!["teletekst", "verkeer"].includes(S.view.soort) || e.target.matches("input,textarea")) return;
  if (/^[0-9]$/.test(e.key)) ttToets(e.key, S.view);
  else if (e.key === "Backspace") ttToets("wis", S.view);
  else if (e.key === "ArrowLeft" && $("#ttvorige") && !$("#ttvorige").disabled){ e.preventDefault(); $("#ttvorige").click(); }
  else if (e.key === "ArrowRight" && $("#ttvolgende") && !$("#ttvolgende").disabled){ e.preventDefault(); $("#ttvolgende").click(); }
  else if (e.key === "Escape" && document.body.classList.contains("ttvol")){ e.stopImmediatePropagation(); ttVolledig(false); }
  else if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.altKey) ttVolledig(!document.body.classList.contains("ttvol"));
});

/* ---------------- Waarschuwingen ---------------- */
function waarschuwingBanner(lijst){
  if (!lijst || !lijst.length) return "";
  return `<div class="waarschuwingen">${lijst.slice(0, 3).map(w => `<div class="wsch wsch-${esc(w.niveau)}" role="alert">${ic("waarschuwing")}<span>${esc(w.tekst)}</span></div>`).join("")}</div>`;
}

/* ---------------- Dialoogvenster ---------------- */
function dialoog(titel, html, knoppen){
  const el = document.createElement("div"); el.className = "dialoogscherm";
  el.innerHTML = `<div class="dialoogkaart" role="dialog" aria-modal="true" aria-label="${esc(titel)}"><h2>${esc(titel)}</h2>${html}<div class="rij dialoogknoppen"></div></div>`;
  const rij = el.querySelector(".dialoogknoppen");
  const sluit = () => { document.removeEventListener("keydown", esc_, true);
    if (animatiesAan()){ el.classList.add("dicht"); setTimeout(() => el.remove(), 200); } else el.remove(); };
  const esc_ = e => { if (e.key === "Escape"){ e.stopPropagation(); sluit(); } };
  (knoppen || [{t:"Sluiten"}]).forEach(k => { const b = document.createElement("button"); b.type = "button"; b.className = "knop" + (k.hoofd ? " hoofd" : ""); b.innerHTML = (k.ic ? ic(k.ic) : "") + esc(k.t);
    b.onclick = async () => { if (k.f){ const r = await k.f(el); if (r === false) return; } sluit(); }; rij.appendChild(b); });
  el.addEventListener("click", e => { if (e.target === el) sluit(); });
  document.addEventListener("keydown", esc_, true);
  document.body.appendChild(el);
  setTimeout(() => { const f = el.querySelector("input,textarea,button.hoofd,button"); if (f) f.focus(); }, 30);
  return el;
}

/* ---------------- Delen per e-mail ---------------- */
function deelArtikel(it){
  dialoog("Artikel delen per e-mail", `<p>Uw e-mailprogramma wordt geopend met dit bericht erin. U kunt het daarna nog aanpassen voordat u het verstuurt.</p>
    <p style="font-weight:700;margin:.8rem 0 .3rem">${esc(it.titel)}</p>
    <label class="veldlabel" for="deelaan">Naar wie? (e-mailadres, mag leeg blijven)</label>
    <input class="veld" id="deelaan" type="email" style="width:100%" placeholder="bijvoorbeeld kleinkind@voorbeeld.nl">`,
    [{t:"Annuleren"}, {t:"E-mail openen", ic:"mail", hoofd:true, f: async el => {
      const r = await api("/api/mail", {id: it.id, aan: el.querySelector("#deelaan").value}).catch(() => ({ok:false}));
      toast(r.ok ? "Uw e-mailprogramma wordt geopend" : "Het e-mailprogramma kon niet worden geopend");
    }}]);
}

/* ---------------- Ochtendoverzicht ---------------- */
async function ochtendCheck(altijd){
  const d = await api("/api/ochtend" + (altijd ? "?altijd=1" : "")).catch(() => null);
  if (!d || !d.toon || $("#ochtend")) return;
  const el = document.createElement("div"); el.id = "ochtend"; el.className = "dialoogscherm";
  el.innerHTML = `<div class="dialoogkaart ochtendkaart" role="dialog" aria-modal="true" aria-labelledby="ochtendtitel">
    <p class="tijd" style="font-size:1rem">${esc(d.datum)}</p><h1 id="ochtendtitel">Goedemorgen</h1>
    ${d.weer ? `<div class="ochtendweer">${weerIcoon(d.weer.code, true)}<div><b>Vandaag ${d.weer.min}° tot ${d.weer.max}°</b><span>${esc(d.weer.omschr)}${d.weer.regen != null ? `, kans op regen ${d.weer.regen}%` : ""}${d.plaats ? ` in ${esc(d.plaats)}` : ""}</span></div></div>` : ""}
    ${waarschuwingBanner(d.waarschuwingen)}
    <h2>Het belangrijkste nieuws</h2>
    <ol class="ochtendlijst">${d.koppen.map((it, i) => `<li><button type="button" data-ochtend="${i}">${chip(it)}<span>${esc(it.titel)}</span></button></li>`).join("")}</ol>
    <div class="rij dialoogknoppen"><button class="knop" type="button" id="ochtendvoor">${ic("luid")} Lees alles voor</button><button class="knop hoofd" type="button" id="ochtenddicht">Naar de voorpagina ${ic("verder")}</button></div></div>`;
  document.body.appendChild(el);
  const sluit = () => { el.remove(); api("/api/ochtendgezien", {}).catch(() => {}); };
  $("#ochtenddicht").onclick = sluit;
  $("#ochtenddicht").focus({preventScroll:true});
  $("#ochtendvoor").onclick = () => {
    let t = `Goedemorgen. Het is ${d.datum}. `;
    if (d.weer) t += `Het weer vandaag${d.plaats ? " in " + d.plaats : ""}: ${d.weer.omschr.toLowerCase()}, tussen de ${d.weer.min} en ${d.weer.max} graden. `;
    (d.waarschuwingen || []).forEach(w => { t += w.tekst + " "; });
    t += "Het belangrijkste nieuws. " + d.koppen.map((it, i) => `Bericht ${i + 1}. ${it.titel}.`).join(" ");
    leesVoor(t);
  };
  el.querySelectorAll("[data-ochtend]").forEach(b => b.onclick = () => { sluit(); openArtikel(+b.dataset.ochtend, d.koppen); });
  el.addEventListener("keydown", e => { if (e.key === "Escape"){ e.stopPropagation(); sluit(); } });
}

/* ---------------- Updates ---------------- */
async function updateCheck(handmatig){
  const d = await api("/api/update").catch(() => null);
  if (!d) return;
  if (!d.ingesteld){ if (handmatig) toast("Automatische updates zijn niet ingesteld"); return; }
  if (d.fout){ if (handmatig) toast("Kon niet controleren op updates. Is er internet?"); return; }
  if (!d.nieuw){ if (handmatig) toast(`U heeft de nieuwste versie (${d.versie})`); return; }
  dialoog("Er is een nieuwe versie", `<p>Versie ${esc(d.nieuwe_versie)} is beschikbaar. U heeft nu versie ${esc(d.versie)}.</p>${d.notities ? `<p class="tijd">${esc(d.notities)}</p>` : ""}<p>Het bijwerken gaat vanzelf. De app sluit even en start daarna opnieuw.</p>`,
    [{t:"Later"}, {t:"Nu bijwerken", ic:"download", hoofd:true, f: async () => { toast("De nieuwe versie wordt gedownload…"); const r = await api("/api/bijwerken", {}).catch(() => ({ok:false})); if (!r.ok) toast("Bijwerken lukte niet"); else if (r.pagina) toast("De downloadpagina is geopend. Download daar de nieuwe versie."); }}]);
}

/* ---------------- Puzzels ---------------- */
function rng(zaad){ let s = (zaad >>> 0) || 1; return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
function schud(a, r){ for (let i = a.length - 1; i > 0; i--){ const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
function dagZaad(n){ const d = new Date(); return d.getFullYear() * 10000 + (d.getMonth() + 1) * 100 + d.getDate() + (n || 0) * 7919; }

VIEWS.puzzels = v => {
  zetKop("Spellen en puzzels", "Rustig aan, er is geen tijdslimiet. Bij schaken en dammen speelt u tegen de computer.");
  inhoud(`<div class="puzzelkeuze">
    <button class="puzzeltegel" type="button" data-ga="schaken"><span class="pz-ic" style="--c:#37474F">${ic("schaak")}</span><span><b>Schaken</b><span>Speel tegen de computer, makkelijk, gemiddeld of moeilijk. De app laat zien waar een stuk heen mag.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="dammen"><span class="pz-ic" style="--c:#8D4E2A">${ic("dam")}</span><span><b>Dammen</b><span>Op een bord van 10 bij 10, met de echte regels. De app helpt als u moet slaan.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="patience"><span class="pz-ic" style="--c:#2F7D4F">${ic("kaarten")}</span><span><b>Patience</b><span>Het bekende kaartspel. Klik op een kaart en hij gaat vanzelf naar een goede plek.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="sudoku"><span class="pz-ic" style="--c:#1565C0">${ic("raster")}</span><span><b>Sudoku</b><span>Vul de cijfers 1 tot en met 9 in. Elk cijfer komt in elke rij, kolom en blok één keer voor.</span></span></button>
    <button class="puzzeltegel" type="button" data-ga="woordzoeker"><span class="pz-ic" style="--c:#2E7D32">${ic("letters")}</span><span><b>Woordzoeker</b><span>Zoek de verstopte woorden. Klik op de eerste en de laatste letter van een woord.</span></span></button>
  </div>`);
};

/* Sudoku */
function sdOk(g, i, n){ const r = Math.floor(i / 9), c = i % 9, br = r - r % 3, bc = c - c % 3;
  for (let k = 0; k < 9; k++){ if (g[r * 9 + k] === n || g[k * 9 + c] === n) return false; }
  for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) if (g[(br + a) * 9 + bc + b] === n) return false; return true; }
function sdTel(g, limiet){
  let beste = -1, kand = null;
  for (let i = 0; i < 81; i++) if (!g[i]){ const k = []; for (let n = 1; n <= 9; n++) if (sdOk(g, i, n)) k.push(n);
    if (!k.length) return 0; if (!kand || k.length < kand.length){ beste = i; kand = k; if (k.length === 1) break; } }
  if (beste < 0) return 1;
  let tot = 0;
  for (const n of kand){ g[beste] = n; tot += sdTel(g, limiet - tot); g[beste] = 0; if (tot >= limiet) break; }
  return tot;
}
function maakSudoku(zaad, niveau){
  const r = rng(zaad), g = Array(81).fill(0);
  const vul = i => { if (i === 81) return true; for (const n of schud([1,2,3,4,5,6,7,8,9], r)){ if (sdOk(g, i, n)){ g[i] = n; if (vul(i + 1)) return true; g[i] = 0; } } return false; };
  vul(0);
  const oplossing = g.slice(), puzzel = g.slice();
  const doel = niveau === "makkelijk" ? 42 : niveau === "moeilijk" ? 28 : 34;
  let gegeven = 81;
  for (const i of schud([...Array(81).keys()], r)){
    if (gegeven <= doel) break;
    const t = puzzel[i]; puzzel[i] = 0;
    if (sdTel(puzzel.slice(), 2) !== 1) puzzel[i] = t; else gegeven--;
  }
  return {puzzel, oplossing};
}
VIEWS.sudoku = v => {
  v.niveau = v.niveau || S.sdNiveau || "makkelijk"; v.nr = v.nr || 0;
  zetKop("Sudoku", "Klik op een leeg vakje en daarna op een cijfer. U kunt ook de cijfertoetsen gebruiken.", [{t:"Terug naar puzzels", ic:"terug", f:() => gaNaar("puzzels")}]);
  if (!v.sd){ const p = maakSudoku(dagZaad(v.nr) + ({makkelijk:1, gemiddeld:2, moeilijk:3}[v.niveau]), v.niveau); v.sd = {...p, invoer:p.puzzel.slice(), sel:-1, fout:new Set()}; }
  inhoud(`<div class="sudokuwrap"><div class="sudoku" id="sudoku" role="grid" aria-label="Sudoku"></div>
    <aside class="puzzelpaneel">
      <div class="keuzes" id="sdniveau">${[["makkelijk","Makkelijk"],["gemiddeld","Gemiddeld"],["moeilijk","Moeilijk"]].map(([k, n]) => `<button type="button" data-n="${k}" aria-pressed="${v.niveau === k}">${n}</button>`).join("")}</div>
      <div class="cijferpad">${[1,2,3,4,5,6,7,8,9].map(n => `<button type="button" data-sdn="${n}">${n}</button>`).join("")}<button type="button" data-sdn="0" class="breed">${ic("kruis")} Wissen</button></div>
      <div class="rij"><button class="knop" type="button" id="sdcheck">${ic("vink")} Controleren</button><button class="knop" type="button" id="sdhint">${ic("hulp")} Hint</button></div>
      <button class="knop" type="button" id="sdnieuw">${ic("vernieuw")} Andere puzzel</button>
      <p class="melding" id="sdmelding"></p></aside></div>`);
  $$("#sdniveau button").forEach(b => b.onclick = () => { S.sdNiveau = b.dataset.n; ga({soort:"sudoku", niveau:b.dataset.n, nr:v.nr}); });
  $$("[data-sdn]").forEach(b => b.onclick = () => sdZet(v, +b.dataset.sdn));
  $("#sdcheck").onclick = () => { const sd = v.sd; sd.fout = new Set(); sd.invoer.forEach((n, i) => { if (n && n !== sd.oplossing[i]) sd.fout.add(i); });
    $("#sdmelding").className = "melding" + (sd.fout.size ? "" : " goed");
    $("#sdmelding").textContent = sd.fout.size ? `Er ${sd.fout.size === 1 ? "is 1 vakje" : `zijn ${sd.fout.size} vakjes`} niet goed. Die zijn rood gemaakt.` : "Alles wat u heeft ingevuld klopt!"; sdTeken(v); };
  $("#sdhint").onclick = () => { const sd = v.sd; const leeg = sd.invoer.map((n, i) => n !== sd.oplossing[i] ? i : -1).filter(i => i >= 0);
    if (!leeg.length) return; const i = sd.sel >= 0 && leeg.includes(sd.sel) ? sd.sel : leeg[Math.floor(Math.random() * leeg.length)];
    sd.invoer[i] = sd.oplossing[i]; sd.sel = i; sd.fout.delete(i); sdTeken(v); sdKlaar(v); };
  $("#sdnieuw").onclick = () => ga({soort:"sudoku", niveau:v.niveau, nr:v.nr + 1});
  sdTeken(v);
};
function sdTeken(v){
  const sd = v.sd, el = $("#sudoku"); if (!el) return;
  const sel = sd.sel, sr = Math.floor(sel / 9), sc = sel % 9, sw = sd.invoer[sel];
  el.innerHTML = sd.invoer.map((n, i) => { const r = Math.floor(i / 9), c = i % 9;
    const cls = ["cel", sd.puzzel[i] ? "vast" : "", i === sel ? "sel" : "", sel >= 0 && (r === sr || c === sc || (Math.floor(r / 3) === Math.floor(sr / 3) && Math.floor(c / 3) === Math.floor(sc / 3))) ? "buur" : "",
      sw && n === sw ? "zelfde" : "", sd.fout.has(i) ? "fout" : "", c % 3 === 2 && c < 8 ? "rr" : "", r % 3 === 2 && r < 8 ? "ro" : ""].join(" ");
    return `<button type="button" class="${cls}" data-cel="${i}" aria-label="Rij ${r + 1}, kolom ${c + 1}${n ? ", " + n : ", leeg"}">${n || ""}</button>`; }).join("");
  el.querySelectorAll("[data-cel]").forEach(b => b.onclick = () => { sd.sel = +b.dataset.cel; sdTeken(v); });
}
function sdZet(v, n){
  const sd = v.sd; if (sd.sel < 0 || sd.puzzel[sd.sel]) { toast("Klik eerst op een leeg vakje"); return; }
  sd.invoer[sd.sel] = n; sd.fout.delete(sd.sel); $("#sdmelding").textContent = ""; sdTeken(v); sdKlaar(v);
}
function sdKlaar(v){ const sd = v.sd; if (sd.invoer.every((n, i) => n === sd.oplossing[i])){ $("#sdmelding").className = "melding goed"; $("#sdmelding").textContent = "Gefeliciteerd! De sudoku is helemaal goed."; GELUID.speel("klaar"); toast("Gefeliciteerd! Puzzel opgelost."); } }
document.addEventListener("keydown", e => {
  if (S.view.soort !== "sudoku" || !S.view.sd || e.target.matches("input,textarea")) return;
  const sd = S.view.sd;
  if (/^[1-9]$/.test(e.key)) sdZet(S.view, +e.key);
  else if (e.key === "Backspace" || e.key === "Delete" || e.key === "0") sdZet(S.view, 0);
  else if (e.key.startsWith("Arrow") && sd.sel >= 0){ e.preventDefault(); e.stopPropagation();
    const d = {ArrowUp:-9, ArrowDown:9, ArrowLeft:-1, ArrowRight:1}[e.key]; sd.sel = (sd.sel + d + 81) % 81; sdTeken(S.view); }
}, true);

/* Woordzoeker */
const WOORDLIJSTEN = {
  "Natuur": ["BOOM","BLAD","BLOEM","RIVIER","HEIDE","DUINEN","VOGEL","EIKEL","KASTANJE","WEIDE","MOERAS","BEEK","VAREN","MOS","STRUIK"],
  "In de keuken": ["PAN","LEPEL","VORK","OVEN","SOEP","BROOD","KAAS","BOTER","KOFFIE","THEE","MELK","RECEPT","TAART","APPEL","SCHAAL"],
  "Nederland": ["MOLEN","KLOMPEN","TULP","DIJK","POLDER","GRACHT","FIETS","HARING","KONING","NOORDZEE","DUIN","KANAAL","SLUIS","WADDEN","HOLLAND"],
  "Dieren": ["KOE","PAARD","SCHAAP","GEIT","KONIJN","EGEL","VOS","OOIEVAAR","MEEUW","ZWAAN","EEND","KIKKER","VLINDER","HOND","MUIS"],
  "Het weer": ["REGEN","ZON","WIND","STORM","WOLK","SNEEUW","HAGEL","MIST","ONWEER","REGENBOOG","DOOI","HITTE","LENTE","WINTER","BUI"],
  "In de tuin": ["SCHEP","HARK","GIETER","ROOS","GRAS","HEG","MOESTUIN","ZAAD","BIET","SLA","KRUIDEN","BANKJE","VIJVER","SCHUUR","TEGEL"],
};
const WOORDLIJSTEN_TAAL = {
  en: {
    "Natuur": ["TREE","LEAF","FLOWER","RIVER","HEATH","DUNES","BIRD","ACORN","CHESTNUT","MEADOW","MARSH","STREAM","FERN","MOSS","BUSH"],
    "In de keuken": ["PAN","SPOON","FORK","OVEN","SOUP","BREAD","CHEESE","BUTTER","COFFEE","TEA","MILK","RECIPE","CAKE","APPLE","BOWL"],
    "Op reis": ["TRAIN","SUITCASE","HOTEL","MAP","BEACH","TICKET","BUS","FERRY","CASTLE","MUSEUM","PASSPORT","CAMERA","HARBOUR","BRIDGE","TOWER"],
    "Dieren": ["COW","HORSE","SHEEP","GOAT","RABBIT","HEDGEHOG","FOX","STORK","GULL","SWAN","DUCK","FROG","BUTTERFLY","DOG","MOUSE"],
    "Het weer": ["RAIN","SUN","WIND","STORM","CLOUD","SNOW","HAIL","FOG","THUNDER","RAINBOW","THAW","HEAT","SPRING","WINTER","SHOWER"],
    "In de tuin": ["SPADE","RAKE","HOSE","ROSE","GRASS","HEDGE","SEEDS","BEETROOT","LETTUCE","HERBS","BENCH","POND","SHED","PATIO","TULIP"]},
  de: {
    "Natuur": ["BAUM","BLATT","BLUME","FLUSS","HEIDE","DUENEN","VOGEL","EICHEL","KASTANIE","WIESE","MOOR","BACH","FARN","MOOS","STRAUCH"],
    "In de keuken": ["TOPF","LOEFFEL","GABEL","OFEN","SUPPE","BROT","KAESE","BUTTER","KAFFEE","TEE","MILCH","REZEPT","KUCHEN","APFEL","SCHALE"],
    "Op reis": ["ZUG","KOFFER","HOTEL","KARTE","STRAND","FAHRKARTE","BUS","FAEHRE","BURG","MUSEUM","PASS","KAMERA","HAFEN","BRUECKE","TURM"],
    "Dieren": ["KUH","PFERD","SCHAF","ZIEGE","HASE","IGEL","FUCHS","STORCH","MOEWE","SCHWAN","ENTE","FROSCH","FALTER","HUND","MAUS"],
    "Het weer": ["REGEN","SONNE","WIND","STURM","WOLKE","SCHNEE","HAGEL","NEBEL","GEWITTER","REGENBOGEN","TAUWETTER","HITZE","FRUEHLING","WINTER","SCHAUER"],
    "In de tuin": ["SPATEN","RECHEN","GIESSKANNE","ROSE","RASEN","HECKE","SAMEN","BEET","SALAT","KRAEUTER","BANK","TEICH","SCHUPPEN","TERRASSE","TULPE"]},
  fr: {
    "Natuur": ["ARBRE","FEUILLE","FLEUR","RIVIERE","LANDE","DUNES","OISEAU","GLAND","CHATAIGNE","PRAIRIE","MARAIS","RUISSEAU","FOUGERE","MOUSSE","BUISSON"],
    "In de keuken": ["POELE","CUILLERE","FOURCHETTE","FOUR","SOUPE","PAIN","FROMAGE","BEURRE","CAFE","THE","LAIT","RECETTE","GATEAU","POMME","BOL"],
    "Op reis": ["TRAIN","VALISE","HOTEL","CARTE","PLAGE","BILLET","BUS","BATEAU","CHATEAU","MUSEE","PASSEPORT","PHOTO","PORT","PONT","TOUR"],
    "Dieren": ["VACHE","CHEVAL","MOUTON","CHEVRE","LAPIN","HERISSON","RENARD","CIGOGNE","MOUETTE","CYGNE","CANARD","GRENOUILLE","PAPILLON","CHIEN","SOURIS"],
    "Het weer": ["PLUIE","SOLEIL","VENT","TEMPETE","NUAGE","NEIGE","GRELE","BROUILLARD","ORAGE","ARCENCIEL","DEGEL","CHALEUR","PRINTEMPS","HIVER","AVERSE"],
    "In de tuin": ["PELLE","RATEAU","ARROSOIR","ROSE","GAZON","HAIE","GRAINES","POTAGER","SALADE","HERBES","BANC","BASSIN","CABANE","TERRASSE","TULIPE"]},
};
function maakWoordzoeker(zaad){
  const LIJST = (typeof TAAL !== "undefined" && WOORDLIJSTEN_TAAL[TAAL]) || WOORDLIJSTEN;
  const r = rng(zaad), N = 12, thema = Object.keys(LIJST)[Math.floor(r() * Object.keys(LIJST).length)];
  const rooster = Array(N * N).fill(""), woorden = [];
  const richtingen = [[0, 1], [1, 0], [1, 1]];
  for (const w of schud(LIJST[thema].slice(), r)){
    if (woorden.length >= 10) break;
    for (let poging = 0; poging < 300; poging++){
      const [dr, dc] = richtingen[Math.floor(r() * richtingen.length)];
      const r0 = Math.floor(r() * N), c0 = Math.floor(r() * N);
      if (r0 + dr * (w.length - 1) >= N || c0 + dc * (w.length - 1) >= N) continue;
      const cellen = [...w].map((_, k) => (r0 + dr * k) * N + c0 + dc * k);
      if (cellen.every((i, k) => !rooster[i] || rooster[i] === w[k])){ cellen.forEach((i, k) => rooster[i] = w[k]); woorden.push({w, cellen, gevonden:false}); break; }
    }
  }
  const vulsel = "EEEEEEEAAAANNNNNTTTTIIIIRRRROOOODDDSSSLLLGGGKKHHUUMMVVWWBBPPJZC";
  for (let i = 0; i < rooster.length; i++) if (!rooster[i]) rooster[i] = vulsel[Math.floor(r() * vulsel.length)];
  woorden.sort((a, b) => a.w.localeCompare(b.w));
  return {N, thema, rooster, woorden, start:-1};
}
const WZ_KLEUR = ["#FFD54F","#81C784","#64B5F6","#F48FB1","#FFB74D","#BA68C8","#4DD0E1","#AED581","#E57373","#90A4AE"];
VIEWS.woordzoeker = v => {
  v.nr = v.nr || 0;
  if (!v.wz) v.wz = maakWoordzoeker(dagZaad(v.nr) + 99);
  zetKop("Woordzoeker", `Thema: ${v.wz.thema}. Klik op de eerste letter en daarna op de laatste letter van een woord.`, [{t:"Terug naar puzzels", ic:"terug", f:() => gaNaar("puzzels")}]);
  inhoud(`<div class="sudokuwrap"><div class="woordrooster" id="wzrooster" style="--n:${v.wz.N}"></div>
    <aside class="puzzelpaneel"><h2 style="margin:0">Zoek deze woorden</h2><ul class="woordlijst" id="wzlijst"></ul>
    <div class="rij"><button class="knop" type="button" id="wzhint">${ic("hulp")} Hint</button><button class="knop" type="button" id="wznieuw">${ic("vernieuw")} Andere puzzel</button></div>
    <p class="melding" id="wzmelding"></p></aside></div>`);
  $("#wznieuw").onclick = () => ga({soort:"woordzoeker", nr:v.nr + 1});
  $("#wzhint").onclick = () => { const w = v.wz.woorden.find(x => !x.gevonden); if (!w) return; v.wz.hint = w.cellen[0]; wzTeken(v); $("#wzmelding").className = "melding"; $("#wzmelding").textContent = `Het woord ${w.w} begint bij het knipperende vakje.`; };
  wzTeken(v);
};
function wzTeken(v){
  const wz = v.wz, el = $("#wzrooster"); if (!el) return;
  const kleurVan = {}; wz.woorden.forEach((w, k) => { if (w.gevonden) w.cellen.forEach(i => kleurVan[i] = WZ_KLEUR[k % WZ_KLEUR.length]); });
  el.innerHTML = wz.rooster.map((l, i) => `<button type="button" class="wzcel${i === wz.start ? " start" : ""}${i === wz.hint ? " hint" : ""}" data-wz="${i}" ${kleurVan[i] ? `style="background:${kleurVan[i]};color:#17212F"` : ""}>${l}</button>`).join("");
  el.querySelectorAll("[data-wz]").forEach(b => b.onclick = () => wzKlik(v, +b.dataset.wz));
  $("#wzlijst").innerHTML = wz.woorden.map(w => `<li class="${w.gevonden ? "gevonden" : ""}">${w.gevonden ? ic("vink") : ""}${esc(w.w)}</li>`).join("");
}
function wzKlik(v, i){
  const wz = v.wz, N = wz.N;
  if (wz.start < 0 || wz.start === i){ wz.start = wz.start === i ? -1 : i; wzTeken(v); return; }
  const r1 = Math.floor(wz.start / N), c1 = wz.start % N, r2 = Math.floor(i / N), c2 = i % N;
  const dr = Math.sign(r2 - r1), dc = Math.sign(c2 - c1), len = Math.max(Math.abs(r2 - r1), Math.abs(c2 - c1)) + 1;
  const rechte = r1 === r2 || c1 === c2 || Math.abs(r2 - r1) === Math.abs(c2 - c1);
  wz.start = -1;
  if (rechte){
    const cellen = [...Array(len).keys()].map(k => (r1 + dr * k) * N + c1 + dc * k);
    const tekst = cellen.map(x => wz.rooster[x]).join("");
    const w = wz.woorden.find(x => !x.gevonden && (x.w === tekst || x.w === [...tekst].reverse().join("")));
    if (w){ w.gevonden = true; wz.hint = -1;
      const over = wz.woorden.filter(x => !x.gevonden).length;
      $("#wzmelding").className = "melding goed";
      $("#wzmelding").textContent = over ? `Goed zo! ${w.w} gevonden. Nog ${over} te gaan.` : "Gefeliciteerd! U heeft alle woorden gevonden.";
      if (!over) GELUID.speel("klaar"); toast("Gefeliciteerd! Puzzel opgelost.");
      wzTeken(v); return;
    }
  }
  $("#wzmelding").className = "melding"; $("#wzmelding").textContent = "Dat is geen woord uit de lijst. Probeer het nog eens.";
  wzTeken(v);
}


/* ---------------- Geen internet ---------------- */
function zetOnline(s){
  if (!s || s.online === undefined) return;
  const was = S.online !== false;
  S.online = s.online;
  const b = $("#offlinebalk");
  if (!s.online){
    b.innerHTML = `${ic("waarschuwing")}<span><b>Geen internet.</b> ${s.laatst_ok ? `U ziet het nieuws van ${esc(s.laatst_ok)}.` : ""} Bewaarde artikelen en puzzels werken gewoon.</span>
      <button class="knop klein" type="button" id="opnieuwverbinden">${ic("vernieuw")} Opnieuw proberen</button>`;
    b.hidden = false;
    $("#opnieuwverbinden").onclick = async () => {
      toast("Even kijken of er internet is…");
      const r = await api("/api/verbinding", {}).catch(() => null);
      if (r) zetOnline(r);
      if (r && !r.online) toast("Er is nog steeds geen internet");
    };
  } else {
    b.hidden = true;
    if (!was){
      toast("Er is weer internet. Het nieuws wordt bijgewerkt.");
      if (S.view.soort === "home"){ delete S.view.data; ga(S.view, $("#hoofd").scrollTop); }
      else if (S.view.soort === "rubriek") laadRubriek(S.view, true, true);
    }
  }
}

/* ---------------- Eenvoudige weergave ---------------- */
async function eenvoudigeHome(v){
  const w = S.start.weer_kort;
  const regio = nieuwsItems().find(x => x.id === "regio");
  const tegels = [["algemeen", "krant", "Het nieuws", "Het laatste nieuws", "#1D4A87"]];
  if (regio) tegels.push(["regio", "pin", "Uit de regio", regio.naam, "#5D4037"]);
  tegels.push(["weer", "weer", "Het weer", w.heeft ? w.tekst : "Woonplaats instellen", "#1E88E5"],
              ["teletekst", "teletekst", "Teletekst", "Pagina 101 en verder", "#2E3B4E"],
              ["luisteren", "radio", "Radio", "Luister naar de radio", "#B3261E"],
              ["puzzels", "puzzel", "Puzzels", "Sudoku en woordzoeker", "#2E7D32"]);
  inhoud(`<div class="eenvoudigkop"><h1>${esc(S.groet)}</h1><p>Het is ${esc(S.datum)}.</p></div>
    <div id="eenvoudigwaarsch"></div>
    <button class="knop hoofd groot voorleesknop" type="button" id="eenvoudigvoorlezen">${ic("luid")} Lees mij het nieuws voor</button>
    <div class="grotetegels">${tegels.map(t => `<button class="grotetegel" type="button" data-ga="${t[0]}"><span class="gt-ic" style="--c:${t[4]}">${ic(t[1])}</span><b>${esc(t[2])}</b><span>${esc(t[3])}</span></button>`).join("")}</div>`);
  $("#eenvoudigvoorlezen").onclick = () => startRadiomodus("algemeen");
  const d = await api("/api/waarschuwingen").catch(() => null);
  if (d && S.view === v && $("#eenvoudigwaarsch")) $("#eenvoudigwaarsch").innerHTML = waarschuwingBanner(d.waarschuwingen);
}

/* ---------------- Alle onderdelen testen ---------------- */
VIEWS.controle = async v => {
  zetKop("Alle onderdelen testen", "De app probeert elke bron één keer. Dit duurt ongeveer tien seconden.",
    [{t:"Opnieuw testen", ic:"vernieuw", f:() => ga({soort:"controle"})}, {t:"Probleem melden", ic:"waarschuwing", f:probleemMelden}]);
  laden("Bezig met testen… even geduld.");
  let d;
  try { d = await api("/api/controle"); } catch(e){ if (S.view === v) fout("Het testen lukte niet", e.message, () => ga({soort:"controle"})); return; }
  if (S.view !== v) return;
  const goed = d.resultaten.filter(r => r.ok === true).length, fout_ = d.resultaten.filter(r => r.ok === false).length;
  inhoud(`<div class="ctrlsamen ${fout_ ? "fout" : "goed"}">${ic(fout_ ? "waarschuwing" : "vink")}<span>${fout_ ? `${goed} onderdelen werken, ${fout_} ${fout_ === 1 ? "werkt" : "werken"} niet.` : "Alles werkt!"}</span></div>
    <div class="controle">${d.resultaten.map(r => `<div class="ctrl ${r.ok === true ? "goed" : r.ok === false ? "fout" : "nvt"}">
      <span class="ctrl-ic">${ic(r.ok === true ? "vink" : r.ok === false ? "kruis" : "min")}</span>
      <div class="ctrl-tekst"><b>${esc(r.naam)}</b><span>${esc(r.detail)}</span></div><span class="tijd">${(r.ms / 1000).toFixed(1)} s</span></div>`).join("")}</div>
    <p class="uitleg">Versie ${esc(d.versie)} op ${esc(d.platform)}. Het resultaat komt ook in het logboek, zodat een helper het later kan nakijken.</p>`);
};

/* ---------------- Probleem melden ---------------- */
function probleemMelden(){
  const mail = S.start.inst.hulp_email;
  dialoog("Probleem melden", `<p>Beschrijf kort wat er misging. De app maakt een rapport met de technische gegevens en zet dat op het bureaublad${mail ? `. U kunt het ook mailen naar ${esc(mail)}` : ""}.</p>
    <label class="veldlabel" for="probleemtekst">Wat ging er mis?</label>
    <textarea class="veld" id="probleemtekst" rows="4" style="width:100%;resize:vertical" placeholder="Bijvoorbeeld: het weer laadt niet"></textarea>
    ${mail ? "" : `<p class="tijd">Tip: vul bij Instellingen het e-mailadres van een helper in. Dan kunt u het rapport ook meteen mailen.</p>`}`,
    [{t:"Annuleren"},
     {t:"Op het bureaublad zetten", ic:"download", hoofd:!mail, f: async el => {
        const r = await api("/api/rapport", {tekst: el.querySelector("#probleemtekst").value}).catch(() => ({ok:false}));
        toast(!r.ok ? "Het rapport kon niet worden gemaakt" : r.bureaublad ? "Het rapport staat op het bureaublad" : `Het rapport staat in de map ‘${r.map}’`); }}]
    .concat(mail ? [{t:"Mailen naar helper", ic:"mail", hoofd:true, f: async el => {
        const r = await api("/api/rapport", {tekst: el.querySelector("#probleemtekst").value, actie:"mail"}).catch(() => ({ok:false}));
        toast(r.ok ? "Uw e-mailprogramma wordt geopend" : "Mailen lukte niet. Het rapport staat wel op het bureaublad."); }}] : []));
}


/* ---------------- Opstartscherm ---------------- */
/* Het opstartscherm blijft minstens ruim twee seconden staan, zodat het geen flits is */
const OPSTART_BEGIN = performance.now();
function opstartKlaar(daarna){
  const el = $("#opstart"); if (!el || el.dataset.klaar){ if (daarna) daarna(); return; }
  el.dataset.klaar = "1";
  const minimaal = S.start && S.start.inst.eerste_start ? 1700 : 2400;
  setTimeout(() => {
    el.classList.add("weg");
    if (daarna) setTimeout(daarna, 250);
    setTimeout(() => el.remove(), 700);
  }, Math.max(0, minimaal - (performance.now() - OPSTART_BEGIN)));
}
setTimeout(() => opstartKlaar(), 9000);

/* ---------------- Net binnen-balk ---------------- */
function zetTicker(lijst){
  const b = $("#tickerbalk"); if (!b) return;
  S.ticker = (lijst || []).filter(x => !x.gelezen);
  if (!S.ticker.length || S.start.inst.eenvoudig){ b.hidden = true; return; }
  if (S.tickerI == null || S.tickerI >= S.ticker.length) S.tickerI = 0;
  const eerste = S.ticker[0].id;
  if (S.tickerEerste && S.tickerEerste !== eerste){ S.tickerI = 0; GELUID.speel("nieuws"); }   /* er is net iets nieuws binnen */
  S.tickerEerste = eerste;
  tickerToon(); b.hidden = false;
}
function tickerToon(){
  const it = S.ticker && S.ticker[S.tickerI]; if (!it) return;
  if ($("#tktitel").textContent !== it.titel){ $("#tktitel").textContent = it.titel; herstart($("#tktitel"), "wissel"); }
  $("#tktijd").textContent = it.tijd;
}
$("#tktitel").onclick = () => { const it = S.ticker && S.ticker[S.tickerI]; if (it) openArtikel(S.tickerI, S.ticker); };
if (!matchMedia("(prefers-reduced-motion: reduce)").matches){
  setInterval(() => { if (S.ticker && S.ticker.length > 1 && !$("#tickerbalk").matches(":hover")){ S.tickerI = (S.tickerI + 1) % S.ticker.length; tickerToon(); } }, 8000);
}

/* ---------------- Nieuw-tellers op de onderwerpen ---------------- */
function zetTellers(tellers){
  S.tellers = tellers || S.tellers || {};
  $$("[data-teller]").forEach(el => { const n = S.tellers[el.dataset.teller] || 0; el.textContent = n > 9 ? "9+" : n; el.hidden = !n; });
}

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

/* ---------------- Afsluiten, met de vraag of u het zeker weet ---------------- */
function vraagAfsluiten(){
  if (document.querySelector(".afsluitvraag")){ herstart(document.querySelector(".afsluitvraag .dialoogkaart"), "schud"); return; }
  lade(false); GELUID.speel("tik");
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

/* ======================================================================
   Welkomstrondleiding: de eerste keer dat de app opent (en later opnieuw
   via Instellingen). Eerst een groot "hallo", daarna stap voor stap de
   belangrijkste keuzes. Alles wat u kiest, ziet u meteen veranderen.
   ====================================================================== */

/* Kleine voorbeeldschermpjes voor licht, donker en automatisch */
function miniScherm(soort){
  const binnen = `<div class="mb"><i></i><u></u></div><div class="mi"><s></s><s></s></div>`;
  if (soort === "auto") return `<div class="minischerm auto" aria-hidden="true">${binnen}<div class="helft minischerm donker">${binnen}</div></div>`;
  return `<div class="minischerm ${soort === "donker" ? "donker" : ""}" aria-hidden="true">${binnen}</div>`;
}
const THEMA_OPTIES = [["licht", "Licht", "zon", "Lichte achtergrond, zoals een krant"],
                      ["donker", "Donker", "maan", "Rustig voor de ogen, ook ’s avonds"],
                      ["auto", "Automatisch", "half", "Volgt de instelling van Windows"]];
function themaKeuzeHTML(huidig){
  return `<div class="themakeuze">${THEMA_OPTIES.map(([id, naam, icoon, uitleg]) =>
    `<button type="button" class="themaoptie" data-thema-kies="${id}" aria-pressed="${huidig === id}">${miniScherm(id)}<span>${ic(icoon)} ${naam}</span><span class="tuitleg">${uitleg}</span></button>`).join("")}</div>`;
}
function bindThemaKeuze(root, I, live){
  root.querySelectorAll("[data-thema-kies]").forEach(b => b.addEventListener("click", () => {
    I.thema = b.dataset.themaKies;
    root.querySelectorAll("[data-thema-kies]").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
    if (live) zetThema(I, true);
  }));
}

/* ---------- Taal en land ---------- */
const TAAL_LAND = {nl:"NL", en:"GB", de:"DE", fr:"FR"};
const TAAL_VLAG = {nl:"NL", en:"GB", de:"DE", fr:"FR"};
function vlag(code){
  const s = {
    NL:'<rect width="60" height="10" fill="#AE1C28"/><rect y="10" width="60" height="10" fill="#fff"/><rect y="20" width="60" height="10" fill="#21468B"/>',
    DE:'<rect width="60" height="10" fill="#000"/><rect y="10" width="60" height="10" fill="#DD0000"/><rect y="20" width="60" height="10" fill="#FFCE00"/>',
    FR:'<rect width="20" height="30" fill="#002654"/><rect x="20" width="20" height="30" fill="#fff"/><rect x="40" width="20" height="30" fill="#ED2939"/>',
    GB:'<rect width="60" height="30" fill="#012169"/><path d="M0,0 60,30M60,0 0,30" stroke="#fff" stroke-width="6"/><path d="M0,0 60,30M60,0 0,30" stroke="#C8102E" stroke-width="2.4"/><path d="M30,0v30M0,15h60" stroke="#fff" stroke-width="10"/><path d="M30,0v30M0,15h60" stroke="#C8102E" stroke-width="6"/>',
  }[code] || "";
  return `<svg class="vlag" viewBox="0 0 60 30" aria-hidden="true" preserveAspectRatio="none">${s}</svg>`;
}
function taalLandHTML(I){
  return `<div class="taalblok"><p class="instlabel notrans">Language · Taal · Sprache · Langue</p>
    <div class="keuzes taalkeuze notrans" role="group" aria-label="Language">${S.start.talen.map(l => `<button type="button" data-taal="${l.code}" aria-pressed="${l.code === I.taal}">${vlag(TAAL_VLAG[l.code])}<b>${esc(l.naam)}</b></button>`).join("")}</div>
    <p class="instlabel">${esc(t("Land"))}</p>
    <div class="keuzes landkeuze" role="group" aria-label="${esc(t("Land"))}">${S.start.landen.map(l => `<button type="button" data-land="${l.code}" aria-pressed="${l.code === I.land}">${vlag(l.code)}<b>${esc(t(l.naam))}</b></button>`).join("")}</div></div>`;
}
async function wisselTaalLand(taal, land){
  const nu = S.start.inst;
  if (taal === nu.taal && land === nu.land) return;
  document.body.classList.add("taalwissel");
  try { await api("/api/instellingen", {taal, land, taalgekozen:true}); } catch(e){ document.body.classList.remove("taalwissel"); toast(e.message); return; }
  location.reload();
}
function bindTaalLand(root){
  if (!root) return;
  root.querySelectorAll("[data-taal]").forEach(b => b.onclick = () => {
    const taal = b.dataset.taal, I = S.start.inst;
    /* bij een andere taal ook het bijpassende land, tenzij er bewust een ander land gekozen is */
    const land = I.land === TAAL_LAND[I.taal] ? TAAL_LAND[taal] : I.land;
    wisselTaalLand(taal, land);
  });
  root.querySelectorAll("[data-land]").forEach(b => b.onclick = () => wisselTaalLand(S.start.inst.taal, b.dataset.land));
}

function openSetup(){
  if ($("#setup")) return;
  if (S.view && ["instellingen", "interesses"].includes(S.view.soort)) ga({soort:"home"});
  lade(false);
  const I = JSON.parse(JSON.stringify(S.start.inst));
  ["geluiden", "animaties"].forEach(k => { if (I[k] === undefined) I[k] = true; });
  I.thema = I.thema || "auto"; I.geluid_volume = I.geluid_volume || "normaal";
  const stemmen = S.start.stemmen.filter(s => S.start.edge || s.id === "windows");
  if (!stemmen.some(s => s.id === I.stem) && stemmen.length) I.stem = stemmen[0].id;
  const keuze = (sleutel, opties) => `<div class="keuzes" data-su-keuze="${sleutel}">${opties.map(o => `<button type="button" data-waarde='${JSON.stringify(o[0])}' aria-pressed="${I[sleutel] === o[0]}">${esc(o[1])}</button>`).join("")}</div>`;

  const STAPPEN = [
    {id:"uiterlijk", ic:"half", kleur:"#5E35B1", titel:"Hoe wilt u dat de app eruitziet?",
     sub:"Klik op een voorbeeld. U ziet het meteen veranderen.", html: themaKeuzeHTML(I.thema)},
    {id:"letters", ic:"letters", kleur:"#1E88E5", titel:"Hoe groot wilt u de letters?",
     sub:"Klik op de knoppen tot u de tekst prettig kunt lezen.",
     html:`<div class="su-letters"><button class="su-rondknop" id="suKleiner" type="button" aria-label="Letters kleiner">A−</button>
       <div class="su-voorbeeld"><b>Storm trekt vannacht over het land</b><p>Het KNMI waarschuwt voor zware windstoten. In het noorden kan het verkeer last hebben van omgewaaide bomen.</p></div>
       <button class="su-rondknop groot" id="suGroter" type="button" aria-label="Letters groter">A+</button></div>
       <div class="schakels su-midden"><button class="schakel" type="button" data-su-aan="hoog_contrast" aria-pressed="${!!I.hoog_contrast}">Hoog contrast: gele letters op zwart</button></div>`},
    {id:"woonplaats", ic:"pin", kleur:"#D84315", titel:"Waar woont u?",
     sub:"Dan ziet u het nieuws uit uw eigen regio en het weer bij u in de buurt. Typ de eerste letters en kies uw woonplaats uit de lijst.", html: plaatsBlok(I)},
    {id:"interesses", ic:"hart", kleur:"#D64550", titel:"Wat vindt u interessant?",
     sub:"Kies zoveel als u wilt. Bij ‘Voor u’ ziet u dan meer van dit nieuws.", html: tegels(I.interesses || [])},
    {id:"voorlezen", ic:"luid", kleur:"#2E7D32", titel:"Welke stem leest het nieuws voor?",
     sub: S.start.edge ? "Klik op ‘Luister’ om een stem te horen. Kies daarna de stem die u het prettigst vindt." : "De app leest het nieuws voor met de stem van uw computer. Klik op ‘Luister’ om hem te horen.",
     html:`<div class="stemmen su-stemmen">${stemmen.map(s => `<div class="stemkaart"><button class="stemkies" type="button" data-su-stem="${esc(s.id)}" aria-pressed="${s.id === I.stem}"><b>${esc(s.naam)}</b><span>${esc(s.sub)}</span></button>
       <button class="knop klein" type="button" data-su-proef="${esc(s.id)}">${ic("play")} Luister</button></div>`).join("")}</div>
       <p class="su-label">Hoe snel?</p>${keuze("voorleessnelheid", [["langzaam", "Langzaam"], ["normaal", "Normaal"], ["snel", "Snel"]])}`},
    {id:"geluid", ic:"noot", kleur:"#C27400", titel:"Geluidjes en bewegingen",
     sub:"Een zacht geluidje als u ergens op klikt, en rustige, vloeiende overgangen tussen de schermen.",
     html:`<div class="su-opties">
       <button class="su-optie" type="button" data-su-aan="geluiden" aria-pressed="${!!I.geluiden}"><span class="su-optie-ic">${ic("noot")}</span><b>Geluidjes</b><span>Een zacht tikje bij elke klik</span><em class="su-aanuit"></em></button>
       <button class="su-optie" type="button" data-su-aan="animaties" aria-pressed="${!!I.animaties}"><span class="su-optie-ic">${ic("ster")}</span><b>Bewegingen</b><span>Vloeiende overgangen</span><em class="su-aanuit"></em></button></div>
       <p class="su-label">Hoe hard?</p><div class="rij su-midden">${keuze("geluid_volume", [["zacht", "Zacht"], ["normaal", "Normaal"], ["luid", "Luid"]])}<button class="knop" type="button" id="suProef">${ic("play")} Laat horen</button></div>`},
    {id:"klaar", ic:null, titel:"U bent er klaar voor", sub:"Alles is ingesteld. U kunt het later altijd veranderen bij Instellingen.", html:`<ul class="su-overzicht" id="suOverzicht"></ul>`},
  ];

  const el = document.createElement("div");
  el.id = "setup"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", "Welkom bij Nieuws voor Iedereen");
  const taalNu = S.start.talen.find(l => l.code === I.taal) || S.start.talen[0];
  el.innerHTML = `<div class="su-achter" aria-hidden="true"><i class="b1"></i><i class="b2"></i><i class="b3"></i></div>
    <div class="su-taalhoek"><button class="su-taalknop notrans" type="button" id="suTaalknop" aria-expanded="false">${vlag(TAAL_VLAG[taalNu.code])}<span>${esc(taalNu.naam)}</span>${ic("verder")}</button>
      <div class="su-taalpaneel" id="suTaalpaneel" hidden>${taalLandHTML(I)}</div></div>
    <section class="su-hallo" id="suHallo">
      ${LOGO}
      <svg class="su-schrift" viewBox="0 0 900 250" role="img" aria-label="Hallo"><text x="450" y="185" text-anchor="middle">hallo</text></svg>
      <h1 class="su-welkom">Welkom bij Nieuws voor Iedereen</h1>
      <p class="su-intro">Rustig en overzichtelijk: nieuws, radio, tv en spellen.</p>
      <button class="su-start" type="button" id="suStart"><span>Beginnen</span>${ic("verder")}</button>
      <button class="su-later" type="button" id="suLater">Overslaan en meteen beginnen</button>
    </section>
    <div class="su-kaart" id="suKaart" hidden>
      <div class="su-voortgang"><div class="su-balk"><i id="suBalk"></i></div><span id="suStapTekst"></span></div>
      <div class="su-podium">${STAPPEN.map((s, k) => `<section class="su-stap" data-stap="${s.id}" aria-hidden="true">
        ${s.ic ? `<div class="su-icoon" style="--c:${s.kleur}">${ic(s.ic)}</div>` : `<svg class="su-vink" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52"/><path d="M37 62l16 16 31-33"/></svg>`}
        <h2 tabindex="-1">${esc(s.titel)}</h2><p class="su-sub">${esc(s.sub)}</p><div class="su-inhoud">${s.html}</div></section>`).join("")}</div>
      <div class="su-knoppen"><button class="knop" type="button" id="suTerug">${ic("vorig")} Terug</button>
        <button class="knop hoofd" type="button" id="suVerder"><span>Verder</span>${ic("verder")}</button></div>
    </div>`;
  document.body.appendChild(el);
  const stapEls = [...el.querySelectorAll(".su-stap")];
  let i = -1;

  /* Wat u kiest, ziet u meteen */
  const live = () => {
    Object.assign(S.start.inst, {thema:I.thema, tekstgrootte:I.tekstgrootte, hoog_contrast:I.hoog_contrast, geluiden:I.geluiden, animaties:I.animaties, geluid_volume:I.geluid_volume});
    document.documentElement.style.setProperty("--fs", Math.round(I.tekstgrootte * 1.17) + "px");
    zetThema(I, true);
    document.body.classList.toggle("contrast", !!I.hoog_contrast);
    document.body.classList.toggle("anim", animatiesAan());
  };
  bindThemaKeuze(el, I, false);
  el.querySelectorAll("[data-thema-kies]").forEach(b => b.addEventListener("click", live));
  el.querySelectorAll("[data-su-aan]").forEach(b => b.addEventListener("click", () => {
    const k = b.dataset.suAan; I[k] = !I[k]; b.setAttribute("aria-pressed", I[k] ? "true" : "false"); live();
    if (k === "geluiden" && I.geluiden) GELUID.speel("aan");
  }));
  el.querySelectorAll("[data-su-keuze]").forEach(g => g.querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
    I[g.dataset.suKeuze] = JSON.parse(b.dataset.waarde);
    g.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false")); live();
  })));
  $("#suKleiner").onclick = () => { I.tekstgrootte = Math.max(12, I.tekstgrootte - 2); live(); };
  $("#suGroter").onclick = () => { I.tekstgrootte = Math.min(40, I.tekstgrootte + 2); live(); };
  $("#suProef").onclick = () => GELUID.speel("nieuws", {altijd:true, volume:I.geluid_volume});
  el.querySelectorAll("[data-su-stem]").forEach(b => b.onclick = () => {
    I.stem = b.dataset.suStem; el.querySelectorAll("[data-su-stem]").forEach(x => x.setAttribute("aria-pressed", x === b ? "true" : "false"));
  });
  el.querySelectorAll("[data-su-proef]").forEach(b => b.onclick = () => {
    const oud = b.innerHTML; b.disabled = true;
    b.innerHTML = `<i class="draai" aria-hidden="true"></i> Even geduld…`;
    let terug = false; const herstel = () => { if (terug) return; terug = true; b.disabled = false; b.innerHTML = oud; };
    setTimeout(herstel, 12000);
    leesVoor("Goedemorgen! Welkom bij Nieuws voor Iedereen. Het is nu 09:45, en het wordt vandaag 8°.", {stem:b.dataset.suProef, snelheid:I.voorleessnelheid, bijDeel:herstel});
  });
  bindDrukknoppen(el.querySelector('[data-stap="interesses"]'));
  const plaatsOk = bindPlaats(I);

  function overzicht(){
    const naam = (THEMA_OPTIES.find(t => t[0] === I.thema) || THEMA_OPTIES[2])[1];
    const stem = stemmen.find(s => s.id === I.stem);
    const n = gekozen().length;
    $("#suOverzicht").innerHTML = [
      ["pin", "Woonplaats", I.woonplaats || "Nog niet ingesteld"],
      ["half", "Weergave", naam + (I.hoog_contrast ? ", hoog contrast" : "")],
      ["hart", "Interesses", n ? `${n} gekozen` : "Nog niets gekozen"],
      ["luid", "Stem", stem ? stem.naam : "Stem van de computer"],
      ["noot", "Geluidjes", I.geluiden ? "Aan" : "Uit"],
    ].map(([icoon, a, b]) => `<li>${ic(icoon)}<b>${esc(a)}</b><span>${esc(b)}</span></li>`).join("");
  }
  const gekozen = () => [...el.querySelectorAll("[data-int]")].filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.dataset.int);

  function naar(n){
    if (n < 0 || n >= stapEls.length || n === i) return;
    if (stapEls[n].dataset.stap === "klaar") overzicht();
    i = n;
    stapEls.forEach((s, k) => { s.classList.toggle("links", k < n); s.classList.toggle("actief", k === n); s.setAttribute("aria-hidden", k === n ? "false" : "true"); s.inert = k !== n; });
    $("#suBalk").style.width = Math.round(100 * (n + 1) / stapEls.length) + "%";
    $("#suStapTekst").textContent = `Stap ${n + 1} van ${stapEls.length}`;
    $("#suTerug").style.visibility = n === 0 ? "hidden" : "visible";
    const laatste = n === stapEls.length - 1;
    $("#suVerder").querySelector("span").textContent = laatste ? "Begin met lezen" : "Verder";
    $("#suVerder").classList.toggle("laatste", laatste);
    if (laatste) GELUID.speel("klaar");
    setTimeout(() => { const h = stapEls[n].querySelector("h2"); if (h) h.focus({preventScroll:true}); }, 60);
  }
  $("#suTerug").onclick = () => naar(i - 1);
  $("#suVerder").onclick = () => {
    if (stapEls[i].dataset.stap === "woonplaats" && !plaatsOk()){ toast("Kies uw woonplaats uit de lijst, of maak het vak leeg om dit over te slaan"); return; }
    if (i === stapEls.length - 1) klaar(); else naar(i + 1);
  };
  el.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.target.closest("input, button, textarea") && !$("#suKaart").hidden){ e.preventDefault(); $("#suVerder").click(); }
  });

  /* Van "hallo" naar de stappen */
  const naarStappen = () => {
    $("#suHallo").classList.add("weg");
    setTimeout(() => { $("#suHallo").hidden = true; $("#suKaart").hidden = false; herstart($("#suKaart"), "in"); naar(0); }, animatiesAan() ? 420 : 0);
  };
  $("#suStart").onclick = naarStappen;
  bindTaalLand(el.querySelector("#suTaalpaneel"));
  $("#suTaalknop").onclick = () => { const p = $("#suTaalpaneel"); p.hidden = !p.hidden; $("#suTaalknop").setAttribute("aria-expanded", String(!p.hidden)); };
  $("#suLater").onclick = async () => { await bewaarInst({eerste_start:false}); sluit(); };
  GELUID.speel("welkom");
  setTimeout(() => { const s = $("#suStart"); if (s) s.focus({preventScroll:true}); }, animatiesAan() ? 2600 : 50);

  async function klaar(){
    $("#suVerder").disabled = true;
    try {
      await bewaarInst({thema:I.thema, tekstgrootte:I.tekstgrootte, hoog_contrast:I.hoog_contrast, geluiden:I.geluiden, animaties:I.animaties,
        geluid_volume:I.geluid_volume, stem:I.stem, voorleessnelheid:I.voorleessnelheid, interesses:gekozen(),
        woonplaats:I.woonplaats, provincie:I.provincie, lat:I.lat, lon:I.lon, eerste_start:false});
    } catch(e){ $("#suVerder").disabled = false; toast("Opslaan lukte niet: " + e.message); return; }
    sluit();
    gaNaar("home");
    setTimeout(() => toast("Alles is klaar. Veel leesplezier!"), 500);
  }
  function sluit(){
    stopSpraak();
    el.classList.add("weg");
    setTimeout(() => el.remove(), animatiesAan() ? 650 : 0);
  }
}

/* ======================================================================
   Luisteren (radio en muziek), tv kijken en live voetbal
   ====================================================================== */

/* ---------------- Radio, met reserve-adressen ---------------- */
const initialen = naam => (naam || "?").replace(/^NPO\s+/i, "").replace(/[^A-Za-z0-9% ]/g, "").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase() || "R";
S.zenderMap = {};
function onthoudZenders(lijst){ (lijst || []).forEach(z => { S.zenderMap[z.id] = z; }); }
function zenderKnop(z){
  return `<button class="zender" type="button" data-zender="${esc(z.id)}" style="--c:${esc(z.kleur || "#455A64")}">
    <span class="zlogo"><span class="zinit${(z.kort || "").length > 2 ? " lang" : ""}">${esc(z.kort || initialen(z.naam))}</span>${z.logo ? `<img src="${esc(z.logo)}" alt="" loading="lazy" onerror="this.remove()">` : ""}</span>
    <span class="ztekst"><b>${esc(z.naam)}</b><span>${esc(z.sub || "")}</span></span><span class="zplay">${ic("play")}</span></button>`;
}
function speelRadio(z){
  if (!z) return;
  stopSpraak();
  if (S.radio && S.radio.id === z.id){ stopRadio(); return; }
  S.radio = z; S.radioUrls = [z.url, ...(z.alt || [])].filter((u, i, a) => u && a.indexOf(u) === i); S.radioPoging = 0;
  probeerRadio();
}
function probeerRadio(){
  const z = S.radio; if (!z) return;
  clearTimeout(S.radioTimer);
  const url = S.radioUrls[S.radioPoging];
  if (!url){
    toast(`${z.naam} is nu niet te bereiken. Probeer het later nog eens, of kies een andere zender.`);
    GELUID.speel("fout"); stopRadio(); return;
  }
  S.radioLaden = true; werkBalkenBij(); markeerZenders();
  speler.src = url; speler.volume = S.volume ?? .8;
  speler.play().catch(() => {});
  /* Komt er na 12 seconden nog niets, dan het volgende adres proberen */
  S.radioTimer = setTimeout(() => { if (S.radio === z && S.radioLaden){ S.radioPoging++; probeerRadio(); } }, 12000);
}
function stopRadio(){
  if (!S.radio) return;
  clearTimeout(S.radioTimer);
  S.radio = null; S.radioLaden = false; speler.pause(); speler.removeAttribute("src"); speler.load();
  werkBalkenBij(); markeerZenders();
}
speler.addEventListener("error", () => { if (S.radio && speler.getAttribute("src")){ S.radioPoging++; probeerRadio(); } });
speler.addEventListener("playing", () => { if (S.radio){ clearTimeout(S.radioTimer); S.radioLaden = false; werkBalkenBij(); markeerZenders(); } });
function markeerZenders(){
  $$("[data-zender]").forEach(b => {
    const aan = S.radio && S.radio.id === b.dataset.zender;
    b.classList.toggle("aan", !!aan); b.classList.toggle("verbinden", !!(aan && S.radioLaden));
    const p = b.querySelector(".zplay");
    if (p) p.innerHTML = aan ? (S.radioLaden ? `<i class="draai" aria-hidden="true"></i>` : ic("stop")) : ic("play");
  });
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-zender]"); if (!b) return;
  speelRadio(S.zenderMap[b.dataset.zender] || (S.start.zenders || []).find(z => z.id === b.dataset.zender));
});

VIEWS.luisteren = async v => {
  zetKop("Luisteren", "Radio, muziek en het nieuws voorgelezen.");
  onthoudZenders(S.start.zenders);
  inhoud(`<section class="vak luisterkaart">
      <div class="lk-kop"><span class="lk-ic">${ic("luid")}</span><div><h2>Het nieuws voorgelezen</h2>
      <p class="vaksub">De app leest de belangrijkste berichten één voor één voor, net als een radiojournaal. U kunt gewoon doorlezen of iets anders doen.</p></div></div>
      <p style="margin:.2rem 0 .6rem;font-weight:600">Welk nieuws?</p>
      <div class="rij"><div class="keuzes" id="rmbron"><button type="button" aria-pressed="true" data-b="algemeen">Laatste nieuws</button>${S.start.omroep_nu ? `<button type="button" aria-pressed="false" data-b="regio">${esc(S.start.omroep_nu)}</button>` : ""}<button type="button" aria-pressed="false" data-b="aanbevolen">Voor u</button><button type="button" aria-pressed="false" data-b="sport">Sport</button></div>
      <button class="knop hoofd groot" type="button" id="rmstart">${ic("play")} Begin met voorlezen</button></div></section>
    <section class="zoekzender"><h2 class="tussen" style="margin:0 0 .6rem">Radio en muziek</h2>
      <div class="rij"><input class="veld" id="zenderzoek" placeholder="Zoek een zender of soort muziek, bijvoorbeeld ‘jazz’" aria-label="Zoek een zender">
      <button class="knop" type="button" id="zenderzoekknop">${ic("zoek")} Zoeken</button></div><div id="zoekzenders"></div></section>
    <div id="zenderlijst"><p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>De zenders worden klaargezet…</p></div>
    <p class="uitleg">${S.start.land.code === "NL" ? "Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid. Op zaterdag en zondag hoort u op NPO Radio 1 live voetbal in ‘Langs de Lijn’." : "Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid."}</p>`);
  bindDrukknoppen($("#inhoud"));
  $("#rmstart").onclick = () => { const b = $("#rmbron [aria-pressed='true']"); startRadiomodus(b ? b.dataset.b : "algemeen"); };
  const zoek = async () => {
    const q = $("#zenderzoek").value.trim(); if (q.length < 2) return;
    $("#zoekzenders").innerHTML = `<p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>Bezig met zoeken…</p>`;
    try {
      const d = await api("/api/radiozoek?q=" + encodeURIComponent(q));
      onthoudZenders(d.zenders);
      $("#zoekzenders").innerHTML = d.zenders.length ? `<h3 class="zgroep">Gevonden</h3><div class="zenders">${d.zenders.map(zenderKnop).join("")}</div>`
        : `<p class="melding">Geen zender gevonden met ‘${esc(q)}’. Probeer een andere naam of een soort muziek, zoals ‘klassiek’ of ‘schlager’.</p>`;
      markeerZenders();
    } catch(e){ $("#zoekzenders").innerHTML = `<p class="melding">Zoeken lukte niet. Is de computer verbonden met internet?</p>`; }
  };
  $("#zenderzoekknop").onclick = zoek;
  $("#zenderzoek").onkeydown = e => { if (e.key === "Enter") zoek(); };
  const toon = d => {
    if (S.view !== v || !$("#zenderlijst")) return;
    onthoudZenders(d.zenders);
    $("#zenderlijst").innerHTML = d.groepen.map(g => {
      const lijst = d.zenders.filter(z => z.groep === g.id); if (!lijst.length) return "";
      return `<h3 class="zgroep">${esc(g.naam)}</h3><div class="zenders">${lijst.map(zenderKnop).join("")}</div>`;
    }).join("");
    markeerZenders();
  };
  try {
    const d = S.zenderData || await api("/api/zenders"); S.zenderData = d; toon(d);
    /* De logo's en actuele adressen komen soms een paar tellen later binnen */
    if (!d.zenders.some(z => z.logo)) setTimeout(async () => { try { const n = await api("/api/zenders"); if (n.zenders.some(z => z.logo)){ S.zenderData = n; toon(n); } } catch(e){} }, 9000);
  } catch(e){ toon({zenders:S.start.zenders, groepen:[{id:"nieuws", naam:"Zenders"}, {id:"hits", naam:""}, {id:"vroeger", naam:""}, {id:"nl", naam:""}, {id:"rustig", naam:""}]}); }
};

/* ---------------- Tv kijken ---------------- */
async function kijk(id){
  stopRadio(); stopSpraak();
  try { const r = await api("/api/kijk", {id}); toast(`${r.naam} wordt geopend in een eigen venster…`); }
  catch(e){ toast("Openen lukte niet: " + e.message); }
}
VIEWS.kijken = v => {
  const L = S.start.land;
  zetKop("Tv kijken", L.code === "NL" ? "Kijk live naar NPO 1, 2 en 3. De zender opent in een eigen, groot venster." : "Kijk live televisie. De zender opent in een eigen, groot venster.");
  const tv = L.tv;
  inhoud(`<div class="tvtegels">${tv.map(([id, nr, naam, sub, kl]) => `<button class="tvtegel" type="button" data-kijk="${id}" style="--c:${kl}">
      <span class="tvnr">${nr}</span><span class="tvtekst"><b>${naam}</b><span>${sub}</span></span><span class="tvplay">${ic("play")} Kijken</span></button>`).join("")}</div>
    <section class="vak" style="margin-top:1.4rem"><div class="vakkop"><h2>Meer om te kijken</h2></div>
      <div class="kijkrij">
        ${L.tv_meer.map(([id, naam]) => `<button class="knop" type="button" data-kijk="${esc(id)}">${ic("tv")} ${esc(naam)}</button>`).join("")}
        <button class="knop" type="button" data-ga="voetbal">${ic("bal")} Voetbal live</button>
      </div></section>
    <p class="uitleg">Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app. ${esc(L.tv_uitleg)}</p>`);
  $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
};

/* ---------------- Voetbal live ---------------- */
VIEWS.voetbal = async v => {
  zetKop("Voetbal live", "Uitslagen van vandaag. Wedstrijden die bezig zijn, worden vanzelf bijgewerkt.",
    [{t:"Vernieuwen", ic:"vernieuw", f:() => laadVoetbal(v, true)}]);
  v.filter = v.filter || "alles";
  laden("De wedstrijden worden opgehaald…", true);
  await laadVoetbal(v);
  clearInterval(S.voetbalTimer);
  S.voetbalTimer = setInterval(() => {
    if (S.view !== v){ clearInterval(S.voetbalTimer); return; }
    if (!document.hidden) laadVoetbal(v, false, true);
  }, 30000);
};
async function laadVoetbal(v, vers, stil){
  let d;
  try { const p = api("/api/voetbal" + (vers ? "?vers=1" : "")); d = stil ? await p : await minstens(p, 600); }
  catch(e){ if (!stil) fout("Het voetbal kon niet worden opgehaald", "Controleer de internetverbinding.", () => laadVoetbal(v, true)); return; }
  if (S.view !== v) return;
  const oud = S.voetbalScores || {}, nieuw = {}, goals = [];
  for (const w of d.wedstrijden){
    const k = w.thuis.score + "-" + w.uit.score; nieuw[w.id] = k;
    if (oud[w.id] !== undefined && oud[w.id] !== k && w.live) goals.push(w.id);
  }
  S.voetbalScores = nieuw; v.data = d;
  toonVoetbal(v, goals);
  if (goals.length){
    const w = d.wedstrijden.find(x => x.id === goals[0]);
    GELUID.speel("nieuws");
    toast(`Doelpunt! ${w.thuis.naam} ${w.thuis.score} – ${w.uit.score} ${w.uit.naam}`);
  }
}
function vbKaart(w, goal){
  const kant = k => `<div class="vbploeg ${k}">${w[k].logo ? `<img src="${esc(w[k].logo)}" alt="" onerror="this.style.visibility='hidden'">` : `<span class="vbgeen"></span>`}<b>${esc(w[k].naam)}</b></div>`;
  const doelp = (w.doelpunten || []).length ? `<div class="vbgoals">${["thuis", "uit"].map(k => `<ul class="${k}">${w.doelpunten.filter(g => g.kant === k).map(g =>
      `<li>${ic("bal")} ${esc(g.minuut)} ${esc(g.speler)}${g.soort === "pen" ? " (strafschop)" : g.soort === "eigen" ? " (eigen doelpunt)" : ""}</li>`).join("")}</ul>`).join("")}</div>` : "";
  return `<article class="vbkaart${w.live ? " live" : ""}${goal ? " goal" : ""}" data-wedstrijd="${esc(w.code)}|${esc(w.id)}" tabindex="0" role="button" aria-label="${esc(w.thuis.naam)} tegen ${esc(w.uit.naam)}, meer informatie">
    <div class="vbkop"><span>${esc(w.competitie)}</span>${w.live ? `<span class="vblive"><i aria-hidden="true"></i>${esc(w.status)}</span>` : `<span>${esc(w.status)}</span>`}</div>
    <div class="vbmidden">${kant("thuis")}<div class="vbscore">${w.staat === "pre" ? `<span class="vbtijd">${esc(w.status)}</span>` : `${esc(w.thuis.score)}<i>–</i>${esc(w.uit.score)}`}</div>${kant("uit")}</div>${doelp}<span class="vbmeer">Goals, kaarten en opstelling ${ic("verder")}</span></article>`;
}
function toonVoetbal(v, goals){
  const d = v.data, f = v.filter;
  const lijst = d.wedstrijden.filter(w => f === "alles" || (f === "nl" ? w.nederlands : !w.nederlands));
  const groep = (titel, staat) => { const l = lijst.filter(w => w.staat === staat); return l.length ? `<h2 class="tussen">${titel}</h2><div class="vbraster">${l.map(w => vbKaart(w, goals.includes(w.id))).join("")}</div>` : ""; };
  const r1 = S.zenderMap.radio1 || (S.start.zenders || []).find(z => z.id === "radio1");
  if (d.regio_radio) onthoudZenders([d.regio_radio]);
  const scroll = $("#hoofd").scrollTop;
  const NLD = S.start.land.code === "NL";
  inhoud(`<div class="rij vbfilter"><div class="keuzes" id="vbfilter">${[["alles", "Alle wedstrijden"], ["nl", NLD ? "Nederlands voetbal" : "Uit eigen land"], ["buiten", "Buitenland"]].map(([k, n]) =>
      `<button type="button" data-f="${k}" aria-pressed="${f === k}">${n}</button>`).join("")}</div><span class="vbbij">Bijgewerkt om ${esc(d.bijgewerkt)}</span></div>
    <section class="vak vbmedia"><div class="vakkop"><h2>Live meeluisteren of kijken</h2></div>
      <div class="kijkrij">
        ${r1 ? `<button class="knop hoofd" type="button" data-zender="radio1">${ic("radio")} Luister live: NPO Radio 1</button>` : ""}
        ${d.regio_radio ? `<button class="knop" type="button" data-zender="regio">${ic("radio")} ${esc(d.regio_radio.naam)}</button>` : ""}
        ${NLD ? `<button class="knop" type="button" data-kijk="noslive">${ic("tv")} NOS Live (gratis)</button>
        <button class="knop" type="button" data-kijk="npo1">${ic("tv")} NPO 1</button>
        <button class="knop" type="button" data-kijk="espn">${ic("tv")} ESPN</button>
        <button class="knop" type="button" data-kijk="ziggo">${ic("tv")} Ziggo Sport</button>
        <button class="knop" type="button" data-kijk="viaplay">${ic("tv")} Viaplay</button>` : [...S.start.land.tv_meer.filter(x => /sport/i.test(x[0])), ...S.start.land.tv.slice(0, 2)].map(x =>
          `<button class="knop" type="button" data-kijk="${esc(x[0])}">${ic("tv")} ${esc(x.length > 2 ? x[2] : x[1])}</button>`).join("")}
      </div>
      ${NLD ? `<p class="vaksub" style="margin:.8rem 0 0">Op de radio hoort u veel wedstrijden gratis live op NPO Radio 1. Live voetbal op tv is meestal alleen te zien met een abonnement:
        de Eredivisie bij ESPN, de Champions League onder andere bij Ziggo Sport. Oranje en grote toernooien zijn vaak gratis te zien bij de NOS op NPO 1.
        Bij ESPN, Ziggo Sport en Viaplay logt u in met uw eigen account.</p>` : `<p class="vaksub" style="margin:.8rem 0 0">Live voetbal op tv is vaak alleen te zien met een abonnement. Grote toernooien zijn meestal gratis te zien bij de publieke omroep.</p>`}</section>
    ${groep("Nu bezig", "in")}${groep("Nog te spelen vandaag", "pre")}${groep("Afgelopen", "post")}
    ${lijst.length ? "" : `<div class="leeg"><h2>Geen wedstrijden</h2><p>Er staan vandaag geen wedstrijden op het programma in deze keuze.</p></div>`}`);
  $("#hoofd").scrollTop = scroll;
  $$("#vbfilter [data-f]").forEach(b => b.onclick = () => { v.filter = b.dataset.f; toonVoetbal(v, []); });
  $$("[data-kijk]").forEach(b => b.onclick = () => kijk(b.dataset.kijk));
  markeerZenders();
}

/* ---------------- Eén wedstrijd: verloop, opstelling en statistieken ---------------- */
document.addEventListener("click", e => {
  const k = e.target.closest("[data-wedstrijd]"); if (!k) return;
  e.stopPropagation();
  const [code, id] = k.dataset.wedstrijd.split("|");
  if (S.view.soort === "voetbal") S.voetbalScroll = $("#hoofd").scrollTop;
  ga({soort:"wedstrijd", code, id, tab:"verloop", terugNaar: S.view.soort === "voetbal" ? "voetbal" : "home"});
}, true);

const GEBEURTENIS = {
  goal:["Doelpunt", "bal"], pen:["Doelpunt uit strafschop", "bal"], eigen:["Eigen doelpunt", "bal"], penmis:["Strafschop gemist", "kruis"],
  geel:["Gele kaart", ""], tweedegeel:["Tweede gele kaart, dus rood", ""], rood:["Rode kaart", ""], wissel:["Wissel", ""], var:["Videoscheidsrechter", "tv"],
};
function kaartje(soort){ return soort === "geel" ? `<span class="kaartje geel"></span>` : soort === "rood" ? `<span class="kaartje rood"></span>` : soort === "tweedegeel" ? `<span class="kaartje geel"></span><span class="kaartje rood"></span>` : ""; }
function gebIcoon(soort){
  if (["geel", "rood", "tweedegeel"].includes(soort)) return `<span class="gbic kaart">${kaartje(soort)}</span>`;
  if (soort === "wissel") return `<span class="gbic wissel"><b>↑</b><i>↓</i></span>`;
  return `<span class="gbic ${soort}">${ic((GEBEURTENIS[soort] || ["", "bal"])[1] || "bal")}</span>`;
}

VIEWS.wedstrijd = async v => {
  zetKop("Wedstrijd", "", [{t: v.terugNaar === "voetbal" ? "Alle wedstrijden" : "Terug", ic:"vorig", f:() => ga({soort: v.terugNaar || "voetbal"}, v.terugNaar === "voetbal" ? S.voetbalScroll : 0)},
                          {t:"Vernieuwen", ic:"vernieuw", f:() => laadWedstrijd(v, true)}]);
  laden("De wedstrijd wordt opgehaald…", true);
  await laadWedstrijd(v);
  clearInterval(S.wedstrijdTimer);
  S.wedstrijdTimer = setInterval(() => {
    if (S.view !== v){ clearInterval(S.wedstrijdTimer); return; }
    if (!document.hidden && v.data && v.data.live) laadWedstrijd(v, false, true);
  }, 30000);
};
async function laadWedstrijd(v, vers, stil){
  let d;
  try { const p = api(`/api/wedstrijd?code=${encodeURIComponent(v.code)}&id=${encodeURIComponent(v.id)}${vers ? "&vers=1" : ""}`); d = stil ? await p : await minstens(p, 500); }
  catch(e){ if (!stil) fout("De wedstrijd kon niet worden opgehaald", "Probeer het zo nog eens.", () => laadWedstrijd(v, true)); return; }
  if (S.view !== v || !d.thuis || !d.uit) return;
  const oud = v.data, goal = oud && (oud.thuis.score !== d.thuis.score || oud.uit.score !== d.uit.score);
  v.data = d;
  toonWedstrijd(v, goal);
  if (goal){ GELUID.speel("nieuws"); toast(`Doelpunt! ${d.thuis.naam} ${d.thuis.score} – ${d.uit.score} ${d.uit.naam}`); }
}
function toonWedstrijd(v, goal){
  const d = v.data, scroll = $("#hoofd").scrollTop;
  $("#titel").textContent = `${d.thuis.naam} – ${d.uit.naam}`;
  const scorers = k => d.gebeurtenissen.filter(g => g.kant === k && ["goal", "pen", "eigen"].includes(g.soort))
    .map(g => `<li>${ic("bal")} ${esc(g.speler)} ${esc(g.minuut)}${g.soort === "pen" ? " (strafschop)" : g.soort === "eigen" ? " (eigen doelpunt)" : ""}</li>`).join("");
  const rood = k => d.gebeurtenissen.filter(g => g.kant === k && ["rood", "tweedegeel"].includes(g.soort)).map(g => `<li>${kaartje("rood")} ${esc(g.speler)} ${esc(g.minuut)}</li>`).join("");
  const ploeg = k => `<div class="wdploeg">${d[k].logo ? `<img src="${esc(d[k].logo)}" alt="" onerror="this.style.visibility='hidden'">` : ""}<b>${esc(d[k].naam)}</b><ul class="wdscorers">${scorers(k)}${rood(k)}</ul></div>`;
  const tabs = [["verloop", "Verloop"], ["opstelling", "Opstelling"], ["stats", "Statistieken"]];
  inhoud(`<section class="wdkop${d.live ? " live" : ""}${goal ? " goal" : ""}">
      <div class="wdmeta"><span>${esc(d.competitie)}</span>${d.live ? `<span class="vblive"><i aria-hidden="true"></i>${esc(d.status)}</span>` : `<span class="wdstatus">${esc(d.status)}</span>`}</div>
      <div class="wdmidden">${ploeg("thuis")}<div class="wdscore">${d.staat === "pre" ? `<span class="vbtijd">${esc(d.status)}</span>` : `${esc(d.thuis.score)}<i>–</i>${esc(d.uit.score)}`}</div>${ploeg("uit")}</div>
      ${d.stadion ? `<p class="wdplek">${ic("pin")} ${esc(d.stadion)}${d.plaats ? `, ${esc(d.plaats)}` : ""}${d.toeschouwers ? ` · ${Number(d.toeschouwers).toLocaleString("nl-NL")} toeschouwers` : ""}</p>` : ""}
    </section>
    <div class="rij wdtabs"><div class="keuzes" id="wdtabs">${tabs.map(([k, n]) => `<button type="button" data-tab="${k}" aria-pressed="${v.tab === k}">${n}</button>`).join("")}</div>
      ${d.live ? `<span class="vbbij">Wordt vanzelf bijgewerkt · ${esc(d.bijgewerkt)}</span>` : ""}</div>
    <div id="wdinhoud">${v.tab === "opstelling" ? wdOpstelling(d) : v.tab === "stats" ? wdStats(d) : wdVerloop(d)}</div>`);
  $("#hoofd").scrollTop = scroll;
  $$("#wdtabs [data-tab]").forEach(b => b.onclick = () => { v.tab = b.dataset.tab; toonWedstrijd(v, false); });
}
function wdVerloop(d){
  const lijst = d.gebeurtenissen.filter(g => g.soort !== "aftrap" || d.gebeurtenissen.length < 3);
  if (!lijst.length) return `<div class="leeg"><h2>${d.staat === "pre" ? "Nog niet begonnen" : "Nog niets gebeurd"}</h2><p>${d.staat === "pre" ? "Zodra de wedstrijd begint, ziet u hier de doelpunten, kaarten en wissels." : "Er zijn nog geen doelpunten, kaarten of wissels."}</p></div>`;
  return `<ol class="tijdlijnwd">${lijst.map(g => {
    if (["rust", "einde", "aftrap"].includes(g.soort)) return `<li class="tlscheid"><span>${g.soort === "rust" ? "Rust" : g.soort === "einde" ? "Einde wedstrijd" : "Aftrap"}</span></li>`;
    const [naam] = GEBEURTENIS[g.soort] || [g.soort];
    const tekst = g.soort === "wissel"
      ? `<b class="erin">${esc(g.speler)}</b><span class="eruit">${esc(g.extra)}</span>`
      : `<b>${esc(g.speler)}</b>${g.extra && ["goal", "pen"].includes(g.soort) ? `<span>Aangever: ${esc(g.extra)}</span>` : ""}`;
    return `<li class="tl ${g.kant || "midden"} ${g.soort}"><div class="tlkaart">${gebIcoon(g.soort)}<div class="tltekst"><span class="tlsoort">${esc(naam)}</span>${tekst}</div></div><span class="tlmin">${esc(g.minuut)}</span></li>`;
  }).join("")}</ol>`;
}
function wdOpstelling(d){
  if (!d.thuis.spelers.length) return `<div class="leeg"><h2>Opstelling nog niet bekend</h2><p>Meestal komt de opstelling ongeveer een uur voor de aftrap.</p></div>`;
  const tekstKleur = hex => { const n = parseInt(hex.slice(1), 16); const r = n >> 16, g = (n >> 8) & 255, b = n & 255; return (r * 299 + g * 587 + b * 114) / 1000 > 150 ? "#111" : "#fff"; };
  let kl = {thuis: d.thuis.kleur, uit: d.uit.kleur};
  if (kl.thuis.toLowerCase() === kl.uit.toLowerCase()) kl.uit = d.uit.kleur2;
  const helft = k => {
    const basis = d[k].spelers.filter(s => s.basis);
    const linies = [0, 1, 2, 3, 4, 5].map(l => basis.filter(s => s.linie === l).sort((a, b) => a.plek - b.plek));
    const rijen = (k === "thuis" ? linies : linies.slice().reverse()).filter(r => r.length);   /* thuis links (keeper links), uit rechts */
    return `<div class="veldhelft ${k}">${rijen.map(r => `<div class="linie">${r.map(s => `<div class="speler" title="${esc(s.naam)}">
        <span class="shirt" style="background:${kl[k]};color:${tekstKleur(kl[k])}">${esc(s.nr)}${s.goals ? `<i class="sp-goal">${ic("bal")}${s.goals > 1 ? s.goals : ""}</i>` : ""}${s.rood ? `<i class="sp-kaart">${kaartje("rood")}</i>` : s.geel ? `<i class="sp-kaart">${kaartje("geel")}</i>` : ""}${s.eruit ? `<i class="sp-wissel">↓</i>` : ""}</span>
        <span class="spnaamwd">${esc(s.kort)}</span></div>`).join("")}</div>`).join("")}</div>`;
  };
  const wissels = k => {
    const l = d[k].spelers.filter(s => !s.basis);
    return `<div class="wissellijst"><h3>${esc(d[k].naam)}${d[k].formatie ? ` <span>${esc(d[k].formatie)}</span>` : ""}</h3><p class="wdklein">Wissels</p><ul>${l.map(s => `<li class="${s.erin ? "erin" : ""}"><span class="wnr">${esc(s.nr)}</span>${esc(s.naam)}${s.erin ? ` <b>↑ ingevallen</b>` : ""}${s.goals ? ` ${ic("bal")}` : ""}${s.geel ? ` ${kaartje("geel")}` : ""}${s.rood ? ` ${kaartje("rood")}` : ""}</li>`).join("") || "<li>Geen wissels bekend</li>"}</ul></div>`;
  };
  return `<div class="opstelling"><div class="voetbalveld" role="img" aria-label="Opstelling op het veld">
      <div class="veldnaam links">${esc(d.thuis.naam)}${d.thuis.formatie ? ` · ${esc(d.thuis.formatie)}` : ""}</div>
      <div class="veldnaam rechts">${esc(d.uit.naam)}${d.uit.formatie ? ` · ${esc(d.uit.formatie)}` : ""}</div>
      ${helft("thuis")}<div class="middenlijn"></div>${helft("uit")}</div>
    <div class="wissels">${wissels("thuis")}${wissels("uit")}</div></div>`;
}
function wdStats(d){
  if (!d.stats.length) return `<div class="leeg"><h2>Nog geen statistieken</h2><p>Die komen zodra de wedstrijd bezig is.</p></div>`;
  return `<div class="wdstats"><div class="wdstatkop"><b>${esc(d.thuis.naam)}</b><b>${esc(d.uit.naam)}</b></div>${d.stats.map(s => {
    const tot = s.a + s.b, pa = tot ? Math.round(100 * s.a / tot) : 50;
    return `<div class="stat"><div class="statrij"><b class="${s.a > s.b ? "meer" : ""}">${esc(s.thuis)}</b><span>${esc(s.naam)}</span><b class="${s.b > s.a ? "meer" : ""}">${esc(s.uit)}</b></div>
      <div class="statbalk"><i class="t" style="width:${pa}%"></i><i class="u" style="width:${100 - pa}%"></i></div></div>`;
  }).join("")}</div>`;
}
document.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.matches && e.target.matches("[data-wedstrijd]")) e.target.click(); });

/* ======================================================================
   Spellen: schaken en dammen tegen de computer
   ====================================================================== */
const SPEL_NIVEAUS = [["makkelijk", "Makkelijk"], ["gemiddeld", "Gemiddeld"], ["moeilijk", "Moeilijk"]];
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
function skZoek(st, diepte, alfa, beta, ply){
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
function skBeste(st, niveau){
  const werk = skKopie(st);
  if (niveau === "moeilijk"){        /* sterkst: 4 zetten vooruit denken, met snoeien vanaf de eerste zet */
    let beste = null, bs = -1e9;
    for (const z of skLegaal(werk).sort((a, b) => skOrde(b) - skOrde(a))){
      const t = skDoe(werk, z); const s = -skZoek(werk, 3, -1e9, -bs, 1); skTerug(werk, z, t);
      if (s > bs){ bs = s; beste = z; }
    }
    return beste;
  }
  const diepte = niveau === "makkelijk" ? 1 : 2;
  const ruis = niveau === "makkelijk" ? 160 : 30;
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
function dmBeste(st, niveau){
  /* makkelijk: 1 zet vooruit, gemiddeld: 2, moeilijk: 3. Met wat menselijke onzekerheid. */
  const diepte = niveau === "makkelijk" ? 1 : niveau === "gemiddeld" ? 2 : 3;
  const ruis = niveau === "makkelijk" ? 130 : niveau === "gemiddeld" ? 35 : 12;
  const scores = dmZetten(st).map(z => ({z, s: -dmZoek(dmDoe(st, z), diepte - 1, -1e9, 1e9, 1, diepte + 2) + Math.random() * ruis}));
  scores.sort((a, b) => b.s - a.s);
  if (!scores.length) return null;
  /* af en toe kiest hij, net als een mens, een iets mindere zet */
  const kans = niveau === "makkelijk" ? .3 : niveau === "gemiddeld" ? .15 : .05;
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
  const o = S.spelOpties[soort] = S.spelOpties[soort] || {niveau:"gemiddeld", kleur:"w", tijd:0};
  const lopend = (S.spel && S.spel.soort === soort && !S.spel.uitkomst) || !!(S.bewaardSpel || {})[soort];
  zetKop(A.naam, A.uitleg, soort === "dammen" ? [{t:"Spelregels", ic:"hulp", f:dmRegels}, {t:"Leren dammen", ic:"lamp", f:() => ga({soort:"damtraining"})}] : [{t:"Leren schaken", ic:"lamp", f:() => ga({soort:"schaaktraining"})}]);
  const groep = (titel, sleutel, opties, uitleg) => `<div class="smgroep"><h3>${titel}</h3>${uitleg ? `<p>${uitleg}</p>` : ""}
    <div class="smopties" data-optie="${sleutel}">${opties.map(([w, n, sub, extra]) => `<button type="button" class="smoptie" data-w='${JSON.stringify(w)}' aria-pressed="${o[sleutel] === w}">${extra || ""}<b>${n}</b>${sub ? `<span>${sub}</span>` : ""}</button>`).join("")}</div></div>`;
  const stuk = (kl) => soort === "schaken" ? `<span class="smstuk stuk ${kl}">♚︎</span>` : `<span class="smschijf schijf ${kl}"></span>`;
  inhoud(`<div class="spelmenu" style="--c:${A.kleur}">
    <div class="smkop"><span class="smicoon">${ic(A.icoon)}</span><div><h2>${A.naam}</h2><p>Kies hoe u wilt spelen en klik op ‘Begin’. Het spel opent over het hele scherm.</p></div></div>
    ${groep("Hoe sterk speelt de computer?", "niveau", [["makkelijk", "Makkelijk", "Om rustig te leren"], ["gemiddeld", "Gemiddeld", "Een gewone tegenstander"], ["moeilijk", "Moeilijk", "Denkt goed vooruit"]])}
    ${groep("Met welke kleur speelt u?", "kleur", [["w", "Wit", "U begint", stuk("wit")], ["b", "Zwart", "De computer begint", stuk("zwart")], ["willekeurig", "Willekeurig", "Laat het lot beslissen", `<span class="smdobbel">${ic("dobbel")}</span>`]])}
    ${groep("Bedenktijd per speler", "tijd", TIJDEN.map(([w, n]) => [w, n, w ? "per speler" : "Rustig aan"]), "Met een klok heeft elke speler een vaste tijd voor het hele spel. Is uw tijd op, dan heeft u verloren.")}
    ${soort === "dammen" ? `<button class="smtraining" type="button" data-ga="damtraining"><span class="smicoon" style="--c:#2E7D32">${ic("lamp")}</span><span><b>Leren dammen</b><span>Schuiven, slaan, een dam halen en slimme slagen. Met opdrachten op het bord.</span></span>${ic("verder")}</button>` : ""}
    ${soort === "schaken" ? `<button class="smtraining" type="button" data-ga="schaaktraining"><span class="smicoon" style="--c:#2E7D32">${ic("lamp")}</span><span><b>Leren schaken</b><span>Korte lessen: hoe lopen de stukken, schaakmat zetten, de vork, rokeren en meer. Met opdrachten op het bord.</span></span>${ic("verder")}</button>` : ""}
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
    toonStats();
  }));
  toonStats();
  api("/api/spelstats").then(d => { S.spelStats = d.stats; toonStats(); }).catch(() => {});
  $("#smbegin").onclick = () => spelStart(soort);
  if ($("#smverder")) $("#smverder").onclick = () => spelHervat(soort);
  if (!lopend && !(S.bewaardGevraagd || {})[soort]){
    (S.bewaardGevraagd = S.bewaardGevraagd || {})[soort] = true;
    api("/api/spelbewaar?soort=" + soort).then(d => {
      if (d.spel && d.spel.st){ (S.bewaardSpel = S.bewaardSpel || {})[soort] = d.spel; if (S.view && S.view.soort === soort) spelMenu(soort); }
    }).catch(() => {});
  }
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
const magTerug = g => g && g.opties.niveau !== "moeilijk" && !g.uitkomst && !g.denkt && !g.typt && g.A.beurt(g.st) === g.mens && (g.terug || []).some(t => t.mens);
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
  const groet = {makkelijk:"Ik speel rustig, dus neem gerust de tijd.", gemiddeld:"Ik zal mijn best doen.", moeilijk:"Ik ga er eens goed voor zitten."}[o.niveau];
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
  const niveau = {makkelijk:"makkelijk", gemiddeld:"gemiddeld", moeilijk:"moeilijk"}[g.opties.niveau];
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
        ${!g.uitkomst && g.opties.niveau !== "moeilijk" ? `<button class="knop groot" type="button" id="spterug" ${magTerug(g) ? "" : "disabled"}>${ic("vorig")} Zet terug</button>` : ""}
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
/* De computer doet alsof hij nadenkt, zoals een echte tegenstander:
   een voor de hand liggende zet gaat vlot, een lastige stelling duurt langer. */
function bedenktijd(g, zetten, beste){
  const r = (a, b) => a + Math.random() * (b - a);
  let ms;
  if (zetten.length === 1) ms = r(700, 1300);
  else if (g.zetten.length < 6) ms = r(900, 2200);
  else if (beste && g.A.slaat(beste) && g.laatste && g.A.slaat(g.laatste)) ms = r(1000, 2400);   /* terugslaan */
  else ms = {makkelijk:r(1500, 3500), gemiddeld:r(2000, 5000), moeilijk:r(2500, 6500)}[g.opties.niveau];
  if (Math.random() < .12 && zetten.length > 3) ms += r(1500, 4000);                              /* af en toe twijfelen */
  if (g.klok){ const over = g.klok[g.A.beurt(g.st)]; ms = Math.min(ms, Math.max(300, over / 25)); }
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
  g.hint = g.A.beste(g.st, "gemiddeld");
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
  const sleutel = `${g.soort}|${g.opties.niveau}|${g.opties.tijd}`;
  const bewaren = api("/api/spelstats", {sleutel, uitslag: winnaar === "remise" ? "r" : winnaar === g.mens ? "w" : "v"})
    .then(d => { S.spelStats = d.stats; return d.record; }).catch(() => null);
  setTimeout(async () => {
    const r = await bewaren;
    if (S.spel !== g) return;
    const advies = r ? spelAdvies(g, r) : null;
    if (advies) chatZeg(g, "c", advies.zin, "advies");
    const reeks = r && !advies && Math.abs(r.reeks) >= 2 ? `<p class="spreeks">${r.reeks > 0 ? `${r.reeks} keer op rij gewonnen` : `${-r.reeks} keer op rij verloren`} op ${esc(g.opties.niveau)}, ${esc(tijdNaam(g.opties.tijd))}.</p>` : "";
    const el = dialoog(soort === "gewonnen" ? "Gewonnen!" : soort === "verloren" ? "Verloren" : "Gelijkspel",
      `<p>${esc(tekst)}</p>${reeks}${advies ? `<div class="spadvies ${advies.soort}"><p>${esc(advies.zin)}</p>${advies.keuzes.length ? `<div class="rij">${advies.keuzes.map((k, i) => `<button class="knop hoofd" type="button" data-advies="${i}">${ic("play")} ${esc(k.t)}</button>`).join("")}</div>` : ""}</div>` : ""}`,
      [{t:"Bord bekijken"}, {t:"Naar het menu", f:spelSluiten},
       ...((g.partij || []).length > 1 ? [{t:"Partij terugkijken", f:() => setTimeout(partijBekijken, 50)}] : []),
       {t:"Nog een keer", hoofd:!advies || !advies.keuzes.length, f:() => spelStart(g.soort)}]);
    if (advies) el.querySelectorAll("[data-advies]").forEach(b => b.onclick = () => {
      Object.assign(S.spelOpties[g.soort], advies.keuzes[+b.dataset.advies].opties);
      el.querySelector(".dialoogknoppen button").click();
      spelStart(g.soort);
      toast(`Nieuw spel: ${S.spelOpties[g.soort].niveau}, ${tijdNaam(S.spelOpties[g.soort].tijd)}.`);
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
const MOEILIJKER = {makkelijk:"gemiddeld", gemiddeld:"moeilijk"}, MAKKELIJKER = {moeilijk:"gemiddeld", gemiddeld:"makkelijk"};
const KORTER = {0:10, 20:10, 15:10, 10:5, 5:1}, LANGER = {1:5, 5:10, 10:20, 15:20};
const tijdNaam = t => t ? `${t} ${t === 1 ? "minuut" : "minuten"}` : "zonder klok";
function spelAdvies(g, r){
  const o = g.opties, uit = [];
  if (r.reeks >= 3 && r.reeks % 3 === 0){
    if (MOEILIJKER[o.niveau]) uit.push({t:`Speel op ${MOEILIJKER[o.niveau]}`, opties:{niveau:MOEILIJKER[o.niveau]}});
    if (KORTER[o.tijd]) uit.push({t:o.tijd ? `Speel met ${KORTER[o.tijd]} ${KORTER[o.tijd] === 1 ? "minuut" : "minuten"}` : "Speel met een klok van 10 minuten", opties:{tijd:KORTER[o.tijd]}});
    const zin = uit.length
      ? `U heeft nu ${r.reeks} keer op rij gewonnen op ${o.niveau}, ${tijdNaam(o.tijd)}. Tijd voor een grotere uitdaging?`
      : `U heeft nu ${r.reeks} keer op rij gewonnen, op de moeilijkste stand met de kortste klok. U bent bijna niet te verslaan!`;
    return {zin, keuzes: uit, soort:"beter"};
  }
  if (r.reeks <= -3 && r.reeks % 3 === 0){
    if (MAKKELIJKER[o.niveau]) uit.push({t:`Speel op ${MAKKELIJKER[o.niveau]}`, opties:{niveau:MAKKELIJKER[o.niveau]}});
    if (o.tijd && LANGER[o.tijd]) uit.push({t:`Speel met ${LANGER[o.tijd]} minuten`, opties:{tijd:LANGER[o.tijd]}});
    if (o.tijd && !LANGER[o.tijd]) uit.push({t:"Speel zonder klok", opties:{tijd:0}});
    if (!uit.length) return null;
    return {zin:`Ik heb nu ${-r.reeks} keer op rij gewonnen. Zal ik het u iets makkelijker maken? Dan wordt het weer leuk.`, keuzes: uit, soort:"rustiger"};
  }
  return null;
}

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
    /* gemiste kans: de tegenstander maakte net een fout, en die werd niet afgestraft */
    const vorige = lijst[i - 1];
    if (vorige && ["fout", "blunder"].includes(vorige.soort) && ["fout", "blunder", "onnauwkeurig"].includes(soort) && verlies >= 150) soort = "gemist";
    const evalWit = voor.beurt === "w" ? begrens(gespeeld) : -begrens(gespeeld);
    const winVoor = winKans(begrens(score)), winNa = winKans(begrens(gespeeld));
    const nauw = Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * Math.max(0, winVoor - winNa)) - 3.1669));
    lijst.push({i, voor, z, beste: zelfde ? z : beste, besteScore: score, verlies, soort, evalWit, nauw, door: voor.beurt});
    if (voortgang) voortgang(i + 1, partij.length);
    await wacht(0);
    if (S.spel !== g) return null;
  }
  lijst.forEach(a => { const w = skWaarom(a, g.mens); a.wat = w.wat; a.beter = w.beter; });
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
    const vorige = lijst[i - 1];
    if (vorige && ["fout", "blunder"].includes(vorige.soort) && ["fout", "blunder", "onnauwkeurig"].includes(soort) && verlies >= 150) soort = "gemist";
    const door = voor.beurt === 1 ? "w" : "b";
    const evalWit = door === "w" ? begrens(gespeeld) : -begrens(gespeeld);
    const nauw = Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * Math.max(0, winKans(begrens(score)) - winKans(begrens(gespeeld)))) - 3.1669));
    lijst.push({i, voor, z, beste: best ? best.z : null, verlies, soort, evalWit, nauw, door});
    if (voortgang) voortgang(i + 1, partij.length);
    await wacht(0);
    if (S.spel !== g) return null;
  }
  lijst.forEach(a => { const w = dmWaarom(a); a.wat = w.wat; a.beter = w.beter; });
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
  const pijl = cur && cur.beste && !R.zelfde(cur.beste, cur.z) && !["boek", "beste", "uitstekend", "goed"].includes(cur.soort);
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
          <p class="anwat">${esc(cur.wat)}</p>${cur.beter ? `<p class="anbeter">${ic("lamp")} ${esc(cur.beter)}</p>` : ""}`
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
      <button class="knop spstop" type="button" id="anmenu">${ic("kruis")} Naar het menu</button>
    </aside></div>`;
  el.querySelectorAll("[data-an]").forEach(b => b.onclick = () => { g.review.i = +b.dataset.an; reviewTeken(); });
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
function reviewNav(w){
  const g = S.spel; if (!g || !g.review) return;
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
const PUZZELS = [{"fen": "3r3r/2p4k/3b2pp/8/p2p4/P2Q1P1q/1P1B1PR1/R4K2 w - -", "goed": ["d3g6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2kr1b1r/pp2qppp/4bn2/2p1N3/1n2PQ2/8/PPP1NPPP/R1B1KB1R b KQ -", "goed": ["b4c2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r3k2r/pp2bppp/3p4/2p1p1Pn/2N1P3/3PB3/1Pn1NP1P/R2K1BR1 b kq -", "goed": ["c2a1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een toren, en de tegenstander kan niet goed terugslaan."}, {"fen": "6k1/2R5/1r6/5np1/1P5p/P6P/1P3PP1/4R1K1 w - -", "goed": ["e1e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1r4kr/7p/1pn1N1p1/4pN2/P1B5/2P2P1P/1K4P1/4R3 w - -", "goed": ["f5h6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "6k1/R3Q1p1/2p2p1p/2Pb4/3r2P1/P2P3P/5P2/2K5 w - -", "goed": ["e7g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "rnbk1br1/p1ppq1pp/7n/1P2pp2/3P3P/2N2PP1/PP2P3/R1BQKBNR w KQ -", "goed": ["c1g5"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "7r/prpk3p/8/4Q3/3Nn2P/P7/2P1PPP1/R3KBR1 w Q -", "goed": ["e5e6"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r5k1/pp4p1/4q1P1/3pP2Q/3B4/P7/1P4P1/1K3R2 w - -", "goed": ["h5h7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "3r3k/4np2/1p6/2ppN2p/7P/1P6/P4PP1/6KR w - -", "goed": ["e5f7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan."}, {"fen": "r3k2r/1pp1qpb1/2n1pn2/1B4Np/p2P2b1/4PN2/PPP2PPP/1RBQK1R1 b kq -", "goed": ["e7b4"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "2kr1br1/2p1qppp/2n5/pB1n4/3P1B2/P4P2/1PP1N1PP/R2Q2KR w - -", "goed": ["b5c6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een paard, en de tegenstander kan niet goed terugslaan."}, {"fen": "7r/pp5k/2b4p/3N4/2B1P1Q1/8/PPK2P2/1R6 w - -", "goed": ["d5f6"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2bk2nr/p2n1ppp/3Q4/3NP3/4P3/2P5/PP3PqP/R3K2R w KQ -", "goed": ["d6c7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "2b1kr2/1ppp1p1p/2n3p1/r1q1p3/4P1n1/P1PB1N2/1BQP1PPP/R4KR1 b - -", "goed": ["c5f2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1r6/p1p1k1p1/2P3r1/3p1p1p/3Pn3/2B4P/4RPP1/4KB1R b K -", "goed": ["b8b1"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k2b2/p3p2B/4p3/8/2p2r2/7P/PP2nKP1/3R1R2 w - -", "goed": ["f2e2"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een paard, en de tegenstander kan niet goed terugslaan."}, {"fen": "r2r4/ppp1kp1Q/1n6/3q2P1/8/2N2N2/4PKPP/5B1R b - -", "goed": ["d5c5"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "1r4k1/5p1p/4R3/3pQ1P1/7q/2P2P2/P1P5/6K1 b - -", "goed": ["b8b1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "5b1r/1QRpk1pp/3p1p1n/1p6/3PP3/3n1N1P/PP3PP1/5K1R w - -", "goed": ["c7d7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "2b2b1r/1pkn2pp/2p5/2Pp1p2/3PpPn1/rN2P3/1R2N1PP/2BK1B1R b - -", "goed": ["g4f2"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "r2q1rk1/2p1bppp/5n2/p2pnb2/3N4/2P1P3/PP1BNPPP/R2QKB1R b K -", "goed": ["e5d3"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r1bqkb1r/p1pnp3/1p3n2/3pNp2/3P2pp/1PP5/P3PPPP/R1BQKBNR w KQkq -", "goed": ["e5c6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "6k1/2p2rpp/r7/3QR1P1/5q2/P6P/2P5/4R1K1 w - -", "goed": ["e5e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1k5r/p1p5/P7/3P1q1p/2P5/r7/4K3/8 b - -", "goed": ["f5c2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r1b1k2r/ppp2pp1/2n1p2p/1Nq5/Q3PNnP/8/PP1P2B1/R1B1K2R w KQkq -", "goed": ["b5c7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan."}, {"fen": "3r3k/1pp5/2b3R1/p7/3p1P2/8/Pn2K1P1/R7 w - -", "goed": ["a1h1"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k5/6R1/4p3/4Bb1p/2P1pPnP/6K1/6P1/3r4 b - -", "goed": ["d1d3"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "7k/8/5bPp/2pB1P2/8/3P4/1pP3K1/4R3 w - -", "goed": ["e1e8"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "5k2/R1P4p/8/1p3P2/8/4P3/1P1n1K2/8 w - -", "goed": ["c7c8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "7k/1p5p/2n5/2r3p1/4P3/4b2P/P5PR/1K3B2 b - -", "goed": ["c5c1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "4qr1k/1Q6/B7/4n3/4pn2/2B4P/PP3P1P/1KR3R1 w - -", "goed": ["b7g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "1rk4r/1bp2R2/4p1p1/3pP3/6P1/2P1b1P1/P1P1B3/R4K2 b - -", "goed": ["h8h1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "rnb1kb1r/pp1p1pp1/2p2n2/4p2p/2PNP1qP/3P1P2/PP1Q2P1/RNB1KB1R b KQkq -", "goed": ["g4g3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "3qr3/2p2p1k/p1p2P1p/2r1P3/6P1/8/1K3PBP/5R2 b - -", "goed": ["d8b8"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "6k1/2R5/2b3p1/3pQ3/2q3P1/2P3BP/P4PB1/4K1R1 w - -", "goed": ["e5g7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r2k1b1r/ppp2ppp/5n2/3B4/3N4/7P/PPP1KPP1/R1BQ3q b - -", "goed": ["h1d1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een dame, en de tegenstander kan niet goed terugslaan."}, {"fen": "2k4r/1b3ppp/2Pbp1n1/3r4/p2N4/P2P4/1Q2KPPP/4RBR1 w - -", "goed": ["b2b7"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r1bqkr2/p2n2Q1/2pb4/3p1p2/1p1Pp2p/1P6/PBP1BPP1/R2NK2R w KQq f6", "goed": ["e2h5"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r1bqkb1r/ppp3pp/8/1N2np2/3Q4/4P1P1/PPP2P1P/R1B1KB1R b KQkq -", "goed": ["e5f3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "3rk2r/1B6/3bb3/4p2p/p1p2p2/P1P2P1P/1P1B2P1/5RKR b - -", "goed": ["d6c5"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "1r2kb1r/p3p1pp/8/1p2NQ2/3Pp3/4P3/PP1P1P2/R1B1KR2 w Qk -", "goed": ["f5d7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r1b2bnr/2p1kppp/pnpqp3/3p4/1Q1PPB2/8/PPPN1PPP/2KR1B1R w - -", "goed": ["f4d6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een dame, en de tegenstander kan niet goed terugslaan."}, {"fen": "r1bk1b1r/1pqnp1pp/8/p2QN3/3P4/8/PP1N1PPP/R1B1K2R w KQ -", "goed": ["e5f7"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "r1b1kb2/ppp1q1pr/3p4/3Qpp1p/P2n4/4PP1P/1PP3P1/RNB1KBNR b KQq -", "goed": ["d4c2"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan."}, {"fen": "4k3/2p2p2/1rq1p2p/Q1bp4/8/2B1PP2/PPP1KP1P/2R5 b - -", "goed": ["b6a6"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "7Q/2pqkp1p/1pn3p1/4p3/4P3/1p5P/1r3PBP/2R1K2R b - -", "goed": ["d7d2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r2N1k1r/ppp4p/3bQ3/3n4/2B5/1PN5/P1P2PPP/R4RK1 w - -", "goed": ["e6f7"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "2k2r2/1rp3R1/1p4p1/p2P3p/7P/8/PP6/RK6 b - -", "goed": ["f8f1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "2k5/p5Qp/3R2p1/2p2rP1/4R3/8/PP2BPP1/4K3 w - -", "goed": ["e4e8"], "mat": true, "tekst": "Wit aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r3kb2/2p2pp1/2p1p2r/p7/P4P2/4qb1P/1PP2N2/RQ3RK1 b q -", "goed": ["h6g6"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r7/2pkppb1/ppn3p1/3p4/3Pn3/1QP1Pq2/PPN2P1P/R1B1KR2 w - -", "goed": ["b3d5"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan."}, {"fen": "r1b1kb1r/ppp2p2/2n3p1/8/3Ppqp1/2N5/PPP1PP1P/R1BQNRK1 b kq d3", "goed": ["f4h2"], "mat": true, "tekst": "Zwart aan zet. Zet mat in één zet.", "waarom": "Schaakmat! De koning kan nergens meer heen."}, {"fen": "r2k4/1pr3pp/p2b4/4qp2/2B5/PQ4P1/1P3PKP/5R1R b - -", "goed": ["e5e4"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "r1bk1b1r/p1p2Qpp/pq2p3/8/1P1PN2P/2P5/P4PP1/R1B1K2R w KQ -", "goed": ["c1g5"], "mat": false, "tekst": "Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "1r2r1k1/2p2pp1/7p/3b4/3P4/P3p2P/1pP1B1PR/1K6 b - -", "goed": ["d5a2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "5r2/2pb2kp/8/2P5/8/3r2P1/4p2K/7R b - -", "goed": ["f8f2"], "mat": false, "tekst": "Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?", "waarom": "Na deze zet kan de tegenstander het mat niet meer tegenhouden."}, {"fen": "r2qk2r/4ppbp/1pp5/pB6/3Bp1b1/P6P/1PP2PP1/R2QK1R1 w Qkq -", "goed": ["b5c6"], "mat": false, "tekst": "Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een pion, en de tegenstander kan niet goed terugslaan."}, {"fen": "r2qkb1r/2p1p1pp/p1n1b3/1p1p1p2/1P1PnP2/P2BPNP1/1RPN3P/2BQK2R b Kkq -", "goed": ["e4c3"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal."}, {"fen": "r1b2k1r/1pp1bppp/p1q1p2n/4P3/3P2P1/1P2N2P/PBQ1PP2/2KR1B1R b - -", "goed": ["c6h1"], "mat": false, "tekst": "Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?", "waarom": "U slaat een toren, en de tegenstander kan niet goed terugslaan."}];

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
    inhoud(`<div class="lesvoortgang"><b>${aantal} van ${lijst.length} lessen gedaan</b><div class="anbalk"><i style="width:${Math.round(100 * aantal / lijst.length)}%"></i></div></div>
      ${dag ? `<div class="lessen lesdagrij">${dag}</div>` : ""}
      ${groepen.map(gr => `<h2 class="tussen">${esc(gr)}</h2><div class="lessen">${lijst.filter(l => l.groep === gr).map(l => `
        <button class="les${klaar.includes(l.id) ? " klaar" : ""}" type="button" data-les="${l.id}">
          <span class="lesstuk">${lesIcoon(l)}</span>
          <span class="lestekst"><b>${esc(l.titel)}</b><span>${l.taken[0].soort === "reeks" ? (l.kleur === "b" ? "Speel mee met zwart" : l.kleur === "w" ? "Speel mee met wit" : "Speel mee") : `${l.taken.length} ${l.taken.length === 1 ? "opdracht" : "opdrachten"}`}</span></span>
          ${klaar.includes(l.id) ? `<span class="lesvink">${ic("vink")}</span>` : ""}</button>`).join("")}</div>`).join("")}`);
    $$("[data-les]").forEach(b => b.onclick = () => lesStart(b.dataset.les, 0));
    if ($("#lesdag")) $("#lesdag").onclick = () => lesStart(dagPuzzelLes(), 0);
  })();
}
VIEWS.schaaktraining = v => lesOverzicht(v, LESSEN, "Leren schaken", "Korte lessen met opdrachten op het bord. Begin bovenaan, of kies wat u wilt oefenen.",
  {t:"Naar schaken", ic:"schaak", f:() => ga({soort:"schaken"})});
VIEWS.damtraining = v => lesOverzicht(v, DAMLESSEN, "Leren dammen", "Korte lessen met opdrachten op het dambord: schuiven, slaan, een dam halen en slimme slagen.",
  {t:"Naar dammen", ic:"dam", f:() => ga({soort:"dammen"})});
const lesIcoon = l => l.spel === "dammen" ? `<span class="schijf ${l.stuk === "dam" ? "wit dam" : "wit"} lesschijf">${l.stuk === "dam" ? "♛︎" : ""}</span>` : l.stuk === "x" ? "✕" : SK_GLIEF[l.stuk] + "︎";
const lesLijst = les => les.spel === "dammen" ? DAMLESSEN : LESSEN;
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
const reeksZoek = (L, id) => lesZetten(L).find(z => lzId(L, z) === id && (!z.promo || z.promo.toLowerCase() === "q"));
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
    const lijst = lesLijst(L.les), k = lijst.indexOf(L.les);
    if (k >= 0 && k < lijst.length - 1) lesStart(lijst[k + 1].id, 0);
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
    case "reeks": return skUci(z) === reeksStap(L)[0] && (!z.promo || z.promo.toLowerCase() === "q");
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
    taken:[{fen:p.fen, soort:p.mat ? "mat" : "zet", goed:p.goed, tekst:p.tekst, goedTekst:p.waarom, kleur:p.fen.split(" ")[1]}]};
}

/* ======================================================================
   Patience (Klondike): grote kaarten, klikken is genoeg
   Klik op een kaart en hij gaat vanzelf naar een goede plek.
   Klik nog eens op dezelfde kaart om hem naar een andere plek te zetten.
   ====================================================================== */
const PT_KLEUREN = [{s:"♥", rood:true}, {s:"♦", rood:true}, {s:"♣", rood:false}, {s:"♠", rood:false}];
const PT_RANG = ["", "A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "B", "V", "H"];
const ptRang = r => ((window.I18N_RANG || {})[r]) || PT_RANG[r];
const ptKaart = (k, open) => ({k, open});              /* k: 0..51 → kleur = k % 4, rang = (k >> 2) + 1 */
const ptKl = c => c.k % 4, ptR = c => (c.k >> 2) + 1, ptRood = c => PT_KLEUREN[ptKl(c)].rood;

function ptNieuw(){
  const stapel = [...Array(52).keys()];
  for (let i = 51; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [stapel[i], stapel[j]] = [stapel[j], stapel[i]]; }
  const kolommen = [...Array(7)].map((_, k) => stapel.splice(0, k + 1).map((c, i) => ptKaart(c, i === k)));
  return {pot: stapel.map(c => ptKaart(c, false)), afleg: [], basis: [[], [], [], []], kolommen, zetten: 0, begin: Date.now(), tijd: 0};
}
const ptKopie = st => JSON.parse(JSON.stringify(st));
const ptTop = l => l[l.length - 1];

/* Mag kaart c op de basis (aas tot heer, zelfde kleur)? */
function ptNaarBasis(st, c){
  if (ptR(c) === 1) return st.basis.findIndex(l => !l.length);
  return st.basis.findIndex(l => l.length && ptKl(ptTop(l)) === ptKl(c) && ptR(ptTop(l)) === ptR(c) - 1);
}
/* Mag een reeks die met kaart c begint op kolom k? */
function ptOpKolom(st, c, k){
  const l = st.kolommen[k];
  if (!l.length) return ptR(c) === 13;
  const t = ptTop(l);
  return t.open && ptRood(t) !== ptRood(c) && ptR(t) === ptR(c) + 1;
}
/* Alle plekken waar de kaart (en wat erop ligt) heen kan */
function ptDoelen(st, bron){
  const c = ptKaartBij(st, bron); if (!c || !c.open) return [];
  const doelen = [];
  const enkel = bron.soort !== "kolom" || bron.i === st.kolommen[bron.k].length - 1;
  if (enkel && bron.soort !== "basis"){ const b = ptNaarBasis(st, c); if (b >= 0) doelen.push({soort:"basis", k:b}); }
  for (let k = 0; k < 7; k++){
    if (bron.soort === "kolom" && bron.k === k) continue;
    if (!ptOpKolom(st, c, k)) continue;
    /* een heer die al onderaan een kolom ligt, hoeft niet naar een andere lege kolom */
    if (!st.kolommen[k].length && bron.soort === "kolom" && bron.i === 0) continue;
    doelen.push({soort:"kolom", k});
  }
  /* liefst eerst naar een kolom met kaarten, pas daarna naar een lege */
  doelen.sort((a, b) => (a.soort === "basis" ? -2 : st.kolommen[a.k].length ? -1 : 0) - (b.soort === "basis" ? -2 : st.kolommen[b.k].length ? -1 : 0));
  return doelen;
}
function ptKaartBij(st, bron){
  if (bron.soort === "afleg") return ptTop(st.afleg);
  if (bron.soort === "basis") return ptTop(st.basis[bron.k]);
  return st.kolommen[bron.k][bron.i];
}
function ptVerplaats(st, bron, doel){
  let kaarten;
  if (bron.soort === "afleg") kaarten = [st.afleg.pop()];
  else if (bron.soort === "basis") kaarten = [st.basis[bron.k].pop()];
  else kaarten = st.kolommen[bron.k].splice(bron.i);
  (doel.soort === "basis" ? st.basis[doel.k] : st.kolommen[doel.k]).push(...kaarten);
  if (bron.soort === "kolom"){ const l = st.kolommen[bron.k]; if (l.length && !ptTop(l).open){ ptTop(l).open = true; } }
  st.zetten++;
}
function ptPak(st){
  if (st.pot.length){ const c = st.pot.pop(); c.open = true; st.afleg.push(c); }
  else { st.pot = st.afleg.reverse().map(c => ({...c, open:false})); st.afleg = []; }
  st.zetten++;
}
const ptGewonnen = st => st.basis.every(l => l.length === 13);
const ptAllesOpen = st => !st.pot.length && !st.afleg.length && st.kolommen.every(l => l.every(c => c.open));

/* Een tip: eerst naar de basis, dan iets dat een dichte kaart vrijmaakt, dan de aflegstapel, dan een kaart pakken */
function ptZoekTip(st){
  const bronnen = [];
  st.kolommen.forEach((l, k) => l.forEach((c, i) => { if (c.open) bronnen.push({soort:"kolom", k, i}); }));
  if (st.afleg.length) bronnen.push({soort:"afleg"});
  let best = null, bs = -1;
  for (const b of bronnen){
    for (const d of ptDoelen(st, b)){
      let s = 0;
      if (d.soort === "basis") s = 50;
      else if (b.soort === "kolom" && b.i > 0 && !st.kolommen[b.k][b.i - 1].open) s = 40;
      else if (b.soort === "afleg") s = 30;
      else if (b.soort === "kolom" && b.i === 0 && st.kolommen[d.k].length) s = 0;
      else if (b.soort === "kolom" && b.i === 0) s = 0;
      else continue;
      if (s > bs){ bs = s; best = {bron:b, doel:d}; }
    }
  }
  if (best && bs > 0) return best;
  if (st.pot.length || st.afleg.length) return {pak:true};
  return null;
}

/* ---------------- Menu en volledig scherm ---------------- */
VIEWS.patience = async v => {
  zetKop("Patience", "Het bekende kaartspel. Leg alle kaarten op volgorde op de vier stapels, van aas tot heer.",
    [{t:"Spelregels", ic:"hulp", f:ptRegels}]);
  if (!S.pt){
    try { const d = await api("/api/spelbewaar?soort=patience"); if (d.spel && d.spel.kolommen) S.pt = {st:d.spel, terug:[]}; } catch(e){}
    if (S.view !== v) return;
  }
  const lopend = S.pt && !ptGewonnen(S.pt.st) && S.pt.st.zetten > 0;
  inhoud(`<div class="spelmenu" style="--c:#2F7D4F">
    <div class="smkop"><span class="smicoon">${ic("kaarten")}</span><div><h2>Patience</h2><p>Het spel opent over het hele scherm, met grote kaarten.</p></div></div>
    <ul class="ptuitleg">
      <li>${ic("vink")} Klik op een kaart: hij gaat vanzelf naar een goede plek.</li>
      <li>${ic("vink")} Klik nog eens op dezelfde kaart om hem ergens anders neer te leggen.</li>
      <li>${ic("vink")} Vast? Klik op ‘Tip’, of zet een zet terug.</li>
    </ul>
    <div class="smstart">${lopend ? `<button class="knop groot" type="button" id="ptverder">${ic("play")} Verder met het vorige spel</button>` : ""}
      <button class="knop hoofd groot smbegin" type="button" id="ptbegin">${ic("play")} ${lopend ? "Nieuw spel" : "Begin"}</button></div>
  </div>`);
  $("#ptbegin").onclick = () => { S.pt = {st:ptNieuw(), terug:[]}; ptOpenen(); ptOpslaan(); };
  if ($("#ptverder")) $("#ptverder").onclick = ptOpenen;
};
function ptOpenen(){
  stopSpraak(); stopRadio();
  let el = $("#spelvol");
  if (!el){ el = document.createElement("div"); el.id = "spelvol"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); document.body.appendChild(el); }
  document.body.classList.add("spelvol-aan");
  if (!S.volledig){ S.spelZetteVol = true; volledigScherm(false, true); }
  S.ptVol = true; S.pt.cyclus = null; S.pt.st.begin = Date.now();
  ptTeken();
  clearInterval(S.ptKlok); S.ptKlok = setInterval(ptTijd, 1000);
  [80, 400].forEach(ms => setTimeout(() => ptTeken(), ms));
}
function ptSluiten(){
  if (!S.ptVol) return;
  S.ptVol = false; clearInterval(S.ptKlok); ptOpslaan();
  const el = $("#spelvol"); if (el) el.remove();
  document.body.classList.remove("spelvol-aan");
  if (S.spelZetteVol){ S.spelZetteVol = false; if (S.volledig) volledigScherm(false, true); }
  if (S.view && S.view.soort === "patience") VIEWS.patience(S.view);
}
function ptTijd(){
  const el = $("#pttijd"); if (!el || !S.pt || !S.ptVol) return;
  const s = Math.floor((S.pt.st.tijd + (ptGewonnen(S.pt.st) ? 0 : Date.now() - S.pt.st.begin)) / 1000);
  el.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function ptKaartHTML(c, attrs, extra){
  if (!c.open) return `<div class="ptkaart dicht" ${attrs || ""}></div>`;
  const kl = PT_KLEUREN[ptKl(c)], r = ptR(c);
  return `<button type="button" class="ptkaart ${kl.rood ? "rood" : "zwart"} ${extra || ""}" ${attrs || ""} aria-label="${ptRang(r)} ${kl.s}">
    <span class="pthoek"><b>${ptRang(r)}</b><i>${kl.s}</i></span><span class="ptmidden">${r > 10 ? `<b>${ptRang(r)}</b>` : ""}${kl.s}</span></button>`;
}
function ptTeken(){
  const P = S.pt, st = P.st;
  const vol = $("#spelvol"); if (!vol || !S.ptVol) return;
  const maat = ptMaatBereken(st);
  const tip = P.tip || {};
  const isTip = b => tip.bron && tip.bron.soort === b.soort && tip.bron.k === b.k && (b.soort !== "kolom" || tip.bron.i === b.i);
  const isDoel = d => tip.doel && tip.doel.soort === d.soort && tip.doel.k === d.k;
  const basis = st.basis.map((l, k) => `<div class="ptplek ptbasis${isDoel({soort:"basis", k}) ? " pttipdoel" : ""}" data-doel="basis|${k}">
      ${l.length ? ptKaartHTML(ptTop(l), `data-bron="basis|${k}"`) : `<span class="ptleeg">A</span>`}</div>`).join("");
  const kolommen = st.kolommen.map((l, k) => `<div class="ptkolom${isDoel({soort:"kolom", k}) ? " pttipdoel" : ""}" data-doel="kolom|${k}" style="--n:${l.length};--sprong:${maat.sprong[k]}px">
      ${l.length ? l.map((c, i) => `<div class="ptlaag" style="--i:${i};--dicht:${l.slice(0, i).filter(x => !x.open).length}">${ptKaartHTML(c, c.open ? `data-bron="kolom|${k}|${i}"` : "", isTip({soort:"kolom", k, i}) ? "pttip" : "")}</div>`).join("")
        : `<span class="ptleeg">H</span>`}</div>`).join("");
  vol.innerHTML = `<div class="patience ptvol" style="--kw:${maat.kw}px">
    <div class="ptbalk">
      <span class="pttitel">${ic("kaarten")} <b>Patience</b></span>
      <span class="ptinfo">${ic("klok")} <b id="pttijd">0:00</b></span>
      <span class="ptinfo">${st.zetten} ${st.zetten === 1 ? "zet" : "zetten"}</span>
      <span class="ptruimte"></span>
      <button class="knop" type="button" id="ptterug" ${P.terug.length ? "" : "disabled"}>${ic("vorig")} Zet terug</button>
      <button class="knop" type="button" id="pttip">${ic("lamp")} Tip</button>
      ${ptAllesOpen(st) && !ptGewonnen(st) ? `<button class="knop hoofd" type="button" id="ptauto">${ic("verder")} Automatisch afmaken</button>` : ""}
      <button class="knop" type="button" id="ptnieuw">${ic("vernieuw")} Nieuw spel</button>
      <button class="knop spstop" type="button" id="ptstop">${ic("kruis")} Stoppen</button>
    </div>
    <div class="pttafel">
      <div class="ptboven">
        <button type="button" class="ptplek ptpot${tip.pak ? " pttipdoel" : ""}" id="ptpot" aria-label="${st.pot.length ? `Stapel: klik om een kaart om te draaien (nog ${st.pot.length})` : "Stapel leeg: klik om opnieuw te beginnen"}">
          ${st.pot.length ? `<div class="ptkaart dicht"></div><span class="pttel">${st.pot.length}</span>` : `<span class="ptleeg">${ic("vernieuw")}</span>`}</button>
        <div class="ptplek ptafleg">${st.afleg.length ? ptKaartHTML(ptTop(st.afleg), `data-bron="afleg"`, isTip({soort:"afleg"}) ? "pttip" : "") : ""}</div>
        <span class="ptgat"></span>
        ${basis}
      </div>
      <div class="ptkolommen">${kolommen}</div>
    </div>
  </div>`;
  ptTijd();
  $("#ptstop").onclick = ptSluiten;
  $("#ptpot").onclick = () => { ptBewaarTerug(); ptPak(P.st); P.tip = null; P.cyclus = null; GELUID.speel("tik"); ptNaZet(); };
  $$("[data-bron]").forEach(el => el.onclick = e => { e.stopPropagation(); ptKlik(el.dataset.bron); });
  $("#ptterug").onclick = () => { if (!P.terug.length) return; P.st = P.terug.pop(); P.tip = null; P.cyclus = null; GELUID.speel("tik"); ptTeken(); ptOpslaan(); };
  $("#pttip").onclick = () => {
    const t = ptZoekTip(P.st);
    P.tip = t; ptTeken();
    toast(!t ? "Er is geen zet meer mogelijk. Begin een nieuw spel." : t.pak ? "Klik op de stapel linksboven voor een nieuwe kaart." : "De gele rand laat zien welke kaart u kunt verplaatsen, en waarheen.");
    setTimeout(() => { if (S.pt === P && P.tip === t){ P.tip = null; ptTeken(); } }, 4000);
  };
  $("#ptnieuw").onclick = () => {
    if (P.st.zetten > 0 && !ptGewonnen(P.st)) dialoog("Nieuw spel beginnen?", "<p>Het huidige spel stopt dan.</p>", [{t:"Nee, verder spelen"}, {t:"Ja, nieuw spel", hoofd:true, f:ptNieuwSpel}]);
    else ptNieuwSpel();
  };
  if ($("#ptauto")) $("#ptauto").onclick = ptAutomatisch;
}
function ptNieuwSpel(){ S.pt = {st:ptNieuw(), terug:[]}; GELUID.speel("aan"); ptTeken(); ptOpslaan(); }
/* Kaartgrootte uit de schermmaat; lange kolommen schuiven de kaarten wat dichter op elkaar */
function ptMaatBereken(st){
  const breed = window.innerWidth - 48, hoog = window.innerHeight - 110;
  const kw = Math.max(50, Math.min(150, (breed - 6 * 14) / 7.3, hoog / 5.2));
  const kh = kw * 1.42, ruimte = hoog - kh * 1.25 - kw * .3 - kh;
  const sprong = st.kolommen.map(l => {
    const dicht = l.filter(c => !c.open).length, open = l.length - dicht;
    const vrij = ruimte - dicht * kw * .13;
    return Math.round(Math.max(kw * .16, Math.min(kw * .34, open > 1 ? vrij / (open - 1) : kw * .34)));
  });
  return {kw: Math.round(kw), sprong};
}
window.addEventListener("resize", () => { if (S.ptVol) ptTeken(); });
function ptBewaarTerug(){ const P = S.pt; P.terug.push(ptKopie(P.st)); if (P.terug.length > 200) P.terug.shift(); }
function ptKlik(sleutel){
  const P = S.pt, [soort, a, b] = sleutel.split("|");
  const bron = soort === "afleg" ? {soort} : soort === "basis" ? {soort, k:+a} : {soort, k:+a, i:+b};
  const doelen = ptDoelen(P.st, bron);
  if (!doelen.length){ GELUID.speel("fout"); toast("Deze kaart kan nu nergens heen."); P.cyclus = null; return; }
  /* zelfde kaart nog eens: naar de volgende mogelijke plek */
  let n = 0;
  if (P.cyclus && P.cyclus.sleutel === sleutel && P.cyclus.zetten === P.st.zetten - 1){
    const vorige = P.terug.pop(); P.st = vorige;
    n = (P.cyclus.n + 1) % ptDoelen(P.st, bron).length;
  }
  const lijst = ptDoelen(P.st, bron), doel = lijst[n];
  ptBewaarTerug();
  ptVerplaats(P.st, bron, doel);
  P.cyclus = lijst.length > 1 ? {sleutel: ptSleutelNa(P.st, doel, bron), n, zetten: P.st.zetten} : null;
  P.tip = null;
  GELUID.speel(doel.soort === "basis" ? "aan" : "tik");
  ptNaZet();
}
/* Waar de verplaatste kaart nu ligt, zodat nog een klik hem verder zet */
function ptSleutelNa(st, doel, bron){
  if (doel.soort === "basis") return `basis|${doel.k}`;
  const l = st.kolommen[doel.k];
  const aantal = bron.soort === "kolom" ? (S.pt.terug.length ? ptKopieLengte(bron) : 1) : 1;
  return `kolom|${doel.k}|${l.length - aantal}`;
}
function ptKopieLengte(bron){ const vorige = S.pt.terug[S.pt.terug.length - 1]; return vorige.kolommen[bron.k].length - bron.i; }
function ptNaZet(){
  const P = S.pt;
  ptTeken(); ptOpslaan();
  if (ptGewonnen(P.st)) ptKlaar();
}
function ptOpslaan(){
  clearTimeout(S.ptOpslaanTimer);
  S.ptOpslaanTimer = setTimeout(() => {
    const st = S.pt && S.pt.st; if (!st) return;
    const bewaar = ptGewonnen(st) ? null : {...st, tijd: st.tijd + (Date.now() - st.begin), begin: Date.now()};
    if (bewaar){ st.tijd = bewaar.tijd; st.begin = bewaar.begin; }
    api("/api/spelbewaar", {soort:"patience", spel:bewaar}).catch(() => {});
  }, 500);
}
async function ptAutomatisch(){
  const P = S.pt;
  while (!ptGewonnen(P.st)){
    let gezet = false;
    for (let k = 0; k < 7 && !gezet; k++){
      const l = P.st.kolommen[k]; if (!l.length) continue;
      const bron = {soort:"kolom", k, i:l.length - 1};
      const b = ptNaarBasis(P.st, ptTop(l));
      if (b >= 0){ ptBewaarTerug(); ptVerplaats(P.st, bron, {soort:"basis", k:b}); gezet = true; }
    }
    if (!gezet) break;
    GELUID.speel("tik"); ptTeken();
    await wacht(140);
    if (S.pt !== P || !S.ptVol) return;
  }
  ptNaZet();
}
function ptKlaar(){
  const st = S.pt.st, s = Math.floor((st.tijd + Date.now() - st.begin) / 1000);
  st.tijd += Date.now() - st.begin; st.begin = Date.now();
  GELUID.speel("klaar");
  api("/api/spelbewaar", {soort:"patience", spel:null}).catch(() => {});
  $(".pttafel") && $(".pttafel").classList.add("ptfeest");
  dialoog("Gewonnen!", `<p>Alle kaarten liggen op hun plek. Knap gedaan!</p><p>U deed er ${Math.floor(s / 60)} minuten en ${s % 60} seconden over, in ${st.zetten} zetten.</p>`,
    [{t:"Bekijken"}, {t:"Nog een keer", hoofd:true, f:ptNieuwSpel}]);
}
function ptRegels(){
  dialoog("Spelregels van patience", `<ul class="regels">
    <li>Het doel: leg alle kaarten op de vier stapels rechtsboven. Per kleur (♥ ♦ ♣ ♠), van aas tot heer.</li>
    <li>In de zeven kolommen legt u kaarten aflopend neer, steeds om en om rood en zwart. Bijvoorbeeld: een rode 7 op een zwarte 8.</li>
    <li>U mag ook een hele rij open kaarten tegelijk verplaatsen.</li>
    <li>Op een lege kolom mag alleen een heer (H).</li>
    <li>Kunt u niets meer? Klik dan op de stapel linksboven voor een nieuwe kaart. Is de stapel op, klik dan nog eens om opnieuw te beginnen.</li>
    <li>Een dichte kaart draait vanzelf om zodra hij vrij ligt.</li></ul>`, [{t:"Begrepen", hoofd:true}]);
}

/* ======================================================================
   Regenradar voor elk land: een kaart rond uw woonplaats met de regen van
   de afgelopen twee uur, als filmpje. Radar: RainViewer. Kaart: CARTO/OSM.
   ====================================================================== */
const RADAR_KLEUR = 2;          /* RainViewer "Universal Blue" (het enige gratis kleurenschema) */
function radarTegel(lat, lon, z){
  const n = 2 ** z, x = (lon + 180) / 360 * n;
  const r = lat * Math.PI / 180, y = (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n;
  return [x, y];
}
async function radarTonen(doel){
  const el = typeof doel === "string" ? $(doel) : doel; if (!el) return;
  el.innerHTML = `<div class="radarkaart laden"><p class="laden"><span class="laadstip"><i></i><i></i><i></i></span>De regenradar wordt geladen…</p></div>`;
  let d;
  try { d = await api("/api/radar"); } catch(e){
    el.innerHTML = `<div class="radarkaart leeg"><p>De regenradar is nu niet beschikbaar. Probeer het later nog eens.</p></div>`; return;
  }
  if (!d.beelden || !d.beelden.length){ el.innerHTML = `<div class="radarkaart leeg"><p>Er zijn nu geen radarbeelden.</p></div>`; return; }
  const z = d.zoom, B = 640, H = 480;                                  /* vaste kaartmaat, schaalt mee met CSS */
  const [cx, cy] = radarTegel(d.lat, d.lon, z);
  const px = cx * 256, py = cy * 256;
  const x0 = Math.floor((px - B / 2) / 256), x1 = Math.floor((px + B / 2) / 256);
  const y0 = Math.floor((py - H / 2) / 256), y1 = Math.floor((py + H / 2) / 256);
  const donker = document.documentElement.classList.contains("donker") || document.body.classList.contains("donker");
  const tegels = laag => { let s = ""; for (let tx = x0; tx <= x1; tx++) for (let ty = y0; ty <= y1; ty++){
      const l = Math.round(tx * 256 - px + B / 2), t = Math.round(ty * 256 - py + H / 2);
      s += `<img alt="" draggable="false" style="left:${l / B * 100}%;top:${t / H * 100}%" src="${laag(tx, ty)}">`; } return s; };
  const kaart = tegels((tx, ty) => `https://basemaps.cartocdn.com/${donker ? "dark_all" : "rastertiles/voyager"}/${z}/${tx}/${ty}.png`);
  const lagen = d.beelden.map((b, i) => `<div class="radarlaag" data-i="${i}"${i === d.beelden.length - 1 ? "" : " hidden"}>${tegels((tx, ty) => `${d.host}${b.pad}/256/${z}/${tx}/${ty}/${RADAR_KLEUR}/1_1.png`)}</div>`).join("");
  el.innerHTML = `<div class="radarkaart" style="--b:${B};--h:${H}">
      <div class="radarvlak">${kaart}${lagen}${d.eigen_plek ? `<span class="radarpunt" title="${esc(S.start.woonplaats || "")}"></span>` : ""}</div>
      <div class="radarbalk">
        <button class="knop klein" type="button" id="radarspeel">${ic("pauze")} <span>Pauze</span></button>
        <input type="range" id="radarschuif" min="0" max="${d.beelden.length - 1}" value="${d.beelden.length - 1}" aria-label="Tijdstip">
        <b id="radartijd">${esc(d.beelden[d.beelden.length - 1].tijd)}</b>
      </div>
      <p class="bron notrans">Radar: <a href="#" id="radarbron">RainViewer</a> · © OpenStreetMap, © CARTO</p></div>`;
  const R = {i: d.beelden.length - 1, speelt: true};
  const toon = i => {
    R.i = i;
    el.querySelectorAll(".radarlaag").forEach(l => { l.hidden = +l.dataset.i !== i; });
    $("#radartijd").textContent = d.beelden[i].tijd + (i === d.beelden.length - 1 ? " ·  " + t("Nu") : "");
    $("#radarschuif").value = i;
  };
  toon(R.i);
  clearInterval(S.radarTimer);
  let pauze = 0;
  S.radarTimer = setInterval(() => {
    if (!document.body.contains(el)){ clearInterval(S.radarTimer); return; }
    if (!R.speelt) return;
    if (pauze > 0){ pauze--; return; }
    const n = (R.i + 1) % d.beelden.length;
    toon(n); if (n === d.beelden.length - 1) pauze = 3;
  }, 700);
  $("#radarspeel").onclick = () => {
    R.speelt = !R.speelt;
    $("#radarspeel").innerHTML = R.speelt ? `${ic("pauze")} <span>${esc(t("Pauze"))}</span>` : `${ic("play")} <span>${esc(t("Afspelen"))}</span>`;
  };
  $("#radarschuif").oninput = e => { R.speelt = false; $("#radarspeel").innerHTML = `${ic("play")} <span>${esc(t("Afspelen"))}</span>`; toon(+e.target.value); };
  $("#radarbron").onclick = e => { e.preventDefault(); api("/api/open", {url:"https://www.rainviewer.com"}).catch(() => {}); };
}

/* Vertalingen: [Nederlands, English, Deutsch, Français]. {0} = een waarde die erin komt. */
const I18N_DATA = [["Kijk live televisie. De zender opent in een eigen, groot venster.","Watch live television. The channel opens in its own large window.","Sehen Sie live fern. Der Sender öffnet sich in einem eigenen großen Fenster.","Regardez la télévision en direct. La chaîne s’ouvre dans sa propre grande fenêtre."],
["Live voetbal op tv is vaak alleen te zien met een abonnement. Grote toernooien zijn meestal gratis te zien bij de publieke omroep.","Live football on TV often requires a subscription. Big tournaments can usually be watched for free on public television.","Fußball live im Fernsehen gibt es oft nur im Abo. Große Turniere laufen meist kostenlos bei den öffentlich-rechtlichen Sendern.","Le football en direct à la télévision nécessite souvent un abonnement. Les grands tournois sont généralement diffusés gratuitement sur les chaînes publiques."],
["Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid.","Use ‘Softer’ and ‘Louder’ at the bottom to set the volume.","Mit ‚Leiser‘ und ‚Lauter‘ unten regeln Sie die Lautstärke.","« Moins fort » et « Plus fort » en bas règlent le volume."],
["Uit eigen land","From your own country","Aus dem eigenen Land","De votre pays"],
["De taal van de app, en uit welk land het nieuws, de radio en de tv komen.","The language of the app, and which country the news, radio and TV come from.","Die Sprache der App und aus welchem Land Nachrichten, Radio und Fernsehen kommen.","La langue de l’application, et le pays d’où viennent les actualités, la radio et la télévision."],
["Taal en land","Language and country","Sprache und Land","Langue et pays"],
["Land","Country","Land","Pays"],
["Language","Language","Sprache","Langue"],
["Daarmee kon de computer in een paar zetten mat geven.","With that the computer could give mate in a few moves.","Damit hätte der Computer in wenigen Zügen matt setzen können.","Avec ce coup, l’ordinateur pouvait faire mat en quelques coups."],
["Daarmee kon u in een paar zetten mat geven.","With that you could give mate in a few moves.","Damit hätten Sie in wenigen Zügen matt setzen können.","Avec ce coup, vous pouviez faire mat en quelques coups."],
["Daarmee slaat de computer {0}.","With that the computer takes {0}.","Damit schlägt der Computer {0|a}.","Avec ce coup, l’ordinateur prend {0}."],
["Daarmee slaat u {0}.","With that you take {0}.","Damit schlagen Sie {0|a}.","Avec ce coup, vous prenez {0}."],
["Daarmee valt de computer {0} op {1} aan.","With that the computer attacks {0} on {1}.","Damit greift der Computer {0|a} auf {1} an.","Avec ce coup, l’ordinateur attaque {0} en {1}."],
["Daarmee valt u {0} op {1} aan.","With that you attack {0} on {1}.","Damit greifen Sie {0|a} auf {1} an.","Avec ce coup, vous attaquez {0} en {1}."],
["Daarmee zet de computer {0} in veiligheid.","With that the computer brings {0} to safety.","Damit bringt der Computer {0|a} in Sicherheit.","Avec ce coup, l’ordinateur met {0} à l’abri."],
["Daarmee zet u {0} in veiligheid.","With that you bring {0} to safety.","Damit bringen Sie {0|a} in Sicherheit.","Avec ce coup, vous mettez {0} à l’abri."],
["Daarna kan de computer een pion winnen.","After that the computer can win a pawn.","Danach kann der Computer einen Bauern gewinnen.","Ensuite, l’ordinateur peut gagner un pion."],
["Daarna kan de computer schaakmat zetten.","After that the computer can give checkmate.","Danach kann der Computer schachmatt setzen.","Ensuite, l’ordinateur peut faire échec et mat."],
["Daarna kan de computer {0} op {1} slaan.","After that the computer can take {0} on {1}.","Danach kann der Computer {0|a} auf {1} schlagen.","Ensuite, l’ordinateur peut prendre {0} en {1}."],
["Daarna kunt u een pion winnen.","After that you can win a pawn.","Danach können Sie einen Bauern gewinnen.","Ensuite, vous pouvez gagner un pion."],
["Daarna kunt u schaakmat zetten.","After that you can give checkmate.","Danach können Sie schachmatt setzen.","Ensuite, vous pouvez faire échec et mat."],
["Daarna kunt u {0} op {1} slaan.","After that you can take {0} on {1}.","Danach können Sie {0|a} auf {1} schlagen.","Ensuite, vous pouvez prendre {0} en {1}."],
["Dan staat uw koning veilig.","Then your king is safe.","Dann steht Ihr König sicher.","Votre roi est alors à l’abri."],
["Dan staat zijn koning veilig.","Then its king is safe.","Dann steht sein König sicher.","Son roi est alors à l’abri."],
["De computer miste de kans om {0} op {1} te slaan.","The computer missed the chance to take {0} on {1}.","Der Computer hat die Chance verpasst, {0|a} auf {1} zu schlagen.","L’ordinateur a manqué l’occasion de prendre {0} en {1}."],
["De computer slaat {0} op {1}.","The computer takes {0} on {1}.","Der Computer schlägt {0|a} auf {1}.","L’ordinateur prend {0} en {1}."],
["Hiermee verloor de computer ongeveer {0} aan waarde.","With this the computer lost about {0} in value.","Damit hat der Computer ungefähr {0|a} an Wert verloren.","L’ordinateur a ainsi perdu environ {0} en valeur."],
["Hiermee verloor u ongeveer {0} aan waarde.","With this you lost about {0} in value.","Damit haben Sie ungefähr {0|a} an Wert verloren.","Vous avez ainsi perdu environ {0} en valeur."],
["In het begin met de koning lopen is gevaarlijk: hij staat dan minder veilig en de computer kan niet meer rokeren.","Walking with the king early on is dangerous: it is less safe and the computer can no longer castle.","Am Anfang mit dem König zu laufen ist gefährlich: Er steht dann weniger sicher, und der Computer kann nicht mehr rochieren.","Déplacer le roi au début est dangereux : il est moins à l’abri et l’ordinateur ne peut plus roquer."],
["In het begin met de koning lopen is gevaarlijk: hij staat dan minder veilig en u kunt niet meer rokeren.","Walking with the king early on is dangerous: it is less safe and you can no longer castle.","Am Anfang mit dem König zu laufen ist gefährlich: Er steht dann weniger sicher, und Sie können nicht mehr rochieren.","Déplacer le roi au début est dangereux : il est moins à l’abri et vous ne pouvez plus roquer."],
["Tip: zet de gekleurde dam naar het gekleurde veld {0}.","Tip: move the highlighted king to the highlighted square {0}.","Tipp: Ziehen Sie die markierte Dame auf das markierte Feld {0}.","Astuce : jouez la dame en couleur vers la case en couleur {0}."],
["Tip: zet de gekleurde schijf naar het gekleurde veld {0}.","Tip: move the highlighted piece to the highlighted square {0}.","Tipp: Ziehen Sie den markierten Stein auf das markierte Feld {0}.","Astuce : jouez le pion en couleur vers la case en couleur {0}."],
["Tip: zet het gekleurde stuk naar het gekleurde vakje {0}.","Tip: move the highlighted piece to the highlighted square {0}.","Tipp: Ziehen Sie die markierte Figur auf das markierte Feld {0}.","Astuce : jouez la pièce en couleur vers la case en couleur {0}."],
["U miste de kans om {0} op {1} te slaan.","You missed the chance to take {0} on {1}.","Sie haben die Chance verpasst, {0|a} auf {1} zu schlagen.","Vous avez manqué l’occasion de prendre {0} en {1}."],
["U slaat {0} op {1}.","You take {0} on {1}.","Sie schlagen {0|a} auf {1}.","Vous prenez {0} en {1}."],
["Zo komt {0} in het spel.","That brings {0} into play.","So kommt {0|n} ins Spiel.","Ainsi, {0} entre en jeu."],
["Zo staat {0} weer veilig.","That makes {0} safe again.","So steht {0|n} wieder sicher.","Ainsi, {0} est de nouveau à l’abri."],
["Ah, daar gaat {0}.","Ah, there goes {0}.","Ach, da geht {0|n} dahin.","Ah, voilà {0} qui s’en va."],
["Au, u heeft {0} geslagen.","Ouch, you took {0}.","Au, Sie haben {0|a} geschlagen.","Aïe, vous avez pris {0}."],
["Ik breng {0} in het spel, naar {1}.","I bring {0} into play, to {1}.","Ich bringe {0|a} ins Spiel, nach {1}.","Je mets {0} en jeu, en {1}."],
["Ik kies voor {0} naar {1}.","I choose {0} to {1}.","Ich entscheide mich für {0|a} nach {1}.","Je choisis {0} en {1}."],
["Ik sla terug: {0} neemt {1} op {2}.","I take back: {0} takes {1} on {2}.","Ich schlage zurück: {0|n} nimmt {1|a} auf {2}.","Je reprends : {0} prend {1} en {2}."],
["Ik sla {0} op {1} met {2}.","I take {0} on {1} with {2}.","Ich schlage {0|a} auf {1} mit {2|d}.","Je prends {0} en {1} avec {2}."],
["Ik twijfel tussen {0} naar {1} en {2} naar {3}.","I am torn between {0} to {1} and {2} to {3}.","Ich schwanke zwischen {0|d} nach {1} und {2|d} nach {3}.","J’hésite entre {0} en {1} et {2} en {3}."],
["Ik zet {0} naar {1}.","I move {0} to {1}.","Ich ziehe {0|a} nach {1}.","Je joue {0} en {1}."],
["{0} gaat naar {1}.","{0|N} goes to {1}.","{0|N} zieht nach {1}.","{0|N} va en {1}."],
["{0} is weg. Goed gezien!","{0|N} is gone. Well spotted!","{0|N} ist weg. Gut gesehen!","{0|N} est perdu{0|fe}. Bien vu !"],
["{0} op {1} slaan met {2}? Nee, dan slaat u terug.","Take {0} on {1} with {2}? No, then you take back.","{0|N} auf {1} mit {2|d} schlagen? Nein, dann schlagen Sie zurück.","Prendre {0} en {1} avec {2} ? Non, vous reprendriez."],
["{0} stond aangevallen. Ik zet {1} in veiligheid op {2}.","{0|N} was under attack. I bring it to safety on {2}.","{0|N} wurde angegriffen. Ich bringe {0|p} auf {2} in Sicherheit.","{0|N} était attaqué{0|fe}. Je {0|p} mets à l’abri en {2}."],
["0 van {0} zetten","0 of {0} moves","0 von {0} Zügen","0 coup sur {0}"],
["Aftrekschaak","Discovered check","Abzugsschach","Échec à la découverte"],
["Al eeuwenoud, maar pas rond 1920 echt populair. In 2020 gaf de Netflix-serie ‘The Queen’s Gambit’ (Engels voor damegambiet) schaken wereldwijd een enorme opleving.","Centuries old, but only really popular from around 1920. In 2020 the Netflix series ‘The Queen’s Gambit’ gave chess a huge boost worldwide.","Jahrhundertealt, aber erst um 1920 richtig beliebt. 2020 sorgte die Netflix-Serie ‚Das Damengambit‘ weltweit für einen riesigen Schach-Boom.","Vieux de plusieurs siècles, mais vraiment populaire seulement vers 1920. En 2020, la série Netflix « Le Jeu de la dame » a donné aux échecs un formidable élan dans le monde entier."],
["Antwoord met e5.","Reply with e5.","Antworten Sie mit e5.","Répondez par e5."],
["Antwoord met uw c-pion naar c5.","Reply with your c-pawn to c5.","Antworten Sie mit Ihrem c-Bauern nach c5.","Répondez avec votre pion c en c5."],
["Begin met de damepion naar d4.","Start with the queen’s pawn to d4.","Beginnen Sie mit dem Damenbauern nach d4.","Commencez avec le pion dame en d4."],
["Begin met de koningspion naar e4.","Start with the king’s pawn to e4.","Beginnen Sie mit dem Königsbauern nach e4.","Commencez avec le pion roi en e4."],
["Begin met e4.","Start with e4.","Beginnen Sie mit e4.","Commencez par e4."],
["Beginstelling","Starting position","Ausgangsstellung","Position de départ"],
["Beste zet","Best move","Bester Zug","Meilleur coup"],
["Beter was: {0}. {1}","Better was: {0}. {1}","Besser war: {0}. {1}","Il valait mieux : {0}. {1}"],
["Bij aftrekschaak gaat een stuk opzij en geeft het stuk erachter ineens schaak. Het stuk dat wegging, kan dan vrij iets aanvallen of slaan.","In a discovered check, one piece moves aside and the piece behind it suddenly gives check. The piece that moved away can then freely attack or capture something.","Beim Abzugsschach zieht eine Figur zur Seite, und die Figur dahinter bietet plötzlich Schach. Die weggezogene Figur kann dann frei etwas angreifen oder schlagen.","Dans un échec à la découverte, une pièce s’écarte et la pièce derrière elle donne soudain échec. La pièce qui s’est déplacée peut alors attaquer ou prendre librement."],
["Bij de eerste zet mag de pion twee vakjes. Zet hem op het sterretje.","On its first move the pawn may go two squares. Put it on the star.","Beim ersten Zug darf der Bauer zwei Felder ziehen. Stellen Sie ihn auf das Sternchen.","Au premier coup, le pion peut avancer de deux cases. Placez-le sur l’étoile."],
["Bij deze opdracht moet de koning zelf weglopen.","In this task the king has to walk away himself.","Bei dieser Aufgabe muss der König selbst weglaufen.","Dans cet exercice, le roi doit lui-même s’enfuir."],
["Bij deze opdracht moet u slaan.","In this task you have to capture.","Bei dieser Aufgabe müssen Sie schlagen.","Dans cet exercice, vous devez prendre."],
["Bij een penning staat een stuk ‘vastgepind’: als het weggaat, kunt u een belangrijker stuk erachter slaan. Staat de koning erachter, dan mag het stuk helemaal niet weg.","With a pin, a piece is ‘pinned’: if it moves away, you can capture a more important piece behind it. If the king is behind it, the piece may not move at all.","Bei einer Fesselung ist eine Figur ‚gefesselt‘: Zieht sie weg, können Sie eine wichtigere Figur dahinter schlagen. Steht der König dahinter, darf die Figur gar nicht weg.","Avec un clouage, une pièce est « clouée » : si elle bouge, vous pouvez prendre une pièce plus importante derrière elle. Si c’est le roi qui est derrière, la pièce ne peut pas bouger du tout."],
["Bij een vork valt één stuk twee stukken tegelijk aan. De ander kan er maar één redden, dus u wint er één. Het paard is daar heel goed in.","With a fork, one piece attacks two pieces at the same time. The other player can only save one, so you win one. The knight is very good at this.","Bei einer Gabel greift eine Figur zwei Figuren gleichzeitig an. Der Gegner kann nur eine retten, also gewinnen Sie eine. Der Springer ist darin sehr gut.","Avec une fourchette, une pièce en attaque deux à la fois. L’adversaire ne peut en sauver qu’une, vous en gagnez donc une. Le cavalier est très doué pour cela."],
["Blunder","Blunder","Grober Fehler","Gaffe"],
["Boekzet","Book move","Theoriezug","Coup théorique"],
["Breng de loper naar het sterretje.","Bring the bishop to the star.","Bringen Sie den Läufer zum Sternchen.","Amenez le fou sur l’étoile."],
["Breng de pion helemaal naar de bovenste rij.","Bring the pawn all the way to the top row.","Bringen Sie den Bauern ganz bis zur obersten Reihe.","Amenez le pion jusqu’à la rangée du haut."],
["Breng de pion naar de overkant. Hij wordt dan een dame!","Bring the pawn to the other side. It will then become a queen!","Bringen Sie den Bauern auf die andere Seite. Dann wird er zur Dame!","Amenez le pion de l’autre côté. Il deviendra une dame !"],
["Breng de schijf in een paar zetten naar het sterretje. Steeds één veld schuin vooruit.","Bring the piece to the star in a few moves. Always one square diagonally forward.","Bringen Sie den Stein in ein paar Zügen zum Sternchen. Immer ein Feld schräg nach vorne.","Amenez le pion sur l’étoile en quelques coups. Toujours une case en diagonale vers l’avant."],
["Breng de toren naar het sterretje.","Bring the rook to the star.","Bringen Sie den Turm zum Sternchen.","Amenez la tour sur l’étoile."],
["Breng een schijf naar de bovenste rij, dan wordt hij een dam.","Bring a piece to the top row, then it becomes a king.","Bringen Sie einen Stein in die oberste Reihe, dann wird er zur Dame.","Amenez un pion sur la rangée du haut : il devient une dame."],
["Breng uw andere paard naar c3.","Bring your other knight to c3.","Bringen Sie Ihren anderen Springer nach c3.","Développez votre autre cavalier en c3."],
["Breng uw laatste paard naar f3.","Bring your last knight to f3.","Bringen Sie Ihren letzten Springer nach f3.","Développez votre dernier cavalier en f3."],
["Breng uw paard naar c3.","Bring your knight to c3.","Bringen Sie Ihren Springer nach c3.","Développez votre cavalier en c3."],
["Breng uw paard naar c6.","Bring your knight to c6.","Bringen Sie Ihren Springer nach c6.","Développez votre cavalier en c6."],
["Breng uw paard naar f3.","Bring your knight to f3.","Bringen Sie Ihren Springer nach f3.","Développez votre cavalier en f3."],
["Breng uw paard naar f6.","Bring your knight to f6.","Bringen Sie Ihren Springer nach f6.","Développez votre cavalier en f6."],
["Computer","Computer","Computer","Ordinateur"],
["Daar staat het niet in de weg. Hierna: loper naar d3 en rokeren.","There it is not in the way. Next: bishop to d3 and castle.","Dort steht er nicht im Weg. Danach: Läufer nach d3 und rochieren.","Là, il ne gêne pas. Ensuite : fou en d3 et roque."],
["Daar staat hij veilig. U heeft een stevige stelling zonder zwakke plekken.","It is safe there. You have a solid position without weak spots.","Dort steht er sicher. Sie haben eine solide Stellung ohne Schwächen.","Il est en sécurité. Vous avez une position solide, sans point faible."],
["Daarmee blijft alles gedekt en staat het beter.","That keeps everything protected and the position is better.","Damit bleibt alles gedeckt, und die Stellung ist besser.","Tout reste protégé et la position est meilleure."],
["Daarmee haalt u een dam.","That gets you a king.","Damit holen Sie eine Dame.","Vous obtenez ainsi une dame."],
["Daarmee wordt een zwak punt verdedigd.","That defends a weak point.","Damit wird ein schwacher Punkt verteidigt.","Cela défend un point faible."],
["Daarna kon de tegenstander {0} slaan.","After that the opponent could capture {0}.","Danach konnte der Gegner {0} schlagen.","Ensuite, l’adversaire pouvait prendre {0}."],
["Daarna staan de stukken beter samen.","After that the pieces work better together.","Danach stehen die Figuren besser zusammen.","Les pièces coopèrent ensuite mieux."],
["Dan blijven al uw schijven veilig staan.","Then all your pieces stay safe.","Dann bleiben alle Ihre Steine sicher stehen.","Tous vos pions restent alors en sécurité."],
["Dat geeft een sterkere stelling.","That gives a stronger position.","Das ergibt eine stärkere Stellung.","Cela donne une position plus forte."],
["Dat geeft schaak en houdt het initiatief.","That gives check and keeps the initiative.","Das gibt Schach und behält die Initiative.","Cela donne échec et garde l’initiative."],
["Dat geeft schaak.","That gives check.","Das gibt Schach.","Cela donne échec."],
["Dat is een spies: eerst het grote stuk aanvallen, dan pakt u wat erachter staat.","That is a skewer: first attack the big piece, then take what is behind it.","Das ist ein Spieß: erst die große Figur angreifen, dann schlagen Sie, was dahinter steht.","C’est une enfilade : on attaque d’abord la grosse pièce, puis on prend ce qui se trouve derrière."],
["Dat is niet de zet die we zoeken. Kijk nog eens goed en probeer het opnieuw.","That is not the move we are looking for. Look again carefully and try again.","Das ist nicht der gesuchte Zug. Schauen Sie noch einmal genau hin und versuchen Sie es erneut.","Ce n’est pas le coup que nous cherchons. Regardez bien et réessayez."],
["Dat is nog geen mat: de koning kan nog ontsnappen. Probeer het opnieuw.","That is not mate yet: the king can still escape. Try again.","Das ist noch kein Matt: Der König kann noch entkommen. Versuchen Sie es noch einmal.","Ce n’est pas encore mat : le roi peut encore s’échapper. Réessayez."],
["Dat kan ook, maar in deze les spelen we een andere zet.","That is possible too, but in this lesson we play a different move.","Das geht auch, aber in dieser Lektion spielen wir einen anderen Zug.","C’est possible aussi, mais dans cette leçon nous jouons un autre coup."],
["Dat lijkt een offer: de ander móet slaan, maar daarna slaat u er meer terug. Zo’n combinatie heet een ‘slag’.","It looks like a sacrifice: the other player must capture, but afterwards you take back more. Such a combination is called a ‘shot’.","Es sieht aus wie ein Opfer: Der Gegner muss schlagen, aber danach schlagen Sie mehr zurück. So eine Kombination heißt ‚Schlag‘.","Cela ressemble à un sacrifice : l’adversaire doit prendre, mais ensuite vous reprenez davantage. Une telle combinaison s’appelle un « coup »."],
["Dat was direct schaakmat!","That was immediate checkmate!","Das war sofort Schachmatt!","C’était mat immédiat !"],
["De Caro-Kann","The Caro-Kann","Die Caro-Kann-Verteidigung","La Caro-Kann"],
["De Franse meester Philidor schreef in 1749: ‘De pionnen zijn de ziel van het schaakspel.’ Hij was ook een bekende componist van opera’s.","The French master Philidor wrote in 1749: ‘Pawns are the soul of chess.’ He was also a well-known composer of operas.","Der französische Meister Philidor schrieb 1749: ‚Die Bauern sind die Seele des Schachspiels.‘ Er war auch ein bekannter Opernkomponist.","Le maître français Philidor écrivit en 1749 : « Les pions sont l’âme des échecs. » Il était aussi un compositeur d’opéras réputé."],
["De Franse verdediging","The French Defence","Die Französische Verteidigung","La défense française"],
["De Italiaan Giulio Polerio schreef er al in 1594 over. De naam komt van het eiland Sicilië. Bobby Fischer en Garri Kasparov, twee van de grootste spelers ooit, waren er dol op.","The Italian Giulio Polerio already wrote about it in 1594. The name comes from the island of Sicily. Bobby Fischer and Garry Kasparov, two of the greatest players ever, loved it.","Der Italiener Giulio Polerio schrieb schon 1594 darüber. Der Name kommt von der Insel Sizilien. Bobby Fischer und Garri Kasparow, zwei der größten Spieler aller Zeiten, liebten sie.","L’Italien Giulio Polerio en parlait déjà en 1594. Le nom vient de l’île de Sicile. Bobby Fischer et Garry Kasparov, deux des plus grands joueurs de tous les temps, l’adoraient."],
["De Italiaanse opening","The Italian Game","Die Italienische Partie","La partie italienne"],
["De Siciliaanse verdediging","The Sicilian Defence","Die Sizilianische Verteidigung","La défense sicilienne"],
["De Spaanse opening","The Spanish Game","Die Spanische Partie","La partie espagnole"],
["De Spaanse opening wordt al 500 jaar gespeeld, ook door wereldkampioenen. De loper valt het paard aan dat de zwarte middenpion beschermt.","The Spanish Game has been played for 500 years, also by world champions. The bishop attacks the knight that protects Black’s centre pawn.","Die Spanische Partie wird seit 500 Jahren gespielt, auch von Weltmeistern. Der Läufer greift den Springer an, der den schwarzen Zentrumsbauern schützt.","La partie espagnole se joue depuis 500 ans, y compris par des champions du monde. Le fou attaque le cavalier qui protège le pion central noir."],
["De basis","The basics","Die Grundlagen","Les bases"],
["De computer","The computer","Der Computer","L’ordinateur"],
["De computer gaat elke zet na en zoekt naar betere zetten.","The computer checks every move and looks for better moves.","Der Computer prüft jeden Zug und sucht nach besseren Zügen.","L’ordinateur examine chaque coup et cherche de meilleurs coups."],
["De dam","The king","Die Dame","La dame"],
["De dame","The queen","Die Dame","La dame"],
["De dame is het sterkste stuk. Ze kan alles wat de toren én de loper kunnen: recht en schuin, zo ver als ze wil.","The queen is the strongest piece. She can do everything the rook and the bishop can: straight and diagonally, as far as she likes.","Die Dame ist die stärkste Figur. Sie kann alles, was Turm und Läufer können: gerade und schräg, so weit sie will.","La dame est la pièce la plus forte. Elle fait tout ce que font la tour et le fou : en ligne droite et en diagonale, aussi loin qu’elle veut."],
["De dame komt terug en dreigt wéér op f7.","The queen comes back and threatens f7 again.","Die Dame kommt zurück und droht wieder auf f7.","La dame revient et menace à nouveau f7."],
["De dame moet weg. Let op: paard naar f6 was hier fout geweest, dan slaat de dame op f7 en staat u mat!","The queen has to move. Note: knight to f6 would have been wrong here, then the queen takes on f7 and you are mated!","Die Dame muss weg. Achtung: Springer nach f6 wäre hier falsch gewesen, dann schlägt die Dame auf f7 und Sie sind matt!","La dame doit partir. Attention : cavalier en f6 aurait été une erreur ici, la dame prend en f7 et vous êtes mat !"],
["De dame vroeg in het spel brengen is riskant: ze kan makkelijk worden aangevallen.","Bringing out the queen early is risky: she can easily be attacked.","Die Dame früh ins Spiel zu bringen ist riskant: Sie kann leicht angegriffen werden.","Sortir la dame tôt est risqué : elle peut facilement être attaquée."],
["De dubbele stap bij de eerste zet kwam er pas in de middeleeuwen, om het begin van het spel sneller te maken. Daarvoor zette een pion altijd maar één vakje.","The double step on the first move only came in the Middle Ages, to make the start of the game faster. Before that, a pawn always moved just one square.","Der Doppelschritt beim ersten Zug kam erst im Mittelalter dazu, um den Spielbeginn schneller zu machen. Davor zog ein Bauer immer nur ein Feld.","Le double pas au premier coup n’est apparu qu’au Moyen Âge, pour accélérer le début de partie. Avant, un pion n’avançait que d’une case."],
["De ene toren houdt rij 5 dicht, de andere duwt.","One rook keeps rank 5 closed, the other pushes.","Ein Turm hält Reihe 5 geschlossen, der andere schiebt.","Une tour bloque la rangée 5, l’autre pousse."],
["De koning","The king","Der König","Le roi"],
["De koning gaat opzij.","The king steps aside.","Der König geht zur Seite.","Le roi s’écarte."],
["De koning gaat weer een rij omhoog.","The king goes up another rank.","Der König geht wieder eine Reihe hoch.","Le roi remonte d’une rangée."],
["De koning is het belangrijkste stuk, maar hij is langzaam: hij gaat maar één vakje, in elke richting.","The king is the most important piece, but he is slow: he only moves one square, in any direction.","Der König ist die wichtigste Figur, aber er ist langsam: Er zieht nur ein Feld, in jede Richtung.","Le roi est la pièce la plus importante, mais il est lent : il ne se déplace que d’une case, dans toutes les directions."],
["De koning kan alleen nog naar e7.","The king can only go to e7 now.","Der König kann nur noch nach e7.","Le roi ne peut plus aller qu’en e7."],
["De koning moet een rij omhoog.","The king has to go up a rank.","Der König muss eine Reihe hoch.","Le roi doit monter d’une rangée."],
["De koning moet naar e7.","The king has to go to e7.","Der König muss nach e7.","Le roi doit aller en e7."],
["De koning staat aan de rand.","The king is on the edge.","Der König steht am Rand.","Le roi est au bord."],
["De koning staat schaak en moet weg. Kijk wat er achter hem staat...","The king is in check and has to move. Look what is behind him...","Der König steht im Schach und muss weg. Schauen Sie, was hinter ihm steht...","Le roi est en échec et doit bouger. Regardez ce qu’il y a derrière lui..."],
["De loper","The bishop","Der Läufer","Le fou"],
["De loper gaat schuin, zo ver als hij wil. Hij blijft altijd op dezelfde kleur vakjes.","The bishop moves diagonally, as far as it likes. It always stays on squares of the same colour.","Der Läufer zieht schräg, so weit er will. Er bleibt immer auf Feldern derselben Farbe.","Le fou se déplace en diagonale, aussi loin qu’il veut. Il reste toujours sur des cases de la même couleur."],
["De loper houdt het paard in de gaten. Slaan mag ook, maar terugtrekken wordt het meest gespeeld.","The bishop keeps an eye on the knight. Capturing is allowed too, but retreating is played most often.","Der Läufer behält den Springer im Auge. Schlagen geht auch, aber Zurückziehen wird am meisten gespielt.","Le fou surveille le cavalier. Prendre est possible aussi, mais le recul est le plus joué."],
["De loper komt naar buiten en valt het paard aan. Daarom speelden we c6 en niet e6.","The bishop comes out and attacks the knight. That is why we played c6 and not e6.","Der Läufer kommt heraus und greift den Springer an. Deshalb haben wir c6 gespielt und nicht e6.","Le fou sort et attaque le cavalier. C’est pour cela que nous avons joué c6 et non e6."],
["De loper mikt op f7.","The bishop aims at f7.","Der Läufer zielt auf f7.","Le fou vise f7."],
["De naam komt van de hooivork: één steel met twee punten, die twee dingen tegelijk prikken.","The name comes from the pitchfork: one handle with two prongs that stab two things at once.","Der Name kommt von der Heugabel: ein Stiel mit zwei Zinken, die zwei Dinge gleichzeitig aufspießen.","Le nom vient de la fourche : un manche à deux dents qui piquent deux choses à la fois."],
["De partij wordt bekeken…","The game is being analysed…","Die Partie wird untersucht…","La partie est en cours d’analyse…"],
["De penning","The pin","Die Fesselung","Le clouage"],
["De pion","The pawn","Der Bauer","Le pion"],
["De pion gaat één vakje vooruit. Bij zijn allereerste zet mag hij er twee. Slaan doet hij schuin vooruit. Komt hij aan de overkant, dan wordt hij een dame.","The pawn moves one square forward. On its very first move it may move two. It captures diagonally forward. If it reaches the other side, it becomes a queen.","Der Bauer zieht ein Feld vorwärts. Bei seinem allerersten Zug darf er zwei. Er schlägt schräg nach vorne. Erreicht er die andere Seite, wird er zur Dame.","Le pion avance d’une case. À son tout premier coup, il peut en faire deux. Il prend en diagonale vers l’avant. S’il atteint l’autre bout, il devient une dame."],
["De pion op d4 is gedekt door uw dame en pakt het midden.","The pawn on d4 is protected by your queen and takes the centre.","Der Bauer auf d4 ist durch Ihre Dame gedeckt und besetzt das Zentrum.","Le pion d4 est protégé par votre dame et occupe le centre."],
["De regels voor pat waren vroeger anders. In Engeland telde pat een tijd lang zelfs als verlies voor wie het veroorzaakte. Pas in de 19e eeuw werd het overal gelijkspel.","The rules for stalemate used to be different. In England, for a while, stalemate even counted as a loss for whoever caused it. Only in the 19th century did it become a draw everywhere.","Die Regeln für das Patt waren früher anders. In England galt ein Patt eine Zeit lang sogar als Niederlage für den, der es verursachte. Erst im 19. Jahrhundert wurde es überall ein Remis.","Les règles du pat étaient autrefois différentes. En Angleterre, le pat a même compté un temps comme une défaite pour celui qui le provoquait. Ce n’est qu’au XIXe siècle qu’il est devenu partout une nullité."],
["De schijf werd een dam!","The piece became a king!","Der Stein wurde zur Dame!","Le pion est devenu une dame !"],
["De slag: één voor twee","The shot: one for two","Der Schlag: einer für zwei","Le coup : un pour deux"],
["De spies","The skewer","Der Spieß","L’enfilade"],
["De spies is een penning andersom: u valt een groot stuk aan, het moet weg, en dan slaat u het stuk dat erachter stond.","The skewer is a pin the other way round: you attack a big piece, it has to move, and then you capture the piece that was behind it.","Der Spieß ist eine umgekehrte Fesselung: Sie greifen eine große Figur an, sie muss weg, und dann schlagen Sie die Figur, die dahinter stand.","L’enfilade est un clouage à l’envers : vous attaquez une grosse pièce, elle doit bouger, puis vous prenez la pièce qui était derrière."],
["De stukken","The pieces","Die Figuren","Les pièces"],
["De toren","The rook","Der Turm","La tour"],
["De toren gaat recht vooruit, achteruit, naar links of naar rechts. Zo ver als u wilt, zolang er niets in de weg staat.","The rook moves straight forward, backward, left or right. As far as you like, as long as nothing is in the way.","Der Turm zieht gerade vorwärts, rückwärts, nach links oder rechts. So weit Sie wollen, solange nichts im Weg steht.","La tour avance tout droit, recule, va à gauche ou à droite. Aussi loin que vous voulez, tant que rien ne bloque le chemin."],
["De val van Légal","Légal’s trap","Die Falle von Légal","Le piège de Légal"],
["De vork","The fork","Die Gabel","La fourchette"],
["De zwarte dame staat vrij. Sla haar!","The black queen is unprotected. Take her!","Die schwarze Dame ist ungedeckt. Schlagen Sie sie!","La dame noire n’est pas protégée. Prenez-la !"],
["De zwarte koning en dame staan op één lijn.","The black king and queen are on one line.","Der schwarze König und die Dame stehen auf einer Linie.","Le roi et la dame noirs sont sur une même ligne."],
["De zwarte koning zit achter zijn eigen pionnen opgesloten. Zet mat met de toren.","The black king is locked in behind his own pawns. Give mate with the rook.","Der schwarze König ist hinter seinen eigenen Bauern eingesperrt. Setzen Sie mit dem Turm matt.","Le roi noir est enfermé derrière ses propres pions. Faites mat avec la tour."],
["Dek d4 met de c-pion: zet hem naar c3.","Protect d4 with the c-pawn: move it to c3.","Decken Sie d4 mit dem c-Bauern: Ziehen Sie ihn nach c3.","Protégez d4 avec le pion c : jouez-le en c3."],
["Dek uw pion op e4: zet de d-pion naar d3.","Protect your pawn on e4: move the d-pawn to d3.","Decken Sie Ihren Bauern auf e4: Ziehen Sie den d-Bauern nach d3.","Protégez votre pion e4 : jouez le pion d en d3."],
["Deze pion pakt het midden en maakt de weg vrij voor uw loper en dame.","This pawn takes the centre and clears the way for your bishop and queen.","Dieser Bauer besetzt das Zentrum und macht den Weg frei für Ihren Läufer und Ihre Dame.","Ce pion occupe le centre et libère le passage pour votre fou et votre dame."],
["Deze zet maakt de stelling wat zwakker.","This move makes the position somewhat weaker.","Dieser Zug macht die Stellung etwas schwächer.","Ce coup affaiblit un peu la position."],
["Deze zet staat al in een Italiaans handschrift van Giulio Polerio uit 1594.","This move already appears in an Italian manuscript by Giulio Polerio from 1594.","Dieser Zug steht schon in einer italienischen Handschrift von Giulio Polerio aus dem Jahr 1594.","Ce coup figure déjà dans un manuscrit italien de Giulio Polerio datant de 1594."],
["Dit had de computer ook gedaan.","The computer would have done this too.","Das hätte der Computer auch gemacht.","L’ordinateur aurait joué la même chose."],
["Dit heet ‘Giuoco Piano’, Italiaans voor ‘het rustige spel’.","This is called ‘Giuoco Piano’, Italian for ‘the quiet game’.","Das heißt ‚Giuoco Piano‘, Italienisch für ‚das ruhige Spiel‘.","On l’appelle « Giuoco Piano », c’est-à-dire « le jeu tranquille » en italien."],
["Dit is de Caro-Kann. Zo kunt u straks d5 spelen.","This is the Caro-Kann. This way you can play d5 later.","Das ist die Caro-Kann-Verteidigung. So können Sie gleich d5 spielen.","C’est la Caro-Kann. Vous pourrez ainsi jouer d5 ensuite."],
["Dit is de Franse verdediging. U bereidt d5 voor.","This is the French Defence. You are preparing d5.","Das ist die Französische Verteidigung. Sie bereiten d5 vor.","C’est la défense française. Vous préparez d5."],
["Dit is de Italiaanse opening! De loper mikt op f7: dat vakje wordt alleen door de zwarte koning verdedigd.","This is the Italian Game! The bishop aims at f7: that square is only defended by the black king.","Das ist die Italienische Partie! Der Läufer zielt auf f7: Dieses Feld wird nur vom schwarzen König verteidigt.","C’est la partie italienne ! Le fou vise f7 : cette case n’est défendue que par le roi noir."],
["Dit is de Siciliaanse verdediging. Uw pion houdt het vakje d4 in de gaten.","This is the Sicilian Defence. Your pawn keeps an eye on the square d4.","Das ist die Sizilianische Verteidigung. Ihr Bauer hat das Feld d4 im Blick.","C’est la défense sicilienne. Votre pion surveille la case d4."],
["Dit is de Spaanse opening! De loper valt het paard aan dat de pion op e5 beschermt.","This is the Spanish Game! The bishop attacks the knight that protects the pawn on e5.","Das ist die Spanische Partie! Der Läufer greift den Springer an, der den Bauern auf e5 schützt.","C’est la partie espagnole ! Le fou attaque le cavalier qui protège le pion e5."],
["Dit is de beroemde Najdorf. Een klein zetje, maar wit kan nu niet meer naar b5.","This is the famous Najdorf. A small move, but White can no longer go to b5.","Das ist der berühmte Najdorf. Ein kleiner Zug, aber Weiß kann nicht mehr nach b5.","C’est la célèbre Najdorf. Un petit coup, mais les blancs ne peuvent plus aller en b5."],
["Dit is het damegambiet. U biedt een pion aan. Slaat zwart hem, dan pakt u het midden met e4.","This is the Queen’s Gambit. You offer a pawn. If Black takes it, you take the centre with e4.","Das ist das Damengambit. Sie bieten einen Bauern an. Schlägt Schwarz ihn, besetzen Sie das Zentrum mit e4.","C’est le gambit dame. Vous offrez un pion. Si les noirs le prennent, vous occupez le centre avec e4."],
["Dit is het idee van de Franse: de witte pionnenrij van onderaf aanvallen.","This is the idea of the French: attack the white pawn chain from below.","Das ist die Idee der Französischen: die weiße Bauernkette von unten angreifen.","C’est l’idée de la française : attaquer la chaîne de pions blanche par la base."],
["Dit is het kenmerk van het Londen-systeem: eerst de loper eruit, dan pas de e-pion. Zo zit de loper niet opgesloten.","This is the hallmark of the London System: get the bishop out first, only then the e-pawn. That way the bishop is not locked in.","Das ist das Kennzeichen des London-Systems: erst den Läufer heraus, dann erst den e-Bauern. So ist der Läufer nicht eingesperrt.","C’est la marque du système de Londres : d’abord sortir le fou, ensuite seulement le pion e. Ainsi le fou n’est pas enfermé."],
["Dit paard speelt straks de hoofdrol.","This knight will soon play the leading role.","Dieser Springer spielt gleich die Hauptrolle.","Ce cavalier va bientôt jouer le premier rôle."],
["Dit stuk kan in één zet bij een sterretje komen.","This piece can reach a star in one move.","Diese Figur kann in einem Zug ein Sternchen erreichen.","Cette pièce peut atteindre une étoile en un coup."],
["Dit was de sterkste zet in deze stelling.","This was the strongest move in this position.","Das war der stärkste Zug in dieser Stellung.","C’était le coup le plus fort dans cette position."],
["Dit zetje heet de Morphy-verdediging, naar de Amerikaan Paul Morphy, rond 1858 de sterkste speler ter wereld.","This little move is called the Morphy Defence, after the American Paul Morphy, around 1858 the strongest player in the world.","Dieser kleine Zug heißt Morphy-Verteidigung, nach dem Amerikaner Paul Morphy, um 1858 der stärkste Spieler der Welt.","Ce petit coup s’appelle la défense Morphy, d’après l’Américain Paul Morphy, le plus fort joueur du monde vers 1858."],
["Drie gouden regels voor het begin: 1. zet een pion in het midden, 2. breng uw paarden en lopers in het spel, 3. rokeer op tijd zodat uw koning veilig staat.","Three golden rules for the opening: 1. put a pawn in the centre, 2. bring your knights and bishops into play, 3. castle in time so your king is safe.","Drei goldene Regeln für den Anfang: 1. einen Bauern ins Zentrum, 2. Springer und Läufer ins Spiel bringen, 3. rechtzeitig rochieren, damit Ihr König sicher steht.","Trois règles d’or pour l’ouverture : 1. un pion au centre, 2. sortir cavaliers et fous, 3. roquer à temps pour mettre le roi à l’abri."],
["Drie schijven geslagen, en u staat bijna op de bovenste rij.","Three pieces captured, and you are almost on the top row.","Drei Steine geschlagen, und Sie stehen fast auf der obersten Reihe.","Trois pions pris, et vous êtes presque sur la rangée du haut."],
["Duw de zwarte koning met uw twee torens naar de bovenrand.","Push the black king to the top edge with your two rooks.","Schieben Sie den schwarzen König mit Ihren zwei Türmen an den oberen Rand.","Repoussez le roi noir vers le bord du haut avec vos deux tours."],
["Een bekende openingszet. Prima!","A well-known opening move. Fine!","Ein bekannter Eröffnungszug. Prima!","Un coup d’ouverture connu. Parfait !"],
["Een beroemde val van bijna 300 jaar oud. U biedt uw dame aan, en als de ander hem pakt, zet u mat met drie kleine stukken.","A famous trap almost 300 years old. You offer your queen, and if the other player takes it, you give mate with three small pieces.","Eine berühmte Falle, fast 300 Jahre alt. Sie bieten Ihre Dame an, und wenn der Gegner sie nimmt, setzen Sie mit drei kleinen Figuren matt.","Un piège célèbre vieux de près de 300 ans. Vous offrez votre dame, et si l’adversaire la prend, vous faites mat avec trois petites pièces."],
["Een bijzondere regel: zet de ander een pion twee vakjes vooruit, naast uw pion, dan mag u hem meteen ‘in het voorbijgaan’ slaan. U zet uw pion dan schuin achter de zwarte pion.","A special rule: if the other player moves a pawn two squares forward, next to your pawn, you may capture it straight away ‘in passing’. Your pawn then moves diagonally behind the black pawn.","Eine besondere Regel: Zieht der Gegner einen Bauern zwei Felder vor, neben Ihren Bauern, dürfen Sie ihn sofort ‚im Vorbeigehen‘ schlagen. Ihr Bauer zieht dann schräg hinter den schwarzen Bauern.","Une règle spéciale : si l’adversaire avance un pion de deux cases, à côté de votre pion, vous pouvez le prendre aussitôt « en passant ». Votre pion se place alors en diagonale derrière le pion noir."],
["Een dam halen","Getting a king","Eine Dame holen","Faire une dame"],
["Een dam vliegt over de lijn. Breng hem in één zet naar het sterretje.","A king flies along the line. Bring it to the star in one move.","Eine Dame fliegt über die Linie. Bringen Sie sie in einem Zug zum Sternchen.","Une dame vole le long de la diagonale. Amenez-la sur l’étoile en un coup."],
["Een eigen pion staat in de weg. Zoek een andere route naar het sterretje.","One of your own pawns is in the way. Find another route to the star.","Ein eigener Bauer steht im Weg. Suchen Sie einen anderen Weg zum Sternchen.","Un de vos pions bloque le passage. Trouvez un autre chemin vers l’étoile."],
["Een prima begin.","A fine start.","Ein prima Anfang.","Un très bon début."],
["Een prima zet.","A fine move.","Ein prima Zug.","Un bon coup."],
["Een schijf aan de rand heeft maar één kant op om te gaan. In het midden staat hij sterker.","A piece on the edge can only go one way. In the middle it is stronger.","Ein Stein am Rand kann nur in eine Richtung. In der Mitte steht er stärker.","Un pion sur le bord ne peut aller que d’un côté. Au centre, il est plus fort."],
["Een schijf schuift schuin naar voren, één veld tegelijk. U speelt alleen op de donkere velden. Elk donker veld heeft een nummer, van 1 tot 50.","A piece moves diagonally forward, one square at a time. You only play on the dark squares. Each dark square has a number, from 1 to 50.","Ein Stein zieht schräg nach vorne, ein Feld nach dem anderen. Sie spielen nur auf den dunklen Feldern. Jedes dunkle Feld hat eine Nummer, von 1 bis 50.","Un pion avance en diagonale, une case à la fois. On ne joue que sur les cases foncées. Chaque case foncée porte un numéro, de 1 à 50."],
["Een schijf schuiven","Moving a piece","Einen Stein ziehen","Avancer un pion"],
["Een stapje terug, maar het paard staat klaar om de witte pionnen aan te vallen.","A small step back, but the knight is ready to attack the white pawns.","Ein Schrittchen zurück, aber der Springer steht bereit, die weißen Bauern anzugreifen.","Un petit pas en arrière, mais le cavalier est prêt à attaquer les pions blancs."],
["Een sterke zet.","A strong move.","Ein starker Zug.","Un coup fort."],
["Een stuk ‘staat vrij’ als de ander het niet kan terugslaan. Kijk voordat u slaat altijd: kan hij terugslaan?","A piece is ‘unprotected’ if the other player cannot take back. Before you capture, always check: can he take back?","Eine Figur ‚steht frei‘, wenn der Gegner nicht zurückschlagen kann. Schauen Sie vor dem Schlagen immer: Kann er zurückschlagen?","Une pièce est « en prise » si l’adversaire ne peut pas reprendre. Avant de prendre, vérifiez toujours : peut-il reprendre ?"],
["Een van de oudste en makkelijkste openingen. U brengt snel uw paard en loper naar buiten en mikt op f7, het zwakste plekje van zwart.","One of the oldest and easiest openings. You quickly bring out your knight and bishop and aim at f7, Black’s weakest spot.","Eine der ältesten und einfachsten Eröffnungen. Sie bringen schnell Springer und Läufer heraus und zielen auf f7, den schwächsten Punkt von Schwarz.","L’une des ouvertures les plus anciennes et les plus simples. Vous sortez vite cavalier et fou et visez f7, le point le plus faible des noirs."],
["Een van de oudste openingen die we kennen. De Italiaan Gioachino Greco speelde hem al rond 1620. Zijn partijen werden met de hand overgeschreven en zo door heel Europa verspreid.","One of the oldest openings we know. The Italian Gioachino Greco already played it around 1620. His games were copied by hand and spread across Europe that way.","Eine der ältesten bekannten Eröffnungen. Der Italiener Gioachino Greco spielte sie schon um 1620. Seine Partien wurden von Hand abgeschrieben und so in ganz Europa verbreitet.","L’une des plus anciennes ouvertures connues. L’Italien Gioachino Greco la jouait déjà vers 1620. Ses parties étaient recopiées à la main et circulaient ainsi dans toute l’Europe."],
["Een ‘slag’ is een truc: u geeft eerst een schijf weg. De ander moet slaan, want slaan is verplicht. Daarna slaat u er meer terug.","A ‘shot’ is a trick: you give away a piece first. The other player must capture, because capturing is compulsory. Then you take back more.","Ein ‚Schlag‘ ist ein Trick: Sie geben zuerst einen Stein weg. Der Gegner muss schlagen, denn Schlagen ist Pflicht. Danach schlagen Sie mehr zurück.","Un « coup » est une astuce : vous donnez d’abord un pion. L’adversaire doit prendre, car la prise est obligatoire. Ensuite, vous en reprenez davantage."],
["Elke dag een nieuwe schaakpuzzel. Zoek de beste zet. Lukt het niet? Met ‘Tip’ ziet u welk stuk u moet zetten.","A new chess puzzle every day. Find the best move. Can’t do it? With ‘Tip’ you will see which piece to move.","Jeden Tag ein neues Schachrätsel. Finden Sie den besten Zug. Klappt es nicht? Mit ‚Tipp‘ sehen Sie, welche Figur Sie ziehen müssen.","Chaque jour un nouveau problème d’échecs. Trouvez le meilleur coup. Vous bloquez ? « Astuce » vous montre quelle pièce jouer."],
["En passant","En passant","En passant","En passant"],
["Er was een iets betere zet.","There was a slightly better move.","Es gab einen etwas besseren Zug.","Il y avait un coup un peu meilleur."],
["Er werd {0} geslagen.","{0} was captured.","Es wurde {0} geschlagen.","{0} a été pris."],
["Geef mat op b8!","Give mate on b8!","Setzen Sie matt auf b8!","Faites mat en b8 !"],
["Geef schaak met de andere toren op b6.","Give check with the other rook on b6.","Bieten Sie mit dem anderen Turm auf b6 Schach.","Faites échec avec l’autre tour en b6."],
["Geef schaak met de toren op a5.","Give check with the rook on a5.","Bieten Sie mit dem Turm auf a5 Schach.","Faites échec avec la tour en a5."],
["Geef schaak met de toren op e1.","Give check with the rook on e1.","Bieten Sie mit dem Turm auf e1 Schach.","Faites échec avec la tour en e1."],
["Geef weer schaak, nu op a7.","Give check again, now on a7.","Bieten Sie wieder Schach, jetzt auf a7.","Refaites échec, maintenant en a7."],
["Geen fouten meer gevonden na deze zet. Goed gespeeld!","No more mistakes found after this move. Well played!","Nach diesem Zug wurden keine Fehler mehr gefunden. Gut gespielt!","Plus aucune erreur après ce coup. Bien joué !"],
["Gelijke stelling","Equal position","Ausgeglichene Stellung","Position égale"],
["Gemiste kans","Missed chance","Verpasste Chance","Occasion manquée"],
["Genoemd naar Miguel Najdorf. Hij was in 1939 met het Poolse team in Argentinië voor de Schaakolympiade toen de Tweede Wereldoorlog uitbrak. Hij bleef daar wonen en werd een van de beste spelers van zijn tijd.","Named after Miguel Najdorf. In 1939 he was in Argentina with the Polish team for the Chess Olympiad when the Second World War broke out. He stayed there and became one of the best players of his time.","Benannt nach Miguel Najdorf. Er war 1939 mit der polnischen Mannschaft zur Schacholympiade in Argentinien, als der Zweite Weltkrieg ausbrach. Er blieb dort und wurde einer der besten Spieler seiner Zeit.","Nommée d’après Miguel Najdorf. En 1939, il était en Argentine avec l’équipe polonaise pour l’Olympiade d’échecs quand la Seconde Guerre mondiale éclata. Il y resta et devint l’un des meilleurs joueurs de son époque."],
["Genoemd naar Ruy López de Segura, een Spaanse priester die er in 1561 over schreef in zijn schaakboek. Daarom heet deze opening in veel landen ‘de Ruy Lopez’. Bijna elke wereldkampioen heeft hem gespeeld.","Named after Ruy López de Segura, a Spanish priest who wrote about it in his chess book in 1561. That is why in many countries this opening is called ‘the Ruy Lopez’. Almost every world champion has played it.","Benannt nach Ruy López de Segura, einem spanischen Priester, der 1561 in seinem Schachbuch darüber schrieb. Deshalb heißt diese Eröffnung in vielen Ländern ‚Ruy López‘. Fast jeder Weltmeister hat sie gespielt.","Nommée d’après Ruy López de Segura, un prêtre espagnol qui en parla dans son livre d’échecs en 1561. C’est pourquoi on l’appelle « Ruy López » dans de nombreux pays. Presque tous les champions du monde l’ont jouée."],
["Genoemd naar de Fransman Kermur de Légal, de sterkste speler van Parijs rond 1750. Hij was de leraar van Philidor, die later nog veel beroemder werd.","Named after the Frenchman Kermur de Légal, the strongest player in Paris around 1750. He was the teacher of Philidor, who later became even more famous.","Benannt nach dem Franzosen Kermur de Légal, dem stärksten Spieler von Paris um 1750. Er war der Lehrer von Philidor, der später noch viel berühmter wurde.","Nommé d’après le Français Kermur de Légal, le plus fort joueur de Paris vers 1750. Il fut le professeur de Philidor, devenu ensuite bien plus célèbre."],
["Genoemd naar een groot toernooi in Londen in 1922, waar meerdere spelers deze opstelling kozen. Lang vond men het saai, maar de laatste jaren spelen zelfs wereldkampioenen het.","Named after a big tournament in London in 1922, where several players chose this set-up. For a long time people found it boring, but in recent years even world champions play it.","Benannt nach einem großen Turnier 1922 in London, bei dem mehrere Spieler diesen Aufbau wählten. Lange galt er als langweilig, aber in den letzten Jahren spielen ihn sogar Weltmeister.","Nommé d’après un grand tournoi à Londres en 1922, où plusieurs joueurs choisirent ce dispositif. On l’a longtemps trouvé ennuyeux, mais ces dernières années même les champions du monde le jouent."],
["Genoemd naar twee schakers uit de 19e eeuw: de Engelsman Horatio Caro en de Oostenrijker Marcus Kann, die de opening in de jaren 1880 onderzochten. Oud-wereldkampioen Anatoli Karpov speelde hem graag.","Named after two 19th-century chess players: the Englishman Horatio Caro and the Austrian Marcus Kann, who studied the opening in the 1880s. Former world champion Anatoly Karpov liked to play it.","Benannt nach zwei Schachspielern des 19. Jahrhunderts: dem Engländer Horatio Caro und dem Österreicher Marcus Kann, die die Eröffnung in den 1880er-Jahren untersuchten. Ex-Weltmeister Anatoli Karpow spielte sie gern.","Nommée d’après deux joueurs du XIXe siècle : l’Anglais Horatio Caro et l’Autrichien Marcus Kann, qui étudièrent l’ouverture dans les années 1880. L’ancien champion du monde Anatoli Karpov aimait la jouer."],
["Gespeeld","Played","Gespielt","Joué"],
["Gewonnen! De koning moest weg, en daardoor kwam de dame vrij te staan.","Won! The king had to move, and that left the queen unprotected.","Gewonnen! Der König musste weg, und dadurch stand die Dame frei.","Gagné ! Le roi devait bouger, et la dame s’est retrouvée sans protection."],
["Goed beginnen","A good start","Gut anfangen","Bien commencer"],
["Goed zo!","Well done!","Gut gemacht!","Bien joué !"],
["Goed zo! Nog {0} {1}.","Well done! {0} {1} to go.","Gut gemacht! Noch {0} {1}.","Bravo ! Encore {0} {1}."],
["Goed!","Good!","Gut!","Bien !"],
["Goed: het midden pakken en de weg vrijmaken voor uw dame.","Good: take the centre and clear the way for your queen.","Gut: das Zentrum besetzen und den Weg für Ihre Dame frei machen.","Bien : occuper le centre et libérer le passage pour votre dame."],
["Goede zet","Good move","Guter Zug","Bon coup"],
["Haal alle sterretjes op. Het mag in meerdere zetten.","Collect all the stars. You may use several moves.","Sammeln Sie alle Sternchen ein. Es darf in mehreren Zügen sein.","Ramassez toutes les étoiles. Vous pouvez utiliser plusieurs coups."],
["Haal alle sterretjes op. Ze staan allemaal op donkere vakjes.","Collect all the stars. They are all on dark squares.","Sammeln Sie alle Sternchen ein. Sie stehen alle auf dunklen Feldern.","Ramassez toutes les étoiles. Elles sont toutes sur des cases foncées."],
["Haal beide sterretjes op. Het mag in meerdere zetten.","Collect both stars. You may use several moves.","Sammeln Sie beide Sternchen ein. Es darf in mehreren Zügen sein.","Ramassez les deux étoiles. Vous pouvez utiliser plusieurs coups."],
["Haal met de dame alle sterretjes op.","Collect all the stars with the queen.","Sammeln Sie mit der Dame alle Sternchen ein.","Ramassez toutes les étoiles avec la dame."],
["Heel goed!","Very good!","Sehr gut!","Très bien !"],
["Herdersmat afgeslagen! Wit heeft veel tijd verspild met de dame, en uw stukken staan mooi.","Scholar’s Mate beaten off! White wasted a lot of time with the queen, and your pieces are well placed.","Schäfermatt abgewehrt! Weiß hat mit der Dame viel Zeit verschwendet, und Ihre Figuren stehen schön.","Coup du berger repoussé ! Les blancs ont perdu beaucoup de temps avec la dame, et vos pièces sont bien placées."],
["Herdersmat voorkomen","Stopping Scholar’s Mate","Schäfermatt verhindern","Éviter le coup du berger"],
["Het Londen-systeem","The London System","Das London-System","Le système de Londres"],
["Het Londen-systeem is ideaal om mee te beginnen: u zet uw stukken bijna altijd op dezelfde plekken, wat zwart ook doet.","The London System is ideal to start with: you almost always put your pieces on the same squares, whatever Black does.","Das London-System ist ideal für den Anfang: Sie stellen Ihre Figuren fast immer auf dieselben Felder, egal was Schwarz macht.","Le système de Londres est idéal pour débuter : vous placez presque toujours vos pièces sur les mêmes cases, quoi que fassent les noirs."],
["Het beroemde herdersmat: dame en loper samen. Zet mat!","The famous Scholar’s Mate: queen and bishop together. Give mate!","Das berühmte Schäfermatt: Dame und Läufer zusammen. Setzen Sie matt!","Le célèbre coup du berger : dame et fou ensemble. Faites mat !"],
["Het damegambiet","The Queen’s Gambit","Das Damengambit","Le gambit dame"],
["Het gekleurde stuk is het stuk dat u moet zetten.","The coloured piece is the one you have to move.","Die markierte Figur ist die, die Sie ziehen müssen.","La pièce en couleur est celle que vous devez jouer."],
["Het internationale dammen op een bord van 10 bij 10 ontstond in de 18e eeuw in Frankrijk. In het Engels heet het nog steeds ‘Polish draughts’: Pools dammen.","International draughts on a 10 by 10 board originated in France in the 18th century. In English it is still called ‘Polish draughts’.","Das internationale Damespiel auf einem Brett mit 10 mal 10 Feldern entstand im 18. Jahrhundert in Frankreich. Auf Englisch heißt es noch immer ‚Polish draughts‘: polnisches Damespiel.","Le jeu de dames international sur un damier de 10 sur 10 est né en France au XVIIIe siècle. En anglais, on l’appelle encore « Polish draughts » : les dames polonaises."],
["Het laddermat","The ladder mate","Das Treppenmatt","Le mat de l’escalier"],
["Het midden pakken, en uw loper op c1 kan nu naar buiten.","Take the centre, and your bishop on c1 can now come out.","Das Zentrum besetzen, und Ihr Läufer auf c1 kann jetzt heraus.","Occuper le centre, et votre fou c1 peut maintenant sortir."],
["Het midden pakken.","Take the centre.","Das Zentrum besetzen.","Occuper le centre."],
["Het midden pakken: altijd een goed begin.","Take the centre: always a good start.","Das Zentrum besetzen: immer ein guter Anfang.","Occuper le centre : toujours un bon début."],
["Het narrenmat","Fool’s Mate","Das Narrenmatt","Le coup du lion"],
["Het paard","The knight","Der Springer","Le cavalier"],
["Het paard dekt d4 en kijkt naar het midden.","The knight covers d4 and looks at the centre.","Der Springer deckt d4 und blickt aufs Zentrum.","Le cavalier protège d4 et regarde vers le centre."],
["Het paard dekt uw pion op e5.","The knight protects your pawn on e5.","Der Springer deckt Ihren Bauern auf e5.","Le cavalier protège votre pion e5."],
["Het paard drukt extra op de zwarte pion op d5.","The knight puts extra pressure on the black pawn on d5.","Der Springer setzt den schwarzen Bauern auf d5 zusätzlich unter Druck.","Le cavalier met une pression supplémentaire sur le pion noir d5."],
["Het paard kan niet weg. Val het nu aan met een pion.","The knight cannot move. Now attack it with a pawn.","Der Springer kann nicht weg. Greifen Sie ihn jetzt mit einem Bauern an.","Le cavalier ne peut pas bouger. Attaquez-le maintenant avec un pion."],
["Het paard springt al zo’n 1400 jaar precies hetzelfde, sinds het Indiase spel ‘chaturanga’ waar schaken uit is ontstaan. Geen ander stuk is zo weinig veranderd.","The knight has jumped exactly the same way for about 1400 years, since the Indian game ‘chaturanga’ that chess came from. No other piece has changed so little.","Der Springer springt seit rund 1400 Jahren genau gleich, seit dem indischen Spiel ‚Chaturanga‘, aus dem das Schach entstand. Keine andere Figur hat sich so wenig verändert.","Le cavalier saute exactement de la même façon depuis environ 1400 ans, depuis le jeu indien « chaturanga », ancêtre des échecs. Aucune autre pièce n’a si peu changé."],
["Het paard springt gewoon over de pionnen heen. Haal alle sterretjes op.","The knight simply jumps over the pawns. Collect all the stars.","Der Springer springt einfach über die Bauern hinweg. Sammeln Sie alle Sternchen ein.","Le cavalier saute simplement par-dessus les pions. Ramassez toutes les étoiles."],
["Het paard springt in een L: twee vakjes rechtdoor en één opzij. Als enige stuk mag het over andere stukken heen springen.","The knight jumps in an L: two squares straight and one to the side. It is the only piece that may jump over other pieces.","Der Springer springt in einem L: zwei Felder geradeaus und eines zur Seite. Als einzige Figur darf er über andere Figuren springen.","Le cavalier saute en L : deux cases tout droit et une sur le côté. C’est la seule pièce qui peut sauter par-dessus les autres."],
["Het paard staat nu tussen de dame en f7. De dreiging is weg.","The knight is now between the queen and f7. The threat is gone.","Der Springer steht jetzt zwischen der Dame und f7. Die Drohung ist weg.","Le cavalier est maintenant entre la dame et f7. La menace a disparu."],
["Het paard valt de pion op e4 aan. Wit moet hem dekken.","The knight attacks the pawn on e4. White has to protect it.","Der Springer greift den Bauern auf e4 an. Weiß muss ihn decken.","Le cavalier attaque le pion e4. Les blancs doivent le protéger."],
["Het paard valt de pion op e5 aan.","The knight attacks the pawn on e5.","Der Springer greift den Bauern auf e5 an.","Le cavalier attaque le pion e5."],
["Het paard valt e5 aan.","The knight attacks e5.","Der Springer greift e5 an.","Le cavalier attaque e5."],
["Het paard valt meteen de zwarte pion op e5 aan.","The knight immediately attacks the black pawn on e5.","Der Springer greift sofort den schwarzen Bauern auf e5 an.","Le cavalier attaque tout de suite le pion noir e5."],
["Het snelste mat dat er bestaat: al na twee zetten. Het gebeurt als iemand in het begin de pionnen voor zijn koning naar voren zet.","The fastest mate there is: after just two moves. It happens when someone pushes the pawns in front of his king forward at the start.","Das schnellste Matt überhaupt: schon nach zwei Zügen. Es passiert, wenn jemand am Anfang die Bauern vor seinem König nach vorne zieht.","Le mat le plus rapide qui existe : en seulement deux coups. Il arrive quand quelqu’un avance au début les pions devant son roi."],
["Het sterretje is niet in één zet te halen. Zet het stuk eerst ergens anders neer.","The star cannot be reached in one move. Put the piece somewhere else first.","Das Sternchen ist nicht in einem Zug zu erreichen. Stellen Sie die Figur erst woanders hin.","L’étoile n’est pas atteignable en un coup. Placez d’abord la pièce ailleurs."],
["Het woord komt van het Perzische ‘rukh’: een strijdwagen. In het oude Indiase spel, zo’n 1400 jaar geleden, was dit stuk ook al een wagen.","The word comes from the Persian ‘rukh’: a chariot. In the old Indian game, some 1400 years ago, this piece was already a chariot.","Das Wort kommt vom persischen ‚Rukh‘: ein Streitwagen. Im alten indischen Spiel, vor rund 1400 Jahren, war diese Figur schon ein Wagen.","Le mot vient du persan « rukh » : un char. Dans l’ancien jeu indien, il y a environ 1400 ans, cette pièce était déjà un char."],
["Het woord ‘schaak’ komt van het Perzische ‘sjah’, dat koning betekent. Het hele spel is dus naar de koning genoemd.","The word ‘chess’ comes from the Persian ‘shah’, which means king. So the whole game is named after the king.","Das Wort ‚Schach‘ kommt vom persischen ‚Schah‘, das König bedeutet. Das ganze Spiel ist also nach dem König benannt.","Le mot « échecs » vient du persan « shah », qui veut dire roi. Tout le jeu porte donc le nom du roi."],
["Het ‘stikmat’: de koning zit klem tussen zijn eigen stukken. Zet mat met het paard.","The ‘smothered mate’: the king is stuck between his own pieces. Give mate with the knight.","Das ‚erstickte Matt‘: Der König ist zwischen seinen eigenen Figuren eingeklemmt. Setzen Sie mit dem Springer matt.","Le « mat étouffé » : le roi est coincé entre ses propres pièces. Faites mat avec le cavalier."],
["Hier begint u met de damepion. Met een tweede pion lokt u zwart weg uit het midden. ‘Gambiet’ betekent: iets aanbieden om er iets voor terug te krijgen.","Here you start with the queen’s pawn. With a second pawn you lure Black away from the centre. ‘Gambit’ means: offering something to get something back.","Hier beginnen Sie mit dem Damenbauern. Mit einem zweiten Bauern locken Sie Schwarz aus dem Zentrum. ‚Gambit‘ heißt: etwas anbieten, um etwas dafür zu bekommen.","Ici, vous commencez avec le pion dame. Avec un deuxième pion, vous éloignez les noirs du centre. « Gambit » signifie : offrir quelque chose pour obtenir autre chose en retour."],
["Horatio Caro en Marcus Kann publiceerden hun onderzoek naar deze zet in 1886.","Horatio Caro and Marcus Kann published their study of this move in 1886.","Horatio Caro und Marcus Kann veröffentlichten ihre Untersuchung dieses Zuges 1886.","Horatio Caro et Marcus Kann publièrent leur étude de ce coup en 1886."],
["In 1927 speelden Capablanca en Aljechin om de wereldtitel. Van de 34 partijen begonnen er 32 met het damegambiet.","In 1927 Capablanca and Alekhine played for the world title. Of the 34 games, 32 started with the Queen’s Gambit.","1927 spielten Capablanca und Aljechin um den Weltmeistertitel. Von den 34 Partien begannen 32 mit dem Damengambit.","En 1927, Capablanca et Alekhine se disputèrent le titre mondial. Sur les 34 parties, 32 commencèrent par le gambit dame."],
["In 1956 won de pas 13-jarige Bobby Fischer met een hele reeks aftrekschaken een partij die nu ‘de partij van de eeuw’ heet.","In 1956 the just 13-year-old Bobby Fischer won a game with a whole series of discovered checks that is now called ‘the game of the century’.","1956 gewann der erst 13-jährige Bobby Fischer mit einer ganzen Reihe von Abzugsschachs eine Partie, die heute ‚die Partie des Jahrhunderts‘ heißt.","En 1956, Bobby Fischer, à peine âgé de 13 ans, gagna avec toute une série d’échecs à la découverte une partie aujourd’hui appelée « la partie du siècle »."],
["In het Engels heet dit ‘Fool’s mate’: het mat van de dwaas. Het is het snelst mogelijke schaakmat.","In English this is called ‘Fool’s mate’. It is the fastest possible checkmate.","Auf Englisch heißt das ‚Fool’s mate‘: das Matt des Narren. Es ist das schnellstmögliche Schachmatt.","En anglais, on l’appelle « Fool’s mate », le mat du fou. C’est le mat le plus rapide possible."],
["In het Engels heet het ‘Scholar’s mate’, het mat van de scholier, omdat zoveel beginners erin trappen. Ook nu nog, overal ter wereld.","In English it is called ‘Scholar’s mate’, because so many beginners fall for it. Still today, all over the world.","Auf Englisch heißt es ‚Scholar’s mate‘, das Matt des Schülers, weil so viele Anfänger darauf hereinfallen. Bis heute, auf der ganzen Welt.","En anglais, on l’appelle « Scholar’s mate », le mat de l’écolier, car tant de débutants tombent dans le piège. Aujourd’hui encore, partout dans le monde."],
["In het begin kunt u beter eerst paarden en lopers in het spel brengen dan met torens of randpionnen schuiven.","At the start it is better to bring knights and bishops into play first, rather than moving rooks or edge pawns.","Am Anfang bringen Sie besser zuerst Springer und Läufer ins Spiel, statt mit Türmen oder Randbauern zu ziehen.","Au début, mieux vaut sortir d’abord cavaliers et fous plutôt que de jouer les tours ou les pions du bord."],
["In het oude Perzische en Arabische schaak was de loper een olifant die maar twee vakjes schuin mocht springen. In het Spaans heet hij daarom nog steeds ‘alfil’, van het Arabische woord voor olifant. Pas rond 1475 kreeg hij zijn lange stappen.","In old Persian and Arabic chess, the bishop was an elephant that could only jump two squares diagonally. That is why in Spanish it is still called ‘alfil’, from the Arabic word for elephant. Only around 1475 did it get its long moves.","Im alten persischen und arabischen Schach war der Läufer ein Elefant, der nur zwei Felder schräg springen durfte. Deshalb heißt er auf Spanisch noch immer ‚alfil‘, vom arabischen Wort für Elefant. Erst um 1475 bekam er seine langen Züge.","Dans les échecs perses et arabes, le fou était un éléphant qui ne pouvait sauter que de deux cases en diagonale. C’est pourquoi on l’appelle encore « alfil » en espagnol, du mot arabe pour éléphant. Ce n’est que vers 1475 qu’il obtint ses longs déplacements."],
["Kijk goed: als zwart moet slaan, waar komt zijn schijf dan terecht?","Look carefully: if Black has to capture, where does his piece end up?","Schauen Sie genau: Wenn Schwarz schlagen muss, wo landet sein Stein dann?","Regardez bien : si les noirs doivent prendre, où leur pion va-t-il atterrir ?"],
["Kijk naar het gekleurde stuk. Waar kan het heen zodat de koning nergens meer naartoe kan?","Look at the coloured piece. Where can it go so that the king cannot go anywhere?","Schauen Sie auf die markierte Figur. Wohin kann sie, damit der König nirgends mehr hin kann?","Regardez la pièce en couleur. Où peut-elle aller pour que le roi ne puisse plus bouger ?"],
["Klaar","Done","Fertig","Terminé"],
["Klik op de koning en daarna twee vakjes opzij.","Click the king and then two squares to the side.","Klicken Sie auf den König und dann zwei Felder zur Seite.","Cliquez sur le roi puis deux cases sur le côté."],
["Klik op ‘Tip’ als u hulp wilt.","Click ‘Tip’ if you want help.","Klicken Sie auf ‚Tipp‘, wenn Sie Hilfe möchten.","Cliquez sur « Astuce » si vous voulez de l’aide."],
["Klik op ‘Volgende’ of op een zet in de lijst om de partij stap voor stap terug te kijken. De groene pijl laat zien wat beter was.","Click ‘Next’ or a move in the list to replay the game step by step. The green arrow shows what was better.","Klicken Sie auf ‚Weiter‘ oder auf einen Zug in der Liste, um die Partie Schritt für Schritt nachzuspielen. Der grüne Pfeil zeigt, was besser war.","Cliquez sur « Suivant » ou sur un coup de la liste pour revoir la partie pas à pas. La flèche verte montre ce qui était meilleur."],
["Knap gedaan!","Well done!","Toll gemacht!","Bravo !"],
["Komt uw schijf op de bovenste rij (veld 1 tot 5), dan wordt hij een dam. Een dam is veel sterker: hij mag over de hele schuine lijn schuiven, vooruit én achteruit.","If your piece reaches the top row (square 1 to 5), it becomes a king. A king is much stronger: it may move along the whole diagonal, forwards and backwards.","Erreicht Ihr Stein die oberste Reihe (Feld 1 bis 5), wird er zur Dame. Eine Dame ist viel stärker: Sie darf über die ganze Diagonale ziehen, vorwärts und rückwärts.","Si votre pion atteint la rangée du haut (cases 1 à 5), il devient une dame. Une dame est bien plus forte : elle peut parcourir toute la diagonale, en avant comme en arrière."],
["Korte lessen met opdrachten op het bord. Begin bovenaan, of kies wat u wilt oefenen.","Short lessons with tasks on the board. Start at the top, or choose what you want to practise.","Kurze Lektionen mit Aufgaben auf dem Brett. Fangen Sie oben an oder wählen Sie, was Sie üben möchten.","De courtes leçons avec des exercices sur l’échiquier. Commencez en haut, ou choisissez ce que vous voulez travailler."],
["Korte lessen met opdrachten op het dambord: schuiven, slaan, een dam halen en slimme slagen.","Short lessons with tasks on the draughts board: moving, capturing, getting a king and clever shots.","Kurze Lektionen mit Aufgaben auf dem Damebrett: ziehen, schlagen, eine Dame holen und schlaue Schläge.","De courtes leçons avec des exercices sur le damier : avancer, prendre, faire une dame et coups astucieux."],
["Kreeg zijn naam in 1834, bij een wedstrijd per brief tussen schakers uit Londen en Parijs. De Parijzenaars speelden deze verdediging, en sindsdien heet hij ‘Frans’.","Got its name in 1834, from a correspondence match between chess players from London and Paris. The Parisians played this defence, and since then it has been called ‘French’.","Bekam ihren Namen 1834 bei einem Fernschachwettkampf zwischen Spielern aus London und Paris. Die Pariser spielten diese Verteidigung, und seitdem heißt sie ‚Französisch‘.","Elle tient son nom d’un match par correspondance en 1834 entre joueurs de Londres et de Paris. Les Parisiens jouèrent cette défense, et depuis on l’appelle « française »."],
["Kunt u op meer manieren slaan? Dan moet u de manier kiezen waarmee u de meeste schijven slaat. Dat heet de meerderheidsregel. De app laat alleen de zetten toe die mogen.","Can you capture in more than one way? Then you must choose the way that captures the most pieces. This is called the majority rule. The app only allows the moves that are permitted.","Können Sie auf mehrere Arten schlagen? Dann müssen Sie die Art wählen, mit der Sie die meisten Steine schlagen. Das heißt Mehrheitsregel. Die App lässt nur erlaubte Züge zu.","Vous pouvez prendre de plusieurs façons ? Vous devez alors choisir celle qui prend le plus de pions. C’est la règle de la prise majoritaire. L’application n’autorise que les coups permis."],
["Leren dammen","Learn draughts","Dame lernen","Apprendre les dames"],
["Leren schaken","Learn chess","Schach lernen","Apprendre les échecs"],
["Les: pak niet zomaar een groot stuk zonder te kijken wat de ander daarna kan doen.","Lesson: don’t just grab a big piece without checking what the other player can do next.","Lehre: Schnappen Sie sich nicht einfach eine große Figur, ohne zu schauen, was der Gegner danach tun kann.","Leçon : ne prenez pas une grosse pièce sans regarder ce que l’adversaire peut faire ensuite."],
["Les: zet in het begin nooit zomaar de f- en g-pion voor uw koning naar voren.","Lesson: never just push the f- and g-pawns in front of your king at the start.","Lehre: Ziehen Sie am Anfang nie einfach den f- und g-Bauern vor Ihrem König nach vorne.","Leçon : n’avancez jamais sans raison les pions f et g devant votre roi au début."],
["Loop met de koning naar de sterretjes, steeds één vakje.","Walk the king to the stars, one square at a time.","Laufen Sie mit dem König zu den Sternchen, immer ein Feld.","Amenez le roi vers les étoiles, une case à la fois."],
["Légal speelde deze partij rond 1750 in Café de la Régence in Parijs, het beroemdste schaakcafé van die tijd. Ook Napoleon kwam daar schaken.","Légal played this game around 1750 at the Café de la Régence in Paris, the most famous chess café of the time. Napoleon came to play chess there too.","Légal spielte diese Partie um 1750 im Café de la Régence in Paris, dem berühmtesten Schachcafé jener Zeit. Auch Napoleon kam dort zum Schachspielen.","Légal joua cette partie vers 1750 au Café de la Régence à Paris, le café d’échecs le plus célèbre de l’époque. Napoléon y venait aussi jouer."],
["Met deze zet won Parijs in 1834 de briefwedstrijd tegen Londen. Zo kreeg de opening de naam ‘Frans’.","With this move Paris won the correspondence match against London in 1834. That is how the opening got the name ‘French’.","Mit diesem Zug gewann Paris 1834 den Fernwettkampf gegen London. So bekam die Eröffnung den Namen ‚Französisch‘.","Avec ce coup, Paris remporta en 1834 le match par correspondance contre Londres. C’est ainsi que l’ouverture fut appelée « française »."],
["Met dit stuk kan nu geen zet. Kies een ander stuk.","This piece cannot move right now. Choose another piece.","Mit dieser Figur geht gerade kein Zug. Wählen Sie eine andere Figur.","Cette pièce ne peut pas jouer pour l’instant. Choisissez-en une autre."],
["Met twee torens duwt u de koning stap voor stap naar de rand, als een ladder. De ene toren houdt een rij dicht, de andere geeft schaak op de volgende rij.","With two rooks you push the king step by step to the edge, like a ladder. One rook keeps a rank closed, the other gives check on the next rank.","Mit zwei Türmen schieben Sie den König Schritt für Schritt an den Rand, wie eine Treppe. Ein Turm hält eine Reihe geschlossen, der andere bietet auf der nächsten Reihe Schach.","Avec deux tours, vous repoussez le roi pas à pas vers le bord, comme une échelle. Une tour bloque une rangée, l’autre fait échec sur la rangée suivante."],
["Met zwart: een heel degelijke verdediging. Net als bij de Franse speelt u d5, maar uw loper komt makkelijker naar buiten.","With Black: a very solid defence. As in the French you play d5, but your bishop comes out more easily.","Mit Schwarz: eine sehr solide Verteidigung. Wie in der Französischen spielen Sie d5, aber Ihr Läufer kommt leichter heraus.","Avec les noirs : une défense très solide. Comme dans la française, vous jouez d5, mais votre fou sort plus facilement."],
["Met zwart: een stevige verdediging. U zet eerst een kleine stap en valt daarna het midden van wit aan.","With Black: a solid defence. You first take a small step and then attack White’s centre.","Mit Schwarz: eine solide Verteidigung. Sie machen erst einen kleinen Schritt und greifen dann das weiße Zentrum an.","Avec les noirs : une défense solide. Vous faites d’abord un petit pas, puis vous attaquez le centre blanc."],
["Mooi!","Nice!","Schön!","Joli !"],
["Na deze zet kan de tegenstander het mat niet meer tegenhouden.","After this move the opponent can no longer prevent mate.","Nach diesem Zug kann der Gegner das Matt nicht mehr verhindern.","Après ce coup, l’adversaire ne peut plus empêcher le mat."],
["Na deze zet kan de tegenstander niet alles meer redden: u wint materiaal.","After this move the opponent cannot save everything: you win material.","Nach diesem Zug kann der Gegner nicht mehr alles retten: Sie gewinnen Material.","Après ce coup, l’adversaire ne peut pas tout sauver : vous gagnez du matériel."],
["Na een sprong mag u meteen doorslaan. Sla beide zwarte schijven in één beurt.","After a jump you may capture again straight away. Capture both black pieces in one turn.","Nach einem Sprung dürfen Sie sofort weiterschlagen. Schlagen Sie beide schwarzen Steine in einem Zug.","Après un saut, vous pouvez reprendre aussitôt. Prenez les deux pions noirs en un seul tour."],
["Naar dammen","To draughts","Zum Damespiel","Vers les dames"],
["Naar het einde","To the end","Zum Ende","Vers la fin"],
["Naar het menu","To the menu","Zum Menü","Vers le menu"],
["Naar mijn volgende fout","To my next mistake","Zu meinem nächsten Fehler","Vers ma prochaine erreur"],
["Naar schaken","To chess","Zum Schach","Vers les échecs"],
["Nederland is een van de sterkste damlanden ter wereld en heeft al veel wereldkampioenen gehad.","The Netherlands is one of the strongest draughts countries in the world and has had many world champions.","Die Niederlande sind eines der stärksten Dame-Länder der Welt und hatten schon viele Weltmeister.","Les Pays-Bas sont l’un des pays les plus forts au monde aux dames et ont eu de nombreux champions du monde."],
["Nog een fout! Nu ligt de witte koning helemaal open.","Another mistake! Now the white king is completely exposed.","Noch ein Fehler! Jetzt liegt der weiße König völlig offen.","Encore une erreur ! Le roi blanc est maintenant complètement à découvert."],
["Nog een keer spelen","Play again","Noch einmal spielen","Rejouer"],
["Nog een slag, nu met drie schijven als beloning.","Another shot, now with three pieces as a reward.","Noch ein Schlag, jetzt mit drei Steinen als Belohnung.","Encore un coup, cette fois avec trois pions en récompense."],
["Nog meer druk op e4.","Even more pressure on e4.","Noch mehr Druck auf e4.","Encore plus de pression sur e4."],
["Nog één rij te gaan.","One more rank to go.","Noch eine Reihe.","Plus qu’une rangée."],
["Nu de truc: sla met uw paard de pion op e5, ook al kan zwart dan uw dame slaan!","Now the trick: take the pawn on e5 with your knight, even though Black can then take your queen!","Jetzt der Trick: Schlagen Sie mit Ihrem Springer den Bauern auf e5, auch wenn Schwarz dann Ihre Dame schlagen kann!","Maintenant l’astuce : prenez le pion e5 avec votre cavalier, même si les noirs peuvent alors prendre votre dame !"],
["Nu dekt de toren uw pion op e4. Alles staat klaar voor het middenspel.","Now the rook protects your pawn on e4. Everything is ready for the middlegame.","Jetzt deckt der Turm Ihren Bauern auf e4. Alles ist bereit für das Mittelspiel.","La tour protège maintenant votre pion e4. Tout est prêt pour le milieu de partie."],
["Nu kan de koning niet meer naar rij 5 of lager.","Now the king can no longer go to rank 5 or lower.","Jetzt kann der König nicht mehr auf Reihe 5 oder tiefer.","Le roi ne peut plus aller sur la rangée 5 ou plus bas."],
["Nu kan ook uw andere loper naar buiten.","Now your other bishop can come out too.","Jetzt kann auch Ihr anderer Läufer heraus.","Votre autre fou peut maintenant sortir aussi."],
["Nu kan uw loper van c8 straks naar buiten.","Now your bishop on c8 can come out later.","Jetzt kann Ihr Läufer von c8 gleich heraus.","Votre fou c8 pourra bientôt sortir."],
["Nu kunt u ook bijna rokeren. Mooi opgebouwd!","Now you can almost castle too. Nicely built up!","Jetzt können Sie auch fast rochieren. Schön aufgebaut!","Vous pouvez presque roquer aussi. Joliment construit !"],
["Nu met het paard: zet het weg zodat de toren schaak geeft, en val tegelijk de dame aan.","Now with the knight: move it away so the rook gives check, and attack the queen at the same time.","Jetzt mit dem Springer: Ziehen Sie ihn weg, damit der Turm Schach bietet, und greifen Sie gleichzeitig die Dame an.","Maintenant avec le cavalier : écartez-le pour que la tour fasse échec, et attaquez la dame en même temps."],
["Nu speelt u met zwart. De Siciliaanse is de populairste verdediging als wit met e4 begint. U kiest een strijdlustig spel in plaats van alles na te doen.","Now you play Black. The Sicilian is the most popular defence when White starts with e4. You choose a fighting game instead of copying everything.","Jetzt spielen Sie Schwarz. Die Sizilianische ist die beliebteste Verteidigung, wenn Weiß mit e4 beginnt. Sie wählen ein kämpferisches Spiel, statt alles nachzumachen.","Vous jouez maintenant les noirs. La sicilienne est la défense la plus populaire quand les blancs commencent par e4. Vous choisissez un jeu combatif plutôt que de tout imiter."],
["Nu staan uw pionnen als een muur: c3, d4 en e3.","Now your pawns stand like a wall: c3, d4 and e3.","Jetzt stehen Ihre Bauern wie eine Mauer: c3, d4 und e3.","Vos pions forment maintenant un mur : c3, d4 et e3."],
["Nu staat het paard op f6 vast: gaat het weg, dan kunt u de dame op d8 slaan. Dat heet een penning.","Now the knight on f6 is stuck: if it moves, you can take the queen on d8. That is called a pin.","Jetzt steht der Springer auf f6 fest: Zieht er weg, können Sie die Dame auf d8 schlagen. Das nennt man Fesselung.","Le cavalier f6 est maintenant bloqué : s’il bouge, vous pouvez prendre la dame en d8. C’est un clouage."],
["Nu u:","Now you:","Jetzt Sie:","À vous :"],
["Nu valt u de pion op e4 aan. Uw pion op d5 is gedekt door de pion op e6.","Now you are attacking the pawn on e4. Your pawn on d5 is protected by the pawn on e6.","Jetzt greifen Sie den Bauern auf e4 an. Ihr Bauer auf d5 ist durch den Bauern auf e6 gedeckt.","Vous attaquez maintenant le pion e4. Votre pion d5 est protégé par le pion e6."],
["Nu valt u e4 aan, en de pion op c6 dekt d5.","Now you are attacking e4, and the pawn on c6 protects d5.","Jetzt greifen Sie e4 an, und der Bauer auf c6 deckt d5.","Vous attaquez maintenant e4, et le pion c6 protège d5."],
["Onnauwkeurig","Inaccuracy","Ungenau","Imprécision"],
["Ook een pion kan een vork maken. Val twee stukken tegelijk aan.","A pawn can make a fork too. Attack two pieces at once.","Auch ein Bauer kann eine Gabel machen. Greifen Sie zwei Figuren gleichzeitig an.","Un pion aussi peut faire une fourchette. Attaquez deux pièces à la fois."],
["Op het toernooi in Londen van 1922 speelde de latere wereldkampioen Capablanca het ook. Hij won dat toernooi.","At the 1922 London tournament, the later world champion Capablanca played it too. He won that tournament.","Beim Turnier in London 1922 spielte es auch der spätere Weltmeister Capablanca. Er gewann das Turnier.","Au tournoi de Londres en 1922, le futur champion du monde Capablanca le joua aussi. Il remporta le tournoi."],
["Opdracht {0} van {1}","Task {0} of {1}","Aufgabe {0} von {1}","Exercice {0} sur {1}"],
["Openingen leren","Learning openings","Eröffnungen lernen","Apprendre les ouvertures"],
["Opgelost! Morgen staat er een nieuwe puzzel klaar.","Solved! A new puzzle will be ready tomorrow.","Gelöst! Morgen wartet ein neues Rätsel.","Résolu ! Un nouveau problème vous attend demain."],
["Opnieuw","Again","Noch einmal","Recommencer"],
["Pakt zwart de dame, dan volgt er mat.","If Black takes the queen, mate follows.","Nimmt Schwarz die Dame, folgt Matt.","Si les noirs prennent la dame, le mat suit."],
["Partij terugkijken","Review the game","Partie nachspielen","Revoir la partie"],
["Pas op voor pat!","Watch out for stalemate!","Vorsicht vor Patt!","Attention au pat !"],
["Pas op! Dame én loper mikken nu op f7. Wit dreigt mat: dame slaat f7.","Careful! Queen and bishop are both aiming at f7. White threatens mate: queen takes f7.","Vorsicht! Dame und Läufer zielen jetzt beide auf f7. Weiß droht Matt: Dame schlägt f7.","Attention ! La dame et le fou visent tous deux f7. Les blancs menacent de mat : la dame prend f7."],
["Pat is als de ander géén schaak staat, maar ook geen enkele zet meer kan doen. Dan is het gelijkspel, ook al staat u ver voor! Geef dus altijd ruimte, of geef mat.","Stalemate is when the other player is not in check but cannot make a single move either. Then it is a draw, even if you are far ahead! So always leave room, or give mate.","Patt ist, wenn der Gegner nicht im Schach steht, aber auch keinen einzigen Zug mehr machen kann. Dann ist es unentschieden, auch wenn Sie weit vorne liegen! Lassen Sie also immer Platz, oder setzen Sie matt.","Il y a pat quand l’adversaire n’est pas en échec mais ne peut plus jouer aucun coup. C’est alors match nul, même si vous avez une grande avance ! Laissez donc toujours de la place, ou faites mat."],
["Pat! De koning staat niet schaak, maar kan ook nergens heen. Dat is gelijkspel. Zoek een zet die wél schaak geeft.","Stalemate! The king is not in check, but cannot go anywhere either. That is a draw. Find a move that does give check.","Patt! Der König steht nicht im Schach, kann aber auch nirgends hin. Das ist unentschieden. Suchen Sie einen Zug, der Schach bietet.","Pat ! Le roi n’est pas en échec, mais ne peut aller nulle part. C’est match nul. Cherchez un coup qui donne échec."],
["Pin de zwarte dame vast voor haar koning met uw toren.","Pin the black queen to her king with your rook.","Fesseln Sie die schwarze Dame mit Ihrem Turm an ihren König.","Clouez la dame noire devant son roi avec votre tour."],
["Prachtig! Eén schijf gegeven, drie teruggepakt.","Wonderful! One piece given, three taken back.","Wunderbar! Einen Stein gegeben, drei zurückgeholt.","Magnifique ! Un pion donné, trois repris."],
["Precies de zet die de computer ook zou kiezen.","Exactly the move the computer would choose too.","Genau der Zug, den auch der Computer wählen würde.","Exactement le coup que l’ordinateur aurait choisi."],
["Precies deze zet beschreef Ruy López in 1561. Ruim 450 jaar later wordt hij nog op elk groot toernooi gespeeld.","Ruy López described exactly this move in 1561. More than 450 years later it is still played at every big tournament.","Genau diesen Zug beschrieb Ruy López 1561. Über 450 Jahre später wird er noch auf jedem großen Turnier gespielt.","Ruy López décrivit exactement ce coup en 1561. Plus de 450 ans plus tard, il est toujours joué dans chaque grand tournoi."],
["Precies goed!","Exactly right!","Genau richtig!","Parfait !"],
["Precies goed.","Exactly right.","Genau richtig.","Parfait."],
["Prima!","Excellent!","Prima!","Excellent !"],
["Puzzel van de dag","Puzzle of the day","Rätsel des Tages","Problème du jour"],
["Regel 1: schuif een schijf naar het midden van het bord.","Rule 1: move a piece towards the middle of the board.","Regel 1: Ziehen Sie einen Stein zur Mitte des Brettes.","Règle 1 : avancez un pion vers le centre du damier."],
["Regel 1: zet een pion naar het midden.","Rule 1: move a pawn to the centre.","Regel 1: Ziehen Sie einen Bauern ins Zentrum.","Règle 1 : avancez un pion au centre."],
["Regel 2: breng een paard in het spel, richting het midden.","Rule 2: bring a knight into play, towards the centre.","Regel 2: Bringen Sie einen Springer ins Spiel, Richtung Zentrum.","Règle 2 : sortez un cavalier, vers le centre."],
["Regel 2: uw schijf op 28 staat alleen. Zet er een schijf achter, zodat hij gedekt is.","Rule 2: your piece on 28 is on its own. Put a piece behind it, so it is protected.","Regel 2: Ihr Stein auf 28 steht allein. Stellen Sie einen Stein dahinter, damit er gedeckt ist.","Règle 2 : votre pion en 28 est isolé. Placez un pion derrière lui pour le protéger."],
["Regel 3: breng uw koning in veiligheid. Rokeer!","Rule 3: get your king to safety. Castle!","Regel 3: Bringen Sie Ihren König in Sicherheit. Rochieren Sie!","Règle 3 : mettez votre roi à l’abri. Roquez !"],
["Rokeer naar de korte kant (rechts).","Castle on the short side (right).","Rochieren Sie kurz (nach rechts).","Roquez du petit côté (à droite)."],
["Rokeer nu al naar de korte kant.","Castle on the short side now.","Rochieren Sie jetzt schon kurz.","Roquez dès maintenant du petit côté."],
["Rokeer nu naar de korte kant: klik op de koning en dan twee vakjes naar rechts.","Castle on the short side now: click the king and then two squares to the right.","Rochieren Sie jetzt kurz: Klicken Sie auf den König und dann zwei Felder nach rechts.","Roquez maintenant du petit côté : cliquez sur le roi puis deux cases à droite."],
["Rokeer nu naar de lange kant (links).","Now castle on the long side (left).","Rochieren Sie jetzt lang (nach links).","Roquez maintenant du grand côté (à gauche)."],
["Rokeren","Castling","Rochade","Le roque"],
["Rokeren is de jongste regel van het schaakspel. In de middeleeuwen bestond het nog niet: de koning mocht hooguit één keer een sprongetje maken. In Italië golden tot rond 1880 nog andere rokeerregels dan in de rest van Europa.","Castling is the youngest rule in chess. In the Middle Ages it did not exist yet: the king could at most make a little jump once. In Italy different castling rules applied until around 1880 than in the rest of Europe.","Die Rochade ist die jüngste Regel im Schach. Im Mittelalter gab es sie noch nicht: Der König durfte höchstens einmal einen kleinen Sprung machen. In Italien galten bis etwa 1880 andere Rochaderegeln als im übrigen Europa.","Le roque est la règle la plus récente des échecs. Au Moyen Âge, il n’existait pas : le roi pouvait au plus faire un petit saut une fois. En Italie, des règles de roque différentes s’appliquaient jusque vers 1880."],
["Rokeren is een speciale zet: de koning gaat twee vakjes opzij en de toren springt over hem heen. Zo staat de koning veilig in de hoek. Klik op de koning en dan twee vakjes opzij.","Castling is a special move: the king moves two squares to the side and the rook jumps over him. That way the king is safe in the corner. Click the king and then two squares to the side.","Die Rochade ist ein besonderer Zug: Der König geht zwei Felder zur Seite, und der Turm springt über ihn hinweg. So steht der König sicher in der Ecke. Klicken Sie auf den König und dann zwei Felder zur Seite.","Le roque est un coup spécial : le roi se déplace de deux cases sur le côté et la tour saute par-dessus lui. Le roi est ainsi à l’abri dans le coin. Cliquez sur le roi puis deux cases sur le côté."],
["Rustig en stevig: e4 is gedekt en uw andere loper kan straks ook naar buiten.","Calm and solid: e4 is protected and your other bishop can come out soon too.","Ruhig und solide: e4 ist gedeckt, und Ihr anderer Läufer kann gleich auch heraus.","Calme et solide : e4 est protégé et votre autre fou pourra bientôt sortir."],
["Schaak: uw koning redden","Check: saving your king","Schach: Ihren König retten","Échec : sauver votre roi"],
["Schaakmat betekent: de koning staat schaak en kan nergens meer heen. Dan is het spel afgelopen. Zoek telkens de zet die meteen mat is.","Checkmate means: the king is in check and cannot go anywhere. Then the game is over. Each time, find the move that is mate straight away.","Schachmatt heißt: Der König steht im Schach und kann nirgends mehr hin. Dann ist das Spiel vorbei. Suchen Sie jedes Mal den Zug, der sofort matt ist.","Échec et mat signifie : le roi est en échec et ne peut plus bouger. La partie est alors terminée. Cherchez à chaque fois le coup qui fait mat immédiatement."],
["Schaakmat in één zet","Checkmate in one move","Schachmatt in einem Zug","Mat en un coup"],
["Schaakmat!","Checkmate!","Schachmatt!","Échec et mat !"],
["Schaakmat! De koning kan nergens heen en niets kan ertussen.","Checkmate! The king cannot go anywhere and nothing can get in between.","Schachmatt! Der König kann nirgends hin, und nichts kann dazwischen.","Échec et mat ! Le roi ne peut aller nulle part et rien ne peut s’interposer."],
["Schaakmat! De koning kan nergens meer heen.","Checkmate! The king cannot go anywhere any more.","Schachmatt! Der König kann nirgends mehr hin.","Échec et mat ! Le roi ne peut plus bouger."],
["Schaakmat! Rij 7 is dicht door de ene toren, rij 8 door de andere.","Checkmate! Rank 7 is closed by one rook, rank 8 by the other.","Schachmatt! Reihe 7 ist durch den einen Turm zu, Reihe 8 durch den anderen.","Échec et mat ! La rangée 7 est bloquée par une tour, la rangée 8 par l’autre."],
["Schaakmat, zonder dame! Drie lichte stukken werken samen.","Checkmate, without a queen! Three minor pieces work together.","Schachmatt, ohne Dame! Drei Leichtfiguren arbeiten zusammen.","Échec et mat, sans dame ! Trois pièces mineures travaillent ensemble."],
["Schuif de schijf naar de bovenste rij en haal een dam.","Move the piece to the top row and get a king.","Ziehen Sie den Stein auf die oberste Reihe und holen Sie eine Dame.","Avancez le pion jusqu’à la rangée du haut pour faire une dame."],
["Schuif de schijf naar het sterretje.","Move the piece to the star.","Ziehen Sie den Stein zum Sternchen.","Avancez le pion jusqu’à l’étoile."],
["Schuif de schijf van 31 naar 27. Ja, die kan geslagen worden!","Move the piece from 31 to 27. Yes, it can be captured!","Ziehen Sie den Stein von 31 nach 27. Ja, er kann geschlagen werden!","Jouez le pion de 31 à 27. Oui, il peut être pris !"],
["Schuif de schijf van 33 naar 29.","Move the piece from 33 to 29.","Ziehen Sie den Stein von 33 nach 29.","Jouez le pion de 33 à 29."],
["Sla de pion op d4.","Take the pawn on d4.","Schlagen Sie den Bauern auf d4.","Prenez le pion d4."],
["Sla de pion op e4.","Take the pawn on e4.","Schlagen Sie den Bauern auf e4.","Prenez le pion e4."],
["Sla de toren die uw koning aanvalt.","Take the rook that is attacking your king.","Schlagen Sie den Turm, der Ihren König angreift.","Prenez la tour qui attaque votre roi."],
["Sla de zwarte pion. Een pion slaat schuin vooruit.","Take the black pawn. A pawn captures diagonally forward.","Schlagen Sie den schwarzen Bauern. Ein Bauer schlägt schräg nach vorne.","Prenez le pion noir. Un pion prend en diagonale vers l’avant."],
["Sla het stuk dat uw koning aanvalt.","Take the piece that is attacking your king.","Schlagen Sie die Figur, die Ihren König angreift.","Prenez la pièce qui attaque votre roi."],
["Sla nu de dame!","Now take the queen!","Schlagen Sie jetzt die Dame!","Prenez maintenant la dame !"],
["Sla nu terug met de schijf van 37: twee schijven in één keer!","Now take back with the piece on 37: two pieces in one go!","Schlagen Sie jetzt mit dem Stein von 37 zurück: zwei Steine auf einmal!","Reprenez maintenant avec le pion de 37 : deux pions d’un coup !"],
["Sla op f7 met de loper: schaak!","Take on f7 with the bishop: check!","Schlagen Sie mit dem Läufer auf f7: Schach!","Prenez en f7 avec le fou : échec !"],
["Sla schuin naar het vakje áchter de zwarte pion.","Capture diagonally to the square behind the black pawn.","Schlagen Sie schräg auf das Feld hinter dem schwarzen Bauern.","Prenez en diagonale vers la case derrière le pion noir."],
["Sla terug met de schijf van 39, zo ver als het gaat!","Take back with the piece on 39, as far as it goes!","Schlagen Sie mit dem Stein von 39 zurück, so weit es geht!","Reprenez avec le pion de 39, aussi loin que possible !"],
["Sla zoveel mogelijk","Capture as many as possible","So viel wie möglich schlagen","Prendre le plus possible"],
["Slaan is verplicht","Capturing is compulsory","Schlagen ist Pflicht","La prise est obligatoire"],
["Slaan is verplicht. Kies een schijf met een rode rand: die kan slaan.","Capturing is compulsory. Choose a piece with a red border: it can capture.","Schlagen ist Pflicht. Wählen Sie einen Stein mit rotem Rand: Der kann schlagen.","La prise est obligatoire. Choisissez un pion entouré de rouge : il peut prendre."],
["Slaan mag ook achteruit. Sla de schijf die achter u staat.","Capturing backwards is allowed too. Take the piece behind you.","Schlagen darf man auch rückwärts. Schlagen Sie den Stein hinter Ihnen.","On peut aussi prendre en arrière. Prenez le pion derrière vous."],
["Slaan: wat staat er vrij?","Capturing: what is unprotected?","Schlagen: Was steht frei?","Prendre : qu’est-ce qui est en prise ?"],
["Slim spelen","Playing smart","Klug spielen","Jouer malin"],
["Slimme trucs","Clever tricks","Schlaue Tricks","Astuces"],
["Speel mee","Play along","Mitspielen","Jouer avec"],
["Speel mee met wit","Play along as White","Mit Weiß mitspielen","Jouer avec les blancs"],
["Speel mee met zwart","Play along as Black","Mit Schwarz mitspielen","Jouer avec les noirs"],
["Spelen","Playing","Spielen","Jouer"],
["Spring met het paard naar het sterretje.","Jump to the star with the knight.","Springen Sie mit dem Springer zum Sternchen.","Sautez sur l’étoile avec le cavalier."],
["Spring over de zwarte schijf heen en sla hem.","Jump over the black piece and capture it.","Springen Sie über den schwarzen Stein und schlagen Sie ihn.","Sautez par-dessus le pion noir et prenez-le."],
["Staat uw koning aangevallen, dan heet dat ‘schaak’. U moet er meteen iets aan doen. Dat kan op drie manieren: weglopen, er iets tussen zetten, of de aanvaller slaan.","If your king is attacked, that is called ‘check’. You must do something about it at once. There are three ways: walk away, put something in between, or capture the attacker.","Wird Ihr König angegriffen, heißt das ‚Schach‘. Sie müssen sofort etwas dagegen tun. Das geht auf drei Arten: weglaufen, etwas dazwischenstellen oder den Angreifer schlagen.","Si votre roi est attaqué, on dit qu’il est « en échec ». Vous devez réagir aussitôt. Il y a trois façons : s’enfuir, interposer une pièce, ou prendre l’attaquant."],
["Stop met voorlezen","Stop reading aloud","Vorlesen beenden","Arrêter la lecture"],
["Terug naar de lessen","Back to the lessons","Zurück zu den Lektionen","Retour aux leçons"],
["Tot ongeveer 1475 was de dame juist een zwak stuk: een raadsheer die maar één vakje schuin mocht. In Spanje werd ze toen ineens het sterkste stuk. Het spel werd daardoor veel sneller en spannender, en zo spelen we het nog steeds.","Until about 1475 the queen was actually a weak piece: an adviser who could only move one square diagonally. In Spain she then suddenly became the strongest piece. The game became much faster and more exciting, and that is how we still play it.","Bis etwa 1475 war die Dame sogar eine schwache Figur: ein Ratgeber, der nur ein Feld schräg ziehen durfte. In Spanien wurde sie dann plötzlich die stärkste Figur. Das Spiel wurde dadurch viel schneller und spannender, und so spielen wir es bis heute.","Jusque vers 1475, la dame était au contraire une pièce faible : un conseiller qui ne pouvait avancer que d’une case en diagonale. En Espagne, elle devint soudain la pièce la plus forte. Le jeu devint bien plus rapide et palpitant, et c’est ainsi que nous le jouons encore."],
["Trek de loper terug naar a4.","Retreat the bishop to a4.","Ziehen Sie den Läufer nach a4 zurück.","Reculez le fou en a4."],
["Twee gouden regels: speel naar het midden van het bord, en houd uw schijven bij elkaar. Een schijf die alleen staat, wordt snel geslagen.","Two golden rules: play towards the middle of the board, and keep your pieces together. A piece on its own is quickly captured.","Zwei goldene Regeln: Spielen Sie zur Mitte des Brettes, und halten Sie Ihre Steine zusammen. Ein Stein, der allein steht, wird schnell geschlagen.","Deux règles d’or : jouez vers le centre du damier, et gardez vos pions groupés. Un pion isolé est vite pris."],
["Twee stukken kunt u slaan, maar één is gedekt door de koning. Sla het juiste stuk.","You can take two pieces, but one is protected by the king. Take the right piece.","Sie können zwei Figuren schlagen, aber eine ist vom König gedeckt. Schlagen Sie die richtige.","Vous pouvez prendre deux pièces, mais l’une est protégée par le roi. Prenez la bonne."],
["Twee zetten: sneller kan een partij niet eindigen.","Two moves: a game cannot end faster than that.","Zwei Züge: Schneller kann eine Partie nicht enden.","Deux coups : une partie ne peut pas finir plus vite."],
["U gaf er één weg en sloeg er twee terug.","You gave one away and took two back.","Sie haben einen hergegeben und zwei zurückgeschlagen.","Vous en avez donné un et repris deux."],
["U heeft alle lessen gedaan. Knap! Tijd voor een echte partij.","You have done all the lessons. Well done! Time for a real game.","Sie haben alle Lektionen gemacht. Toll! Zeit für eine echte Partie.","Vous avez fait toutes les leçons. Bravo ! Place à une vraie partie."],
["U kunt op twee manieren slaan. Kies de slag met de meeste schijven.","You can capture in two ways. Choose the capture with the most pieces.","Sie können auf zwei Arten schlagen. Wählen Sie den Schlag mit den meisten Steinen.","Vous pouvez prendre de deux façons. Choisissez la prise avec le plus de pions."],
["U ruilt een pion. Zo ontstaat er ruimte voor uw stukken.","You exchange a pawn. That creates room for your pieces.","Sie tauschen einen Bauern. So entsteht Platz für Ihre Figuren.","Vous échangez un pion. Cela libère de l’espace pour vos pièces."],
["U ruilt uw c-pion tegen een middenpion van wit. Zo krijgt u straks meer pionnen in het midden.","You exchange your c-pawn for a white centre pawn. That way you will soon have more pawns in the centre.","Sie tauschen Ihren c-Bauern gegen einen weißen Zentrumsbauern. So haben Sie bald mehr Bauern im Zentrum.","Vous échangez votre pion c contre un pion central blanc. Vous aurez ainsi bientôt plus de pions au centre."],
["U slaat door over een schijf van de ander heen te springen, naar het lege veld erachter. Slaan is verplicht: als het kan, móet u het doen. Slaan mag ook achteruit.","You capture by jumping over one of the other player’s pieces, onto the empty square behind it. Capturing is compulsory: if you can, you must. Capturing backwards is allowed too.","Sie schlagen, indem Sie über einen Stein des Gegners auf das leere Feld dahinter springen. Schlagen ist Pflicht: Wenn es geht, müssen Sie es tun. Schlagen darf man auch rückwärts.","On prend en sautant par-dessus un pion adverse, vers la case vide derrière lui. La prise est obligatoire : si c’est possible, vous devez le faire. On peut aussi prendre en arrière."],
["U slaat een dame, en de tegenstander kan niet goed terugslaan.","You take a queen, and the opponent cannot take back properly.","Sie schlagen eine Dame, und der Gegner kann nicht richtig zurückschlagen.","Vous prenez une dame, et l’adversaire ne peut pas bien reprendre."],
["U slaat een paard, en de tegenstander kan niet goed terugslaan.","You take a knight, and the opponent cannot take back properly.","Sie schlagen einen Springer, und der Gegner kann nicht richtig zurückschlagen.","Vous prenez un cavalier, et l’adversaire ne peut pas bien reprendre."],
["U slaat een pion, en de tegenstander kan niet goed terugslaan.","You take a pawn, and the opponent cannot take back properly.","Sie schlagen einen Bauern, und der Gegner kann nicht richtig zurückschlagen.","Vous prenez un pion, et l’adversaire ne peut pas bien reprendre."],
["U slaat een toren, en de tegenstander kan niet goed terugslaan.","You take a rook, and the opponent cannot take back properly.","Sie schlagen einen Turm, und der Gegner kann nicht richtig zurückschlagen.","Vous prenez une tour, et l’adversaire ne peut pas bien reprendre."],
["U speelt met wit","You play White","Sie spielen Weiß","Vous jouez les blancs"],
["U speelt met wit. De computer speelt zwart en legt uit wat hij doet.","You play White. The computer plays Black and explains what it is doing.","Sie spielen Weiß. Der Computer spielt Schwarz und erklärt, was er tut.","Vous jouez les blancs. L’ordinateur joue les noirs et explique ce qu’il fait."],
["U speelt met wit. De computer speelt zwart.","You play White. The computer plays Black.","Sie spielen Weiß. Der Computer spielt Schwarz.","Vous jouez les blancs. L’ordinateur joue les noirs."],
["U speelt met wit. Zwart gaat zich vergissen...","You play White. Black is going to make a mistake...","Sie spielen Weiß. Schwarz wird sich vertun...","Vous jouez les blancs. Les noirs vont se tromper..."],
["U speelt met zwart","You play Black","Sie spielen Schwarz","Vous jouez les noirs"],
["U speelt met zwart. De computer speelt wit en begint.","You play Black. The computer plays White and starts.","Sie spielen Schwarz. Der Computer spielt Weiß und beginnt.","Vous jouez les noirs. L’ordinateur joue les blancs et commence."],
["U speelt met zwart. Kijk wat wit doet...","You play Black. Watch what White does...","Sie spielen Schwarz. Schauen Sie, was Weiß macht...","Vous jouez les noirs. Regardez ce que font les blancs..."],
["U speelt met zwart. Wit gaat proberen u snel mat te zetten.","You play Black. White is going to try to mate you quickly.","Sie spielen Schwarz. Weiß wird versuchen, Sie schnell matt zu setzen.","Vous jouez les noirs. Les blancs vont essayer de vous mater rapidement."],
["Uit de geschiedenis","From history","Aus der Geschichte","Un peu d’histoire"],
["Uit de geschiedenis.","From history.","Aus der Geschichte.","Un peu d’histoire."],
["Uitstekend","Excellent","Ausgezeichnet","Excellent"],
["Uw koning helpt mee. Zet mat met de toren.","Your king helps. Give mate with the rook.","Ihr König hilft mit. Setzen Sie mit dem Turm matt.","Votre roi vous aide. Faites mat avec la tour."],
["Uw koning staat schaak door de toren. Loop met de koning weg.","Your king is in check from the rook. Walk away with the king.","Ihr König steht durch den Turm im Schach. Laufen Sie mit dem König weg.","Votre roi est en échec par la tour. Déplacez le roi."],
["Uw koning staat veilig en de toren doet mee.","Your king is safe and the rook joins in.","Ihr König steht sicher, und der Turm macht mit.","Votre roi est à l’abri et la tour entre en jeu."],
["Uw loper staat tussen de toren en de zwarte koning. Zet de loper weg en sla meteen iets groots.","Your bishop is between the rook and the black king. Move the bishop away and take something big straight away.","Ihr Läufer steht zwischen dem Turm und dem schwarzen König. Ziehen Sie den Läufer weg und schlagen Sie sofort etwas Großes.","Votre fou est entre la tour et le roi noir. Écartez le fou et prenez tout de suite quelque chose de gros."],
["Uw pion op e4 lijkt los te staan, maar eerst brengt u de koning in veiligheid. De toren helpt zo meteen.","Your pawn on e4 seems to be hanging, but first you bring your king to safety. The rook will help in a moment.","Ihr Bauer auf e4 scheint ungedeckt zu sein, aber zuerst bringen Sie den König in Sicherheit. Der Turm hilft gleich.","Votre pion e4 semble en prise, mais vous mettez d’abord le roi à l’abri. La tour va bientôt aider."],
["Uw zet","Your move","Ihr Zug","Votre coup"],
["Val de witte pionnen aan met c5.","Attack the white pawns with c5.","Greifen Sie die weißen Bauern mit c5 an.","Attaquez les pions blancs avec c5."],
["Val met het paard de koning en de dame tegelijk aan.","Attack the king and the queen at the same time with the knight.","Greifen Sie mit dem Springer gleichzeitig König und Dame an.","Attaquez le roi et la dame en même temps avec le cavalier."],
["Valstrikken","Traps","Fallen","Pièges"],
["Veel mensen proberen in het begin snel mat te geven met dame en loper op f7. Hier leert u hoe u dat rustig afslaat.","Many people try to give a quick mate at the start with queen and bishop on f7. Here you learn how to calmly fend that off.","Viele versuchen am Anfang, mit Dame und Läufer auf f7 schnell matt zu setzen. Hier lernen Sie, wie Sie das in Ruhe abwehren.","Beaucoup essaient au début de faire vite mat avec la dame et le fou sur f7. Ici, vous apprenez à le repousser calmement."],
["Volgende les","Next lesson","Nächste Lektion","Leçon suivante"],
["Volgende opdracht","Next task","Nächste Aufgabe","Exercice suivant"],
["Volgende zet","Next move","Nächster Zug","Coup suivant"],
["Vorige zet","Previous move","Voriger Zug","Coup précédent"],
["Vroeger was het gebruikelijk om hardop ‘schaak!’ te zeggen. Dat hoeft al lang niet meer, maar veel mensen doen het thuis nog steeds.","In the past it was customary to say ‘check!’ out loud. That has not been necessary for a long time, but many people still do it at home.","Früher war es üblich, laut ‚Schach!‘ zu sagen. Das muss man schon lange nicht mehr, aber viele machen es zu Hause noch immer.","Autrefois, il était d’usage de dire « échec ! » à voix haute. Ce n’est plus obligatoire depuis longtemps, mais beaucoup le font encore à la maison."],
["Weer zet mat in één. Dame naar g6 lijkt mooi, maar is pat. Wat dan wel?","Again mate in one. Queen to g6 looks nice, but is stalemate. What then?","Wieder Matt in einem Zug. Dame nach g6 sieht schön aus, ist aber Patt. Was dann?","Encore un mat en un coup. Dame en g6 semble joli, mais c’est pat. Que jouer alors ?"],
["Welk zwart stuk kunt u slaan zonder dat het terug kan?","Which black piece can you take without it being taken back?","Welche schwarze Figur können Sie schlagen, ohne dass zurückgeschlagen wird?","Quelle pièce noire pouvez-vous prendre sans qu’elle soit reprise ?"],
["Wist u dat?","Did you know?","Wussten Sie schon?","Le saviez-vous ?"],
["Wit","White","Weiß","Blancs"],
["Wit aan zet. Er is één zet die duidelijk materiaal wint. Welke?","White to move. There is one move that clearly wins material. Which one?","Weiß am Zug. Es gibt einen Zug, der deutlich Material gewinnt. Welchen?","Les blancs jouent. Un coup gagne nettement du matériel. Lequel ?"],
["Wit aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?","White to move. You can give mate in two moves. What is the first move?","Weiß am Zug. Sie können in zwei Zügen matt setzen. Was ist der erste Zug?","Les blancs jouent. Vous pouvez faire mat en deux coups. Quel est le premier coup ?"],
["Wit aan zet. Zet mat in één zet.","White to move. Give mate in one move.","Weiß am Zug. Setzen Sie in einem Zug matt.","Les blancs jouent. Faites mat en un coup."],
["Wit begint met de koningspion naar e4.","White starts with the king’s pawn to e4.","Weiß beginnt mit dem Königsbauern nach e4.","Les blancs commencent avec le pion roi en e4."],
["Wit begint met e4.","White starts with e4.","Weiß beginnt mit e4.","Les blancs commencent par e4."],
["Wit brengt zijn paard naar f3.","White brings his knight to f3.","Weiß bringt seinen Springer nach f3.","Les blancs développent leur cavalier en f3."],
["Wit dekt e4 met zijn andere paard.","White protects e4 with his other knight.","Weiß deckt e4 mit seinem anderen Springer.","Les blancs protègent e4 avec leur autre cavalier."],
["Wit dekt e4 met zijn paard.","White protects e4 with his knight.","Weiß deckt e4 mit seinem Springer.","Les blancs protègent e4 avec leur cavalier."],
["Wit maakt zijn pion op e5 extra stevig.","White makes his pawn on e5 extra solid.","Weiß macht seinen Bauern auf e5 besonders stabil.","Les blancs consolident leur pion e5."],
["Wit opent het midden met d4.","White opens the centre with d4.","Weiß öffnet das Zentrum mit d4.","Les blancs ouvrent le centre avec d4."],
["Wit schuift zijn pion door en valt uw paard aan.","White pushes his pawn on and attacks your knight.","Weiß schiebt seinen Bauern vor und greift Ihren Springer an.","Les blancs poussent leur pion et attaquent votre cavalier."],
["Wit slaat terug met het paard.","White takes back with the knight.","Weiß schlägt mit dem Springer zurück.","Les blancs reprennent avec le cavalier."],
["Wit zet nog een pion in het midden.","White puts another pawn in the centre.","Weiß stellt noch einen Bauern ins Zentrum.","Les blancs placent un autre pion au centre."],
["Wit zet zijn f-pion vooruit. Niet zo slim: dit maakt de koning zwakker.","White moves his f-pawn forward. Not very clever: this weakens the king.","Weiß zieht seinen f-Bauern vor. Nicht so klug: Das schwächt den König.","Les blancs avancent leur pion f. Pas très malin : cela affaiblit le roi."],
["Wit zet zijn loper op c4. Die mikt op f7!","White puts his bishop on c4. It aims at f7!","Weiß stellt seinen Läufer auf c4. Der zielt auf f7!","Les blancs placent leur fou en c4. Il vise f7 !"],
["Wit zet zijn paard weg en valt uw loper aan.","White moves his knight away and attacks your bishop.","Weiß zieht seinen Springer weg und greift Ihren Läufer an.","Les blancs déplacent leur cavalier et attaquent votre fou."],
["Zet de a-pion naar a6.","Move the a-pawn to a6.","Ziehen Sie den a-Bauern nach a6.","Jouez le pion a en a6."],
["Zet de c-pion naar c4.","Move the c-pawn to c4.","Ziehen Sie den c-Bauern nach c4.","Jouez le pion c en c4."],
["Zet de c-pion één vakje vooruit, naar c3.","Move the c-pawn one square forward, to c3.","Ziehen Sie den c-Bauern ein Feld vor, nach c3.","Avancez le pion c d’une case, en c3."],
["Zet de e-pion één vakje vooruit.","Move the e-pawn one square forward.","Ziehen Sie den e-Bauern ein Feld vor.","Avancez le pion e d’une case."],
["Zet de g-pion naar g6 en jaag de dame weg.","Move the g-pawn to g6 and chase the queen away.","Ziehen Sie den g-Bauern nach g6 und verjagen Sie die Dame.","Jouez le pion g en g6 et chassez la dame."],
["Zet de loper terug naar g6.","Put the bishop back on g6.","Ziehen Sie den Läufer nach g6 zurück.","Replacez le fou en g6."],
["Zet de loper zo neer dat het zwarte paard vastzit voor zijn koning.","Place the bishop so that the black knight is stuck in front of its king.","Stellen Sie den Läufer so, dass der schwarze Springer vor seinem König festsitzt.","Placez le fou de façon à clouer le cavalier noir devant son roi."],
["Zet een ander stuk tussen de toren en de koning.","Put another piece between the rook and the king.","Stellen Sie eine andere Figur zwischen Turm und König.","Placez une autre pièce entre la tour et le roi."],
["Zet het paard op d5. Mat!","Put the knight on d5. Mate!","Stellen Sie den Springer auf d5. Matt!","Placez le cavalier en d5. Mat !"],
["Zet het paard terug naar d7.","Move the knight back to d7.","Ziehen Sie den Springer nach d7 zurück.","Reculez le cavalier en d7."],
["Zet het paard zó dat het de koning én de toren aanvalt.","Place the knight so that it attacks the king and the rook.","Stellen Sie den Springer so, dass er König und Turm angreift.","Placez le cavalier de façon à attaquer le roi et la tour."],
["Zet mat met de dame.","Give mate with the queen.","Setzen Sie mit der Dame matt.","Faites mat avec la dame."],
["Zet mat met de dame. Let op: één verkeerde zet en het is pat.","Give mate with the queen. Careful: one wrong move and it is stalemate.","Setzen Sie mit der Dame matt. Vorsicht: ein falscher Zug, und es ist Patt.","Faites mat avec la dame. Attention : un mauvais coup et c’est pat."],
["Zet nu een stuk tússen de toren en uw koning.","Now put a piece between the rook and your king.","Stellen Sie jetzt eine Figur zwischen den Turm und Ihren König.","Placez maintenant une pièce entre la tour et votre roi."],
["Zet nu uw d-pion naar d5.","Now move your d-pawn to d5.","Ziehen Sie jetzt Ihren d-Bauern nach d5.","Jouez maintenant votre pion d en d5."],
["Zet nu wel uw paard op f6.","Now do put your knight on f6.","Stellen Sie jetzt aber Ihren Springer auf f6.","Placez maintenant votre cavalier en f6."],
["Zet uw andere paard op d2.","Put your other knight on d2.","Stellen Sie Ihren anderen Springer auf d2.","Placez votre autre cavalier en d2."],
["Zet uw c-pion één vakje vooruit, naar c6.","Move your c-pawn one square forward, to c6.","Ziehen Sie Ihren c-Bauern ein Feld vor, nach c6.","Avancez votre pion c d’une case, en c6."],
["Zet uw d-pion naar d5.","Move your d-pawn to d5.","Ziehen Sie Ihren d-Bauern nach d5.","Jouez votre pion d en d5."],
["Zet uw d-pion één vakje vooruit.","Move your d-pawn one square forward.","Ziehen Sie Ihren d-Bauern ein Feld vor.","Avancez votre pion d d’une case."],
["Zet uw dame op h4. Kijk wat er gebeurt...","Put your queen on h4. See what happens...","Stellen Sie Ihre Dame auf h4. Schauen Sie, was passiert...","Placez votre dame en h4. Regardez ce qui se passe..."],
["Zet uw damepion twee vakjes vooruit: van d2 naar d4.","Move your queen’s pawn two squares forward: from d2 to d4.","Ziehen Sie Ihren Damenbauern zwei Felder vor: von d2 nach d4.","Avancez votre pion dame de deux cases : de d2 à d4."],
["Zet uw e-pion maar één vakje vooruit, naar e6.","Move your e-pawn just one square forward, to e6.","Ziehen Sie Ihren e-Bauern nur ein Feld vor, nach e6.","Avancez votre pion e d’une seule case, en e6."],
["Zet uw koningspion naar e5.","Move your king’s pawn to e5.","Ziehen Sie Ihren Königsbauern nach e5.","Jouez votre pion roi en e5."],
["Zet uw koningspion twee vakjes vooruit: van e2 naar e4.","Move your king’s pawn two squares forward: from e2 to e4.","Ziehen Sie Ihren Königsbauern zwei Felder vor: von e2 nach e4.","Avancez votre pion roi de deux cases : de e2 à e4."],
["Zet uw loper meteen naar f4.","Move your bishop straight to f4.","Ziehen Sie Ihren Läufer gleich nach f4.","Sortez tout de suite votre fou en f4."],
["Zet uw loper op b5.","Put your bishop on b5.","Stellen Sie Ihren Läufer auf b5.","Placez votre fou en b5."],
["Zet uw loper op c4.","Put your bishop on c4.","Stellen Sie Ihren Läufer auf c4.","Placez votre fou en c4."],
["Zet uw loper op f5.","Put your bishop on f5.","Stellen Sie Ihren Läufer auf f5.","Placez votre fou en f5."],
["Zet uw loper op g5.","Put your bishop on g5.","Stellen Sie Ihren Läufer auf g5.","Placez votre fou en g5."],
["Zet uw toren op e1.","Put your rook on e1.","Stellen Sie Ihren Turm auf e1.","Placez votre tour en e1."],
["Zet van de computer","Computer’s move","Zug des Computers","Coup de l’ordinateur"],
["Zo blijven uw schijven beter bij elkaar.","That keeps your pieces closer together.","So bleiben Ihre Steine besser zusammen.","Vos pions restent ainsi mieux groupés."],
["Zo kan ook uw andere loper naar buiten, en d4 staat extra stevig.","That lets your other bishop come out too, and d4 is extra solid.","So kann auch Ihr anderer Läufer heraus, und d4 steht besonders stabil.","Votre autre fou peut ainsi sortir aussi, et d4 est encore plus solide."],
["Zo krijgt u meer ruimte in het midden.","That gives you more room in the centre.","So bekommen Sie mehr Platz im Zentrum.","Vous gagnez ainsi de l’espace au centre."],
["Zo kunt u later d4 spelen. Dan heeft u twee pionnen in het midden.","That way you can play d4 later. Then you have two pawns in the centre.","So können Sie später d4 spielen. Dann haben Sie zwei Bauern im Zentrum.","Vous pourrez ainsi jouer d4 plus tard. Vous aurez alors deux pions au centre."],
["Zo speelt u de Caro-Kann: c6 en d5, dan de loper naar f5.","This is how you play the Caro-Kann: c6 and d5, then the bishop to f5.","So spielen Sie die Caro-Kann: c6 und d5, dann den Läufer nach f5.","Voici comment jouer la Caro-Kann : c6 et d5, puis le fou en f5."],
["Zo speelt u de Franse verdediging: e6 en d5, en daarna aanvallen met c5.","This is how you play the French Defence: e6 and d5, and then attack with c5.","So spielen Sie die Französische Verteidigung: e6 und d5, danach mit c5 angreifen.","Voici comment jouer la défense française : e6 et d5, puis attaquer avec c5."],
["Zo speelt u de Italiaanse opening: e4, paard f3, loper c4, en op tijd rokeren.","This is how you play the Italian Game: e4, knight f3, bishop c4, and castle in time.","So spielen Sie die Italienische Partie: e4, Springer f3, Läufer c4 und rechtzeitig rochieren.","Voici comment jouer la partie italienne : e4, cavalier f3, fou c4, et roquer à temps."],
["Zo speelt u de Siciliaanse verdediging: c5 tegen e4. Spannend en vol kansen.","This is how you play the Sicilian Defence: c5 against e4. Exciting and full of chances.","So spielen Sie die Sizilianische Verteidigung: c5 gegen e4. Spannend und voller Chancen.","Voici comment jouer la défense sicilienne : c5 contre e4. Palpitant et plein d’occasions."],
["Zo speelt u de Spaanse opening: e4, paard f3, loper b5. Een van de beste openingen die er is.","This is how you play the Spanish Game: e4, knight f3, bishop b5. One of the best openings there is.","So spielen Sie die Spanische Partie: e4, Springer f3, Läufer b5. Eine der besten Eröffnungen überhaupt.","Voici comment jouer la partie espagnole : e4, cavalier f3, fou b5. L’une des meilleures ouvertures qui soient."],
["Zo speelt u het Londen-systeem: d4, loper f4, e3, paard f3, c3 en paard d2. Makkelijk te onthouden!","This is how you play the London System: d4, bishop f4, e3, knight f3, c3 and knight d2. Easy to remember!","So spielen Sie das London-System: d4, Läufer f4, e3, Springer f3, c3 und Springer d2. Leicht zu merken!","Voici comment jouer le système de Londres : d4, fou f4, e3, cavalier f3, c3 et cavalier d2. Facile à retenir !"],
["Zo speelt u het damegambiet: d4 en c4, dan paarden en lopers naar buiten.","This is how you play the Queen’s Gambit: d4 and c4, then knights and bishops out.","So spielen Sie das Damengambit: d4 und c4, dann Springer und Läufer heraus.","Voici comment jouer le gambit dame : d4 et c4, puis sortir cavaliers et fous."],
["Zo werkt een slag: eerst iets weggeven, dan meer terugpakken.","That is how a shot works: first give something away, then take more back.","So funktioniert ein Schlag: erst etwas hergeben, dann mehr zurückholen.","Voici comment fonctionne un coup : d’abord donner, puis reprendre davantage."],
["Zo werkt het laddermat. Let op: houd uw torens ver genoeg van de koning, anders slaat hij ze.","That is how the ladder mate works. Careful: keep your rooks far enough from the king, or he will take them.","So funktioniert das Treppenmatt. Vorsicht: Halten Sie Ihre Türme weit genug vom König weg, sonst schlägt er sie.","Voici comment fonctionne le mat de l’escalier. Attention : gardez vos tours assez loin du roi, sinon il les prendra."],
["Zwart","Black","Schwarz","Noirs"],
["Zwart aan zet. Er is één zet die duidelijk materiaal wint. Welke?","Black to move. There is one move that clearly wins material. Which one?","Schwarz am Zug. Es gibt einen Zug, der deutlich Material gewinnt. Welchen?","Les noirs jouent. Un coup gagne nettement du matériel. Lequel ?"],
["Zwart aan zet. U kunt in twee zetten mat zetten. Wat is de eerste zet?","Black to move. You can give mate in two moves. What is the first move?","Schwarz am Zug. Sie können in zwei Zügen matt setzen. Was ist der erste Zug?","Les noirs jouent. Vous pouvez faire mat en deux coups. Quel est le premier coup ?"],
["Zwart aan zet. Zet mat in één zet.","Black to move. Give mate in one move.","Schwarz am Zug. Setzen Sie in einem Zug matt.","Les noirs jouent. Faites mat en un coup."],
["Zwart antwoordt met e5.","Black replies with e5.","Schwarz antwortet mit e5.","Les noirs répondent par e5."],
["Zwart brengt ook zijn tweede paard en valt uw pion op e4 aan.","Black also brings out his second knight and attacks your pawn on e4.","Schwarz bringt auch seinen zweiten Springer und greift Ihren Bauern auf e4 an.","Les noirs sortent aussi leur second cavalier et attaquent votre pion e4."],
["Zwart brengt zijn paard en valt uw pion op e4 aan.","Black brings out his knight and attacks your pawn on e4.","Schwarz bringt seinen Springer und greift Ihren Bauern auf e4 an.","Les noirs sortent leur cavalier et attaquent votre pion e4."],
["Zwart brengt zijn paard.","Black brings out his knight.","Schwarz bringt seinen Springer.","Les noirs sortent leur cavalier."],
["Zwart dekt d5 nog een keer, met zijn paard.","Black protects d5 once more, with his knight.","Schwarz deckt d5 noch einmal, mit seinem Springer.","Les noirs protègent encore d5, avec leur cavalier."],
["Zwart dekt e5 met een pion.","Black protects e5 with a pawn.","Schwarz deckt e5 mit einem Bauern.","Les noirs protègent e5 avec un pion."],
["Zwart dekt ook rustig zijn pion op e5.","Black also calmly protects his pawn on e5.","Schwarz deckt auch in Ruhe seinen Bauern auf e5.","Les noirs protègent aussi tranquillement leur pion e5."],
["Zwart dekt zijn pion met het paard.","Black protects his pawn with the knight.","Schwarz deckt seinen Bauern mit dem Springer.","Les noirs protègent leur pion avec le cavalier."],
["Zwart doet een rustige zet. Dat is de fout!","Black makes a quiet move. That is the mistake!","Schwarz macht einen ruhigen Zug. Das ist der Fehler!","Les noirs jouent un coup tranquille. C’est l’erreur !"],
["Zwart doet hetzelfde en pakt ook een stukje van het midden.","Black does the same and also takes a bit of the centre.","Schwarz macht dasselbe und besetzt auch ein Stück vom Zentrum.","Les noirs font de même et prennent aussi une part du centre."],
["Zwart doet hetzelfde.","Black does the same.","Schwarz macht dasselbe.","Les noirs font de même."],
["Zwart jaagt de loper weg: ‘ga je slaan, of ga je weg?’","Black chases the bishop away: ‘are you going to take, or are you leaving?’","Schwarz verjagt den Läufer: ‚Schlägst du, oder gehst du weg?‘","Les noirs chassent le fou : « tu prends, ou tu t’en vas ? »"],
["Zwart moet slaan en komt op 33 terecht.","Black has to capture and ends up on 33.","Schwarz muss schlagen und landet auf 33.","Les noirs doivent prendre et arrivent en 33."],
["Zwart móet nu slaan.","Black now has to capture.","Schwarz muss jetzt schlagen.","Les noirs doivent maintenant prendre."],
["Zwart pakt gretig uw dame...","Black greedily grabs your queen...","Schwarz schnappt sich gierig Ihre Dame...","Les noirs prennent avidement votre dame..."],
["Zwart rokeert en zet zijn koning veilig.","Black castles and puts his king in safety.","Schwarz rochiert und bringt seinen König in Sicherheit.","Les noirs roquent et mettent leur roi à l’abri."],
["Zwart slaat niet, maar dekt d5 stevig. Dit heet ‘damegambiet geweigerd’.","Black does not take, but protects d5 firmly. This is called ‘Queen’s Gambit Declined’.","Schwarz schlägt nicht, sondern deckt d5 fest. Das heißt ‚Abgelehntes Damengambit‘.","Les noirs ne prennent pas, mais protègent solidement d5. C’est le « gambit dame refusé »."],
["Zwart slaat, want het moet.","Black captures, because he has to.","Schwarz schlägt, weil er muss.","Les noirs prennent, car c’est obligatoire."],
["Zwart slaat, want het moet. Zijn schijf landt op 32.","Black captures, because he has to. His piece lands on 32.","Schwarz schlägt, weil er muss. Sein Stein landet auf 32.","Les noirs prennent, car c’est obligatoire. Leur pion arrive en 32."],
["Zwart valt uw pion op d4 aan met zijn c-pion.","Black attacks your pawn on d4 with his c-pawn.","Schwarz greift Ihren Bauern auf d4 mit seinem c-Bauern an.","Les noirs attaquent votre pion d4 avec leur pion c."],
["Zwart zet nog meer druk op d4.","Black puts even more pressure on d4.","Schwarz setzt d4 noch stärker unter Druck.","Les noirs mettent encore plus de pression sur d4."],
["Zwart zet zijn loper ertussen. Nu is de penning weg.","Black puts his bishop in between. Now the pin is gone.","Schwarz stellt seinen Läufer dazwischen. Jetzt ist die Fesselung weg.","Les noirs interposent leur fou. Le clouage a disparu."],
["Zwart zet zijn loper net zo neer. Dit heet ‘het rustige spel’.","Black puts his bishop in the same place. This is called ‘the quiet game’.","Schwarz stellt seinen Läufer genauso hin. Das heißt ‚das ruhige Spiel‘.","Les noirs placent leur fou de la même façon. On l’appelle « le jeu tranquille »."],
["Zwart zet zijn loper op e7, zodat hij ook kan rokeren.","Black puts his bishop on e7, so he can castle too.","Schwarz stellt seinen Läufer auf e7, damit er auch rochieren kann.","Les noirs placent leur fou en e7, pour pouvoir roquer aussi."],
["Zwart zet zijn loper op g4. Nu staat uw paard vast voor uw dame.","Black puts his bishop on g4. Now your knight is pinned to your queen.","Schwarz stellt seinen Läufer auf g4. Jetzt ist Ihr Springer vor Ihrer Dame gefesselt.","Les noirs placent leur fou en g4. Votre cavalier est maintenant cloué devant votre dame."],
["Zwart zet zijn pion er recht tegenover.","Black puts his pawn right opposite.","Schwarz stellt seinen Bauern direkt gegenüber.","Les noirs placent leur pion juste en face."],
["Zwart zet zijn pion er tegenover.","Black puts his pawn opposite.","Schwarz stellt seinen Bauern gegenüber.","Les noirs placent leur pion en face."],
["Zwart zette zijn pion net van d7 naar d5. Sla hem en passant.","Black has just moved his pawn from d7 to d5. Take it en passant.","Schwarz hat seinen Bauern gerade von d7 nach d5 gezogen. Schlagen Sie ihn en passant.","Les noirs viennent de jouer leur pion de d7 à d5. Prenez-le en passant."],
["de computer","the computer","der Computer","l’ordinateur"],
["{0} U heeft de les ‘{1}’ afgerond.","{0} You have completed the lesson ‘{1}’.","{0} Sie haben die Lektion ‚{1}‘ abgeschlossen.","{0} Vous avez terminé la leçon « {1} »."],
["{0} staat beter","{0} is better","{0} steht besser","Les {0} sont mieux"],
["{0} staat duidelijk beter","{0} is clearly better","{0} steht deutlich besser","Les {0} sont nettement mieux"],
["{0} staat gewonnen","{0} is winning","{0} steht auf Gewinn","Les {0} gagnent"],
["{0} staat iets beter","{0} is slightly better","{0} steht etwas besser","Les {0} sont légèrement mieux"],
["{0} van {1} lessen gedaan","{0} of {1} lessons done","{0} von {1} Lektionen erledigt","{0} leçons sur {1} terminées"],
["{0} van {1} zetten","{0} of {1} moves","{0} von {1} Zügen","{0} coups sur {1}"],
["één schijf","one piece","ein Stein","un pion"],
["‘En passant’ is Frans voor ‘in het voorbijgaan’. De regel kwam er toen pionnen twee stappen mochten zetten: zo kon een pion niet stiekem langs een vijandelijke pion glippen.","‘En passant’ is French for ‘in passing’. The rule came about when pawns were allowed to move two steps: that way a pawn could not sneak past an enemy pawn.","‚En passant‘ ist Französisch für ‚im Vorbeigehen‘. Die Regel kam auf, als Bauern zwei Schritte ziehen durften: So konnte ein Bauer nicht heimlich an einem gegnerischen Bauern vorbeischlüpfen.","« En passant » est une expression française. La règle est apparue quand les pions ont pu avancer de deux cases : un pion ne pouvait ainsi pas se faufiler discrètement à côté d’un pion adverse."],
["‘Schaakmat’ komt uit het Perzisch: ‘sjah mat’ betekent ‘de koning is verslagen’. Het stikmat staat al in een Spaans schaakboek van Lucena uit 1497.","‘Checkmate’ comes from Persian: ‘shah mat’ means ‘the king is defeated’. The smothered mate already appears in a Spanish chess book by Lucena from 1497.","‚Schachmatt‘ kommt aus dem Persischen: ‚Schah mat‘ heißt ‚der König ist besiegt‘. Das erstickte Matt steht schon in einem spanischen Schachbuch von Lucena aus dem Jahr 1497.","« Échec et mat » vient du persan : « shah mat » signifie « le roi est vaincu ». Le mat étouffé figure déjà dans un livre d’échecs espagnol de Lucena datant de 1497."],
["(deel {0} van {1})","(part {0} of {1})","(Teil {0} von {1})","(partie {0} sur {1})"],
[", kans op regen {0}%",", chance of rain {0}%",", Regenwahrscheinlichkeit {0} %",", risque de pluie {0} %"],
[", leeg",", empty",", leer",", vide"],
[". U kunt het ook mailen naar {0}",". You can also e-mail it to {0}",". Sie können ihn auch an {0} mailen",". Vous pouvez aussi l’envoyer par e-mail à {0}"],
["Afstandsbediening","Remote control","Fernbedienung","Télécommande"],
["Alle onderdelen testen","Test all parts","Alle Teile testen","Tester tous les éléments"],
["Alles wat u heeft ingevuld klopt!","Everything you filled in is correct!","Alles, was Sie eingetragen haben, stimmt!","Tout ce que vous avez rempli est correct !"],
["Alles werkt!","Everything works!","Alles funktioniert!","Tout fonctionne !"],
["Andere puzzel","Another puzzle","Anderes Rätsel","Autre grille"],
["Annuleren","Cancel","Abbrechen","Annuler"],
["Artikel delen per e-mail","Share article by e-mail","Artikel per E-Mail teilen","Partager l’article par e-mail"],
["Automatische updates zijn niet ingesteld","Automatic updates have not been set up","Automatische Updates sind nicht eingerichtet","Les mises à jour automatiques ne sont pas configurées"],
["Bericht {0} van {1}","Article {0} of {1}","Meldung {0} von {1}","Article {0} sur {1}"],
["Bericht {0}. {1}.","Article {0}. {1}.","Meldung {0}. {1}.","Article {0}. {1}."],
["Bericht {0}. {1}. {2}","Article {0}. {1}. {2}","Meldung {0}. {1}. {2}","Article {0}. {1}. {2}"],
["Beschrijf kort wat er misging. De app maakt een rapport met de technische gegevens en zet dat op het bureaublad{0}.","Briefly describe what went wrong. The app will create a report with the technical details and put it on the desktop{0}.","Beschreiben Sie kurz, was schiefgegangen ist. Die App erstellt einen Bericht mit den technischen Daten und legt ihn auf dem Desktop ab{0}.","Décrivez brièvement ce qui n’a pas marché. L’application crée un rapport avec les détails techniques et le place sur le bureau{0}."],
["Bezig met testen… even geduld.","Testing… please wait.","Test läuft… bitte warten.","Test en cours… veuillez patienter."],
["Bezig met voorlezen{0}","Reading aloud{0}","Wird vorgelesen{0}","Lecture en cours{0}"],
["Bijvoorbeeld: het weer laadt niet","For example: the weather does not load","Zum Beispiel: Das Wetter lädt nicht","Par exemple : la météo ne se charge pas"],
["Bijwerken lukte niet","Updating failed","Aktualisieren hat nicht geklappt","La mise à jour a échoué"],
["Bron: ANWB, via NOS Teletekst. Met ‘Volgend deel’ ziet u meer files.","Source: ANWB, via NOS Teletext. ‘Next part’ shows more traffic jams.","Quelle: ANWB, über NOS-Videotext. Mit ‚Nächster Teil‘ sehen Sie mehr Staus.","Source : ANWB, via le télétexte NOS. « Partie suivante » affiche plus de bouchons."],
["Controleren","Check","Prüfen","Vérifier"],
["Dammen","Draughts","Dame","Dames"],
["Dat is geen woord uit de lijst. Probeer het nog eens.","That is not a word from the list. Try again.","Das ist kein Wort aus der Liste. Versuchen Sie es noch einmal.","Ce n’est pas un mot de la liste. Réessayez."],
["Dat was het nieuws.","That was the news.","Das waren die Nachrichten.","C’était l’actualité."],
["De app probeert elke bron één keer. Dit duurt ongeveer tien seconden.","The app tries each source once. This takes about ten seconds.","Die App prüft jede Quelle einmal. Das dauert etwa zehn Sekunden.","L’application teste chaque source une fois. Cela prend environ dix secondes."],
["De downloadpagina is geopend. Download daar de nieuwe versie.","The download page has been opened. Download the new version there.","Die Download-Seite wurde geöffnet. Laden Sie dort die neue Version herunter.","La page de téléchargement est ouverte. Téléchargez-y la nouvelle version."],
["De nieuwe versie wordt gedownload…","Downloading the new version…","Die neue Version wird heruntergeladen…","Téléchargement de la nouvelle version…"],
["Dieren","Animals","Tiere","Animaux"],
["E-mail openen","Open e-mail","E-Mail öffnen","Ouvrir l’e-mail"],
["Er is een nieuwe versie","There is a new version","Es gibt eine neue Version","Une nouvelle version est disponible"],
["Er is nog steeds geen internet","There is still no internet","Es gibt immer noch kein Internet","Toujours pas d’internet"],
["Er is weer internet. Het nieuws wordt bijgewerkt.","The internet is back. The news is being updated.","Das Internet ist wieder da. Die Nachrichten werden aktualisiert.","Internet est revenu. Les actualités sont mises à jour."],
["Er zijn nu geen berichten om voor te lezen","There are no articles to read aloud right now","Zurzeit gibt es keine Meldungen zum Vorlesen","Il n’y a pas d’article à lire pour l’instant"],
["Er {0} niet goed. Die zijn rood gemaakt.","{0} not right. They have been coloured red.","{0} nicht richtig. Sie wurden rot markiert.","{0} incorrect(s). Ils sont en rouge."],
["Even geduld, de stem wordt klaargemaakt…","Please wait, the voice is getting ready…","Einen Moment, die Stimme wird vorbereitet…","Un instant, la voix se prépare…"],
["Even geduld…","Please wait…","Einen Moment…","Un instant…"],
["Even kijken of er internet is…","Checking whether there is internet…","Es wird geprüft, ob Internet da ist…","Vérification de la connexion internet…"],
["Files en verkeer","Traffic jams and travel","Staus und Verkehr","Bouchons et circulation"],
["Geen internet.","No internet.","Kein Internet.","Pas d’internet."],
["Gefeliciteerd! De sudoku is helemaal goed.","Congratulations! The sudoku is completely correct.","Herzlichen Glückwunsch! Das Sudoku ist komplett richtig.","Félicitations ! Le sudoku est entièrement juste."],
["Gefeliciteerd! Puzzel opgelost.","Congratulations! Puzzle solved.","Herzlichen Glückwunsch! Rätsel gelöst.","Félicitations ! Grille résolue."],
["Gefeliciteerd! U heeft alle woorden gevonden.","Congratulations! You found all the words.","Herzlichen Glückwunsch! Sie haben alle Wörter gefunden.","Félicitations ! Vous avez trouvé tous les mots."],
["Gemiddeld","Medium","Mittel","Moyen"],
["Goed zo! {0} gevonden. Nog {1} te gaan.","Well done! {0} found. {1} to go.","Gut gemacht! {0} gefunden. Noch {1}.","Bravo ! {0} trouvé. Encore {1}."],
["Goedemorgen. Het is {0}.","Good morning. It is {0}.","Guten Morgen. Es ist {0}.","Bonjour. Nous sommes {0}."],
["Harder","Louder","Lauter","Plus fort"],
["Het bekende kaartspel. Klik op een kaart en hij gaat vanzelf naar een goede plek.","The well-known card game. Click a card and it goes to a good spot by itself.","Das bekannte Kartenspiel. Klicken Sie auf eine Karte, und sie geht von selbst an einen guten Platz.","Le célèbre jeu de cartes. Cliquez sur une carte, elle va toute seule au bon endroit."],
["Het belangrijkste nieuws","The most important news","Die wichtigsten Nachrichten","L’actualité principale"],
["Het belangrijkste nieuws.","The most important news.","Die wichtigsten Nachrichten.","L’actualité principale."],
["Het bijwerken gaat vanzelf. De app sluit even en start daarna opnieuw.","Updating happens by itself. The app closes briefly and then starts again.","Das Aktualisieren geht von selbst. Die App schließt kurz und startet dann neu.","La mise à jour se fait toute seule. L’application se ferme un instant puis redémarre."],
["Het e-mailprogramma kon niet worden geopend","The e-mail program could not be opened","Das E-Mail-Programm konnte nicht geöffnet werden","Le programme de messagerie n’a pas pu être ouvert"],
["Het is {0}.","It is {0}.","Es ist {0}.","Il est {0}."],
["Het laatste nieuws","The latest news","Die neuesten Nachrichten","Les dernières actualités"],
["Het nieuws","The news","Die Nachrichten","L’actualité"],
["Het nieuws kon niet worden opgehaald","The news could not be fetched","Die Nachrichten konnten nicht abgerufen werden","Les actualités n’ont pas pu être récupérées"],
["Het nieuws wordt klaargezet…","Getting the news ready…","Die Nachrichten werden vorbereitet…","Préparation des actualités…"],
["Het rapport kon niet worden gemaakt","The report could not be created","Der Bericht konnte nicht erstellt werden","Le rapport n’a pas pu être créé"],
["Het rapport staat in de map ‘{0}’","The report is in the folder ‘{0}’","Der Bericht liegt im Ordner ‚{0}‘","Le rapport se trouve dans le dossier « {0} »"],
["Het rapport staat op het bureaublad","The report is on the desktop","Der Bericht liegt auf dem Desktop","Le rapport est sur le bureau"],
["Het testen lukte niet","Testing failed","Der Test hat nicht geklappt","Le test a échoué"],
["Het volgende stuk wordt klaargemaakt…","Getting the next part ready…","Der nächste Teil wird vorbereitet…","Préparation de la partie suivante…"],
["Het weer","The weather","Das Wetter","La météo"],
["Het weer vandaag{0}: {1}, tussen de {2} en {3} graden.","The weather today{0}: {1}, between {2} and {3} degrees.","Das Wetter heute{0}: {1}, zwischen {2} und {3} Grad.","La météo aujourd’hui{0} : {1}, entre {2} et {3} degrés."],
["Het woord {0} begint bij het knipperende vakje.","The word {0} starts at the flashing square.","Das Wort {0} beginnt beim blinkenden Feld.","Le mot {0} commence à la case qui clignote."],
["Hier is het nieuws.","Here is the news.","Hier sind die Nachrichten.","Voici l’actualité."],
["Hint","Hint","Hinweis","Indice"],
["In de keuken","In the kitchen","In der Küche","Dans la cuisine"],
["In de tuin","In the garden","Im Garten","Au jardin"],
["Kies een ander nummer.","Choose another number.","Wählen Sie eine andere Zahl.","Choisissez un autre chiffre."],
["Klein scherm","Small screen","Kleiner Bildschirm","Petit écran"],
["Klik eerst op een leeg vakje","First click an empty square","Klicken Sie zuerst auf ein leeres Feld","Cliquez d’abord sur une case vide"],
["Klik op een leeg vakje en daarna op een cijfer. U kunt ook de cijfertoetsen gebruiken.","Click an empty square and then a number. You can also use the number keys.","Klicken Sie auf ein leeres Feld und dann auf eine Zahl. Sie können auch die Zifferntasten benutzen.","Cliquez sur une case vide puis sur un chiffre. Vous pouvez aussi utiliser les touches chiffrées."],
["Kon niet controleren op updates. Is er internet?","Could not check for updates. Is there internet?","Konnte nicht nach Updates suchen. Gibt es Internet?","Impossible de vérifier les mises à jour. Y a-t-il internet ?"],
["Later","Later","Später","Plus tard"],
["Lees alles voor","Read everything aloud","Alles vorlesen","Tout lire à voix haute"],
["Lees dit bericht","Read this article","Diese Meldung vorlesen","Lire cet article"],
["Lees mij het nieuws voor","Read me the news","Lies mir die Nachrichten vor","Lis-moi l’actualité"],
["Luister naar de radio","Listen to the radio","Radio hören","Écouter la radio"],
["Mailen lukte niet. Het rapport staat wel op het bureaublad.","E-mailing failed. The report is on the desktop though.","Mailen hat nicht geklappt. Der Bericht liegt aber auf dem Desktop.","L’envoi par e-mail a échoué. Le rapport est quand même sur le bureau."],
["Mailen naar helper","E-mail to helper","An Hilfsperson mailen","Envoyer à la personne qui vous aide"],
["Makkelijk","Easy","Leicht","Facile"],
["Moeilijk","Hard","Schwer","Difficile"],
["Naar de voorpagina","To the front page","Zur Startseite","Vers l’accueil"],
["Naar wie? (e-mailadres, mag leeg blijven)","To whom? (e-mail address, may be left empty)","An wen? (E-Mail-Adresse, darf leer bleiben)","À qui ? (adresse e-mail, peut rester vide)"],
["Natuur","Nature","Natur","Nature"],
["Nederland","Netherlands","Niederlande","Pays-Bas"],
["Nieuws","News","Nachrichten","Actualités"],
["Nu aan: {0}","Now playing: {0}","Läuft gerade: {0}","En cours : {0}"],
["Nu bijwerken","Update now","Jetzt aktualisieren","Mettre à jour maintenant"],
["Op een bord van 10 bij 10, met de echte regels. De app helpt als u moet slaan.","On a 10 by 10 board, with the real rules. The app helps when you have to capture.","Auf einem Brett mit 10 mal 10 Feldern, mit den echten Regeln. Die App hilft, wenn Sie schlagen müssen.","Sur un damier de 10 sur 10, avec les vraies règles. L’application vous aide quand vous devez prendre."],
["Op het bureaublad zetten","Put on the desktop","Auf den Desktop legen","Placer sur le bureau"],
["Opnieuw proberen","Try again","Noch einmal versuchen","Réessayer"],
["Opnieuw testen","Test again","Erneut testen","Tester à nouveau"],
["Pagina 101 en verder","Page 101 and on","Seite 101 und weiter","Page 101 et suivantes"],
["Pagina voorlezen","Read page aloud","Seite vorlesen","Lire la page à voix haute"],
["Pagina {0} is niet beschikbaar.","Page {0} is not available.","Seite {0} ist nicht verfügbar.","La page {0} n’est pas disponible."],
["Patience","Patience","Patience","Patience"],
["Pauze","Pause","Pause","Pause"],
["Probleem melden","Report a problem","Problem melden","Signaler un problème"],
["Puzzels","Puzzles","Rätsel","Jeux"],
["Rij {0}, kolom {0}{0}","Row {0}, column {0}{0}","Zeile {0}, Spalte {0}{0}","Ligne {0}, colonne {0}{0}"],
["Rustig aan, er is geen tijdslimiet. Bij schaken en dammen speelt u tegen de computer.","Take your time, there is no time limit. In chess and draughts you play against the computer.","Ganz in Ruhe, es gibt kein Zeitlimit. Bei Schach und Dame spielen Sie gegen den Computer.","Prenez votre temps, il n’y a pas de limite. Aux échecs et aux dames, vous jouez contre l’ordinateur."],
["Schaken","Chess","Schach","Échecs"],
["Sluiten","Close","Schließen","Fermer"],
["Speel tegen de computer, makkelijk, gemiddeld of moeilijk. De app laat zien waar een stuk heen mag.","Play against the computer: easy, medium or hard. The app shows where a piece may go.","Spielen Sie gegen den Computer: leicht, mittel oder schwer. Die App zeigt, wohin eine Figur ziehen darf.","Jouez contre l’ordinateur : facile, moyen ou difficile. L’application montre où une pièce peut aller."],
["Spellen en puzzels","Games and puzzles","Spiele und Rätsel","Jeux et casse-têtes"],
["Stoppen","Stop","Stopp","Arrêter"],
["Sudoku en woordzoeker","Sudoku and word search","Sudoku und Suchsel","Sudoku et mots mêlés"],
["Teletekst","Teletext","Videotext","Télétexte"],
["Teletekst bediening","Teletext controls","Videotext-Bedienung","Commandes du télétexte"],
["Terug naar puzzels","Back to puzzles","Zurück zu den Rätseln","Retour aux jeux"],
["Thema: {0}. Klik op de eerste letter en daarna op de laatste letter van een woord.","Theme: {0}. Click the first letter and then the last letter of a word.","Thema: {0}. Klicken Sie auf den ersten und dann auf den letzten Buchstaben eines Wortes.","Thème : {0}. Cliquez sur la première lettre puis sur la dernière lettre d’un mot."],
["Tip: vul bij Instellingen het e-mailadres van een helper in. Dan kunt u het rapport ook meteen mailen.","Tip: fill in a helper’s e-mail address in Settings. Then you can e-mail the report straight away.","Tipp: Tragen Sie in den Einstellungen die E-Mail-Adresse einer Hilfsperson ein. Dann können Sie den Bericht sofort mailen.","Astuce : indiquez dans les réglages l’adresse e-mail d’une personne qui vous aide. Vous pourrez alors envoyer le rapport directement."],
["Typ een paginanummer met de cijfers, of klik op een nummer in de pagina.","Type a page number with the digits, or click a number on the page.","Geben Sie eine Seitenzahl ein oder klicken Sie auf eine Zahl auf der Seite.","Tapez un numéro de page ou cliquez sur un numéro dans la page."],
["Typ een paginanummer met de cijfertoetsen. Pijltjes: vorige en volgende pagina. Esc: terug.","Type a page number with the number keys. Arrows: previous and next page. Esc: back.","Geben Sie eine Seitenzahl mit den Zifferntasten ein. Pfeile: vorige und nächste Seite. Esc: zurück.","Tapez un numéro de page avec les touches chiffrées. Flèches : page précédente et suivante. Échap : retour."],
["U heeft de nieuwste versie ({0})","You have the latest version ({0})","Sie haben die neueste Version ({0})","Vous avez la dernière version ({0})"],
["U ziet het nieuws van {0}.","You are seeing the news from {0}.","Sie sehen die Nachrichten von {0}.","Vous voyez l’actualité de {0}."],
["Uit de regio","From the region","Aus der Region","De la région"],
["Uw e-mailprogramma wordt geopend","Your e-mail program is opening","Ihr E-Mail-Programm wird geöffnet","Votre messagerie s’ouvre"],
["Uw e-mailprogramma wordt geopend met dit bericht erin. U kunt het daarna nog aanpassen voordat u het verstuurt.","Your e-mail program will open with this message in it. You can still change it before you send it.","Ihr E-Mail-Programm öffnet sich mit dieser Nachricht. Sie können sie vor dem Senden noch ändern.","Votre messagerie va s’ouvrir avec ce message. Vous pourrez encore le modifier avant de l’envoyer."],
["Vandaag {0}° tot {1}°","Today {0}° to {1}°","Heute {0}° bis {1}°","Aujourd’hui de {0}° à {1}°"],
["Verbinden met {0}…","Connecting to {0}…","Verbindung mit {0}…","Connexion à {0}…"],
["Verder","Continue","Weiter","Continuer"],
["Verkeer","Traffic","Verkehr","Circulation"],
["Versie {0} is beschikbaar. U heeft nu versie {1}.","Version {0} is available. You now have version {1}.","Version {0} ist verfügbar. Sie haben jetzt Version {1}.","La version {0} est disponible. Vous avez la version {1}."],
["Versie {0} op {1}. Het resultaat komt ook in het logboek, zodat een helper het later kan nakijken.","Version {0} on {1}. The result is also written to the log, so a helper can check it later.","Version {0} auf {1}. Das Ergebnis steht auch im Protokoll, damit eine Hilfsperson es später nachsehen kann.","Version {0} sur {1}. Le résultat est aussi écrit dans le journal, pour qu’une personne puisse le vérifier plus tard."],
["Volgend bericht","Next article","Nächste Meldung","Article suivant"],
["Volgend deel","Next part","Nächster Teil","Partie suivante"],
["Volgende","Next","Weiter","Suivant"],
["Volume {0}%","Volume {0}%","Lautstärke {0} %","Volume {0} %"],
["Voorlezen is op deze computer helaas niet beschikbaar","Reading aloud is unfortunately not available on this computer","Vorlesen ist auf diesem Computer leider nicht verfügbar","La lecture à voix haute n’est malheureusement pas disponible sur cet ordinateur"],
["Vorig bericht","Previous article","Vorige Meldung","Article précédent"],
["Vorig deel","Previous part","Voriger Teil","Partie précédente"],
["Vorige","Previous","Zurück","Précédent"],
["Vul de cijfers 1 tot en met 9 in. Elk cijfer komt in elke rij, kolom en blok één keer voor.","Fill in the numbers 1 to 9. Each number appears once in every row, column and block.","Tragen Sie die Zahlen 1 bis 9 ein. Jede Zahl kommt in jeder Zeile, Spalte und jedem Block einmal vor.","Remplissez les chiffres de 1 à 9. Chaque chiffre apparaît une fois par ligne, colonne et carré."],
["Wat ging er mis?","What went wrong?","Was ist schiefgegangen?","Qu’est-ce qui n’a pas marché ?"],
["Weer","Weather","Wetter","Météo"],
["Wissen","Clear","Löschen","Effacer"],
["Woonplaats instellen","Set home town","Wohnort einstellen","Définir votre ville"],
["Woordzoeker","Word search","Suchsel","Mots mêlés"],
["Zachter","Softer","Leiser","Moins fort"],
["Zoek de verstopte woorden. Klik op de eerste en de laatste letter van een woord.","Find the hidden words. Click the first and the last letter of a word.","Finden Sie die versteckten Wörter. Klicken Sie auf den ersten und den letzten Buchstaben eines Wortes.","Trouvez les mots cachés. Cliquez sur la première et la dernière lettre d’un mot."],
["Zoek deze woorden","Find these words","Finden Sie diese Wörter","Trouvez ces mots"],
["bijvoorbeeld kleinkind@voorbeeld.nl","for example grandchild@example.com","zum Beispiel enkel@beispiel.de","par exemple petitenfant@exemple.fr"],
["is 1 vakje","is 1 square","ist 1 Feld","1 case est"],
["zijn {0} vakjes","are {0} squares","sind {0} Felder","{0} cases sont"],
["{0} Bewaarde artikelen en puzzels werken gewoon.","{0} Saved articles and puzzles still work.","{0} Gespeicherte Artikel und Rätsel funktionieren weiterhin.","{0} Les articles enregistrés et les jeux fonctionnent toujours."],
["{0} onderdelen werken, {1} {2} niet.","{0} parts work, {1} {2} not.","{0} Teile funktionieren, {1} {2} nicht.","{0} éléments fonctionnent, {1} {2} pas."],
["(eigen doelpunt)","(own goal)","(Eigentor)","(contre son camp)"],
["Aangever: {0}","Assist: {0}","Vorlage: {0}","Passe décisive : {0}"],
["Afgelopen","Full time","Abgepfiffen","Terminé"],
["Aftrap","Kick-off","Anstoß","Coup d’envoi"],
["Alle wedstrijden","All matches","Alle Spiele","Tous les matchs"],
["Begin met voorlezen","Start reading aloud","Vorlesen starten","Commencer la lecture"],
["Bezig met zoeken…","Searching…","Suche läuft…","Recherche en cours…"],
["Bijgewerkt om {0}","Updated at {0}","Aktualisiert um {0}","Mis à jour à {0}"],
["Controleer de internetverbinding.","Check the internet connection.","Prüfen Sie die Internetverbindung.","Vérifiez la connexion internet."],
["De app leest de belangrijkste berichten één voor één voor, net als een radiojournaal. U kunt gewoon doorlezen of iets anders doen.","The app reads the most important articles aloud one by one, just like a radio news bulletin. You can keep reading or do something else.","Die App liest die wichtigsten Meldungen nacheinander vor, wie die Radionachrichten. Sie können weiterlesen oder etwas anderes tun.","L’application lit les principaux articles un par un, comme un journal radio. Vous pouvez continuer à lire ou faire autre chose."],
["De wedstrijd kon niet worden opgehaald","The match could not be fetched","Das Spiel konnte nicht abgerufen werden","Le match n’a pas pu être récupéré"],
["De wedstrijd wordt opgehaald…","Fetching the match…","Das Spiel wird geladen…","Chargement du match…"],
["De wedstrijden worden opgehaald…","Fetching the matches…","Die Spiele werden geladen…","Chargement des matchs…"],
["De zenders worden klaargezet…","Getting the stations ready…","Die Sender werden vorbereitet…","Préparation des stations…"],
["Die komen zodra de wedstrijd bezig is.","They will appear once the match is under way.","Die kommen, sobald das Spiel läuft.","Ils apparaîtront dès que le match aura commencé."],
["Doelpunt","Goal","Tor","But"],
["Doelpunt uit strafschop","Goal from a penalty","Tor per Elfmeter","But sur penalty"],
["Doelpunt! {0} {1} – {2} {3}","Goal! {0} {1} – {2} {3}","Tor! {0} {1} – {2} {3}","But ! {0} {1} – {2} {3}"],
["Eigen doelpunt","Own goal","Eigentor","But contre son camp"],
["Einde wedstrijd","End of the match","Spielende","Fin du match"],
["Er staan vandaag geen wedstrijden op het programma in deze keuze.","There are no matches scheduled today in this selection.","Heute stehen in dieser Auswahl keine Spiele auf dem Programm.","Aucun match n’est prévu aujourd’hui dans cette sélection."],
["Er zijn nog geen doelpunten, kaarten of wissels.","No goals, cards or substitutions yet.","Noch keine Tore, Karten oder Wechsel.","Pas encore de but, de carton ou de remplacement."],
["Geen wedstrijden","No matches","Keine Spiele","Aucun match"],
["Geen wissels bekend","No substitutions known","Keine Wechsel bekannt","Aucun remplacement connu"],
["Geen zender gevonden met ‘{0}’. Probeer een andere naam of een soort muziek, zoals ‘klassiek’ of ‘schlager’.","No station found with ‘{0}’. Try another name or a type of music, such as ‘classical’ or ‘jazz’.","Kein Sender mit ‚{0}‘ gefunden. Versuchen Sie einen anderen Namen oder eine Musikrichtung, zum Beispiel ‚Klassik‘ oder ‚Schlager‘.","Aucune station trouvée avec « {0} ». Essayez un autre nom ou un style de musique, comme « classique » ou « jazz »."],
["Gele kaart","Yellow card","Gelbe Karte","Carton jaune"],
["Gevonden","Found","Gefunden","Trouvées"],
["Goals, kaarten en opstelling","Goals, cards and line-up","Tore, Karten und Aufstellung","Buts, cartons et composition"],
["Het nieuws voorgelezen","The news read aloud","Die Nachrichten vorgelesen","L’actualité lue à voix haute"],
["Het voetbal kon niet worden opgehaald","The football could not be fetched","Der Fußball konnte nicht abgerufen werden","Le football n’a pas pu être récupéré"],
["Kijk live naar NPO 1, 2 en 3. De zender opent in een eigen, groot venster.","Watch NPO 1, 2 and 3 live. The channel opens in its own large window.","Sehen Sie NPO 1, 2 und 3 live. Der Sender öffnet sich in einem eigenen großen Fenster.","Regardez NPO 1, 2 et 3 en direct. La chaîne s’ouvre dans sa propre grande fenêtre."],
["Kijken","Watch","Ansehen","Regarder"],
["Live meeluisteren of kijken","Listen or watch live","Live mithören oder zuschauen","Écouter ou regarder en direct"],
["Luister live: NPO Radio 1","Listen live: NPO Radio 1","Live hören: NPO Radio 1","Écouter en direct : NPO Radio 1"],
["Luisteren","Listen","Hören","Écouter"],
["Meer om te kijken","More to watch","Mehr zum Anschauen","Plus à regarder"],
["Meestal komt de opstelling ongeveer een uur voor de aftrap.","The line-up is usually known about an hour before kick-off.","Die Aufstellung kommt meist etwa eine Stunde vor dem Anstoß.","La composition est généralement connue environ une heure avant le coup d’envoi."],
["Met ‘Zachter’ en ‘Harder’ onderin regelt u het geluid. Op zaterdag en zondag hoort u op NPO Radio 1 live voetbal in ‘Langs de Lijn’.","Use ‘Softer’ and ‘Louder’ at the bottom to set the volume. On Saturday and Sunday you can hear live football on NPO Radio 1 in ‘Langs de Lijn’.","Mit ‚Leiser‘ und ‚Lauter‘ unten regeln Sie die Lautstärke. Am Samstag und Sonntag hören Sie auf NPO Radio 1 Fußball live in ‚Langs de Lijn‘.","« Moins fort » et « Plus fort » en bas règlent le volume. Le samedi et le dimanche, NPO Radio 1 diffuse du football en direct dans « Langs de Lijn »."],
["NOS Live (gratis)","NOS Live (free)","NOS Live (kostenlos)","NOS Live (gratuit)"],
["Nederlands voetbal","Dutch football","Niederländischer Fußball","Football néerlandais"],
["Nog geen statistieken","No statistics yet","Noch keine Statistiken","Pas encore de statistiques"],
["Nog niet begonnen","Not started yet","Noch nicht begonnen","Pas encore commencé"],
["Nog niets gebeurd","Nothing has happened yet","Noch nichts passiert","Rien ne s’est encore passé"],
["Nog te spelen vandaag","Still to be played today","Heute noch zu spielen","Encore à jouer aujourd’hui"],
["Nu bezig","In progress","Läuft gerade","En cours"],
["Op de radio hoort u veel wedstrijden gratis live op NPO Radio 1. Live voetbal op tv is meestal alleen te zien met een abonnement: de Eredivisie bij ESPN, de Champions League onder andere bij Ziggo Sport. Oranje en grote toernooien zijn vaak gratis te zien bij de NOS op NPO 1. Bij ESPN, Ziggo Sport en Viaplay logt u in met uw eigen account.","On the radio you can hear many matches live for free on NPO Radio 1. Live football on TV usually requires a subscription: the Eredivisie on ESPN, the Champions League on Ziggo Sport among others. The Dutch national team and big tournaments are often free on NOS via NPO 1. For ESPN, Ziggo Sport and Viaplay you sign in with your own account.","Im Radio hören Sie viele Spiele kostenlos live auf NPO Radio 1. Fußball live im Fernsehen gibt es meist nur im Abo: die Eredivisie bei ESPN, die Champions League unter anderem bei Ziggo Sport. Die Nationalmannschaft und große Turniere sind oft kostenlos bei der NOS auf NPO 1 zu sehen. Bei ESPN, Ziggo Sport und Viaplay melden Sie sich mit Ihrem eigenen Konto an.","À la radio, beaucoup de matchs sont diffusés gratuitement en direct sur NPO Radio 1. Le football en direct à la télévision nécessite le plus souvent un abonnement : l’Eredivisie sur ESPN, la Ligue des champions notamment sur Ziggo Sport. L’équipe nationale et les grands tournois sont souvent gratuits sur la NOS via NPO 1. Pour ESPN, Ziggo Sport et Viaplay, vous vous connectez avec votre propre compte."],
["Openen lukte niet:","Opening failed:","Öffnen hat nicht geklappt:","L’ouverture a échoué :"],
["Opstelling","Line-up","Aufstellung","Composition"],
["Opstelling nog niet bekend","Line-up not known yet","Aufstellung noch nicht bekannt","Composition pas encore connue"],
["Opstelling op het veld","Line-up on the pitch","Aufstellung auf dem Feld","Composition sur le terrain"],
["Probeer het zo nog eens.","Try again in a moment.","Versuchen Sie es gleich noch einmal.","Réessayez dans un instant."],
["Radio en muziek","Radio and music","Radio und Musik","Radio et musique"],
["Radio, muziek en het nieuws voorgelezen.","Radio, music and the news read aloud.","Radio, Musik und vorgelesene Nachrichten.","Radio, musique et actualités lues à voix haute."],
["Rode kaart","Red card","Rote Karte","Carton rouge"],
["Rust","Half time","Halbzeit","Mi-temps"],
["Statistieken","Statistics","Statistiken","Statistiques"],
["Strafschop gemist","Penalty missed","Elfmeter verschossen","Penalty manqué"],
["Terug","Back","Zurück","Retour"],
["Tv kijken","Watch TV","Fernsehen","Regarder la télé"],
["Tweede gele kaart, dus rood","Second yellow card, so red","Zweite gelbe Karte, also Rot","Deuxième carton jaune, donc rouge"],
["Uitslagen van vandaag. Wedstrijden die bezig zijn, worden vanzelf bijgewerkt.","Today’s results. Matches in progress are updated automatically.","Ergebnisse von heute. Laufende Spiele werden automatisch aktualisiert.","Les résultats du jour. Les matchs en cours sont mis à jour automatiquement."],
["Verloop","Timeline","Spielverlauf","Déroulement"],
["Vernieuwen","Refresh","Aktualisieren","Actualiser"],
["Videoscheidsrechter","Video referee","Videoschiedsrichter","Arbitrage vidéo"],
["Voetbal live","Football live","Fußball live","Football en direct"],
["Voor u","For you","Für Sie","Pour vous"],
["Wedstrijd","Match","Spiel","Match"],
["Welk nieuws?","Which news?","Welche Nachrichten?","Quelles actualités ?"],
["Wissel","Substitution","Wechsel","Remplacement"],
["Wissels","Substitutions","Wechsel","Remplacements"],
["Wordt vanzelf bijgewerkt · {0}","Updated automatically · {0}","Wird automatisch aktualisiert · {0}","Mis à jour automatiquement · {0}"],
["Zenders","Stations","Sender","Stations"],
["Zodra de wedstrijd begint, ziet u hier de doelpunten, kaarten en wissels.","Once the match starts, you will see the goals, cards and substitutions here.","Sobald das Spiel beginnt, sehen Sie hier Tore, Karten und Wechsel.","Dès que le match commence, vous verrez ici les buts, cartons et remplacements."],
["Zoek een zender","Find a station","Sender suchen","Chercher une station"],
["Zoek een zender of soort muziek, bijvoorbeeld ‘jazz’","Find a station or type of music, for example ‘jazz’","Suchen Sie einen Sender oder eine Musikrichtung, zum Beispiel ‚Jazz‘","Cherchez une station ou un style de musique, par exemple « jazz »"],
["Zoeken","Search","Suchen","Rechercher"],
["Zoeken lukte niet. Is de computer verbonden met internet?","Searching failed. Is the computer connected to the internet?","Die Suche hat nicht geklappt. Ist der Computer mit dem Internet verbunden?","La recherche a échoué. L’ordinateur est-il connecté à internet ?"],
["{0} is nu niet te bereiken. Probeer het later nog eens, of kies een andere zender.","{0} cannot be reached right now. Try again later, or choose another station.","{0} ist gerade nicht erreichbar. Versuchen Sie es später noch einmal oder wählen Sie einen anderen Sender.","{0} est injoignable pour l’instant. Réessayez plus tard ou choisissez une autre station."],
["{0} tegen {0}, meer informatie","{0} versus {0}, more information","{0} gegen {0}, mehr Informationen","{0} contre {0}, plus d’informations"],
["{0} wordt geopend in een eigen venster…","{0} is opening in its own window…","{0} wird in einem eigenen Fenster geöffnet…","{0} s’ouvre dans sa propre fenêtre…"],
["· {0} toeschouwers","· {0} spectators","· {0} Zuschauer","· {0} spectateurs"],
["↑ ingevallen","↑ came on","↑ eingewechselt","↑ entré en jeu"],
["Alle kaarten liggen op hun plek. Knap gedaan!","All the cards are in place. Well done!","Alle Karten liegen an ihrem Platz. Gut gemacht!","Toutes les cartes sont à leur place. Bravo !"],
["Automatisch afmaken","Finish automatically","Automatisch beenden","Terminer automatiquement"],
["Begin","Start","Start","Commencer"],
["Begrepen","Got it","Verstanden","Compris"],
["Bekijken","Look","Ansehen","Voir"],
["De gele rand laat zien welke kaart u kunt verplaatsen, en waarheen.","The yellow border shows which card you can move, and where to.","Der gelbe Rand zeigt, welche Karte Sie verschieben können und wohin.","Le cadre jaune montre quelle carte vous pouvez déplacer, et où."],
["Deze kaart kan nu nergens heen.","This card cannot go anywhere right now.","Diese Karte kann gerade nirgendwohin.","Cette carte ne peut aller nulle part pour l’instant."],
["Een dichte kaart draait vanzelf om zodra hij vrij ligt.","A face-down card turns over by itself as soon as it is free.","Eine verdeckte Karte dreht sich von selbst um, sobald sie frei liegt.","Une carte retournée se dévoile d’elle-même dès qu’elle est libre."],
["Er is geen zet meer mogelijk. Begin een nieuw spel.","No more moves are possible. Start a new game.","Es ist kein Zug mehr möglich. Beginnen Sie ein neues Spiel.","Plus aucun coup n’est possible. Commencez une nouvelle partie."],
["Gewonnen!","You won!","Gewonnen!","Gagné !"],
["Het bekende kaartspel. Leg alle kaarten op volgorde op de vier stapels, van aas tot heer.","The well-known card game. Put all the cards in order on the four piles, from ace to king.","Das bekannte Kartenspiel. Legen Sie alle Karten der Reihe nach auf die vier Stapel, vom Ass bis zum König.","Le célèbre jeu de cartes. Rangez toutes les cartes dans l’ordre sur les quatre piles, de l’as au roi."],
["Het doel: leg alle kaarten op de vier stapels rechtsboven. Per kleur (♥ ♦ ♣ ♠), van aas tot heer.","The goal: put all the cards on the four piles at the top right. Per suit (♥ ♦ ♣ ♠), from ace to king.","Das Ziel: Legen Sie alle Karten auf die vier Stapel oben rechts. Pro Farbe (♥ ♦ ♣ ♠), vom Ass bis zum König.","Le but : placer toutes les cartes sur les quatre piles en haut à droite. Par couleur (♥ ♦ ♣ ♠), de l’as au roi."],
["Het huidige spel stopt dan.","The current game will then stop.","Das aktuelle Spiel endet dann.","La partie en cours s’arrêtera."],
["Het spel opent over het hele scherm, met grote kaarten.","The game opens full screen, with large cards.","Das Spiel öffnet sich im Vollbild, mit großen Karten.","Le jeu s’ouvre en plein écran, avec de grandes cartes."],
["In de zeven kolommen legt u kaarten aflopend neer, steeds om en om rood en zwart. Bijvoorbeeld: een rode 7 op een zwarte 8.","In the seven columns you lay cards in descending order, alternating red and black. For example: a red 7 on a black 8.","In den sieben Spalten legen Sie Karten absteigend ab, immer abwechselnd rot und schwarz. Zum Beispiel: eine rote 7 auf eine schwarze 8.","Dans les sept colonnes, vous posez les cartes en ordre décroissant, en alternant rouge et noir. Par exemple : un 7 rouge sur un 8 noir."],
["Ja, nieuw spel","Yes, new game","Ja, neues Spiel","Oui, nouvelle partie"],
["Klik nog eens op dezelfde kaart om hem ergens anders neer te leggen.","Click the same card again to put it somewhere else.","Klicken Sie noch einmal auf dieselbe Karte, um sie woanders hinzulegen.","Cliquez à nouveau sur la même carte pour la poser ailleurs."],
["Klik op de stapel linksboven voor een nieuwe kaart.","Click the pile at the top left for a new card.","Klicken Sie auf den Stapel oben links für eine neue Karte.","Cliquez sur la pioche en haut à gauche pour une nouvelle carte."],
["Klik op een kaart: hij gaat vanzelf naar een goede plek.","Click a card: it goes to a good spot by itself.","Klicken Sie auf eine Karte: Sie geht von selbst an einen guten Platz.","Cliquez sur une carte : elle va toute seule au bon endroit."],
["Kunt u niets meer? Klik dan op de stapel linksboven voor een nieuwe kaart. Is de stapel op, klik dan nog eens om opnieuw te beginnen.","Stuck? Then click the pile at the top left for a new card. When the pile is empty, click again to start over.","Kommen Sie nicht weiter? Dann klicken Sie auf den Stapel oben links für eine neue Karte. Ist der Stapel leer, klicken Sie noch einmal, um neu anzufangen.","Bloqué ? Cliquez sur la pioche en haut à gauche pour une nouvelle carte. Quand la pioche est vide, cliquez encore pour recommencer."],
["Nee, verder spelen","No, keep playing","Nein, weiterspielen","Non, continuer"],
["Nieuw spel","New game","Neues Spiel","Nouvelle partie"],
["Nieuw spel beginnen?","Start a new game?","Neues Spiel beginnen?","Commencer une nouvelle partie ?"],
["Nog een keer","One more time","Noch einmal","Encore une fois"],
["Op een lege kolom mag alleen een heer (H).","Only a king (K) may go on an empty column.","Auf eine leere Spalte darf nur ein König (K).","Seul un roi (R) peut aller sur une colonne vide."],
["Spelregels","Rules","Spielregeln","Règles du jeu"],
["Spelregels van patience","Rules of patience","Spielregeln von Patience","Règles de la patience"],
["Stapel leeg: klik om opnieuw te beginnen","Pile empty: click to start over","Stapel leer: klicken, um neu anzufangen","Pioche vide : cliquez pour recommencer"],
["Stapel: klik om een kaart om te draaien (nog {0})","Pile: click to turn over a card ({0} left)","Stapel: klicken, um eine Karte umzudrehen (noch {0})","Pioche : cliquez pour retourner une carte (encore {0})"],
["Tip","Tip","Tipp","Astuce"],
["U deed er {0} minuten en {1} seconden over, in {2} zetten.","It took you {0} minutes and {1} seconds, in {2} moves.","Sie haben {0} Minuten und {1} Sekunden gebraucht, in {2} Zügen.","Vous avez mis {0} minutes et {1} secondes, en {2} coups."],
["U mag ook een hele rij open kaarten tegelijk verplaatsen.","You may also move a whole row of face-up cards at once.","Sie dürfen auch eine ganze Reihe offener Karten auf einmal verschieben.","Vous pouvez aussi déplacer d’un coup toute une série de cartes visibles."],
["Vast? Klik op ‘Tip’, of zet een zet terug.","Stuck? Click ‘Tip’, or undo a move.","Kommen Sie nicht weiter? Klicken Sie auf ‚Tipp‘ oder nehmen Sie einen Zug zurück.","Bloqué ? Cliquez sur « Astuce » ou annulez un coup."],
["Verder met het vorige spel","Continue the previous game","Mit dem vorigen Spiel weitermachen","Reprendre la partie précédente"],
["Zet terug","Undo move","Zug zurück","Annuler le coup"],
["Het programma is afgesloten","The program has been closed","Das Programm wurde beendet","Le programme est fermé"],
["Het programma wordt gesloten. Uw bewaarde artikelen en instellingen blijven bewaard. Tot de volgende keer!","The program is closing. Your saved articles and settings are kept. See you next time!","Das Programm wird beendet. Ihre gespeicherten Artikel und Einstellungen bleiben erhalten. Bis zum nächsten Mal!","Le programme se ferme. Vos articles enregistrés et vos réglages sont conservés. À bientôt !"],
["Ja, afsluiten","Yes, close","Ja, beenden","Oui, quitter"],
["Nee, blijven","No, stay","Nein, bleiben","Non, rester"],
["U kunt dit venster nu sluiten.","You can close this window now.","Sie können dieses Fenster jetzt schließen.","Vous pouvez fermer cette fenêtre."],
["Volledig scherm","Full screen","Vollbild","Plein écran"],
["Volledig scherm uit","Exit full screen","Vollbild beenden","Quitter le plein écran"],
["Volledig scherm. Druk op F11 of Esc om terug te gaan.","Full screen. Press F11 or Esc to go back.","Vollbild. Drücken Sie F11 oder Esc, um zurückzukehren.","Plein écran. Appuyez sur F11 ou Échap pour revenir."],
["Weer een gewoon venster","Back to a normal window","Wieder ein normales Fenster","Retour à une fenêtre normale"],
["Weet u zeker dat u wilt afsluiten?","Are you sure you want to close?","Möchten Sie wirklich beenden?","Voulez-vous vraiment quitter ?"],
["A+ Groter","A+ Larger","A+ Größer","A+ Plus grand"],
["Afgelopen week","Past week","Letzte Woche","Semaine passée"],
["Alles bekijken","See all","Alle ansehen","Tout voir"],
["Alles gelezen","All read","Alles gelesen","Tout est lu"],
["Alles terugzetten","Reset everything","Alles zurücksetzen","Tout réinitialiser"],
["A− Kleiner","A− Smaller","A− Kleiner","A− Plus petit"],
["Bedankt. U krijgt meer berichten zoals dit.","Thank you. You will get more articles like this.","Danke. Sie bekommen mehr Meldungen wie diese.","Merci. Vous recevrez plus d’articles de ce type."],
["Bedankt. U krijgt minder berichten zoals dit.","Thank you. You will get fewer articles like this.","Danke. Sie bekommen weniger Meldungen wie diese.","Merci. Vous recevrez moins d’articles de ce type."],
["Begin met typen, bijvoorbeeld Zwolle","Start typing, for example London","Beginnen Sie zu tippen, zum Beispiel München","Commencez à taper, par exemple Lyon"],
["Belangrijkste nieuws","Top news","Wichtigste Nachrichten","L’essentiel de l’actualité"],
["Bericht {0}","Article {0}","Meldung {0}","Article {0}"],
["Berichten die bij uw interesses passen. Onder elk artikel kunt u aangeven of u meer of minder van dat soort nieuws wilt.","Articles that match your interests. Below each article you can say whether you want more or less of that kind of news.","Meldungen, die zu Ihren Interessen passen. Unter jedem Artikel können Sie angeben, ob Sie mehr oder weniger solcher Nachrichten möchten.","Des articles qui correspondent à vos centres d’intérêt. Sous chaque article, vous pouvez indiquer si vous voulez plus ou moins de ce type d’actualité."],
["Bewaard","Saved","Gespeichert","Enregistrés"],
["Bewaard. U vindt het terug onder ‘Bewaard’.","Saved. You will find it under ‘Saved’.","Gespeichert. Sie finden es unter ‚Gespeichert‘.","Enregistré. Vous le retrouverez sous « Enregistrés »."],
["Bewaren","Save","Speichern","Enregistrer"],
["Bewaren.","Save.","Speichern.","Enregistrer."],
["Bewegingen en vloeiende overgangen","Movement and smooth transitions","Bewegungen und fließende Übergänge","Mouvements et transitions fluides"],
["Bij dit bericht is helaas geen tekst beschikbaar.","Unfortunately there is no text available for this article.","Zu dieser Meldung ist leider kein Text verfügbar.","Malheureusement, aucun texte n’est disponible pour cet article."],
["Bij ‘Voor u’ ziet u berichten die hierbij passen.","Under ‘For you’ you will see articles that match.","Unter ‚Für Sie‘ sehen Sie passende Meldungen.","Dans « Pour vous », vous verrez les articles qui correspondent."],
["Bovenaan ziet u het belangrijkste nieuws met een grote foto. Met de pijlen bladert u verder. Klik op de foto om het bericht te lezen.","At the top you see the most important news with a large photo. Use the arrows to browse. Click the photo to read the article.","Oben sehen Sie die wichtigsten Nachrichten mit einem großen Foto. Mit den Pfeilen blättern Sie weiter. Klicken Sie auf das Foto, um die Meldung zu lesen.","En haut, vous voyez l’actualité principale avec une grande photo. Les flèches permettent de faire défiler. Cliquez sur la photo pour lire l’article."],
["Bron: {0}","Source: {0}","Quelle: {0}","Source : {0}"],
["Controleer of de computer verbonden is met internet.","Check that the computer is connected to the internet.","Prüfen Sie, ob der Computer mit dem Internet verbunden ist.","Vérifiez que l’ordinateur est connecté à internet."],
["Controleer of de computer verbonden is met internet. Uw bewaarde artikelen en oud nieuws kunt u wel bekijken.","Check that the computer is connected to the internet. You can still read your saved articles and older news.","Prüfen Sie, ob der Computer mit dem Internet verbunden ist. Ihre gespeicherten Artikel und ältere Nachrichten können Sie trotzdem ansehen.","Vérifiez que l’ordinateur est connecté à internet. Vous pouvez quand même consulter vos articles enregistrés et les anciennes actualités."],
["Controleren op een nieuwe versie","Check for a new version","Nach neuer Version suchen","Rechercher une nouvelle version"],
["Dan ziet u hier het nieuws van uw eigen regionale omroep.","Then you will see news from your own regional broadcaster here.","Dann sehen Sie hier die Nachrichten Ihres regionalen Senders.","Vous verrez alors ici l’actualité de votre région."],
["Dan ziet u hier het weer voor uw eigen plaats.","Then you will see the weather for your own town here.","Dann sehen Sie hier das Wetter für Ihren Ort.","Vous verrez alors ici la météo de votre ville."],
["De app bewaart automatisch al het nieuws dat hij ophaalt. Hoe langer u de app gebruikt, hoe meer u hier terugvindt.","The app automatically keeps all the news it fetches. The longer you use the app, the more you will find here.","Die App speichert automatisch alle Nachrichten, die sie abruft. Je länger Sie die App nutzen, desto mehr finden Sie hier.","L’application conserve automatiquement toutes les actualités qu’elle récupère. Plus vous l’utilisez, plus vous en trouverez ici."],
["De app kon niet starten","The app could not start","Die App konnte nicht starten","L’application n’a pas pu démarrer"],
["De belangrijkste koppen voorlezen","Read the top headlines aloud","Die wichtigsten Schlagzeilen vorlesen","Lire les gros titres à voix haute"],
["De instellingen zijn opgeslagen","The settings have been saved","Die Einstellungen wurden gespeichert","Les réglages ont été enregistrés"],
["De instellingen zijn teruggezet","The settings have been reset","Die Einstellungen wurden zurückgesetzt","Les réglages ont été réinitialisés"],
["De komende 24 uur","The next 24 hours","Die nächsten 24 Stunden","Les prochaines 24 heures"],
["De komende dagen","The coming days","Die nächsten Tage","Les prochains jours"],
["De letters, kleuren, onderwerpen en andere instellingen worden teruggezet. Uw woonplaats, interesses en bewaarde artikelen blijven bewaard.","Text size, colours, topics and other settings will be reset. Your home town, interests and saved articles are kept.","Schrift, Farben, Themen und andere Einstellungen werden zurückgesetzt. Ihr Wohnort, Ihre Interessen und gespeicherten Artikel bleiben erhalten.","Le texte, les couleurs, les sujets et les autres réglages seront réinitialisés. Votre ville, vos centres d’intérêt et vos articles enregistrés sont conservés."],
["De map kon niet worden geopend","The folder could not be opened","Der Ordner konnte nicht geöffnet werden","Le dossier n’a pas pu être ouvert"],
["De natuurlijke stemmen zijn op deze computer nog niet geïnstalleerd. Ze komen er vanzelf bij als het programma opnieuw gemaakt wordt met maak_exe.bat (of: pip install edge-tts).","The natural voices are not yet installed on this computer. They will be added automatically when the program is rebuilt with maak_exe.bat (or: pip install edge-tts).","Die natürlichen Stimmen sind auf diesem Computer noch nicht installiert. Sie kommen automatisch dazu, wenn das Programm mit maak_exe.bat neu erstellt wird (oder: pip install edge-tts).","Les voix naturelles ne sont pas encore installées sur cet ordinateur. Elles seront ajoutées automatiquement si le programme est recréé avec maak_exe.bat (ou : pip install edge-tts)."],
["De rest van het artikel wordt opgehaald…","Fetching the rest of the article…","Der Rest des Artikels wird geladen…","Chargement de la suite de l’article…"],
["De selectie kon niet worden gemaakt","The selection could not be made","Die Auswahl konnte nicht erstellt werden","La sélection n’a pas pu être faite"],
["De tekst wordt opgehaald…","Fetching the text…","Der Text wird geladen…","Chargement du texte…"],
["De voorpagina kon niet worden geladen","The front page could not be loaded","Die Startseite konnte nicht geladen werden","La page d’accueil n’a pas pu être chargée"],
["De voorpagina wordt klaargezet…","Getting the front page ready…","Die Startseite wird vorbereitet…","Préparation de la page d’accueil…"],
["Delen","Share","Teilen","Partager"],
["Delen.","Share.","Teilen.","Partager."],
["Deze artikelen blijven bewaard. U kunt ze ook zonder internet lezen.","These articles stay saved. You can read them without internet too.","Diese Artikel bleiben gespeichert. Sie können sie auch ohne Internet lesen.","Ces articles restent enregistrés. Vous pouvez aussi les lire sans internet."],
["Dit artikel kon niet worden geopend","This article could not be opened","Dieser Artikel konnte nicht geöffnet werden","Cet article n’a pas pu être ouvert"],
["E-mailadres van een helper, bijvoorbeeld een kind of kleinkind","E-mail address of a helper, for example a child or grandchild","E-Mail-Adresse einer Hilfsperson, zum Beispiel eines Kindes oder Enkelkindes","Adresse e-mail d’une personne qui vous aide, par exemple un enfant ou petit-enfant"],
["Eenvoudige weergave: alleen grote knoppen","Simple view: large buttons only","Einfache Ansicht: nur große Schaltflächen","Affichage simple : uniquement de grands boutons"],
["Eigen onderwerpen","Your own topics","Eigene Themen","Vos propres sujets"],
["Elke 10 minuten","Every 10 minutes","Alle 10 Minuten","Toutes les 10 minutes"],
["Elke 15 minuten","Every 15 minutes","Alle 15 Minuten","Toutes les 15 minutes"],
["Elke 30 minuten","Every 30 minutes","Alle 30 Minuten","Toutes les 30 minutes"],
["Elke dag een nieuwe sudoku en woordzoeker.","A new sudoku and word search every day.","Jeden Tag ein neues Sudoku und Suchsel.","Chaque jour un nouveau sudoku et des mots mêlés."],
["Er is een proefmelding gestuurd","A test notification has been sent","Eine Testbenachrichtigung wurde gesendet","Une notification de test a été envoyée"],
["Er zijn op dit moment geen nieuwe berichten voor u. Kijk straks nog eens.","There are no new articles for you right now. Have another look later.","Zurzeit gibt es keine neuen Meldungen für Sie. Schauen Sie später noch einmal.","Il n’y a pas de nouvel article pour vous pour l’instant. Revenez un peu plus tard."],
["Er {0} sinds uw vorige bezoek.","There {0} since your last visit.","Seit Ihrem letzten Besuch {0}.","Depuis votre dernière visite, il y a {0}."],
["Files van de ANWB","Traffic jams from the ANWB","Staus vom ANWB","Bouchons de l’ANWB"],
["Foto's tonen","Show photos","Fotos anzeigen","Afficher les photos"],
["Foto: {0}","Photo: {0}","Foto: {0}","Photo : {0}"],
["Fout","Error","Fehler","Erreur"],
["Geen plaats gevonden die zo begint. Controleer de spelling.","No place found that starts like that. Check the spelling.","Kein Ort gefunden, der so anfängt. Prüfen Sie die Schreibweise.","Aucune ville ne commence ainsi. Vérifiez l’orthographe."],
["Geen plaats gevonden. Controleer de spelling of probeer een grotere plaats in de buurt.","No place found. Check the spelling or try a larger place nearby.","Kein Ort gefunden. Prüfen Sie die Schreibweise oder versuchen Sie einen größeren Ort in der Nähe.","Aucune ville trouvée. Vérifiez l’orthographe ou essayez une ville plus grande à proximité."],
["Gekozen op basis van uw interesses en wat u eerder las","Chosen based on your interests and what you read before","Ausgewählt nach Ihren Interessen und dem, was Sie zuvor gelesen haben","Choisi selon vos centres d’intérêt et vos lectures précédentes"],
["Gele letters op zwart","Yellow letters on black","Gelbe Schrift auf Schwarz","Lettres jaunes sur fond noir"],
["Gelezen","Read","Gelesen","Lu"],
["Geluiden en beweging","Sounds and movement","Töne und Bewegung","Sons et mouvements"],
["Geluidjes laten horen","Play sounds","Töne abspielen","Jouer des sons"],
["Gisteren","Yesterday","Gestern","Hier"],
["Goedemorgen! Het is nu 09:45. Vandaag wordt het 8°, met 40% kans op regen. Feyenoord won gisteren met 2-1.","Good morning! It is now 09:45. Today it will be 8°, with a 40% chance of rain. Your team won 2-1 yesterday.","Guten Morgen! Es ist jetzt 09:45 Uhr. Heute werden es 8°, mit 40 % Regenwahrscheinlichkeit. Ihr Verein hat gestern 2:1 gewonnen.","Bonjour ! Il est 09h45. Aujourd’hui il fera 8°, avec 40 % de risque de pluie. Votre équipe a gagné 2-1 hier."],
["Grootte van de letters","Text size","Schriftgröße","Taille du texte"],
["Grotere letters.","Larger text.","Größere Schrift.","Texte plus grand."],
["Het artikel wordt geopend…","Opening the article…","Der Artikel wird geöffnet…","Ouverture de l’article…"],
["Het belangrijkste nieuws van dit moment","The most important news right now","Die wichtigsten Nachrichten im Moment","L’actualité la plus importante du moment"],
["Het is {0}.{1}","It is {0}.{1}","Es ist {0}.{1}","Il est {0}.{1}"],
["Het nieuws is bijgewerkt","The news has been updated","Die Nachrichten wurden aktualisiert","Les actualités ont été mises à jour"],
["Het nieuws wordt opgehaald…","Fetching the news…","Die Nachrichten werden geladen…","Chargement des actualités…"],
["Het nieuws wordt verzameld…","Collecting the news…","Die Nachrichten werden gesammelt…","Collecte des actualités…"],
["Het nieuws wordt voor het eerst verzameld. Dit duurt een halve minuut…","Collecting the news for the first time. This takes about half a minute…","Die Nachrichten werden zum ersten Mal gesammelt. Das dauert etwa eine halbe Minute…","Première collecte des actualités. Cela prend environ une demi-minute…"],
["Het weer in {0}","The weather in {0}","Das Wetter in {0}","La météo à {0}"],
["Het weer kon niet worden opgehaald","The weather could not be loaded","Das Wetter konnte nicht abgerufen werden","La météo n’a pas pu être chargée"],
["Het weer wordt opgehaald…","Fetching the weather…","Das Wetter wird geladen…","Chargement de la météo…"],
["Hier staat nog niets","Nothing here yet","Hier ist noch nichts","Rien pour l’instant"],
["Hiermee kiest de app de berichten bij ‘Voor u’.","The app uses this to choose the articles under ‘For you’.","Damit wählt die App die Meldungen unter ‚Für Sie‘ aus.","L’application s’en sert pour choisir les articles de « Pour vous »."],
["Hoe hard?","How loud?","Wie laut?","Quel volume ?"],
["Hoog contrast: gele letters op zwart","High contrast: yellow letters on black","Hoher Kontrast: gelbe Schrift auf Schwarz","Contraste élevé : lettres jaunes sur fond noir"],
["Hulp","Help","Hilfe","Aide"],
["Hulp en problemen","Help and problems","Hilfe und Probleme","Aide et problèmes"],
["In het kort","In brief","Kurz gefasst","En bref"],
["Ingesteld: {0} ({1}).","Set: {0} ({1}).","Eingestellt: {0} ({1}).","Défini : {0} ({1})."],
["Instellingen","Settings","Einstellungen","Réglages"],
["Instellingen terugzetten","Reset settings","Einstellungen zurücksetzen","Réinitialiser les réglages"],
["Instellingen terugzetten?","Reset settings?","Einstellungen zurücksetzen?","Réinitialiser les réglages ?"],
["Interesses aanpassen","Change interests","Interessen ändern","Modifier les centres d’intérêt"],
["Interesses kiezen","Choose interests","Interessen wählen","Choisir des centres d’intérêt"],
["Is er per ongeluk iets vreemds ingesteld? Hiermee zet u de weergave en instellingen terug zoals ze eerst waren. Uw woonplaats, interesses en bewaarde artikelen blijven bewaard.","Has something strange been set by accident? This puts the display and settings back the way they were. Your home town, interests and saved articles are kept.","Ist aus Versehen etwas Seltsames eingestellt? Damit setzen Sie Ansicht und Einstellungen auf den Anfangszustand zurück. Ihr Wohnort, Ihre Interessen und gespeicherten Artikel bleiben erhalten.","Un réglage étrange a été fait par erreur ? Ceci remet l’affichage et les réglages comme au départ. Votre ville, vos centres d’intérêt et vos articles enregistrés sont conservés."],
["Ja, meer van dit soort","Yes, more like this","Ja, mehr davon","Oui, plus de ce genre"],
["Ja, terugzetten","Yes, reset","Ja, zurücksetzen","Oui, réinitialiser"],
["Kies de stem die u het prettigst vindt. Klik op ‘Luister’ om de stem te horen.","Choose the voice you like best. Click ‘Listen’ to hear the voice.","Wählen Sie die Stimme, die Ihnen am besten gefällt. Klicken Sie auf ‚Anhören‘, um die Stimme zu hören.","Choisissez la voix que vous préférez. Cliquez sur « Écouter » pour l’entendre."],
["Kies eerst uw woonplaats uit de lijst","First choose your home town from the list","Wählen Sie zuerst Ihren Wohnort aus der Liste","Choisissez d’abord votre ville dans la liste"],
["Kies wat u interessant vindt. Dan ziet u bij ‘Voor u’ berichten die bij u passen.","Choose what you find interesting. Then under ‘For you’ you will see articles that suit you.","Wählen Sie, was Sie interessiert. Dann sehen Sie unter ‚Für Sie‘ passende Meldungen.","Choisissez ce qui vous intéresse. Vous verrez alors dans « Pour vous » des articles adaptés."],
["Kies wat voor u het prettigst leest. U ziet het meteen. ‘Automatisch’ volgt de instelling van Windows.","Choose what is most comfortable to read. You will see it straight away. ‘Automatic’ follows the Windows setting.","Wählen Sie, was sich für Sie am angenehmsten liest. Sie sehen es sofort. ‚Automatisch‘ folgt der Windows-Einstellung.","Choisissez ce qui est le plus agréable à lire. Le changement est immédiat. « Automatique » suit le réglage de Windows."],
["Kies welke onderwerpen bovenaan en in het menu staan.","Choose which topics are at the top and in the menu.","Wählen Sie, welche Themen oben und im Menü stehen.","Choisissez les sujets affichés en haut et dans le menu."],
["Kijk straks nog eens.","Have another look later.","Schauen Sie später noch einmal.","Revenez un peu plus tard."],
["Klik bovenaan op ‘Zoeken’. Typ een woord, of kies een dag.","Click ‘Search’ at the top. Type a word, or choose a day.","Klicken Sie oben auf ‚Suchen‘. Geben Sie ein Wort ein oder wählen Sie einen Tag.","Cliquez sur « Rechercher » en haut. Tapez un mot ou choisissez un jour."],
["Klik in een artikel op ‘Bewaren’. U vindt het terug onder ‘Bewaard’, ook zonder internet.","In an article, click ‘Save’. You will find it under ‘Saved’, even without internet.","Klicken Sie in einem Artikel auf ‚Speichern‘. Sie finden ihn unter ‚Gespeichert‘, auch ohne Internet.","Dans un article, cliquez sur « Enregistrer ». Vous le retrouverez dans « Enregistrés », même sans internet."],
["Klik in een artikel op ‘Delen’ om het per e-mail naar familie of vrienden te sturen.","In an article, click ‘Share’ to send it by e-mail to family or friends.","Klicken Sie in einem Artikel auf ‚Teilen‘, um ihn per E-Mail an Familie oder Freunde zu senden.","Dans un article, cliquez sur « Partager » pour l’envoyer par e-mail à votre famille ou à vos amis."],
["Klik op alles wat u leuk vindt. U kunt het later altijd veranderen.","Click everything you like. You can always change it later.","Klicken Sie alles an, was Ihnen gefällt. Sie können es später jederzeit ändern.","Cliquez sur tout ce qui vous plaît. Vous pourrez toujours changer plus tard."],
["Klik op een knop in de rij bovenaan, bijvoorbeeld Sport. Met ‘Menu’ linksboven ziet u alles op een rij.","Click a button in the row at the top, for example Sport. ‘Menu’ at the top left shows everything in a list.","Klicken Sie auf eine Schaltfläche in der oberen Reihe, zum Beispiel Sport. Mit ‚Menü‘ oben links sehen Sie alles auf einen Blick.","Cliquez sur un bouton de la rangée du haut, par exemple Sport. « Menu » en haut à gauche affiche tout."],
["Klik op uw woonplaats:","Click your home town:","Klicken Sie auf Ihren Wohnort:","Cliquez sur votre ville :"],
["Klik op ‘Voorlezen’. Met ‘Stoppen’ onderaan stopt het voorlezen.","Click ‘Read aloud’. ‘Stop’ at the bottom stops the reading.","Klicken Sie auf ‚Vorlesen‘. Mit ‚Stopp‘ unten hört das Vorlesen auf.","Cliquez sur « Lire à voix haute ». « Arrêter » en bas arrête la lecture."],
["Klik voor alle wedstrijden en live meeluisteren","Click for all matches and live radio","Klicken für alle Spiele und Live-Radio","Cliquez pour tous les matchs et la radio en direct"],
["Klik voor goals, kaarten en opstelling","Click for goals, cards and line-up","Klicken für Tore, Karten und Aufstellung","Cliquez pour les buts, les cartons et la composition"],
["Koppen voorlezen","Read headlines aloud","Schlagzeilen vorlesen","Lire les titres à voix haute"],
["Laat horen","Play","Abspielen","Écouter"],
["Langzaam","Slow","Langsam","Lent"],
["Lees ook","Read also","Lesen Sie auch","À lire aussi"],
["Leesgeschiedenis en aanbevelingen wissen","Clear reading history and recommendations","Leseverlauf und Empfehlungen löschen","Effacer l’historique de lecture et les recommandations"],
["Letters en weergave","Text and display","Schrift und Ansicht","Texte et affichage"],
["Letters groter","Larger text","Größere Schrift","Texte plus grand"],
["Letters kleiner","Smaller text","Kleinere Schrift","Texte plus petit"],
["Licht of donker","Light or dark","Hell oder dunkel","Clair ou sombre"],
["Luid","Loud","Laut","Fort"],
["Luister","Listen","Anhören","Écouter"],
["Luister live naar de radio, of laat de app het nieuws één voor één voorlezen.","Listen to live radio, or let the app read the news aloud one by one.","Hören Sie live Radio, oder lassen Sie sich die Nachrichten nacheinander vorlesen.","Écoutez la radio en direct, ou laissez l’application lire les actualités une par une."],
["Luisteren.","Listen.","Anhören.","Écouter."],
["Map met het logboek openen","Open the folder with the log","Ordner mit dem Protokoll öffnen","Ouvrir le dossier du journal"],
["Meescrollen en de alinea laten oplichten tijdens het voorlezen","Scroll along and highlight the paragraph while reading aloud","Beim Vorlesen mitscrollen und den Absatz hervorheben","Faire défiler et surligner le paragraphe pendant la lecture"],
["Meestal kiest de app deze vanzelf.","The app usually chooses this by itself.","Meistens wählt die App das von selbst.","L’application le choisit généralement toute seule."],
["Meldingen bij belangrijk nieuws","Notifications for important news","Benachrichtigungen bei wichtigen Nachrichten","Notifications pour l’actualité importante"],
["Meldingen werken niet op deze computer","Notifications do not work on this computer","Benachrichtigungen funktionieren auf diesem Computer nicht","Les notifications ne fonctionnent pas sur cet ordinateur"],
["Menu","Menu","Menü","Menu"],
["Menu openen","Open menu","Menü öffnen","Ouvrir le menu"],
["Menu sluiten","Close menu","Menü schließen","Fermer le menu"],
["Met de knop ‘Terug’ of de Esc-toets gaat u terug.","The ‘Back’ button or the Esc key takes you back.","Mit der Schaltfläche ‚Zurück‘ oder der Esc-Taste gehen Sie zurück.","Le bouton « Retour » ou la touche Échap vous ramène en arrière."],
["Mijn regio","My region","Meine Region","Ma région"],
["Muziek en nieuws","Music and news","Musik und Nachrichten","Musique et infos"],
["NOS Nieuws","News","Nachrichten","Actualités"],
["NPO 1, 2 en 3 live","Live TV","Fernsehen live","TV en direct"],
["Naar het begin","To the start","Zum Anfang","Au début"],
["Naar links","To the left","Nach links","Vers la gauche"],
["Naar rechts","To the right","Nach rechts","Vers la droite"],
["Nee, minder van dit soort","No, less like this","Nein, weniger davon","Non, moins de ce genre"],
["Net binnen","Just in","Gerade eingetroffen","À l’instant"],
["Net binnen.","Just in.","Gerade eingetroffen.","À l’instant."],
["Niet","Not","Nicht","Non"],
["Niet meer bewaard","No longer saved","Nicht mehr gespeichert","N’est plus enregistré"],
["Niets gevonden","Nothing found","Nichts gefunden","Rien trouvé"],
["Nieuw","New","Neu","Nouveau"],
["Nieuwe artikelen sinds uw vorige bezoek","New articles since your last visit","Neue Meldungen seit Ihrem letzten Besuch","Nouveaux articles depuis votre dernière visite"],
["Nieuws van de NOS en de regionale omroepen. Het weer komt van Open-Meteo.","News from public broadcasters and regional stations. The weather comes from Open-Meteo.","Nachrichten öffentlich-rechtlicher und regionaler Sender. Das Wetter kommt von Open-Meteo.","Actualités des médias publics et régionaux. La météo provient d’Open-Meteo."],
["Nieuws vanzelf bijwerken","Update the news automatically","Nachrichten automatisch aktualisieren","Mettre à jour les actualités automatiquement"],
["Nieuws voor Iedereen","News for Everyone","Nachrichten für alle","Actualités pour tous"],
["Nieuws voor Iedereen, naar de voorpagina","News for Everyone, to the front page","Nachrichten für alle, zur Startseite","Actualités pour tous, vers la page d’accueil"],
["Nieuws voor Iedereen, versie {0}. Nieuws van de NOS en de regionale omroepen, het weer van Open-Meteo, weerwaarschuwingen van MeteoAlarm.","News for Everyone, version {0}. News from public and regional broadcasters, weather from Open-Meteo, weather warnings from MeteoAlarm.","Nachrichten für alle, Version {0}. Nachrichten öffentlich-rechtlicher und regionaler Sender, Wetter von Open-Meteo, Unwetterwarnungen von MeteoAlarm.","Actualités pour tous, version {0}. Actualités des médias publics et régionaux, météo d’Open-Meteo, alertes météo de MeteoAlarm."],
["Normaal","Normal","Normal","Normal"],
["Ochtendoverzicht en meldingen","Morning overview and notifications","Morgenübersicht und Benachrichtigungen","Résumé du matin et notifications"],
["Ochtendoverzicht laten zien","Show the morning overview","Morgenübersicht anzeigen","Afficher le résumé du matin"],
["Ochtendoverzicht nu bekijken","View the morning overview now","Morgenübersicht jetzt ansehen","Voir le résumé du matin maintenant"],
["Of kies een dag","Or choose a day","Oder wählen Sie einen Tag","Ou choisissez un jour"],
["Om {0}. {1}.","At {0}. {1}.","Um {0}. {1}.","À {0}. {1}."],
["Onderwerpen","Topics","Themen","Sujets"],
["Onderwerpen.","Topics.","Themen.","Sujets."],
["Open een artikel en klik bovenaan op ‘Bewaren’. Dan vindt u het hier terug.","Open an article and click ‘Save’ at the top. Then you will find it here.","Öffnen Sie einen Artikel und klicken Sie oben auf ‚Speichern‘. Dann finden Sie ihn hier.","Ouvrez un article et cliquez sur « Enregistrer » en haut. Vous le retrouverez ici."],
["Open het menu en klik op A+. Bij Instellingen kiest u een lichte of donkere weergave, of de eenvoudige weergave met alleen grote knoppen.","Open the menu and click A+. In Settings you can choose a light or dark display, or the simple view with only large buttons.","Öffnen Sie das Menü und klicken Sie auf A+. In den Einstellungen wählen Sie eine helle oder dunkle Ansicht oder die einfache Ansicht mit nur großen Schaltflächen.","Ouvrez le menu et cliquez sur A+. Dans les réglages, vous pouvez choisir un affichage clair ou sombre, ou l’affichage simple avec uniquement de grands boutons."],
["Opslaan","Save","Speichern","Enregistrer"],
["Oud nieuws zoeken","Search old news","Alte Nachrichten suchen","Rechercher d’anciennes actualités"],
["Oud nieuws zoeken.","Search old news.","Alte Nachrichten suchen.","Rechercher d’anciennes actualités."],
["Over deze app","About this app","Über diese App","À propos de cette application"],
["Pas de app aan zoals u het prettig vindt.","Adjust the app the way you like it.","Passen Sie die App so an, wie Sie es mögen.","Réglez l’application à votre convenance."],
["Privacy","Privacy","Datenschutz","Confidentialité"],
["Probeer een ander of korter woord. Het archief bevat alleen nieuws sinds u de app gebruikt.","Try a different or shorter word. The archive only contains news since you started using the app.","Versuchen Sie ein anderes oder kürzeres Wort. Das Archiv enthält nur Nachrichten seit Sie die App nutzen.","Essayez un autre mot ou un mot plus court. L’archive ne contient que les actualités depuis que vous utilisez l’application."],
["Proefmelding sturen","Send a test notification","Testbenachrichtigung senden","Envoyer une notification de test"],
["Puzzels.","Puzzles.","Rätsel.","Jeux."],
["Regen in de komende twee uur","Rain in the next two hours","Regen in den nächsten zwei Stunden","Pluie dans les deux prochaines heures"],
["Regenradar van Nederland","Rain radar of the Netherlands","Regenradar der Niederlande","Radar de pluie des Pays-Bas"],
["Regenradar:","Rain radar:","Regenradar:","Radar de pluie :"],
["Regionaal nieuws van {0}.","Regional news from {0}.","Regionale Nachrichten von {0}.","Actualités régionales de {0}."],
["Schaken, dammen, sudoku","Chess, draughts, sudoku","Schach, Dame, Sudoku","Échecs, dames, sudoku"],
["Snel","Fast","Schnell","Rapide"],
["Snel naar","Quick links","Schnell zu","Accès rapide"],
["Snelheid","Speed","Geschwindigkeit","Vitesse"],
["Spellen","Games","Spiele","Jeux"],
["Teletekst.","Teletext.","Videotext.","Télétexte."],
["Terug.","Back.","Zurück.","Retour."],
["Test alle onderdelen, of maak een rapport dat u naar een helper kunt sturen.","Test all parts, or create a report you can send to a helper.","Testen Sie alle Teile oder erstellen Sie einen Bericht für eine Hilfsperson.","Testez tous les éléments, ou créez un rapport à envoyer à une personne qui vous aide."],
["Typ de eerste letters van uw woonplaats en kies hem uit de lijst.","Type the first letters of your home town and choose it from the list.","Tippen Sie die ersten Buchstaben Ihres Wohnorts und wählen Sie ihn aus der Liste.","Tapez les premières lettres de votre ville et choisissez-la dans la liste."],
["Typ een paginanummer met de grote cijfertoetsen, net als met de afstandsbediening.","Type a page number with the large number keys, just like with the remote control.","Geben Sie eine Seitenzahl mit den großen Zifferntasten ein, wie mit der Fernbedienung.","Tapez un numéro de page avec les grandes touches chiffrées, comme avec la télécommande."],
["Typ een woord, bijvoorbeeld een plaatsnaam","Type a word, for example a place name","Geben Sie ein Wort ein, zum Beispiel einen Ortsnamen","Tapez un mot, par exemple un nom de ville"],
["Typ zelf woorden, gescheiden door een komma. Bijvoorbeeld: Elfstedentocht, PEC Zwolle, tuinieren","Type your own words, separated by a comma. For example: Wimbledon, gardening, Liverpool","Geben Sie eigene Wörter ein, durch Komma getrennt. Zum Beispiel: Bundesliga, Garten, Bayern München","Tapez vos propres mots, séparés par une virgule. Par exemple : Tour de France, jardinage, Marseille"],
["U heeft nog geen interesses gekozen. Kies wat u leuk vindt, dan passen de berichten beter bij u.","You have not chosen any interests yet. Choose what you like and the articles will suit you better.","Sie haben noch keine Interessen gewählt. Wählen Sie, was Ihnen gefällt, dann passen die Meldungen besser zu Ihnen.","Vous n’avez pas encore choisi de centres d’intérêt. Choisissez ce qui vous plaît, les articles vous correspondront mieux."],
["U heeft nog niets bewaard","You have not saved anything yet","Sie haben noch nichts gespeichert","Vous n’avez encore rien enregistré"],
["U kunt dit ook altijd in het menu veranderen met A− en A+.","You can always change this in the menu with A− and A+.","Sie können das jederzeit im Menü mit A− und A+ ändern.","Vous pouvez toujours changer cela dans le menu avec A− et A+."],
["Uitslagen en meeluisteren","Results and live radio","Ergebnisse und Live-Radio","Résultats et radio en direct"],
["Uw interesses","Your interests","Ihre Interessen","Vos centres d’intérêt"],
["Uw interesses zijn opgeslagen","Your interests have been saved","Ihre Interessen wurden gespeichert","Vos centres d’intérêt ont été enregistrés"],
["Uw interesses:","Your interests:","Ihre Interessen:","Vos centres d’intérêt :"],
["Uw persoonlijke selectie wordt gemaakt…","Making your personal selection…","Ihre persönliche Auswahl wird erstellt…","Création de votre sélection personnelle…"],
["Uw woonplaats","Your home town","Ihr Wohnort","Votre ville"],
["Vandaag","Today","Heute","Aujourd’hui"],
["Verwijderd uit Bewaard","Removed from Saved","Aus ‚Gespeichert‘ entfernt","Retiré des articles enregistrés"],
["Verwijderen","Remove","Entfernen","Supprimer"],
["Voelt als {0}°","Feels like {0}°","Gefühlt {0}°","Ressenti {0}°"],
["Voetbaluitslagen op de voorpagina","Football results on the front page","Fußballergebnisse auf der Startseite","Résultats de football sur la page d’accueil"],
["Voetbaluitslagen, klik voor alle wedstrijden","Football results, click for all matches","Fußballergebnisse, klicken für alle Spiele","Résultats de football, cliquez pour tous les matchs"],
["Voor u.","For you.","Für Sie.","Pour vous."],
["Voorlezen","Read aloud","Vorlesen","Lire à voix haute"],
["Voorlezen.","Read aloud.","Vorlesen.","Lire à voix haute."],
["Voorpagina","Front page","Startseite","Accueil"],
["Voorpagina.","Front page.","Startseite.","Accueil."],
["Vul eerst uw woonplaats in","First fill in your home town","Geben Sie zuerst Ihren Wohnort ein","Indiquez d’abord votre ville"],
["Vul uw woonplaats in om hier het weer te zien.","Fill in your home town to see the weather here.","Geben Sie Ihren Wohnort ein, um hier das Wetter zu sehen.","Indiquez votre ville pour voir la météo ici."],
["Wat u leest en bewaart, blijft alleen op deze computer.","What you read and save stays on this computer only.","Was Sie lesen und speichern, bleibt nur auf diesem Computer.","Ce que vous lisez et enregistrez reste uniquement sur cet ordinateur."],
["Wat vindt u interessant?","What do you find interesting?","Was interessiert Sie?","Qu’est-ce qui vous intéresse ?"],
["Weerbericht voorlezen","Read the weather forecast aloud","Wetterbericht vorlesen","Lire la météo à voix haute"],
["Weet u het zeker? Klik nog een keer om te wissen","Are you sure? Click once more to delete","Sind Sie sicher? Klicken Sie noch einmal zum Löschen","Vous êtes sûr ? Cliquez encore une fois pour effacer"],
["Welkomstrondleiding opnieuw doen","Take the welcome tour again","Begrüßungsrundgang wiederholen","Refaire la visite de bienvenue"],
["Werkt er iets niet?","Is something not working?","Funktioniert etwas nicht?","Quelque chose ne fonctionne pas ?"],
["Werkt er iets niet? Test alle onderdelen, of maak een rapport voor een helper.","Is something not working? Test all parts, or create a report for a helper.","Funktioniert etwas nicht? Testen Sie alle Teile oder erstellen Sie einen Bericht für eine Hilfsperson.","Quelque chose ne fonctionne pas ? Testez tous les éléments, ou créez un rapport pour une personne qui vous aide."],
["Wilt u meer van dit soort nieuws zien?","Would you like to see more news like this?","Möchten Sie mehr Nachrichten wie diese sehen?","Voulez-vous voir plus d’actualités de ce genre ?"],
["Windkracht {0} uit het {1}","Wind force {0} from the {1}","Windstärke {0} aus {1}","Vent force {0} venant du {1}"],
["Woonplaats","Home town","Wohnort","Ville"],
["Zacht","Soft","Leise","Doux"],
["Zachte geluidjes als u ergens op klikt, en vloeiende overgangen tussen de schermen.","Soft sounds when you click something, and smooth transitions between screens.","Leise Töne, wenn Sie etwas anklicken, und fließende Übergänge zwischen den Bildschirmen.","Des sons doux quand vous cliquez, et des transitions fluides entre les écrans."],
["Zo werkt de app","How the app works","So funktioniert die App","Comment fonctionne l’application"],
["Zo ziet de tekst eruit.","This is what the text looks like.","So sieht der Text aus.","Voici à quoi ressemble le texte."],
["Zoeken in oud nieuws","Search old news","In alten Nachrichten suchen","Rechercher dans les anciennes actualités"],
["Zoeken lukte niet. Controleer de internetverbinding.","Searching failed. Check the internet connection.","Die Suche hat nicht geklappt. Prüfen Sie die Internetverbindung.","La recherche a échoué. Vérifiez la connexion internet."],
["Zoekwoord","Search word","Suchwort","Mot recherché"],
["Zon onder om {0}","Sunset at {0}","Sonnenuntergang um {0}","Coucher du soleil à {0}"],
["Zon op om {0}","Sunrise at {0}","Sonnenaufgang um {0}","Lever du soleil à {0}"],
["is 1 nieuw bericht","is 1 new article","ist 1 neue Meldung","1 nouvel article"],
["voor Iedereen","for Everyone","für alle","pour tous"],
["zijn {0} nieuwe berichten","are {0} new articles","sind {0} neue Meldungen","{0} nouveaux articles"],
["{0} min lezen","{0} min read","{0} Min. Lesezeit","{0} min de lecture"],
["‘s Ochtends ziet u eerst een kort overzicht. Bij weeralarm of nieuws over uw woonplaats krijgt u een melding op het scherm.","In the morning you first see a short overview. When there is a weather alert or news about your town, you get a notification on the screen.","Morgens sehen Sie zuerst eine kurze Übersicht. Bei einer Unwetterwarnung oder Nachrichten aus Ihrem Wohnort bekommen Sie eine Meldung auf dem Bildschirm.","Le matin, vous voyez d’abord un court résumé. En cas d’alerte météo ou d’actualité sur votre ville, vous recevez une notification à l’écran."],
["✓ Gewist","✓ Deleted","✓ Gelöscht","✓ Effacé"],
["✓ {0} ({1}) gekozen.","✓ {0} ({1}) chosen.","✓ {0} ({1}) gewählt.","✓ {0} ({1}) choisi."],
[", hoog contrast",", high contrast",", hoher Kontrast",", contraste élevé"],
["Aan","On","Ein","Activé"],
["Alles is ingesteld. U kunt het later altijd veranderen bij Instellingen.","Everything is set. You can always change it later in Settings.","Alles ist eingestellt. Sie können es später jederzeit in den Einstellungen ändern.","Tout est réglé. Vous pourrez toujours le modifier plus tard dans les réglages."],
["Alles is klaar. Veel leesplezier!","Everything is ready. Enjoy your reading!","Alles ist fertig. Viel Spaß beim Lesen!","Tout est prêt. Bonne lecture !"],
["Automatisch","Automatic","Automatisch","Automatique"],
["Begin met lezen","Start reading","Mit dem Lesen beginnen","Commencer à lire"],
["Beginnen","Start","Los geht’s","Commencer"],
["Bewegingen","Movement","Bewegungen","Mouvements"],
["Dan ziet u het nieuws uit uw eigen regio en het weer bij u in de buurt. Typ de eerste letters en kies uw woonplaats uit de lijst.","Then you will see news from your own region and the weather near you. Type the first letters and choose your home town from the list.","Dann sehen Sie Nachrichten aus Ihrer Region und das Wetter in Ihrer Nähe. Tippen Sie die ersten Buchstaben und wählen Sie Ihren Wohnort aus der Liste.","Vous verrez alors l’actualité de votre région et la météo près de chez vous. Tapez les premières lettres et choisissez votre ville dans la liste."],
["De app leest het nieuws voor met de stem van uw computer. Klik op ‘Luister’ om hem te horen.","The app reads the news aloud with your computer’s voice. Click ‘Listen’ to hear it.","Die App liest die Nachrichten mit der Stimme Ihres Computers vor. Klicken Sie auf ‚Anhören‘, um sie zu hören.","L’application lit les actualités avec la voix de votre ordinateur. Cliquez sur « Écouter » pour l’entendre."],
["Donker","Dark","Dunkel","Sombre"],
["Een zacht geluidje als u ergens op klikt, en rustige, vloeiende overgangen tussen de schermen.","A soft sound when you click something, and calm, smooth transitions between screens.","Ein leiser Ton, wenn Sie etwas anklicken, und ruhige, fließende Übergänge zwischen den Bildschirmen.","Un son doux quand vous cliquez, et des transitions calmes et fluides entre les écrans."],
["Een zacht tikje bij elke klik","A soft tick with every click","Ein leises Klicken bei jedem Klick","Un petit clic doux à chaque clic"],
["Geluidjes","Sounds","Töne","Sons"],
["Geluidjes en bewegingen","Sounds and movement","Töne und Bewegungen","Sons et mouvements"],
["Goedemorgen! Welkom bij Nieuws voor Iedereen. Het is nu 09:45, en het wordt vandaag 8°.","Good morning! Welcome to News for Everyone. It is now 09:45, and today it will be 8°.","Guten Morgen! Willkommen bei Nachrichten für alle. Es ist jetzt 09:45 Uhr, und heute werden es 8°.","Bonjour ! Bienvenue dans Actualités pour tous. Il est 09h45, et il fera 8° aujourd’hui."],
["Hallo","Hello","Hallo","Bonjour"],
["Het KNMI waarschuwt voor zware windstoten. In het noorden kan het verkeer last hebben van omgewaaide bomen.","The weather service warns of severe gusts. In the north, traffic may be hindered by fallen trees.","Der Wetterdienst warnt vor schweren Sturmböen. Im Norden kann der Verkehr durch umgestürzte Bäume behindert werden.","Les services météo alertent sur de fortes rafales. Dans le nord, la circulation peut être gênée par des chutes d’arbres."],
["Hoe groot wilt u de letters?","How large would you like the text?","Wie groß möchten Sie die Schrift?","Quelle taille de texte souhaitez-vous ?"],
["Hoe snel?","How fast?","Wie schnell?","Quelle vitesse ?"],
["Hoe wilt u dat de app eruitziet?","How would you like the app to look?","Wie soll die App aussehen?","Comment souhaitez-vous que l’application apparaisse ?"],
["Interesses","Interests","Interessen","Centres d’intérêt"],
["Kies uw woonplaats uit de lijst, of maak het vak leeg om dit over te slaan","Choose your home town from the list, or clear the box to skip this","Wählen Sie Ihren Wohnort aus der Liste, oder leeren Sie das Feld, um dies zu überspringen","Choisissez votre ville dans la liste, ou videz la case pour passer cette étape"],
["Kies zoveel als u wilt. Bij ‘Voor u’ ziet u dan meer van dit nieuws.","Choose as many as you like. Under ‘For you’ you will then see more of this news.","Wählen Sie so viel Sie möchten. Unter ‚Für Sie‘ sehen Sie dann mehr davon.","Choisissez-en autant que vous voulez. Vous en verrez plus dans « Pour vous »."],
["Klik op de knoppen tot u de tekst prettig kunt lezen.","Click the buttons until the text is comfortable to read.","Klicken Sie auf die Schaltflächen, bis Sie den Text gut lesen können.","Cliquez sur les boutons jusqu’à ce que le texte soit agréable à lire."],
["Klik op een voorbeeld. U ziet het meteen veranderen.","Click an example. You will see it change straight away.","Klicken Sie auf ein Beispiel. Sie sehen die Änderung sofort.","Cliquez sur un exemple. Le changement est immédiat."],
["Klik op ‘Luister’ om een stem te horen. Kies daarna de stem die u het prettigst vindt.","Click ‘Listen’ to hear a voice. Then choose the voice you like best.","Klicken Sie auf ‚Anhören‘, um eine Stimme zu hören. Wählen Sie dann die Stimme, die Ihnen am besten gefällt.","Cliquez sur « Écouter » pour entendre une voix. Choisissez ensuite celle que vous préférez."],
["Licht","Light","Hell","Clair"],
["Lichte achtergrond, zoals een krant","Light background, like a newspaper","Heller Hintergrund, wie eine Zeitung","Fond clair, comme un journal"],
["Nog niet ingesteld","Not set yet","Noch nicht eingestellt","Pas encore défini"],
["Nog niets gekozen","Nothing chosen yet","Noch nichts gewählt","Rien de choisi pour l’instant"],
["Opslaan lukte niet:","Saving failed:","Speichern hat nicht geklappt:","L’enregistrement a échoué :"],
["Overslaan en meteen beginnen","Skip and start right away","Überspringen und gleich beginnen","Passer et commencer tout de suite"],
["Rustig voor de ogen, ook ’s avonds","Easy on the eyes, also in the evening","Schonend für die Augen, auch abends","Reposant pour les yeux, même le soir"],
["Stap {0} van {1}","Step {0} of {1}","Schritt {0} von {1}","Étape {0} sur {1}"],
["Stem","Voice","Stimme","Voix"],
["Storm trekt vannacht over het land","Storm crosses the country tonight","Sturm zieht heute Nacht über das Land","Une tempête traverse le pays cette nuit"],
["U bent er klaar voor","You are ready","Sie sind startklar","Vous êtes prêt"],
["Uit","Off","Aus","Désactivé"],
["Vloeiende overgangen","Smooth transitions","Fließende Übergänge","Transitions fluides"],
["Volgt de instelling van Windows","Follows the Windows setting","Folgt der Windows-Einstellung","Suit le réglage de Windows"],
["Waar woont u?","Where do you live?","Wo wohnen Sie?","Où habitez-vous ?"],
["Weergave","Display","Ansicht","Affichage"],
["Welke stem leest het nieuws voor?","Which voice reads the news aloud?","Welche Stimme liest die Nachrichten vor?","Quelle voix lit les actualités ?"],
["Welkom bij Nieuws voor Iedereen","Welcome to News for Everyone","Willkommen bei Nachrichten für alle","Bienvenue dans Actualités pour tous"],
["Aanvriezende motregen, kans op gladheid","Freezing drizzle, risk of slippery roads","Gefrierender Sprühregen, Glättegefahr","Bruine verglaçante, risque de verglas"],
["Belangrijk nieuws","Important news","Wichtige Nachrichten","Actualité importante"],
["Bewolkt","Cloudy","Bewölkt","Nuageux"],
["Cultuur & media","Culture & media","Kultur & Medien","Culture & médias"],
["Cultuur & televisie","Culture & television","Kultur & Fernsehen","Culture & télévision"],
["Den Haag en Leiden","The Hague and Leiden","Den Haag und Leiden","La Haye et Leyde"],
["Dichte motregen","Dense drizzle","Starker Sprühregen","Bruine dense"],
["Economie","Economy","Wirtschaft","Économie"],
["Friesland","Friesland","Friesland","Frise"],
["Geen berichten gevonden","No articles found","Keine Meldungen gefunden","Aucun article trouvé"],
["Gezondheid & zorg","Health & care","Gesundheit & Pflege","Santé & soins"],
["Half bewolkt","Partly cloudy","Teilweise bewölkt","Partiellement nuageux"],
["Helder","Clear","Klar","Dégagé"],
["IJzel, kans op gladheid","Freezing rain, risk of slippery roads","Glatteis, Glättegefahr","Verglas, risque de routes glissantes"],
["Koningshuis","Royal family","Königshaus","Famille royale"],
["Korrelsneeuw","Snow grains","Griesel","Neige en grains"],
["Lichte motregen","Light drizzle","Leichter Sprühregen","Bruine légère"],
["Lichte regen","Light rain","Leichter Regen","Pluie légère"],
["Lichte regenbuien","Light showers","Leichte Regenschauer","Averses légères"],
["Lichte sneeuw","Light snow","Leichter Schneefall","Neige légère"],
["Lichte sneeuwbuien","Light snow showers","Leichte Schneeschauer","Averses de neige légères"],
["Lijkt op wat u eerder las","Similar to what you read before","Ähnlich wie das, was Sie zuvor gelesen haben","Proche de ce que vous avez déjà lu"],
["Misdaad & rechtspraak","Crime & justice","Kriminalität & Justiz","Faits divers & justice"],
["Mist","Fog","Nebel","Brouillard"],
["Mist met rijp","Fog with frost","Nebel mit Raureif","Brouillard givrant"],
["Motregen","Drizzle","Sprühregen","Bruine"],
["Natuur & dieren","Nature & animals","Natur & Tiere","Nature & animaux"],
["Onweer","Thunderstorm","Gewitter","Orage"],
["Onweer met hagel","Thunderstorm with hail","Gewitter mit Hagel","Orage avec grêle"],
["Opmerkelijk","Odd news","Kurioses","Insolite"],
["Over","About","Über","À propos"],
["Overwegend helder","Mostly clear","Überwiegend klar","Plutôt dégagé"],
["Overwegend zonnig","Mostly sunny","Überwiegend sonnig","Plutôt ensoleillé"],
["Pensioen & geld","Pensions & money","Rente & Geld","Retraite & argent"],
["Politiek","Politics","Politik","Politique"],
["Regen","Rain","Regen","Pluie"],
["Regenbuien","Showers","Regenschauer","Averses"],
["Regio","Region","Region","Région"],
["Rotterdam en omgeving","Rotterdam and surroundings","Rotterdam und Umgebung","Rotterdam et environs"],
["Sneeuw","Snow","Schnee","Neige"],
["Technologie","Technology","Technik","Technologie"],
["Uit uw regio","From your region","Aus Ihrer Region","De votre région"],
["Verkeer & reizen","Traffic & travel","Verkehr & Reisen","Circulation & voyages"],
["Weer & klimaat","Weather & climate","Wetter & Klima","Météo & climat"],
["Wereldnieuws","World news","Weltnachrichten","Actualité mondiale"],
["Wetenschap & techniek","Science & technology","Wissenschaft & Technik","Sciences & techniques"],
["Wielrennen, schaatsen & meer","Cycling, skating & more","Radsport, Eisschnelllauf & mehr","Cyclisme, patinage & plus"],
["Wonen","Housing","Wohnen","Logement"],
["Zonnig","Sunny","Sonnig","Ensoleillé"],
["Zwaar onweer met hagel","Severe thunderstorm with hail","Schweres Gewitter mit Hagel","Orage violent avec grêle"],
["Zware regen","Heavy rain","Starker Regen","Forte pluie"],
["Zware regenbuien","Heavy showers","Starke Regenschauer","Fortes averses"],
["Zware sneeuw","Heavy snow","Starker Schneefall","Fortes chutes de neige"],
["Zware sneeuwbuien","Heavy snow showers","Starke Schneeschauer","Fortes averses de neige"],
["gisteren om {0}","yesterday at {0}","gestern um {0}","hier à {0}"],
["{0} minuten geleden","{0} minutes ago","vor {0} Minuten","il y a {0} minutes"],
["{0} uur geleden","{0} hours ago","vor {0} Stunden","il y a {0} heures"],
[", tot {0}",", until {0}",", bis {0}",", jusqu’à {0}"],
[", vanaf {0}",", from {0}",", ab {0}",", à partir de {0}"],
["Geen update beschikbaar","No update available","Kein Update verfügbar","Aucune mise à jour disponible"],
["Groetjes","Best wishes","Viele Grüße","Amitiés"],
["Hallo,\n\nDit bericht wilde ik met je delen:\n\n{0}","Hello,\n\nI wanted to share this article with you:\n\n{0}","Hallo,\n\ndiesen Artikel wollte ich mit dir teilen:\n\n{0}","Bonjour,\n\nje voulais partager cet article avec toi :\n\n{0}"],
["Lees verder: {0}","Read more: {0}","Weiterlesen: {0}","Lire la suite : {0}"],
["Nieuws over {0}","News about {0}","Nachrichten über {0}","Actualités sur {0}"],
["Nieuws voor u","News for you","Nachrichten für Sie","Actualités pour vous"],
["Ongeldig paginanummer","Invalid page number","Ungültige Seitenzahl","Numéro de page non valide"],
["Ongeldige GitHub-naam","Invalid GitHub name","Ungültiger GitHub-Name","Nom GitHub non valide"],
["Waddeneilanden","Wadden Islands","Watteninseln","Îles de la Frise"],
["Waddenzee","Wadden Sea","Wattenmeer","Mer des Wadden"],
["Weerwaarschuwing","Weather warning","Unwetterwarnung","Alerte météo"],
["Weerwaarschuwingen","Weather warnings","Unwetterwarnungen","Alertes météo"],
["Zo ziet een melding eruit.","This is what a notification looks like.","So sieht eine Benachrichtigung aus.","Voici à quoi ressemble une notification."],
["dichte mist","thick fog","dichter Nebel","brouillard épais"],
["harde wind","strong wind","starker Wind","vent fort"],
["hoog water aan de kust","high water on the coast","Hochwasser an der Küste","hautes eaux sur la côte"],
["sneeuw en gladheid","snow and ice","Schnee und Glätte","neige et verglas"],
["strenge kou","severe cold","strenge Kälte","grand froid"],
["veel regen","heavy rain","viel Regen","fortes pluies"],
["Alle zenders van ARD","All ARD channels","Alle Sender der ARD","Toutes les chaînes de l’ARD"],
["Arte: cultuur en documentaires","Arte: culture and documentaries","Arte: Kultur und Dokumentationen","Arte : culture et documentaires"],
["BBC News: live nieuws","BBC News: live news","BBC News: Nachrichten live","BBC News : l’info en direct"],
["Beieren","Bavaria","Bayern","Bavière"],
["Bekende hits en gezelligheid","Well-known hits and good company","Bekannte Hits und Gemütlichkeit","Tubes connus et bonne humeur"],
["Berlijn","Berlin","Berlin","Berlin"],
["Chansons en muziek van vroeger","Chansons and music from the past","Chansons und Musik von früher","Chansons et musique d’autrefois"],
["Corsica","Corsica","Korsika","Corse"],
["Cultuur en gesprekken","Culture and conversation","Kultur und Gespräche","Culture et débats"],
["Cultuur, gesprekken en muziek","Culture, conversation and music","Kultur, Gespräche und Musik","Culture, débats et musique"],
["De grootste hits van vroeger","The greatest hits of the past","Die größten Hits von früher","Les plus grands tubes d’autrefois"],
["De hele dag nieuws","News all day long","Den ganzen Tag Nachrichten","De l’info toute la journée"],
["De hits van nu","Today’s hits","Die Hits von heute","Les tubes du moment"],
["De mooiste liedjes van vroeger","The most beautiful songs of the past","Die schönsten Lieder von früher","Les plus belles chansons d’autrefois"],
["Documentaires en gesprekken","Documentaries and conversation","Dokumentationen und Gespräche","Documentaires et débats"],
["Documentaires, comedy en series","Documentaries, comedy and series","Dokumentationen, Comedy und Serien","Documentaires, comédie et séries"],
["Documentaires, natuur en cultuur","Documentaries, nature and culture","Dokumentationen, Natur und Kultur","Documentaires, nature et culture"],
["Duitsland","Germany","Deutschland","Allemagne"],
["Engeland","England","England","Angleterre"],
["Frankrijk","France","Frankreich","France"],
["Gezondheid","Health","Gesundheit","Santé"],
["Heute-journaal, series en sport","Heute news, series and sport","Heute-Nachrichten, Serien und Sport","Le journal Heute, séries et sport"],
["Hits en goed humeur","Hits and good mood","Hits und gute Laune","Tubes et bonne humeur"],
["Hits en nieuws uit het noorden","Hits and news from the north","Hits und Nachrichten aus dem Norden","Tubes et infos du nord"],
["Hits en popmuziek","Hits and pop music","Hits und Popmusik","Tubes et musique pop"],
["Hits van vroeger en nu","Hits from then and now","Hits von früher und heute","Tubes d’hier et d’aujourd’hui"],
["Journaal, series en grote evenementen","News, series and big events","Nachrichten, Serien und große Ereignisse","Journal, séries et grands événements"],
["Journaal, shows en sport","News, shows and sport","Nachrichten, Shows und Sport","Journal, divertissements et sport"],
["Kijken via NPO Start kan alleen in Nederland. De eerste keer vraagt NPO misschien of u cookies accepteert.","Watching via NPO Start only works in the Netherlands. The first time, NPO may ask whether you accept cookies.","NPO Start funktioniert nur in den Niederlanden. Beim ersten Mal fragt NPO vielleicht, ob Sie Cookies akzeptieren.","NPO Start ne fonctionne qu’aux Pays-Bas. La première fois, NPO vous demandera peut-être d’accepter les cookies."],
["Klassiek en jazz","Classical and jazz","Klassik und Jazz","Classique et jazz"],
["Klassiek, jazz en rustige muziek","Classical, jazz and relaxing music","Klassik, Jazz und ruhige Musik","Classique, jazz et musique douce"],
["Klassieke muziek","Classical music","Klassische Musik","Musique classique"],
["Klassieke muziek en filmmuziek","Classical music and film music","Klassische Musik und Filmmusik","Musique classique et musique de film"],
["Klassieke muziek, rustig","Classical music, relaxing","Klassische Musik, entspannt","Musique classique, tout en douceur"],
["Londen","London","London","Londres"],
["Muziek van vroeger","Music from the past","Musik von früher","Musique d’autrefois"],
["Nedersaksen","Lower Saxony","Niedersachsen","Basse-Saxe"],
["Nieuws en live sport","News and live sport","Nachrichten und Live-Sport","Infos et sport en direct"],
["Nieuws en praatradio","News and talk radio","Nachrichten und Talkradio","Infos et radio de débat"],
["Nieuws, achtergronden en gesprekken","News, background and conversation","Nachrichten, Hintergründe und Gespräche","Infos, analyses et débats"],
["Nieuws, drama, quizzen en grote evenementen","News, drama, quizzes and big events","Nachrichten, Drama, Quizshows und große Ereignisse","Infos, fictions, jeux et grands événements"],
["Nieuws, gesprekken en humor","News, conversation and humour","Nachrichten, Gespräche und Humor","Infos, débats et humour"],
["Nieuws, hits en live voetbal","News, hits and live football","Nachrichten, Hits und Fußball live","Infos, tubes et football en direct"],
["Nieuws, praat en sport","News, talk and sport","Nachrichten, Talk und Sport","Infos, débats et sport"],
["Nieuws, praatprogramma’s en hoorspelen","News, talk shows and radio plays","Nachrichten, Talkshows und Hörspiele","Infos, débats et fictions radio"],
["Nieuws, praatprogramma’s en sport","News, talk shows and sport","Nachrichten, Talkshows und Sport","Infos, débats et sport"],
["Normandië","Normandy","Normandie","Normandie"],
["Occitanië","Occitania","Okzitanien","Occitanie"],
["Oldies en muziek van vroeger","Oldies and music from the past","Oldies und Musik von früher","Oldies et musique d’autrefois"],
["Pop en hits","Pop and hits","Pop und Hits","Pop et tubes"],
["Regionaal nieuws en ontspanning","Regional news and entertainment","Regionale Nachrichten und Unterhaltung","Infos régionales et divertissement"],
["Rock en pop","Rock and pop","Rock und Pop","Rock et pop"],
["Rustige hits en chansons","Relaxing hits and chansons","Entspannte Hits und Chansons","Tubes doux et chansons"],
["Rustige hits van vroeger en nu","Relaxing hits from then and now","Entspannte Hits von früher und heute","Tubes doux d’hier et d’aujourd’hui"],
["Saksen","Saxony","Sachsen","Saxe"],
["Schlager en Volksmusik","Schlager and folk music","Schlager und Volksmusik","Schlager et musique populaire"],
["Schlager en muziek van vroeger","Schlager and music from the past","Schlager und Musik von früher","Schlager et musique d’autrefois"],
["Schotland","Scotland","Schottland","Écosse"],
["Series, spelprogramma’s en sport","Series, game shows and sport","Serien, Spielshows und Sport","Séries, jeux télévisés et sport"],
["Sommige programma’s zijn alleen in Duitsland te zien. De eerste keer vraagt de zender misschien of u cookies accepteert.","Some programmes can only be watched in Germany. The first time, the channel may ask whether you accept cookies.","Manche Sendungen sind nur in Deutschland zu sehen. Beim ersten Mal fragt der Sender vielleicht, ob Sie Cookies akzeptieren.","Certains programmes ne sont visibles qu’en Allemagne. La première fois, la chaîne vous demandera peut-être d’accepter les cookies."],
["Sommige programma’s zijn alleen in Frankrijk te zien. De eerste keer vraagt de zender misschien of u cookies accepteert.","Some programmes can only be watched in France. The first time, the channel may ask whether you accept cookies.","Manche Sendungen sind nur in Frankreich zu sehen. Beim ersten Mal fragt der Sender vielleicht, ob Sie Cookies akzeptieren.","Certains programmes ne sont visibles qu’en France. La première fois, la chaîne vous demandera peut-être d’accepter les cookies."],
["Sportschau: live sport","Sportschau: live sport","Sportschau: Sport live","Sportschau : sport en direct"],
["Verenigd Koninkrijk","United Kingdom","Vereinigtes Königreich","Royaume-Uni"],
["Verrassende mix van muziek","A surprising mix of music","Eine überraschende Musikmischung","Un mélange musical surprenant"],
["Voor BBC iPlayer heeft u een tv-licentie nodig en het werkt alleen in het Verenigd Koninkrijk. De eerste keer moet u misschien inloggen.","For BBC iPlayer you need a TV licence and it only works in the United Kingdom. The first time you may need to sign in.","Für BBC iPlayer brauchen Sie eine TV-Lizenz, und es funktioniert nur im Vereinigten Königreich. Beim ersten Mal müssen Sie sich vielleicht anmelden.","BBC iPlayer nécessite une redevance TV et ne fonctionne qu’au Royaume-Uni. La première fois, vous devrez peut-être vous connecter."],
["Vrolijke hits","Cheerful hits","Fröhliche Hits","Tubes joyeux"],
["Wetenschap","Science","Wissenschaft","Sciences"],
["(...ingekort, het hele rapport staat in het bestand)","(...shortened, the full report is in the file)","(...gekürzt, der vollständige Bericht steht in der Datei)","(...raccourci, le rapport complet se trouve dans le fichier)"],
["(niet ingevuld)","(not filled in)","(nicht ausgefüllt)","(non renseigné)"],
["Alleen op Windows","Only on Windows","Nur unter Windows","Uniquement sous Windows"],
["Bureaublad","Desktop","Desktop","Bureau"],
["Eigen programmavenster","Own program window","Eigenes Programmfenster","Fenêtre de programme propre"],
["Geen woonplaats ingesteld","No home town set","Kein Wohnort eingestellt","Aucune ville définie"],
["Gemaakt: {0}","Created: {0}","Erstellt: {0}","Créé : {0}"],
["Hallo,\n\nIk heb een probleem met Nieuws voor Iedereen.\n\n{0}","Hello,\n\nI have a problem with News for Everyone.\n\n{0}","Hallo,\n\nich habe ein Problem mit Nachrichten für alle.\n\n{0}","Bonjour,\n\nj’ai un problème avec Actualités pour tous.\n\n{0}"],
["Het volledige rapport staat op mijn computer in: {0}\n\n---\n{1}","The full report is on my computer in: {0}\n\n---\n{1}","Der vollständige Bericht liegt auf meinem Computer in: {0}\n\n---\n{1}","Le rapport complet se trouve sur mon ordinateur dans : {0}\n\n---\n{1}"],
["Natuurlijke stemmen","Natural voices","Natürliche Stimmen","Voix naturelles"],
["Niet geïnstalleerd: pip install edge-tts (maak_exe.bat doet dit vanzelf)","Not installed: pip install edge-tts (maak_exe.bat does this automatically)","Nicht installiert: pip install edge-tts (maak_exe.bat erledigt das automatisch)","Non installé : pip install edge-tts (maak_exe.bat le fait automatiquement)"],
["Pagina 101 geladen","Page 101 loaded","Seite 101 geladen","Page 101 chargée"],
["PowerShell gevonden","PowerShell found","PowerShell gefunden","PowerShell trouvé"],
["PowerShell ontbreekt","PowerShell missing","PowerShell fehlt","PowerShell manquant"],
["Probleem met Nieuws voor Iedereen","Problem with News for Everyone","Problem mit Nachrichten für alle","Problème avec Actualités pour tous"],
["Stem {0} werkt","Voice {0} works","Stimme {0} funktioniert","La voix {0} fonctionne"],
["Voetbaluitslagen","Football results","Fußballergebnisse","Résultats de football"],
["Werkt, nu geen waarschuwingen","Works, no warnings right now","Funktioniert, zurzeit keine Warnungen","Fonctionne, aucune alerte pour l’instant"],
["Werkt, nu geen wedstrijden","Works, no matches right now","Funktioniert, zurzeit keine Spiele","Fonctionne, aucun match pour l’instant"],
["niet geïnstalleerd","not installed","nicht installiert","non installé"],
["pywebview ontbreekt: de app opent dan in een los Edge-venster","pywebview missing: the app will open in a separate Edge window","pywebview fehlt: Die App öffnet sich dann in einem eigenen Edge-Fenster","pywebview manquant : l’application s’ouvrira dans une fenêtre Edge séparée"],
["{0} berichten van {1} ({2})","{0} articles from {1} ({2})","{0} Meldungen von {1} ({2})","{0} articles de {1} ({2})"],
["{0} waarschuwing(en) voor uw gebied","{0} warning(s) for your area","{0} Warnung(en) für Ihr Gebiet","{0} alerte(s) pour votre zone"],
["{0}° in {1}","{0}° in {1}","{0}° in {1}","{0}° à {1}"],
["Alleen Nederlandstalige muziek","Only Dutch-language music","Nur niederländischsprachige Musik","Uniquement de la musique néerlandophone"],
["Argentinië","Argentina","Argentinien","Argentine"],
["België","Belgium","Belgien","Belgique"],
["Bezig","In progress","Läuft","En cours"],
["Bosnië","Bosnia","Bosnien","Bosnie"],
["Brazilië","Brazil","Brasilien","Brésil"],
["Buitenspel","Offsides","Abseits","Hors-jeu"],
["Classic hits en rock","Classic hits and rock","Klassische Hits und Rock","Tubes classiques et rock"],
["De beste hits van vroeger","The best hits of the past","Die besten Hits von früher","Les meilleurs tubes d’autrefois"],
["De grootste hits en gezelligheid","The greatest hits and good company","Die größten Hits und Gemütlichkeit","Les plus grands tubes et la bonne humeur"],
["Denemarken","Denmark","Dänemark","Danemark"],
["Evergreens uit de jaren 60 en 70","Evergreens from the 60s and 70s","Evergreens aus den 60ern und 70ern","Les classiques des années 60 et 70"],
["Gele kaarten","Yellow cards","Gelbe Karten","Cartons jaunes"],
["Griekenland","Greece","Griechenland","Grèce"],
["Hits en vrolijke muziek","Hits and cheerful music","Hits und fröhliche Musik","Tubes et musique joyeuse"],
["Hits uit de jaren 60, 70 en 80","Hits from the 60s, 70s and 80s","Hits aus den 60ern, 70ern und 80ern","Tubes des années 60, 70 et 80"],
["Hoekschoppen","Corners","Ecken","Corners"],
["Hongarije","Hungary","Ungarn","Hongrie"],
["Ierland","Ireland","Irland","Irlande"],
["Italië","Italy","Italien","Italie"],
["Klassiek, jazz en wereldmuziek","Classical, jazz and world music","Klassik, Jazz und Weltmusik","Classique, jazz et musiques du monde"],
["Klassieke rock","Classic rock","Klassischer Rock","Rock classique"],
["Kroatië","Croatia","Kroatien","Croatie"],
["Lijst met zenders niet bereikbaar, vaste adressen gebruikt","Station list unavailable, fixed addresses used","Senderliste nicht erreichbar, feste Adressen verwendet","Liste des stations indisponible, adresses fixes utilisées"],
["Litouwen","Lithuania","Litauen","Lituanie"],
["Live voetbal","Live football","Fußball live","Football en direct"],
["Marokko","Morocco","Marokko","Maroc"],
["Mexico","Mexico","Mexiko","Mexique"],
["Muziek uit de jaren 80, 90 en nu","Music from the 80s, 90s and today","Musik aus den 80ern, 90ern und heute","Musique des années 80, 90 et d’aujourd’hui"],
["Nederlandse muziek van toen en nu","Dutch music from then and now","Niederländische Musik von früher und heute","Musique néerlandaise d’hier et d’aujourd’hui"],
["Nederlandstalige muziek","Dutch-language music","Niederländischsprachige Musik","Musique néerlandophone"],
["Nieuws en muziek uit uw regio","News and music from your region","Nachrichten und Musik aus Ihrer Region","Infos et musique de votre région"],
["Nieuws en sport, live voetbal in ‘Langs de Lijn’","News and sport, live football in ‘Langs de Lijn’","Nachrichten und Sport, Fußball live in ‘Langs de Lijn’","Infos et sport, football en direct dans ‘Langs de Lijn’"],
["Nieuws over economie en geld","News about the economy and money","Nachrichten über Wirtschaft und Geld","Infos sur l’économie et l’argent"],
["Non-stop muziek","Non-stop music","Musik nonstop","Musique non-stop"],
["Noorwegen","Norway","Norwegen","Norvège"],
["Oefenwedstrijd","Friendly","Freundschaftsspiel","Match amical"],
["Oekraïne","Ukraine","Ukraine","Ukraine"],
["Onbekend spel","Unknown game","Unbekanntes Spiel","Jeu inconnu"],
["Onbekende les","Unknown lesson","Unbekannte Lektion","Leçon inconnue"],
["Onbekende uitslag","Unknown result","Unbekanntes Ergebnis","Résultat inconnu"],
["Onbekende wedstrijd","Unknown match","Unbekanntes Spiel","Match inconnu"],
["Onbekende zender","Unknown station","Unbekannter Sender","Station inconnue"],
["Oostenrijk","Austria","Österreich","Autriche"],
["Overtredingen","Fouls","Fouls","Fautes"],
["Passes","Passes","Pässe","Passes"],
["Polen","Poland","Polen","Pologne"],
["Pop en rock","Pop and rock","Pop und Rock","Pop et rock"],
["Radiozenders","Radio stations","Radiosender","Stations de radio"],
["Reddingen","Saves","Paraden","Arrêts"],
["Rode kaarten","Red cards","Rote Karten","Cartons rouges"],
["Roemenië","Romania","Rumänien","Roumanie"],
["Schoten","Shots","Schüsse","Tirs"],
["Schoten op doel","Shots on target","Schüsse aufs Tor","Tirs cadrés"],
["Servië","Serbia","Serbien","Serbie"],
["Soul en jazz","Soul and jazz","Soul und Jazz","Soul et jazz"],
["Soul, funk en jazz","Soul, funk and jazz","Soul, Funk und Jazz","Soul, funk et jazz"],
["Spanje","Spain","Spanien","Espagne"],
["Spel te groot","Game too large","Spiel zu groß","Partie trop volumineuse"],
["Tackles","Tackles","Zweikämpfe","Tacles"],
["Tsjechië","Czechia","Tschechien","Tchéquie"],
["Turkije","Turkey","Türkei","Turquie"],
["Verenigde Staten","United States","Vereinigte Staaten","États-Unis"],
["Zender","Station","Sender","Station"],
["Zweden","Sweden","Schweden","Suède"],
["Zwitserland","Switzerland","Schweiz","Suisse"],
["{0} zenders bijgewerkt","{0} stations updated","{0} Sender aktualisiert","{0} stations mises à jour"],
[", {0} jaar,",", {0} years old,",", {0} Jahre,",", {0} ans,"],
["Duitse mannenstem","German male voice","Deutsche Männerstimme","Voix masculine allemande"],
["Duitse vrouwenstem","German female voice","Deutsche Frauenstimme","Voix féminine allemande"],
["Duitse vrouwenstem, rustig","German female voice, calm","Deutsche Frauenstimme, ruhig","Voix féminine allemande, calme"],
["Engelse mannenstem","English male voice","Englische Männerstimme","Voix masculine anglaise"],
["Engelse vrouwenstem","English female voice","Englische Frauenstimme","Voix féminine anglaise"],
["Engelse vrouwenstem, rustig","English female voice, calm","Englische Frauenstimme, ruhig","Voix féminine anglaise, calme"],
["Franse mannenstem","French male voice","Französische Männerstimme","Voix masculine française"],
["Franse vrouwenstem","French female voice","Französische Frauenstimme","Voix féminine française"],
["Franse vrouwenstem, rustig","French female voice, calm","Französische Frauenstimme, ruhig","Voix féminine française, calme"],
["Nederlandse mannenstem","Dutch male voice","Niederländische Männerstimme","Voix masculine néerlandaise"],
["Nederlandse vrouwenstem","Dutch female voice","Niederländische Frauenstimme","Voix féminine néerlandaise"],
["Nederlandse vrouwenstem, rustig","Dutch female voice, calm","Niederländische Frauenstimme, ruhig","Voix féminine néerlandaise, calme"],
["Vlaamse mannenstem","Flemish male voice","Flämische Männerstimme","Voix masculine flamande"],
["Vlaamse vrouwenstem","Flemish female voice","Flämische Frauenstimme","Voix féminine flamande"],
["Werkt ook zonder internet","Also works without internet","Funktioniert auch ohne Internet","Fonctionne aussi sans internet"],
["geen geluid ontvangen","no sound received","kein Ton empfangen","aucun son reçu"],
[", bijgewerkt om {0}",", updated at {0}",", aktualisiert um {0}",", mis à jour à {0}"],
[", kans op regen {0} procent.",", chance of rain {0} percent.",", Regenwahrscheinlichkeit {0} Prozent.",", risque de pluie {0} pour cent."],
["Aanbevolen voor u","Recommended for you","Empfohlen für Sie","Recommandé pour vous"],
["Afgelast","Called off","Abgesagt","Annulé"],
["Afsluiten","Close","Beenden","Quitter"],
["Alle bestanden","All files","Alle Dateien","Tous les fichiers"],
["Andere bestanden","Other files","Andere Dateien","Autres fichiers"],
["Automatisch, op basis van uw woonplaats","Automatic, based on your home town","Automatisch, anhand Ihres Wohnorts","Automatique, selon votre ville"],
["Bestand opslaan","Save file","Datei speichern","Enregistrer le fichier"],
["De komende twee uur blijft het droog.","It will stay dry for the next two hours.","Die nächsten zwei Stunden bleibt es trocken.","Il ne pleuvra pas dans les deux prochaines heures."],
["Dit artikel is niet gevonden.","This article was not found.","Dieser Artikel wurde nicht gefunden.","Cet article est introuvable."],
["Er staan {0} berichten in uw archief, vanaf {1}.","There are {0} articles in your archive, from {1}.","In Ihrem Archiv sind {0} Meldungen, ab {1}.","Votre archive contient {0} articles, depuis le {1}."],
["Er staat windkracht {0} uit het {1}.","There is a force {0} wind from the {1}.","Es weht Windstärke {0} aus {1}.","Le vent souffle force {0}, venant du {1}."],
["Geen nieuwe berichten sinds uw vorige bezoek","No new articles since your last visit","Keine neuen Meldungen seit Ihrem letzten Besuch","Aucun nouvel article depuis votre dernière visite"],
["Geen toegang","No access","Kein Zugriff","Pas d’accès"],
["Gekozen op basis van uw interesses","Chosen based on your interests","Ausgewählt nach Ihren Interessen","Choisi selon vos centres d’intérêt"],
["Gestaakt","Abandoned","Abgebrochen","Interrompu"],
["Gisteren om {0}","Yesterday at {0}","Gestern um {0}","Hier à {0}"],
["Het archief is nog leeg. Al het nieuws dat de app ophaalt, wordt hier vanzelf bewaard.","The archive is still empty. All the news the app fetches is saved here automatically.","Das Archiv ist noch leer. Alle Nachrichten, die die App abruft, werden hier automatisch gespeichert.","L’archive est encore vide. Toutes les actualités récupérées par l’application y sont enregistrées automatiquement."],
["Het blijft de komende twee uur regenen.","It will keep raining for the next two hours.","Es regnet die nächsten zwei Stunden weiter.","Il va continuer de pleuvoir pendant deux heures."],
["Het is nu {0} graden. {1}.","It is now {0} degrees. {1}.","Es ist jetzt {0} Grad. {1}.","Il fait maintenant {0} degrés. {1}."],
["Het nieuws van de afgelopen week","The news of the past week","Die Nachrichten der letzten Woche","L’actualité de la semaine passée"],
["Het nieuws van {0}","The news of {0}","Die Nachrichten vom {0}","L’actualité du {0}"],
["Het regent nu. Vanaf {0} wordt het droog.","It is raining now. From {0} it will be dry.","Es regnet gerade. Ab {0} wird es trocken.","Il pleut en ce moment. À partir de {0}, ce sera sec."],
["Het voelt als {0} graden.","It feels like {0} degrees.","Es fühlt sich an wie {0} Grad.","Le ressenti est de {0} degrés."],
["Het weer in {0}.","The weather in {0}.","Das Wetter in {0}.","La météo à {0}."],
["Het weer kon niet worden opgehaald.","The weather could not be loaded.","Das Wetter konnte nicht abgerufen werden.","La météo n’a pas pu être chargée."],
["Meer","More","Mehr","Plus"],
["Morgen","Tomorrow","Morgen","Demain"],
["Na strafschoppen","After penalties","Nach Elfmeterschießen","Après tirs au but"],
["Na verlenging","After extra time","Nach Verlängerung","Après prolongation"],
["Nieuws uit uw regio","News from your region","Nachrichten aus Ihrer Region","Actualités de votre région"],
["Nu","Now","Jetzt","Maintenant"],
["Onbekend","Unknown","Unbekannt","Inconnu"],
["Radio en voorlezen","Radio and reading aloud","Radio und Vorlesen","Radio et lecture à voix haute"],
["Uitgesteld","Postponed","Verschoben","Reporté"],
["Vanaf ongeveer {0} gaat het regenen.","From about {0} it will start raining.","Ab etwa {0} beginnt es zu regnen.","Vers {0}, la pluie va commencer."],
["Vandaag om {0}","Today at {0}","Heute um {0}","Aujourd’hui à {0}"],
["Weet u zeker dat u Nieuws voor Iedereen wilt afsluiten?","Are you sure you want to close News for Everyone?","Möchten Sie Nachrichten für alle wirklich beenden?","Voulez-vous vraiment quitter Actualités pour tous ?"],
["geen afbeelding","no image","kein Bild","pas d’image"],
["geen verbinding","no connection","keine Verbindung","pas de connexion"],
["ongeldig adres","invalid address","ungültige Adresse","adresse non valide"],
["{0} gevonden voor ‘{1}’","{0} found for ‘{1}’","{0} gefunden für ‘{1}’","{0} trouvé(s) pour « {1} »"],
["{0} sinds uw vorige bezoek","{0} since your last visit","{0} seit Ihrem letzten Besuch","{0} depuis votre dernière visite"],
["{0}: berichten uit de afgelopen maand","{0}: articles from the past month","{0}: Meldungen aus dem letzten Monat","{0} : articles du mois dernier"],
["{0}: {1}, tussen de {2} en {3} graden","{0}: {1}, between {2} and {3} degrees","{0}: {1}, zwischen {2} und {3} Grad","{0} : {1}, entre {2} et {3} degrés"],
["({0} schijven)","({0} pieces)","({0} Steine)","({0} pions)"],
[", slaat {0}",", takes {0}",", schlägt {0|a}",", prend {0}"],
[", witte",", white",", weiß",", blanc"],
[", zwarte",", black",", schwarz",", noir"],
[", {0} keer gelijk",", {0} times a draw",", {0}-mal unentschieden",", {0} fois match nul"],
["Aangenomen damegambiet","Queen’s Gambit Accepted","Angenommenes Damengambit","Gambit dame accepté"],
["Aha, even kijken.","Aha, let me see.","Aha, mal sehen.","Ah, voyons voir."],
["Aha. Even kijken wat dat betekent.","Aha. Let me see what that means.","Aha. Mal sehen, was das bedeutet.","Ah. Voyons ce que cela signifie."],
["Alle vier de paarden staan klaar. Rustig en degelijk.","All four knights are ready. Calm and solid.","Alle vier Springer stehen bereit. Ruhig und solide.","Les quatre cavaliers sont prêts. Calme et solide."],
["Allebei een pion in het midden. Dat geeft een open, levendige partij.","Both sides have a pawn in the centre. That makes for an open, lively game.","Beide haben einen Bauern im Zentrum. Das ergibt eine offene, lebhafte Partie.","Chacun a un pion au centre. Cela donne une partie ouverte et animée."],
["Als ik dit doe, wat doet u dan?","If I do this, what will you do?","Wenn ich das mache, was machen Sie dann?","Si je fais ceci, que ferez-vous ?"],
["Au, daar gaat een schijf.","Ouch, there goes a piece.","Au, da geht ein Stein.","Aïe, voilà un pion de moins."],
["Bedenktijd per speler","Thinking time per player","Bedenkzeit pro Spieler","Temps de réflexion par joueur"],
["Begint aan de zijkant en mikt later op het midden.","Starts on the side and aims for the centre later.","Beginnt am Rand und zielt später auf das Zentrum.","Commence sur le côté et vise le centre plus tard."],
["Bord bekijken","Look at the board","Brett ansehen","Voir l’échiquier"],
["Daar laat u een opening…","You are leaving a gap there…","Da lassen Sie eine Lücke…","Vous laissez une ouverture…"],
["Daar staat hij veilig.","It is safe there.","Dort steht er sicher.","Il est en sécurité là."],
["Dambord","Draughts board","Damebrett","Damier"],
["Damegambiet","Queen’s Gambit","Damengambit","Gambit dame"],
["Damepionopening","Queen’s Pawn Opening","Damenbauernspiel","Ouverture du pion dame"],
["De Engelse opening, maar dan met de kleuren omgedraaid.","The English Opening, but with the colours reversed.","Die Englische Eröffnung, nur mit vertauschten Farben.","L’ouverture anglaise, mais avec les couleurs inversées."],
["De computer begint","The computer starts","Der Computer beginnt","L’ordinateur commence"],
["De computer denkt na…","The computer is thinking…","Der Computer denkt nach…","L’ordinateur réfléchit…"],
["De computer heeft gewonnen.","The computer has won.","Der Computer hat gewonnen.","L’ordinateur a gagné."],
["De computer kan geen zet meer doen.","The computer cannot make a move.","Der Computer kann keinen Zug mehr machen.","L’ordinateur ne peut plus jouer."],
["De computer typt","The computer is typing","Der Computer tippt","L’ordinateur écrit"],
["De computer won {0} keer op rij.","The computer won {0} times in a row.","Der Computer hat {0}-mal in Folge gewonnen.","L’ordinateur a gagné {0} fois de suite."],
["De groene vakjes laten een goede zet zien.","The green squares show a good move.","Die grünen Felder zeigen einen guten Zug.","Les cases vertes montrent un bon coup."],
["De loper op c4 mikt op het zwakke punt f7. Een van de oudste openingen die er is.","The bishop on c4 aims at the weak point f7. One of the oldest openings there is.","Der Läufer auf c4 zielt auf den schwachen Punkt f7. Eine der ältesten Eröffnungen überhaupt.","Le fou en c4 vise le point faible f7. L’une des plus anciennes ouvertures."],
["De loper pint het paard op c3. Een opening voor kenners.","The bishop pins the knight on c3. An opening for connoisseurs.","Der Läufer fesselt den Springer auf c3. Eine Eröffnung für Kenner.","Le fou cloue le cavalier en c3. Une ouverture de connaisseurs."],
["De meest gespeelde eerste zet: de pion naar het midden, zodat dame en loper vrij komen.","The most played first move: the pawn to the centre, so the queen and bishop get free.","Der meistgespielte erste Zug: der Bauer ins Zentrum, damit Dame und Läufer frei werden.","Le premier coup le plus joué : le pion au centre, pour libérer la dame et le fou."],
["De meest gespeelde eerste zet: recht naar het midden.","The most played first move: straight to the centre.","Der meistgespielte erste Zug: direkt ins Zentrum.","Le premier coup le plus joué : droit au centre."],
["De tijd van de computer is op.","The computer’s time is up.","Die Zeit des Computers ist abgelaufen.","Le temps de l’ordinateur est écoulé."],
["Denkt goed vooruit","Thinks well ahead","Denkt weit voraus","Anticipe bien"],
["Deze keer win ik. U speelde goed, hoor.","This time I win. You played well, though.","Diesmal gewinne ich. Sie haben aber gut gespielt.","Cette fois, je gagne. Vous avez bien joué, vous savez."],
["Die had ik niet verwacht.","I did not expect that.","Damit hatte ich nicht gerechnet.","Je ne m’y attendais pas."],
["Een dam voor u! Die moet ik in de gaten houden.","A king for you! I need to keep an eye on that one.","Eine Dame für Sie! Die muss ich im Auge behalten.","Une dame pour vous ! Je dois la surveiller."],
["Een eenvoudig, stevig plan: de loper komt vroeg naar f4.","A simple, solid plan: the bishop comes out to f4 early.","Ein einfacher, solider Plan: Der Läufer kommt früh nach f4.","Un plan simple et solide : le fou sort tôt en f4."],
["Een gewone tegenstander","An ordinary opponent","Ein normaler Gegner","Un adversaire ordinaire"],
["Een klassieke opening. Mooi.","A classical opening. Nice.","Eine klassische Eröffnung. Schön.","Une ouverture classique. Joli."],
["Een ongewone start die vooral op het veld e5 mikt.","An unusual start that mainly aims at the square e5.","Ein ungewöhnlicher Anfang, der vor allem auf das Feld e5 zielt.","Un début inhabituel qui vise surtout la case e5."],
["Een opening met een Nederlandse naam! Zwart vecht om het veld e4.","An opening with a Dutch name! Black fights for the square e4.","Eine Eröffnung mit niederländischem Namen! Schwarz kämpft um das Feld e4.","Une ouverture au nom hollandais ! Les noirs se battent pour la case e4."],
["Een opening via de rechterkant.","An opening via the right-hand side.","Eine Eröffnung über die rechte Seite.","Une ouverture par l’aile droite."],
["Een rustige opening via de linkerkant.","A quiet opening via the left-hand side.","Eine ruhige Eröffnung über die linke Seite.","Une ouverture tranquille par l’aile gauche."],
["Een rustige verdediging, genoemd naar een Franse schaker en componist.","A calm defence, named after a French chess player and composer.","Eine ruhige Verteidigung, benannt nach einem französischen Schachspieler und Komponisten.","Une défense calme, qui porte le nom d’un joueur d’échecs et compositeur français."],
["Een solide verdediging: straks steunt de c-pion de opmars naar d5.","A solid defence: soon the c-pawn will support the advance to d5.","Eine solide Verteidigung: Gleich unterstützt der c-Bauer den Vorstoß nach d5.","Une défense solide : le pion c soutiendra bientôt l’avancée en d5."],
["Een stevige start, iets meer naar rechts.","A solid start, a little more to the right.","Ein solider Anfang, etwas weiter rechts.","Un début solide, un peu plus à droite."],
["Een stevige start: de pion op d4 houdt het midden in de gaten.","A solid start: the pawn on d4 keeps an eye on the centre.","Ein solider Anfang: Der Bauer auf d4 hat das Zentrum im Blick.","Un début solide : le pion en d4 surveille le centre."],
["Een tip: probeer uw {0} naar {1}.","A tip: try your {0} to {1}.","Ein Tipp: Versuchen Sie {0|uwa} nach {1}.","Un conseil : essayez {0|uw} en {1}."],
["Een tip: schuif van {0} naar {1}.","A tip: move from {0} to {1}.","Ein Tipp: Ziehen Sie von {0} nach {1}.","Un conseil : jouez de {0} à {1}."],
["Eerst moet mijn koning uit het schaak.","First my king has to get out of check.","Zuerst muss mein König aus dem Schach.","D’abord, mon roi doit sortir de l’échec."],
["Engelse opening","English Opening","Englische Eröffnung","Ouverture anglaise"],
["Even denken…","Let me think…","Mal überlegen…","Réfléchissons…"],
["Even kijken waar ik heen kan.","Let me see where I can go.","Mal sehen, wohin ich ziehen kann.","Voyons où je peux aller."],
["Even kijken…","Let me see…","Mal sehen…","Voyons…"],
["Even tellen…","Let me count…","Mal zählen…","Comptons…"],
["Franse verdediging","French Defence","Französische Verteidigung","Défense française"],
["Geen klok","No clock","Keine Uhr","Sans pendule"],
["Geen probleem, we doen hem over.","No problem, we will do it again.","Kein Problem, wir machen ihn noch einmal.","Pas de problème, on le refait."],
["Gefeliciteerd, u heeft gewonnen! Heel goed gespeeld.","Congratulations, you won! Very well played.","Herzlichen Glückwunsch, Sie haben gewonnen! Sehr gut gespielt.","Félicitations, vous avez gagné ! Très bien joué."],
["Gelijkspel","Draw","Unentschieden","Match nul"],
["Gelijkspel.","Draw.","Unentschieden.","Match nul."],
["Gelijkspel. Dat was spannend!","A draw. That was exciting!","Unentschieden. Das war spannend!","Match nul. C’était passionnant !"],
["Geweigerd damegambiet","Queen’s Gambit Declined","Abgelehntes Damengambit","Gambit dame refusé"],
["Goed, die zet nemen we terug. Kijk nog eens rustig.","All right, we will take that move back. Have another calm look.","Gut, den Zug nehmen wir zurück. Schauen Sie in Ruhe noch einmal.","Bien, on reprend ce coup. Regardez tranquillement encore une fois."],
["Hallo! Ik speel met {0}. {1} Veel plezier!","Hello! I am playing {0}. {1} Have fun!","Hallo! Ich spiele {0}. {1} Viel Spaß!","Bonjour ! Je joue avec les {0}. {1} Amusez-vous bien !"],
["Het lot heeft gekozen: u speelt met wit en begint.","Fate has decided: you play white and start.","Das Los hat entschieden: Sie spielen Weiß und beginnen.","Le sort a décidé : vous jouez les blancs et commencez."],
["Het lot heeft gekozen: u speelt met zwart. De computer begint.","Fate has decided: you play black. The computer starts.","Das Los hat entschieden: Sie spielen Schwarz. Der Computer beginnt.","Le sort a décidé : vous jouez les noirs. L’ordinateur commence."],
["Hm, daar kan ik iets mee.","Hm, I can do something with that.","Hm, damit kann ich etwas anfangen.","Hum, je peux en tirer quelque chose."],
["Hm, {0} op {1} staat onbeschermd.","Hm, {0} on {1} is unprotected.","Hm, {0|n} auf {1} ist ungedeckt.","Hum, {0} en {1} n’est pas protégé{0|fe}."],
["Hmm… of kunt u nu slaan?","Hmm… or can you capture now?","Hmm… oder können Sie jetzt schlagen?","Hmm… ou pouvez-vous prendre maintenant ?"],
["Hoe sterk speelt de computer?","How strongly does the computer play?","Wie stark spielt der Computer?","À quel niveau joue l’ordinateur ?"],
["Hollandse verdediging","Dutch Defence","Holländische Verteidigung","Défense hollandaise"],
["Ik ga er eens goed voor zitten.","I am going to give this my full attention.","Ich nehme mir richtig Zeit dafür.","Je vais m’y mettre sérieusement."],
["Ik heb er nu {0}, u {1}.","I now have {0}, you have {1}.","Ich habe jetzt {0}, Sie {1}.","J’en ai maintenant {0}, vous {1}."],
["Ik heb gewonnen. Bedankt voor het spel! Nog een keer?","I won. Thanks for the game! One more?","Ich habe gewonnen. Danke für das Spiel! Noch eins?","J’ai gagné. Merci pour la partie ! On en refait une ?"],
["Ik heb maar één mogelijke zet…","I only have one possible move…","Ich habe nur einen möglichen Zug…","Je n’ai qu’un seul coup possible…"],
["Ik heb nu {0} keer op rij gewonnen. Zal ik het u iets makkelijker maken? Dan wordt het weer leuk.","I have now won {0} times in a row. Shall I make it a little easier for you? Then it will be fun again.","Ich habe jetzt {0}-mal in Folge gewonnen. Soll ich es Ihnen etwas leichter machen? Dann macht es wieder Spaß.","J’ai gagné {0} fois de suite. Voulez-vous que je vous facilite un peu la tâche ? Ce sera plus amusant."],
["Ik kies voor {0} {1}. {2}","I choose {0} {1}. {2}","Ich wähle {0} {1}. {2}","Je choisis {0} {1}. {2}"],
["Ik moet op mijn koning letten.","I must watch my king.","Ich muss auf meinen König aufpassen.","Je dois surveiller mon roi."],
["Ik moet slaan, er is maar één manier…","I have to capture, there is only one way…","Ich muss schlagen, es gibt nur einen Weg…","Je dois prendre, il n’y a qu’une façon…"],
["Ik moet slaan. Welke kant op…","I have to capture. Which way…","Ich muss schlagen. In welche Richtung…","Je dois prendre. Dans quel sens…"],
["Ik rokeer. Dan staat mijn koning veilig achter de pionnen.","I castle. Then my king is safe behind the pawns.","Ich rochiere. Dann steht mein König sicher hinter den Bauern.","Je roque. Mon roi est ainsi à l’abri derrière les pions."],
["Ik schuif van {0} naar {1}.","I move from {0} to {1}.","Ich ziehe von {0} nach {1}.","Je joue de {0} à {1}."],
["Ik sla uw schijf op {0}.","I take your piece on {0}.","Ich schlage Ihren Stein auf {0}.","Je prends votre pion en {0}."],
["Ik sla {0} schijven in één keer!","I take {0} pieces in one go!","Ich schlage {0} Steine auf einmal!","Je prends {0} pions d’un coup !"],
["Ik speel rustig, dus neem gerust de tijd.","I play calmly, so take your time.","Ich spiele ruhig, also lassen Sie sich ruhig Zeit.","Je joue tranquillement, prenez votre temps."],
["Ik sta nu {0} voor.","I am now {0} ahead.","Ich bin jetzt {0|a} vorne.","J’ai maintenant {0} d’avance."],
["Ik wil geen schijven weggeven.","I do not want to give away any pieces.","Ich will keine Steine verschenken.","Je ne veux pas donner de pions."],
["Ik zal mijn best doen.","I will do my best.","Ich gebe mein Bestes.","Je vais faire de mon mieux."],
["Ik zet mijn pion naar {0}. Zo krijg ik ruimte in het midden.","I move my pawn to {0}. That gives me room in the centre.","Ich ziehe meinen Bauern nach {0}. So bekomme ich Platz im Zentrum.","J’avance mon pion en {0}. J’obtiens ainsi de l’espace au centre."],
["Ik zie wat u van plan bent: het herdersmat! Dame en loper samen op f","I see what you are up to: Scholar’s Mate! Queen and bishop together on f","Ich sehe, was Sie vorhaben: das Schäfermatt! Dame und Läufer zusammen auf f","Je vois ce que vous préparez : le coup du berger ! La dame et le fou ensemble sur f"],
["In het midden staat hij sterk.","It is strong in the centre.","In der Mitte steht er stark.","Au centre, il est fort."],
["Indische verdediging","Indian Defence","Indische Verteidigung","Défense indienne"],
["Interessante zet.","Interesting move.","Interessanter Zug.","Coup intéressant."],
["Italiaans voor ‘rustig spel’: beide lopers mikken op het midden.","Italian for ‘quiet game’: both bishops aim at the centre.","Italienisch für ‚ruhiges Spiel‘: Beide Läufer zielen auf das Zentrum.","« Jeu tranquille » en italien : les deux fous visent le centre."],
["Italiaanse partij","Italian Game","Italienische Partie","Partie italienne"],
["Ja, stoppen","Yes, stop","Ja, aufhören","Oui, arrêter"],
["Ja, u kunt nu slaan. Dan gaan we ruilen.","Yes, you can capture now. Then we will exchange.","Ja, Sie können jetzt schlagen. Dann tauschen wir.","Oui, vous pouvez prendre maintenant. On va échanger."],
["Kan u daarna slaan?","Can you capture after that?","Können Sie danach schlagen?","Pourrez-vous prendre ensuite ?"],
["Kies hoe u wilt spelen en klik op ‘Begin’. Het spel opent over het hele scherm.","Choose how you want to play and click ‘Start’. The game opens full screen.","Wählen Sie, wie Sie spielen möchten, und klicken Sie auf ‚Start‘. Das Spiel öffnet sich im Vollbild.","Choisissez comment jouer et cliquez sur « Commencer ». Le jeu s’ouvre en plein écran."],
["Kijk eens aan:","Look at that:","Schauen Sie mal:","Regardez :"],
["Komt een schijf op de achterste rij van de ander, dan wordt hij een","When a piece reaches the other side’s back row, it becomes a","Erreicht ein Stein die hinterste Reihe des Gegners, wird er zur","Quand un pion atteint la dernière rangée de l’adversaire, il devient une"],
["Koningsgambiet","King’s Gambit","Königsgambit","Gambit du roi"],
["Koningsindische verdediging","King’s Indian Defence","Königsindische Verteidigung","Défense est-indienne"],
["Koningspionopening","King’s Pawn Opening","Königsbauernspiel","Ouverture du pion roi"],
["Korte lessen: hoe lopen de stukken, schaakmat zetten, de vork, rokeren en meer. Met opdrachten op het bord.","Short lessons: how the pieces move, checkmate, the fork, castling and more. With tasks on the board.","Kurze Lektionen: wie die Figuren ziehen, Schachmatt setzen, die Gabel, Rochade und mehr. Mit Aufgaben auf dem Brett.","De courtes leçons : la marche des pièces, le mat, la fourchette, le roque et plus encore. Avec des exercices sur l’échiquier."],
["Kunt u op meer manieren slaan, dan moet u de manier kiezen waarmee u de meeste schijven slaat.","If you can capture in more than one way, you must choose the way that captures the most pieces.","Können Sie auf mehrere Arten schlagen, müssen Sie die Art wählen, mit der Sie die meisten Steine schlagen.","Si vous pouvez prendre de plusieurs façons, vous devez choisir celle qui prend le plus de pions."],
["Laat het lot beslissen","Let fate decide","Das Los entscheiden lassen","Laisser le sort décider"],
["Laat me even nadenken.","Let me think for a moment.","Lassen Sie mich kurz nachdenken.","Laissez-moi réfléchir un instant."],
["Let op {0} op {1}!","Watch out for {0} on {1}!","Achtung, {0|n} auf {1}!","Attention à {0} en {1} !"],
["Met dit stuk kunt u nu geen zet doen.","You cannot move this piece right now.","Mit dieser Figur können Sie jetzt keinen Zug machen.","Vous ne pouvez pas jouer cette pièce pour l’instant."],
["Met een klok heeft elke speler een vaste tijd voor het hele spel. Is uw tijd op, dan heeft u verloren.","With a clock, each player has a fixed amount of time for the whole game. If your time runs out, you lose.","Mit einer Uhr hat jeder Spieler eine feste Zeit für die ganze Partie. Ist Ihre Zeit um, haben Sie verloren.","Avec une pendule, chaque joueur a un temps fixe pour toute la partie. Si votre temps est écoulé, vous avez perdu."],
["Met welke kleur speelt u?","Which colour do you play?","Mit welcher Farbe spielen Sie?","Avec quelle couleur jouez-vous ?"],
["Mijn pion haalt de overkant en wordt een dame!","My pawn reaches the other side and becomes a queen!","Mein Bauer erreicht die andere Seite und wird zur Dame!","Mon pion atteint l’autre bout et devient une dame !"],
["Mijn schijf wordt een dam!","My piece becomes a king!","Mein Stein wird zur Dame!","Mon pion devient une dame !"],
["Mijn {0} gaat naar {1}.","My {0} goes to {1}.","{0|Mijnn} zieht nach {1}.","{0|Mijn} va en {1}."],
["Na een sprong mag u meteen doorslaan als dat kan. De app laat zien welke zetten mogen.","After a jump you may capture again straight away if possible. The app shows which moves are allowed.","Nach einem Sprung dürfen Sie gleich weiterschlagen, wenn das geht. Die App zeigt, welche Züge erlaubt sind.","Après un saut, vous pouvez reprendre aussitôt si c’est possible. L’application montre les coups permis."],
["Naar {0} schuiven? Nee, dan slaat u {1}.","Move to {0}? No, then you take {1}.","Nach {0} ziehen? Nein, dann schlagen Sie {1}.","Aller en {0} ? Non, vous prendriez {1}."],
["Nieuw spel: {0}, {1}.","New game: {0}, {1}.","Neues Spiel: {0}, {1}.","Nouvelle partie : {0}, {1}."],
["Nimzo-Indische verdediging","Nimzo-Indian Defence","Nimzo-Indische Verteidigung","Défense nimzo-indienne"],
["Nog even en dit wordt een dam.","A little more and this will become a king.","Gleich wird das eine Dame.","Encore un peu et ce sera une dame."],
["Nu val ik {0} op {1} aan.","Now I attack {0} on {1}.","Jetzt greife ich {0|a} auf {1} an.","Maintenant j’attaque {0} en {1}."],
["Oei, schaak. Even opletten.","Oops, check. Careful now.","Oje, Schach. Aufpassen.","Oups, échec. Attention."],
["Om rustig te leren","To learn at your own pace","Um in Ruhe zu lernen","Pour apprendre tranquillement"],
["Omgekeerde Siciliaan","Reversed Sicilian","Umgekehrter Sizilianer","Sicilienne inversée"],
["Ook een sterke start naar het midden.","Also a strong start towards the centre.","Auch ein starker Anfang Richtung Zentrum.","Aussi un bon début vers le centre."],
["Ook wel Petrov genoemd: zwart valt meteen terug aan in plaats van te verdedigen.","Also called the Petrov: Black counter-attacks straight away instead of defending.","Auch Petrow genannt: Schwarz greift sofort zurück an, statt zu verteidigen.","Aussi appelée Petrov : les noirs contre-attaquent tout de suite au lieu de défendre."],
["Ook wel Ruy López genoemd. De loper zet druk op het paard dat e5 verdedigt.","Also called the Ruy López. The bishop puts pressure on the knight that defends e5.","Auch Ruy López genannt. Der Läufer setzt den Springer unter Druck, der e5 verteidigt.","Aussi appelée Ruy López. Le fou met la pression sur le cavalier qui défend e5."],
["Op deze stand: {0} keer gespeeld, {1} keer gewonnen{2}.","At this setting: played {0} times, won {1} times{2}.","Bei dieser Einstellung: {0}-mal gespielt, {1}-mal gewonnen{2}.","À ce niveau : {0} parties jouées, {1} gagnées{2}."],
["Open spel","Open Game","Offene Partie","Partie ouverte"],
["Pat: gelijkspel.","Stalemate: draw.","Patt: unentschieden.","Pat : match nul."],
["Russische verdediging","Russian Defence","Russische Verteidigung","Défense russe"],
["Rustig aan","Take it easy","Ganz in Ruhe","Tranquillement"],
["Scandinavische verdediging","Scandinavian Defence","Skandinavische Verteidigung","Défense scandinave"],
["Schaak!","Check!","Schach!","Échec !"],
["Schaak! Uw koning wordt aangevallen.","Check! Your king is being attacked.","Schach! Ihr König wird angegriffen.","Échec ! Votre roi est attaqué."],
["Schaak, hè? Daar moet ik iets aan doen.","Check, eh? I need to do something about that.","Schach, was? Da muss ich etwas tun.","Échec, hein ? Je dois réagir."],
["Schaakbord","Chessboard","Schachbrett","Échiquier"],
["Schotse partij","Scotch Game","Schottische Partie","Partie écossaise"],
["Schuiven, slaan, een dam halen en slimme slagen. Met opdrachten op het bord.","Moving, capturing, getting a king and clever shots. With tasks on the board.","Ziehen, schlagen, eine Dame holen und schlaue Schläge. Mit Aufgaben auf dem Brett.","Avancer, prendre, faire une dame et coups astucieux. Avec des exercices sur le damier."],
["Siciliaanse verdediging","Sicilian Defence","Sizilianische Verteidigung","Défense sicilienne"],
["Slaan doet u door over een schijf van de ander heen te springen. Dat mag ook achteruit.","You capture by jumping over one of the other player’s pieces. This may also be done backwards.","Sie schlagen, indem Sie über einen Stein des Gegners springen. Das darf auch rückwärts sein.","On prend en sautant par-dessus un pion adverse. C’est permis aussi vers l’arrière."],
["Slaan is verplicht.","Capturing is compulsory.","Schlagen ist Pflicht.","La prise est obligatoire."],
["Slaan is verplicht. Wat is het beste?","Capturing is compulsory. What is best?","Schlagen ist Pflicht. Was ist am besten?","La prise est obligatoire. Quel est le meilleur choix ?"],
["Slavische verdediging","Slav Defence","Slawische Verteidigung","Défense slave"],
["Spaanse partij","Spanish Game","Spanische Partie","Partie espagnole"],
["Speel met een klok van 10 minuten","Play with a 10-minute clock","Mit 10-Minuten-Uhr spielen","Jouer avec une pendule de 10 minutes"],
["Speel met {0} minuten","Play with {0} minutes","Mit {0} Minuten spielen","Jouer avec {0} minutes"],
["Speel met {0} {1}","Play with {0} {1}","Mit {0} {1} spielen","Jouer avec {0} {1}"],
["Speel op {0}","Play at {0}","Auf {0} spielen","Jouer en {0}"],
["Speel zonder klok","Play without a clock","Ohne Uhr spielen","Jouer sans pendule"],
["Spelregels van dammen","Rules of draughts","Spielregeln für Dame","Règles du jeu de dames"],
["Staat alles nog gedekt?","Is everything still protected?","Ist noch alles gedeckt?","Tout est-il encore protégé ?"],
["Teruggezet. Neem gerust de tijd.","Taken back. Take your time.","Zurückgenommen. Lassen Sie sich ruhig Zeit.","Coup annulé. Prenez votre temps."],
["Tweepaardenspel","Two Knights Defence","Zweispringerspiel","Défense des deux cavaliers"],
["U begint","You start","Sie beginnen","Vous commencez"],
["U bent aan zet.","It is your move.","Sie sind am Zug.","À vous de jouer."],
["U heeft gewonnen!","You won!","Sie haben gewonnen!","Vous avez gagné !"],
["U heeft gewonnen. Knap gedaan!","You won. Well done!","Sie haben gewonnen. Toll gemacht!","Vous avez gagné. Bravo !"],
["U heeft nu {0} keer op rij gewonnen op {1}, {2}. Tijd voor een grotere uitdaging?","You have now won {0} times in a row at {1}, {2}. Time for a bigger challenge?","Sie haben jetzt {0}-mal in Folge auf {1}, {2} gewonnen. Zeit für eine größere Herausforderung?","Vous avez gagné {0} fois de suite en {1}, {2}. Prêt pour un plus grand défi ?"],
["U heeft nu {0} keer op rij gewonnen, op de moeilijkste stand met de kortste klok. U bent bijna niet te verslaan!","You have now won {0} times in a row, at the hardest setting with the shortest clock. You are almost unbeatable!","Sie haben jetzt {0}-mal in Folge gewonnen, auf der schwersten Stufe mit der kürzesten Uhr. Sie sind fast unschlagbar!","Vous avez gagné {0} fois de suite, au niveau le plus difficile avec la pendule la plus courte. Vous êtes presque imbattable !"],
["U heeft {0} keer op rij gewonnen!","You have won {0} times in a row!","Sie haben {0}-mal in Folge gewonnen!","Vous avez gagné {0} fois de suite !"],
["U kunt geen zet meer doen.","You cannot make a move any more.","Sie können keinen Zug mehr machen.","Vous ne pouvez plus jouer."],
["U kunt later verder spelen via ‘Verder met het vorige spel’ in het menu.","You can continue later via ‘Continue the previous game’ in the menu.","Sie können später über ‚Mit dem vorigen Spiel weitermachen‘ im Menü weiterspielen.","Vous pourrez reprendre plus tard via « Reprendre la partie précédente » dans le menu."],
["U mag slaan, maar dan sla ik terug.","You may capture, but then I will take back.","Sie dürfen schlagen, aber dann schlage ich zurück.","Vous pouvez prendre, mais je reprendrai."],
["U moet slaan. De schijven met een rode rand kunnen slaan.","You must capture. The pieces with a red border can capture.","Sie müssen schlagen. Die Steine mit rotem Rand können schlagen.","Vous devez prendre. Les pions entourés de rouge peuvent prendre."],
["U moet slaan{0}!","You must capture{0}!","Sie müssen schlagen{0}!","Vous devez prendre{0} !"],
["U opent met {0}. {1}","You open with the {0}. {1}","Sie eröffnen mit der {0}. {1}","Vous ouvrez avec la {0}. {1}"],
["U rokeert.","You castle.","Sie rochieren.","Vous roquez."],
["U rokeert. Verstandig, uw koning staat nu veiliger.","You castle. Sensible, your king is safer now.","Sie rochieren. Vernünftig, Ihr König steht jetzt sicherer.","Vous roquez. Sage décision, votre roi est plus en sécurité."],
["U slaat een schijf van mij. Goed gezien.","You take one of my pieces. Well spotted.","Sie schlagen einen Stein von mir. Gut gesehen.","Vous prenez un de mes pions. Bien vu."],
["U slaat er {0} in één keer. Knap!","You take {0} at once. Impressive!","Sie schlagen {0} auf einmal. Toll!","Vous en prenez {0} d’un coup. Bravo !"],
["U staat {0} voor. Ik moet goed opletten.","You are {0} ahead. I need to be careful.","Sie sind {0|a} vorne. Ich muss gut aufpassen.","Vous avez {0} d’avance. Je dois faire attention."],
["U: {0} naar {1}{2}{3}.","You: {0} to {1}{2}{3}.","Sie: {0} nach {1}{2}{3}.","Vous : {0} en {1}{2}{3}."],
["Uw tijd is op.","Your time is up.","Ihre Zeit ist abgelaufen.","Votre temps est écoulé."],
["Verloren","Lost","Verloren","Perdu"],
["Vierpaardenspel","Four Knights Game","Vierspringerspiel","Partie des quatre cavaliers"],
["Wat bent u van plan…","What are you up to…","Was haben Sie vor…","Que préparez-vous…"],
["Wat de computer denkt","What the computer is thinking","Was der Computer denkt","Ce que pense l’ordinateur"],
["Wat doet u als ik dit doe?","What will you do if I do this?","Was machen Sie, wenn ich das mache?","Que ferez-vous si je fais ceci ?"],
["Wat zijn mijn mogelijkheden…","What are my options…","Was sind meine Möglichkeiten…","Quelles sont mes options…"],
["We hebben allebei {0} {1}. Ik denk mee op mijn eigen klok.","We both have {0} {1}. I think along on my own clock.","Wir haben beide {0} {1}. Ich denke auf meiner eigenen Uhr mit.","Nous avons tous les deux {0} {1}. Je réfléchis sur ma propre pendule."],
["We hebben er allebei {0}.","We both have {0}.","Wir haben beide {0}.","Nous en avons {0} chacun."],
["We staan weer gelijk.","We are level again.","Wir stehen wieder gleich.","Nous sommes de nouveau à égalité."],
["Weense partij","Vienna Game","Wiener Partie","Partie viennoise"],
["Welkom terug! We gaan verder waar we gebleven waren.","Welcome back! Let’s carry on where we left off.","Willkommen zurück! Wir machen da weiter, wo wir aufgehört haben.","Bon retour ! Reprenons là où nous en étions."],
["Wie geen zet meer kan doen, heeft verloren.","Whoever cannot make a move any more has lost.","Wer keinen Zug mehr machen kann, hat verloren.","Celui qui ne peut plus jouer a perdu."],
["Willekeurig","Random","Zufällig","Au hasard"],
["Wilt u stoppen met dit spel?","Do you want to stop this game?","Möchten Sie dieses Spiel beenden?","Voulez-vous arrêter cette partie ?"],
["Wit begint. U schuift een schijf schuin naar voren, één vakje.","White starts. You move a piece diagonally forward, one square.","Weiß beginnt. Sie schieben einen Stein schräg nach vorne, ein Feld.","Les blancs commencent. Vous avancez un pion en diagonale, d’une case."],
["Wit biedt een pion aan om het midden te veroveren.","White offers a pawn to conquer the centre.","Weiß bietet einen Bauern an, um das Zentrum zu erobern.","Les blancs offrent un pion pour conquérir le centre."],
["Wit brengt eerst het paard en houdt de pion op f2 achter de hand.","White first brings out the knight and keeps the pawn on f2 in reserve.","Weiß bringt erst den Springer und hält den Bauern auf f2 in Reserve.","Les blancs sortent d’abord le cavalier et gardent le pion f2 en réserve."],
["Wit offert een pion voor een snelle aanval. Spannend en ouderwets!","White sacrifices a pawn for a quick attack. Exciting and old-fashioned!","Weiß opfert einen Bauern für einen schnellen Angriff. Spannend und altmodisch!","Les blancs sacrifient un pion pour une attaque rapide. Palpitant et à l’ancienne !"],
["Wit opent meteen het midden.","White opens the centre straight away.","Weiß öffnet sofort das Zentrum.","Les blancs ouvrent tout de suite le centre."],
["Zwart bouwt een stevige pionketen en valt het midden later aan.","Black builds a solid pawn chain and attacks the centre later.","Schwarz baut eine solide Bauernkette und greift das Zentrum später an.","Les noirs construisent une chaîne de pions solide et attaquent le centre plus tard."],
["Zwart brengt eerst het paard en wacht af wat wit doet.","Black first brings out the knight and waits to see what White does.","Schwarz bringt erst den Springer und wartet ab, was Weiß macht.","Les noirs sortent d’abord le cavalier et attendent de voir ce que font les blancs."],
["Zwart laat wit eerst het midden nemen en valt het later aan.","Black lets White take the centre first and attacks it later.","Schwarz lässt Weiß zuerst das Zentrum nehmen und greift es später an.","Les noirs laissent d’abord le centre aux blancs et l’attaquent plus tard."],
["Zwart laat wit het midden nemen en valt het later aan.","Black lets White take the centre and attacks it later.","Schwarz lässt Weiß das Zentrum nehmen und greift es später an.","Les noirs laissent le centre aux blancs et l’attaquent plus tard."],
["Zwart lokt de witte pionnen naar voren om ze later aan te vallen.","Black lures the white pawns forward to attack them later.","Schwarz lockt die weißen Bauern nach vorne, um sie später anzugreifen.","Les noirs attirent les pions blancs vers l’avant pour les attaquer plus tard."],
["Zwart neemt de pion niet en houdt het midden stevig vast.","Black does not take the pawn and holds the centre firmly.","Schwarz nimmt den Bauern nicht und hält das Zentrum fest.","Les noirs ne prennent pas le pion et tiennent fermement le centre."],
["Zwart pakt de pion, maar wit krijgt er ruimte voor terug.","Black takes the pawn, but White gets space in return.","Schwarz nimmt den Bauern, aber Weiß bekommt dafür Raum.","Les noirs prennent le pion, mais les blancs obtiennent de l’espace en échange."],
["Zwart steunt de pion op d5 met de c-pion. Heel solide.","Black supports the pawn on d5 with the c-pawn. Very solid.","Schwarz stützt den Bauern auf d5 mit dem c-Bauern. Sehr solide.","Les noirs soutiennent le pion d5 avec le pion c. Très solide."],
["Zwart valt de pion op e4 meteen aan.","Black attacks the pawn on e4 straight away.","Schwarz greift sofort den Bauern auf e4 an.","Les noirs attaquent tout de suite le pion e4."],
["Zwart valt meteen de pion op e4 aan. Het kan snel scherp worden.","Black attacks the pawn on e4 straight away. Things can get sharp quickly.","Schwarz greift sofort den Bauern auf e4 an. Es kann schnell scharf werden.","Les noirs attaquent tout de suite le pion e4. Ça peut vite devenir tendu."],
["Zwart vecht vanaf de zijkant om het midden. Een van de meest gespeelde verdedigingen ter wereld.","Black fights for the centre from the side. One of the most played defences in the world.","Schwarz kämpft vom Rand aus um das Zentrum. Eine der meistgespielten Verteidigungen der Welt.","Les noirs se battent pour le centre depuis le côté. L’une des défenses les plus jouées au monde."],
["denkt na","is thinking","denkt nach","réfléchit"],
["een pion","a pawn","ein Bauer","un pion"],
["een schijf","a piece","ein Stein","un pion"],
["een stuk","a piece","eine Figur","une pièce"],
["een toren","a rook","ein Turm","une tour"],
["flink wat","quite a lot","deutlich","nettement"],
["geen zetten","no moves","keine Züge","plus de coups"],
["mijn schijf","my piece","mein Stein","mon pion"],
["per speler","per player","pro Spieler","par joueur"],
["uw pion","your pawn","Ihr Bauer","votre pion"],
["zonder klok","without a clock","ohne Uhr","sans pendule"],
["{0} keer op rij gewonnen","won {0} times in a row","{0}-mal in Folge gewonnen","{0} victoires de suite"],
["{0} keer op rij verloren","lost {0} times in a row","{0}-mal in Folge verloren","{0} défaites de suite"],
["{0} op {1}, {2}.","{0} on {1}, {2}.","{0} auf {1}, {2}.","{0} en {1}, {2}."],
["{0}u speelt {1} {2}. {3}","{0}you play {1} {2}. {3}","{0}Sie spielen {1} {2}. {3}","{0}vous jouez {1} {2}. {3}"],
["Binnenland","National","Inland","National"],
["Buitenland","World","Ausland","Monde"],
["Laatste nieuws","Latest news","Neueste Nachrichten","Dernières actualités"],
["Voetbal","Football","Fußball","Football"],
["Goedemorgen","Good morning","Guten Morgen","Bonjour"],
["Goedemiddag","Good afternoon","Guten Tag","Bon après-midi"],
["Goedenavond","Good evening","Guten Abend","Bonsoir"],
["Goedenacht","Good night","Gute Nacht","Bonne nuit"],
["Achtergronden, documentaires en cultuur","Background, documentaries and culture","Hintergründe, Dokumentationen und Kultur","Analyses, documentaires et culture"],
["Alle zenders van NPO","All NPO channels","Alle Sender der NPO","Toutes les chaînes NPO"],
["Journaal, quizzen, sport en grote evenementen","News, quizzes, sport and big events","Nachrichten, Quizshows, Sport und große Ereignisse","Journal, jeux, sport et grands événements"],
["Series, humor en programma’s voor jongeren","Series, comedy and programmes for young people","Serien, Humor und Sendungen für junge Leute","Séries, humour et programmes pour les jeunes"],
["Regenradar","Rain radar","Regenradar","Radar de pluie"],
["Regionale omroep","Regional broadcaster","Regionaler Sender","Média régional"],
["Stem van de computer","Computer voice","Stimme des Computers","Voix de l’ordinateur"],
["Dit is een test.","This is a test.","Das ist ein Test.","Ceci est un test."],
["Balbezit","Possession","Ballbesitz","Possession"],
["Naar boven","To the top","Nach oben","Haut de page"],
["NOS-nieuws","NOS news","NOS-Nachrichten","Actualités NOS"],
["Hmm…","Hmm…","Hmm…","Hmm…"],
["Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app. {0}","Close the window with the cross at the top right; then you are back in this app. {0}","Das Fenster schließen Sie mit dem Kreuz oben rechts; dann sind Sie wieder in dieser App. {0}","Fermez la fenêtre avec la croix en haut à droite ; vous revenez alors dans l’application. {0}"],
["Een dam slaat ook van een afstand. Sla de zwarte schijf; u mag kiezen waar u landt.","A king also captures from a distance. Take the black piece; you may choose where to land.","Eine Dame schlägt auch aus der Entfernung. Schlagen Sie den schwarzen Stein; Sie dürfen wählen, wo Sie landen.","Une dame prend aussi à distance. Prenez le pion noir ; vous pouvez choisir où atterrir."],
["U speelt met zwart; het bord staat nu omgedraaid. De computer speelt wit en begint.","You play Black; the board is now turned around. The computer plays White and starts.","Sie spielen Schwarz; das Brett ist jetzt umgedreht. Der Computer spielt Weiß und beginnt.","Vous jouez les noirs ; l’échiquier est maintenant retourné. L’ordinateur joue les blancs et commence."],
["Eerst het paard eruit; de pionnen volgen later.","The knight comes out first; the pawns follow later.","Zuerst der Springer heraus; die Bauern folgen später.","D’abord le cavalier ; les pions suivront plus tard."],
["Op een bord van 10 bij 10, met de echte regels. Slaan is verplicht; de app laat zien welke schijven moeten slaan.","On a 10 by 10 board, with the real rules. Capturing is compulsory; the app shows which pieces have to capture.","Auf einem Brett mit 10 mal 10 Feldern, mit den echten Regeln. Schlagen ist Pflicht; die App zeigt, welche Steine schlagen müssen.","Sur un damier de 10 sur 10, avec les vraies règles. La prise est obligatoire ; l’application montre quels pions doivent prendre."],
["Speel tegen de computer. Klik op een stuk; de app laat zien waar het heen mag.","Play against the computer. Click a piece; the app shows where it may go.","Spielen Sie gegen den Computer. Klicken Sie auf eine Figur; die App zeigt, wohin sie ziehen darf.","Jouez contre l’ordinateur. Cliquez sur une pièce ; l’application montre où elle peut aller."],
["Nu u: {0}","Now you: {0}","Jetzt Sie: {0}","À vous : {0}"],
["Goed! {0}","Good! {0}","Gut! {0}","Bien ! {0}"],
["Wit: {0}","White: {0}","Weiß: {0}","Blancs : {0}"],
["U","You","Sie","Vous"],
["nauwkeurig","accurate","genau","de précision"],
["Bewaarde artikelen en puzzels werken gewoon.","Saved articles and puzzles still work.","Gespeicherte Artikel und Rätsel funktionieren weiterhin.","Les articles enregistrés et les jeux fonctionnent toujours."],
["geel","yellow","Gelb","jaune"],
["oranje","orange","Orange","orange"],
["rood","red","Rot","rouge"],
["Code {0}: {1} in {2}, vanaf {3}, tot {4}.","Code {0}: {1} in {2}, from {3} until {4}.","Warnstufe {0}: {1} in {2}, ab {3} bis {4}.","Vigilance {0} : {1} en {2}, de {3} à {4}."],
["Code {0}: {1} in {2}, tot {3}.","Code {0}: {1} in {2}, until {3}.","Warnstufe {0}: {1} in {2}, bis {3}.","Vigilance {0} : {1} en {2}, jusqu’à {3}."],
["Code {0}: {1} in {2}, vanaf {3}.","Code {0}: {1} in {2}, from {3}.","Warnstufe {0}: {1} in {2}, ab {3}.","Vigilance {0} : {1} en {2}, à partir de {3}."],
["Code {0}: {1} in {2}.","Code {0}: {1} in {2}.","Warnstufe {0}: {1} in {2}.","Vigilance {0} : {1} en {2}."],
["Code {0}: {1}, tot {2}.","Code {0}: {1}, until {2}.","Warnstufe {0}: {1}, bis {2}.","Vigilance {0} : {1}, jusqu’à {2}."],
["Code {0}: {1}.","Code {0}: {1}.","Warnstufe {0}: {1}.","Vigilance {0} : {1}."],
["{0} ({1})","{0} ({1})","{0} ({1})","{0} ({1})"],
["Mecklenburg-Voor-Pommeren","Mecklenburg-Western Pomerania","Mecklenburg-Vorpommern","Mecklembourg-Poméranie-Occidentale"],
["Noordrijn-Westfalen","North Rhine-Westphalia","Nordrhein-Westfalen","Rhénanie-du-Nord-Westphalie"],
["Rijnland-Palts","Rhineland-Palatinate","Rheinland-Pfalz","Rhénanie-Palatinat"],
["Saksen-Anhalt","Saxony-Anhalt","Sachsen-Anhalt","Saxe-Anhalt"],
["Sleeswijk-Holstein","Schleswig-Holstein","Schleswig-Holstein","Schleswig-Holstein"],
["Noord-Ierland","Northern Ireland","Nordirland","Irlande du Nord"],
["U: {0} naar {1}, slaat {2}, wordt een dame.","You: {0} to {1}, takes {2}, becomes a queen.","Sie: {0} nach {1}, schlägt {2|a}, wird zur Dame.","Vous : {0} en {1}, prend {2}, devient une dame."],
["U: {0} naar {1}, slaat {2}.","You: {0} to {1}, takes {2}.","Sie: {0} nach {1}, schlägt {2|a}.","Vous : {0} en {1}, prend {2}."],
["U: {0} naar {1}, wordt een dame.","You: {0} to {1}, becomes a queen.","Sie: {0} nach {1}, wird zur Dame.","Vous : {0} en {1}, devient une dame."],
["U: {0} naar {1}.","You: {0} to {1}.","Sie: {0} nach {1}.","Vous : {0} en {1}."],
["opdracht","task","Aufgabe","exercice"],
["opdrachten","tasks","Aufgaben","exercices"],
["sterretje","star","Sternchen","étoile"],
["sterretjes","stars","Sternchen","étoiles"],
["minuut","minute","Minute","minute"],
["minuten","minutes","Minuten","minutes"],
["zet","move","Zug","coup"],
["zetten","moves","Züge","coups"],
["schijven","pieces","Steine","pions"],
["wit","white","Weiß","blancs"],
["zwart","black","Schwarz","noirs"],
["makkelijk","easy","leicht","facile"],
["gemiddeld","medium","mittel","moyen"],
["moeilijk","hard","schwer","difficile"],
["Op reis","Travel","Auf Reisen","En voyage"],
["Dichtbij huis","Close to home","In Ihrer Nähe","Près de chez vous"],
["Nieuws uit uw regio ({0})","News from your region ({0})","Nachrichten aus Ihrer Region ({0})","Actualités de votre région ({0})"],
["Eerst nieuws uit {0}, daarna uit de rest van de regio ({1})","News from {0} first, then from the rest of the region ({1})","Zuerst Nachrichten aus {0}, dann aus der übrigen Region ({1})","D’abord les actualités de {0}, puis du reste de la région ({1})"],
["Alleen nieuws uit {0} ({1})","Only news from {0} ({1})","Nur Nachrichten aus {0} ({1})","Uniquement les actualités de {0} ({1})"],
["Nu geen nieuws over {0}, daarom het nieuws uit de hele regio ({1})","No news about {0} right now, so here is news from the whole region ({1})","Gerade keine Nachrichten über {0}, deshalb Nachrichten aus der ganzen Region ({1})","Pas d’actualités sur {0} pour le moment, voici donc celles de toute la région ({1})"],
["Alleen nieuws uit mijn eigen stad (niet uit de rest van de regio)","Only news from my own town (not from the rest of the region)","Nur Nachrichten aus meiner eigenen Stadt (nicht aus der übrigen Region)","Uniquement les actualités de ma ville (pas du reste de la région)"],
["Voor het nieuws dichtbij huis en het weer. Nieuws uit uw eigen stad staat altijd bovenaan.","For news close to home and the weather. News from your own town is always at the top.","Für Nachrichten aus Ihrer Nähe und das Wetter. Nachrichten aus Ihrer eigenen Stadt stehen immer oben.","Pour les actualités près de chez vous et la météo. Les actualités de votre ville sont toujours en haut."],
["De teletekst van de ARD opent in een eigen, groot venster.","ARD's teletext opens in its own large window.","Der ARD Text öffnet sich in einem eigenen, großen Fenster.","Le télétexte de l’ARD s’ouvre dans sa propre grande fenêtre."],
["Nieuws, sport, weer en tv-gids, net als op de televisie","News, sport, weather and TV guide, just like on television","Nachrichten, Sport, Wetter und TV-Programm, wie im Fernsehen","Actualités, sport, météo et programme TV, comme à la télévision"],
["Openen","Open","Öffnen","Ouvrir"],
["Het venster sluit u met het kruisje rechtsboven; dan bent u weer terug in deze app.","Close the window with the cross at the top right to return to this app.","Schließen Sie das Fenster mit dem Kreuz oben rechts, dann sind Sie wieder in dieser App.","Fermez la fenêtre avec la croix en haut à droite pour revenir à cette application."],
["Blauw","Blue","Blau","Bleu"],
["Groen","Green","Grün","Vert"],
["Paars","Purple","Lila","Violet"],
["Rood","Red","Rot","Rouge"],
["Grijs","Grey","Grau","Gris"],
["Kleur","Colour","Farbe","Couleur"],
["Lettertype","Font","Schriftart","Police"],
["Standaard","Standard","Standard","Standard"],
["Extra duidelijk","Extra clear","Besonders deutlich","Très lisible"],
["Klassiek","Classic","Klassisch","Classique"],
["Ruim","Wide","Weit","Large"],
["Extra ruim","Extra wide","Besonders weit","Très large"],
["Ruimte tussen de letters","Space between letters","Abstand zwischen den Buchstaben","Espace entre les lettres"],
["Ruimte tussen de regels","Space between lines","Abstand zwischen den Zeilen","Espace entre les lignes"],
["Uw eigen stijl","Your own style","Ihr eigener Stil","Votre propre style"],
["Maak de app zoals u hem het prettigst vindt. U ziet het meteen.","Make the app the way you like it best. You will see the change straight away.","Gestalten Sie die App so, wie es Ihnen am besten gefällt. Sie sehen es sofort.","Réglez l’application comme vous la préférez. Vous voyez le résultat tout de suite."],
["Grotere knoppen","Larger buttons","Größere Schaltflächen","Boutons plus grands"],
["Grote muisaanwijzer","Large mouse pointer","Großer Mauszeiger","Grand pointeur de souris"],
["Klok met AM en PM (12 uur)","Clock with AM and PM (12-hour)","Uhr mit AM und PM (12 Stunden)","Horloge avec AM et PM (12 heures)"],
["Op de voorpagina","On the front page","Auf der Startseite","Sur la page d’accueil"],
["Kies wat u op de voorpagina wilt zien.","Choose what you want to see on the front page.","Wählen Sie, was Sie auf der Startseite sehen möchten.","Choisissez ce que vous voulez voir sur la page d’accueil."],
["Grote foto’s bovenaan","Large photos at the top","Große Fotos oben","Grandes photos en haut"],
["‘In het kort’","‘In brief’","‚Kurz gesagt‘","« En bref »"],
["‘Uw interesses’","‘Your interests’","‚Ihre Interessen‘","« Vos centres d’intérêt »"],
["Snelknoppen (voetbal, radio, spellen)","Quick buttons (football, radio, games)","Schnelltasten (Fußball, Radio, Spiele)","Boutons rapides (football, radio, jeux)"],
["Rustig en overzichtelijk: nieuws, radio, tv en spellen.","Calm and clear: news, radio, TV and games.","Ruhig und übersichtlich: Nachrichten, Radio, TV und Spiele.","Calme et clair : actualités, radio, télé et jeux."],
["De regenradar wordt geladen…","Loading the rain radar…","Das Regenradar wird geladen…","Chargement du radar de pluie…"],
["Afspelen","Play","Abspielen","Lecture"],
["Er zijn nu geen radarbeelden.","There are no radar images right now.","Gerade gibt es keine Radarbilder.","Aucune image radar pour le moment."],
["Sport","Sport","Sport","Sport"],
["Radio","Radio","Radio","Radio"],
["De regenradar is nu niet beschikbaar. Probeer het later nog eens.","The rain radar is not available right now. Please try again later.","Das Regenradar ist gerade nicht verfügbar. Bitte versuchen Sie es später noch einmal.","Le radar de pluie n’est pas disponible pour le moment. Réessayez plus tard."]];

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


/* ---------------- Gebeurtenissen ---------------- */
document.addEventListener("click", e => {
  const del = e.target.closest("[data-verwijder]");
  if (del){
    e.stopPropagation();
    const it = (S.lijsten.hoofd || [])[+del.dataset.verwijder];
    if (it) api("/api/bewaar", {id: it.id, aan:false}).then(d => { S.start.menu = d.menu; renderMenu(); toast("Verwijderd uit Bewaard"); ga({soort:"bewaard"}, $("#hoofd").scrollTop); });
    return;
  }
  const k = e.target.closest("#inhoud [data-i]");
  if (k && !e.target.closest(".pijl,.stip")){ openArtikel(+k.dataset.i, S.lijsten[k.dataset.lijst || "hoofd"]); return; }
  const g = e.target.closest("[data-ga]");
  if (g){ gaNaar(g.dataset.ga); return; }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape"){ if ($("#lade").classList.contains("open")) lade(false); else if (S.view.soort === "artikel") terug(); else stopSpraak(); }
  if (e.key === "Enter" && e.target.matches && e.target.matches("[data-i]") && e.target.tagName !== "BUTTON") e.target.click();
});
$("#menuknop").onclick = () => lade(true);
$("#afsluitknop").onclick = vraagAfsluiten;
$("#volledigknop").onclick = () => { lade(false); volledigScherm(false); };
zetVolledigKnop();
$("#ladedicht").onclick = () => lade(false);
$("#ladescherm").onclick = () => lade(false);
$("#weerknop").onclick = () => gaNaar(S.start.weer_kort.heeft ? "weer" : "instellingen");
$("#kleiner").onclick = () => bewaarInst({tekstgrootte: S.start.inst.tekstgrootte - 2});
$("#groter").onclick = () => bewaarInst({tekstgrootte: S.start.inst.tekstgrootte + 2});
$("#contrastknop").onclick = () => bewaarInst({hoog_contrast: !S.start.inst.hoog_contrast});
$("#hoofd").addEventListener("scroll", () => { $("#naarboven").hidden = $("#hoofd").scrollTop < 900; }, {passive:true});
$("#naarboven").onclick = () => { $("#hoofd").scrollTo({top:0, behavior: animatiesAan() ? "smooth" : "auto"}); };
horizontaalWiel($("#pillen"));
$("#pillen").addEventListener("scroll", pijltjes, {passive:true});
window.addEventListener("resize", pijltjes);
$("#pilLinks").onclick = () => { $("#pillen").scrollLeft -= 320; };
$("#pilRechts").onclick = () => { $("#pillen").scrollLeft += 320; };

async function statusNu(){
  try {
    const s = await api("/api/status");
    systeemThema(s.systeem_donker);
    S.start.weer_kort = s.weer_kort; zetWeerknop(); zetOnline(s); zetTicker(s.laatste); zetTellers(s.tellers);
    if (s.versie !== S.versie){ S.versie = s.versie; if (S.view.soort === "rubriek") laadRubriek(S.view, false, true); }
  } catch(e){}
}
setInterval(statusNu, 30000);
window.addEventListener("online", async () => { zetOnline(await api("/api/verbinding", {}).catch(() => ({online:false}))); });

/* ---------------- Start ---------------- */
(async function(){
  klok(); setInterval(klok, 10000);
  try { S.start = await api("/api/start"); }
  catch(e){ opstartKlaar(); inhoud(`<div class="leeg"><h2>De app kon niet starten</h2><p>${esc(e.message)}</p></div>`); return; }
  S.versie = S.start.versie;
  try { i18nStart(S.start.inst.taal || "nl"); } catch(e){ console.warn(e); }
  if (S.start.systeem_donker != null) S.sysDonker = S.start.systeem_donker;
  pasToe();
  statusNu();
  if (S.start.inst.eerste_start){ gaNaar("home"); opstartKlaar(openSetup); }
  else { gaNaar("home"); opstartKlaar(() => setTimeout(() => ochtendCheck(false), 900)); }
  if (S.start.update_ingesteld) setTimeout(() => updateCheck(false), 8000);
})();
</script>
</body>
</html>
'''

# ==========================================================================
# Voorlezen: tekst uitspreekbaar maken en natuurlijke stemmen
# ==========================================================================

try:
    import asyncio
    import edge_tts  # mooie, natuurlijke stemmen (pip install edge-tts)
    EDGE_OK = True
except Exception:
    EDGE_OK = False

STEMMEN = [
    {"id": "nl-NL-FennaNeural", "naam": "Fenna", "sub": "Nederlandse vrouwenstem"},
    {"id": "nl-NL-MaartenNeural", "naam": "Maarten", "sub": "Nederlandse mannenstem"},
    {"id": "nl-NL-ColetteNeural", "naam": "Colette", "sub": "Nederlandse vrouwenstem, rustig"},
    {"id": "nl-BE-DenaNeural", "naam": "Dena", "sub": "Vlaamse vrouwenstem"},
    {"id": "nl-BE-ArnaudNeural", "naam": "Arnaud", "sub": "Vlaamse mannenstem"},
    {"id": "en-GB-SoniaNeural", "naam": "Sonia", "sub": "Engelse vrouwenstem"},
    {"id": "en-GB-RyanNeural", "naam": "Ryan", "sub": "Engelse mannenstem"},
    {"id": "en-GB-LibbyNeural", "naam": "Libby", "sub": "Engelse vrouwenstem, rustig"},
    {"id": "de-DE-KatjaNeural", "naam": "Katja", "sub": "Duitse vrouwenstem"},
    {"id": "de-DE-ConradNeural", "naam": "Conrad", "sub": "Duitse mannenstem"},
    {"id": "de-DE-AmalaNeural", "naam": "Amala", "sub": "Duitse vrouwenstem, rustig"},
    {"id": "fr-FR-DeniseNeural", "naam": "Denise", "sub": "Franse vrouwenstem"},
    {"id": "fr-FR-HenriNeural", "naam": "Henri", "sub": "Franse mannenstem"},
    {"id": "fr-FR-EloiseNeural", "naam": "Eloise", "sub": "Franse vrouwenstem, rustig"},
    {"id": "windows", "naam": "Stem van de computer", "sub": "Werkt ook zonder internet"},
]
STEM_IDS = {s["id"] for s in STEMMEN}


def stemmen_voor(taal):
    """De stemmen die bij de gekozen taal passen, plus de stem van de computer."""
    return [s for s in STEMMEN if s["id"] == "windows" or s["id"].lower().startswith((taal or "nl") + "-")]


STANDAARD_STEM = {"nl": "nl-NL-FennaNeural", "en": "en-GB-SoniaNeural", "de": "de-DE-KatjaNeural", "fr": "fr-FR-DeniseNeural"}

_EENHEDEN = ["nul", "een", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen", "tien", "elf",
             "twaalf", "dertien", "veertien", "vijftien", "zestien", "zeventien", "achttien", "negentien"]
_TIENTALLEN = {2: "twintig", 3: "dertig", 4: "veertig", 5: "vijftig", 6: "zestig", 7: "zeventig", 8: "tachtig",
               9: "negentig"}
_RANG = {1: "eerste", 2: "tweede", 3: "derde", 4: "vierde", 5: "vijfde", 6: "zesde", 7: "zevende", 8: "achtste",
         9: "negende", 10: "tiende", 11: "elfde", 12: "twaalfde", 13: "dertiende", 14: "veertiende",
         15: "vijftiende", 16: "zestiende", 17: "zeventiende", 18: "achttiende", 19: "negentiende"}
MAAND_NAMEN = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
               "oktober", "november", "december"]


def getal_woord(n, los=True, jaar=True):
    """12 -> 'twaalf', 1985 -> 'negentienhonderdvijfentachtig' (als jaartal), 1 -> 'één'."""
    if n < 0:
        return "min " + getal_woord(-n)
    if n == 1 and los:
        return "één"
    if n < 20:
        return _EENHEDEN[n]
    if n < 100:
        t, e = divmod(n, 10)
        if not e:
            return _TIENTALLEN[t]
        w = _EENHEDEN[e]
        return w + ("ën" if w.endswith("e") else "en") + _TIENTALLEN[t]
    if n < 1000:
        h, r = divmod(n, 100)
        return ("honderd" if h == 1 else _EENHEDEN[h] + "honderd") + (getal_woord(r, False) if r else "")
    if jaar and 1100 <= n < 2000:
        h, r = divmod(n, 100)
        return getal_woord(h, False) + "honderd" + (getal_woord(r, False) if r else "")
    if n < 1_000_000:
        d, r = divmod(n, 1000)
        return ("duizend" if d == 1 else getal_woord(d, False) + "duizend") + (" " + getal_woord(r, False) if r else "")
    if n < 1_000_000_000:
        m, r = divmod(n, 1_000_000)
        return getal_woord(m) + " miljoen" + (" " + getal_woord(r, False) if r else "")
    if n < 1_000_000_000_000:
        m, r = divmod(n, 1_000_000_000)
        return getal_woord(m) + " miljard" + (" " + getal_woord(r, False) if r else "")
    return " ".join(_EENHEDEN[int(c)] for c in str(n))


def rang_woord(n):
    if n in _RANG:
        return _RANG[n]
    rest = n % 100
    if n > 100 and rest in _RANG:
        return getal_woord(n - rest, False) + _RANG[rest]
    return getal_woord(n, False) + "ste"


def _decimaal(geheel, deel):
    deel = deel.rstrip("0") or "0"
    if len(deel) <= 2 and not deel.startswith("0"):
        d = getal_woord(int(deel))
    else:
        d = " ".join(_EENHEDEN[int(c)] for c in deel)
    return f"{getal_woord(int(geheel))} komma {d}"


_AFKORTINGEN = [
    (r"\bkm/u\b|\bkm/h\b|\bkm per uur\b", "kilometer per uur"), (r"\bo\.a\.", "onder andere"),
    (r"\bbijv\.", "bijvoorbeeld"), (r"\bca\.", "circa"), (r"\bt/m\b", "tot en met"), (r"\bnr\.", "nummer"),
    (r"\bmln\b\.?", "miljoen"), (r"\bmld\b\.?", "miljard"), (r"\bmin\.", "minuten"), (r"\bjr\.?\b", "jaar"),
    (r"\bdhr\.", "meneer"), (r"\bmevr\.", "mevrouw"), (r"\bz\.s\.m\.", "zo snel mogelijk"), (r"\bi\.p\.v\.", "in plaats van"),
    (r"\bd\.w\.z\.", "dat wil zeggen"), (r"\benz\.", "enzovoort"), (r"\bm\.b\.t\.", "met betrekking tot"),
    (r"\bBft\b", "beaufort"), (r"\bvs\.", "tegen"),
]
_EENHEID_NA_GETAL = [("km", "kilometer"), ("kg", "kilo"), ("cm", "centimeter"), ("mm", "millimeter"),
                     ("m2", "vierkante meter"), ("m²", "vierkante meter")]
_SPEL_ALTIJD = {"AOW", "EU", "VS", "UWV", "ANWB", "RIVM", "GGD", "CDA", "VVD", "PVV", "SP", "AZ", "PSV", "BBC",
                "VN", "OM", "ICT", "AI", "NS", "KNMI", "CBS", "NPO", "WK", "EK", "NAVO", "BN", "ZZP", "VWS", "AVG",
                "KLM", "ING", "CJIB", "BSN", "IC", "SEH", "TBS"}
_SPEL_NIET = {"NOS", "NATO", "AVRO", "NAVO", "HAVO", "VWO", "MAVO", "VMBO", "COVID", "UEFA", "FIFA", "NASA",
              "ESA", "UNICEF", "OPEC", "ABN", "AMRO", "HEMA"}
_EENHEDEN_RANGE = r"(?=\s*(?:graden|procent|jaar|jaren|dagen|weken|maanden|uur|minuten|euro|kilometer|meter|kilo|mensen|personen|°|%))"


def spreekbaar(tekst):
    """Maakt een tekst geschikt om voor te lezen: getallen, tijden, bedragen en afkortingen in woorden."""
    t = tekst or ""
    t = re.sub(r"https?://\S+", "", t)
    t = t.replace("­", "").replace("…", ".").replace("½", " en een half")
    t = re.sub(r"\s[–—]\s", ", ", t)
    t = re.sub(r"[“”„\"«»]", "", t)
    t = re.sub(r"[‘’]", "'", t)
    t = t.replace("&", " en ").replace("•", ",")
    for patroon, vervang in _AFKORTINGEN:
        t = re.sub(patroon, vervang, t, flags=re.I)

    # Duizendtallen: 1.234.567 -> 1234567
    t = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b(?!,\d)", lambda m: getal_woord(int(m.group(0).replace(".", "")), jaar=False), t)
    t = re.sub(r"\b(\d{1,3}(?:\.\d{3})+),(\d+)", lambda m: m.group(1).replace(".", "") + "," + m.group(2), t)

    # Geld
    def geld(m):
        bedrag, cent, groot = m.group(1), m.group(2), (m.group(3) or "").strip()
        if groot:
            groot = {"mln": "miljoen", "mld": "miljard"}.get(groot.lower(), groot)
            return (_decimaal(bedrag, cent) if cent and cent != "-" else getal_woord(int(bedrag))) + f" {groot} euro"
        uit = f"{getal_woord(int(bedrag))} euro"
        if cent and cent not in ("-", "00"):
            uit += " " + getal_woord(int(cent.ljust(2, "0")))
        return uit
    t = re.sub(r"€\s?(\d+)(?:,(\d{1,2}|-))?(\s*(?:miljoen|miljard|mln|mld)\b)?", geld, t)
    t = re.sub(r"\b(\d+)(?:,(\d{1,2}))?\s?euro\b",
               lambda m: f"{getal_woord(int(m.group(1)))} euro" + (f" {getal_woord(int(m.group(2).ljust(2, '0')))}" if m.group(2) and m.group(2) != "00" else ""), t)

    # Datums: 25-11-2026 en 25-11
    t = re.sub(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\b",
               lambda m: f"{m.group(1)} {MAAND_NAMEN[int(m.group(2)) - 1]} {m.group(3)}" if 1 <= int(m.group(2)) <= 12 else m.group(0), t)

    # Tijden: 09:45 / 9.45 uur
    def tijd(m):
        u, mi = int(m.group(1)), int(m.group(2))
        return f"{getal_woord(u)} uur" + (f" {getal_woord(mi)}" if mi else "")
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)(?:\s*uur\b)?", tijd, t)
    t = re.sub(r"\b([01]?\d|2[0-3])\.([0-5]\d)\s*uur\b", tijd, t)

    # Temperatuur en procenten
    t = re.sub(r"(-|−)?(\d+)(?:,(\d+))?\s?°(?:\s?C\b)?|(-|−)?(\d+)(?:,(\d+))?\s?°",
               lambda m: (("min " if (m.group(1) or m.group(4)) else "")
                          + (_decimaal(m.group(2) or m.group(5), m.group(3) or m.group(6)) if (m.group(3) or m.group(6))
                             else getal_woord(int(m.group(2) or m.group(5)))) + " graden"), t)
    t = re.sub(r"(\d+)(?:,(\d+))?\s?%", lambda m: (_decimaal(m.group(1), m.group(2)) if m.group(2) else getal_woord(int(m.group(1)))) + " procent", t)

    # Leeftijd tussen haakjes: "Jules Croiset (89)" -> "Jules Croiset, 89 jaar,"
    t = re.sub(r"(?<=[A-Za-zÀ-ÿ])\s*\((\d{1,3})\)", lambda m: f", {getal_woord(int(m.group(1)))} jaar,", t)

    # Bereik (10-15 graden) en uitslagen (2-1)
    t = re.sub(r"\b(\d+)\s?-\s?(\d+)\b" + _EENHEDEN_RANGE, lambda m: f"{m.group(1)} tot {m.group(2)}", t)
    t = re.sub(r"\b(\d{1,2})-(\d{1,2})\b", lambda m: f"{getal_woord(int(m.group(1)))}, {getal_woord(int(m.group(2)))}", t)

    # Rangtelwoorden: 3e, 21ste, 1ste
    t = re.sub(r"\b(\d+)(?:e|ste|de)\b", lambda m: rang_woord(int(m.group(1))), t)

    # Eenheden direct na een getal
    for kort_, lang in _EENHEID_NA_GETAL:
        t = re.sub(r"(\d)\s?" + re.escape(kort_) + r"\b", r"\1 " + lang, t)

    # Wegnummers en codes: A12 -> A 12, D66 -> D 66
    t = re.sub(r"\b([A-Z])(\d+)\b", r"\1 \2", t)

    # Afkortingen in hoofdletters spellen: KNMI -> K N M I
    def spel(m):
        w = m.group(0)
        if w in _SPEL_NIET:
            return w
        if w in _SPEL_ALTIJD or (2 <= len(w) <= 4 and not re.search(r"[AEIOUY]", w)):
            return " ".join(w)
        return w
    t = re.sub(r"\b[A-Z]{2,5}\b", spel, t)

    # Kommagetallen en overige getallen
    t = re.sub(r"\b(\d+),(\d+)\b", lambda m: _decimaal(m.group(1), m.group(2)), t)
    t = re.sub(r"\b\d+\b", lambda m: getal_woord(int(m.group(0))) if len(m.group(0)) <= 13 else m.group(0), t)

    t = re.sub(r"\s+([,.!?])", r"\1", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r",\s*,", ",", t)
    return t.strip()


def maak_spraak(tekst, stem, snelheid, map_):
    """Maakt een mp3 met een natuurlijke stem (Microsoft Edge, via edge-tts). Geeft de bestandsnaam terug."""
    rate = {"langzaam": "-15%", "normaal": "-5%", "snel": "+10%"}.get(snelheid, "-5%")
    sleutel = hashlib.sha1(f"{stem}|{rate}|{tekst}".encode("utf-8")).hexdigest()
    pad = os.path.join(map_, sleutel + ".mp3")
    if os.path.exists(pad) and os.path.getsize(pad) > 0:
        return sleutel
    tijdelijk = pad + f".{threading.get_ident()}.tmp"

    async def maak():
        await edge_tts.Communicate(tekst, stem, rate=rate).save(tijdelijk)
    try:
        asyncio.run(asyncio.wait_for(maak(), 40))
        if not os.path.exists(tijdelijk) or os.path.getsize(tijdelijk) == 0:
            raise RuntimeError("geen geluid ontvangen")
        os.replace(tijdelijk, pad)
    finally:
        if os.path.exists(tijdelijk):
            try:
                os.remove(tijdelijk)
            except OSError:
                pass
    return sleutel


class SpraakMixin:
    def _spraak_init(self):
        self.spraak_map = os.path.join(data_map(), "spraak")
        os.makedirs(self.spraak_map, exist_ok=True)
        self.edge_mislukt = 0
        grens = time.time() - 3 * 86400
        for naam in os.listdir(self.spraak_map):
            p = os.path.join(self.spraak_map, naam)
            try:
                if os.path.getmtime(p) < grens:
                    os.remove(p)
            except OSError:
                pass

    def api_spraak(self, q, b):
        ruw = str(b.get("tekst", ""))[:6000]
        # Getallen en afkortingen in woorden zetten doen we alleen in het Nederlands; de andere stemmen kunnen dat zelf.
        tekst = spreekbaar(ruw) if self.inst.get("taal", "nl") == "nl" else re.sub(r"https?://\S+", "", ruw).strip()
        stem = b.get("stem") if b.get("stem") in STEM_IDS else self.inst.get("stem", STEMMEN[0]["id"])
        snelheid = b.get("snelheid") or self.inst.get("voorleessnelheid", "normaal")
        if EDGE_OK and stem != "windows" and tekst and time.time() - self.edge_mislukt > 300:
            try:
                sleutel = maak_spraak(tekst, stem, snelheid, self.spraak_map)
                self.bron("stem", "Natuurlijke stemmen", True, stem)
                return {"soort": "audio", "url": f"/spraak?t={self.token}&f={sleutel}", "tekst": tekst}
            except Exception as e:
                self.edge_mislukt = time.time()
                self.bron("stem", "Natuurlijke stemmen", False, e)
        return {"soort": "tekst", "tekst": tekst}

    def spraakbestand(self, sleutel):
        if not re.fullmatch(r"[0-9a-f]{40}", sleutel or ""):
            raise ValueError("ongeldig")
        with open(os.path.join(self.spraak_map, sleutel + ".mp3"), "rb") as fh:
            return fh.read()


# ==========================================================================
# Foutenlogboek, probleem melden en controle van de bronnen
# ==========================================================================

import logging
import logging.handlers
import platform
import traceback

LOG = logging.getLogger("nieuws")
LOG.addHandler(logging.NullHandler())
LOGBOEK_PAD = ""


def start_logboek():
    """Schrijft fouten en meldingen naar logboek.txt in de map van de app (maximaal ±1,2 MB)."""
    global LOGBOEK_PAD
    LOGBOEK_PAD = os.path.join(data_map(), "logboek.txt")
    try:
        h = logging.handlers.RotatingFileHandler(LOGBOEK_PAD, maxBytes=400_000, backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%Y-%m-%d %H:%M:%S"))
        LOG.addHandler(h)
        LOG.setLevel(logging.INFO)
    except OSError:
        pass

    def onverwacht(soort, waarde, tb):
        LOG.error("Onverwachte fout:\n%s", "".join(traceback.format_exception(soort, waarde, tb)))
    sys.excepthook = onverwacht
    if hasattr(threading, "excepthook"):
        threading.excepthook = lambda a: LOG.error(
            "Fout in een achtergrondtaak:\n%s", "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    return LOGBOEK_PAD


def laatste_regels(n=250):
    try:
        with open(LOGBOEK_PAD, "r", encoding="utf-8", errors="replace") as fh:
            return fh.readlines()[-n:]
    except OSError:
        return []


def bureaublad():
    thuis = os.path.expanduser("~")
    for kandidaat in (os.path.join(thuis, "Desktop"), os.path.join(thuis, "Bureaublad"),
                      os.path.join(thuis, "OneDrive", "Desktop"), os.path.join(thuis, "OneDrive", "Bureaublad")):
        if os.path.isdir(kandidaat):
            return kandidaat
    return data_map()


def _versie_van(module):
    try:
        m = __import__(module)
        return getattr(m, "__version__", "geïnstalleerd")
    except Exception:
        return "niet geïnstalleerd"


class LogboekMixin:
    def _logboek_init(self):
        self.bron_status = {}
        self.js_fouten = 0
        LOG.info("App gestart: versie %s, %s, Python %s%s", VERSIE, platform.platform(), platform.python_version(),
                 " (.exe)" if getattr(sys, "frozen", False) else "")

    def bron(self, sleutel, naam, ok, detail=""):
        vorige = self.bron_status.get(sleutel, {}).get("ok")
        self.bron_status[sleutel] = {"naam": naam, "ok": ok, "detail": str(detail)[:200],
                                     "tijd": datetime.now().strftime("%H:%M")}
        if not ok and vorige is not False:
            LOG.warning("%s werkt niet: %s", naam, detail)
        elif ok and vorige is False:
            LOG.info("%s werkt weer", naam)

    # ---- fouten uit het scherm
    def api_jsfout(self, q, b):
        self.js_fouten += 1
        if self.js_fouten <= 30:
            LOG.error("Fout in het scherm: %s (%s regel %s)", str(b.get("bericht", ""))[:300],
                      str(b.get("bron", ""))[-60:], b.get("regel", "?"))
        return {"ok": True}

    # ---- alle bronnen testen
    def api_controle(self, q, b):
        def test(naam, functie):
            begin = time.time()
            try:
                ok, detail = functie()
            except Exception as e:
                ok, detail = False, f"{e.__class__.__name__}: {e}"
            return {"naam": naam, "ok": ok, "detail": str(detail)[:220], "ms": int((time.time() - begin) * 1000)}

        def nos():
            items, _ = haal_feed(RUBRIEKEN[0][2], "NOS", "algemeen")
            return True, f"{len(items)} berichten"

        def regio():
            info = self.rubriek_info("regio")
            if not info:
                return None, "Geen woonplaats ingesteld"
            items, url = haal_feed(omroep_urls(OMROEPEN[info["oid"]][2]), info["bron"], "regio")
            return True, f"{len(items)} berichten van {info['naam']} ({url})"

        def weer():
            if self.inst.get("lat") is None:
                return None, "Geen woonplaats ingesteld"
            w = haal_weer(self.inst["lat"], self.inst["lon"])
            return "current" in w, f"{round(w['current']['temperature_2m'])}° in {self.inst.get('woonplaats')}"

        def waarsch():
            lijst = haal_waarschuwingen(self.inst.get("provincie", ""), self.inst.get("lat"), self.inst.get("lon"))
            return True, f"{len(lijst)} waarschuwing(en) voor uw gebied" if lijst else "Werkt, nu geen waarschuwingen"

        def tt():
            p = haal_teletekst("101")
            return bool(p["inhoud"]), "Pagina 101 geladen"

        def uitslagen():
            lijst = haal_uitslagen(lambda u: u)
            return True, f"{len(lijst)} wedstrijden" if lijst else "Werkt, nu geen wedstrijden"

        def radar():
            data, _ = haal_op("https://api.rainviewer.com/public/weather-maps.json", timeout=10)
            n = len((json.loads(data.decode("utf-8")).get("radar") or {}).get("past") or [])
            return n > 0, f"{n} radarbeelden"

        def stemmen():
            if not EDGE_OK:
                return False, "Niet geïnstalleerd: pip install edge-tts (maak_exe.bat doet dit vanzelf)"
            stem = self.inst.get("stem") if self.inst.get("stem") != "windows" else STEMMEN[0]["id"]
            maak_spraak("Dit is een test.", stem, "normaal", self.spraak_map)
            return True, f"Stem {stem} werkt"

        def windows_stem():
            if not sys.platform.startswith("win"):
                return None, "Alleen op Windows"
            return bool(shutil.which("powershell")), "PowerShell gevonden" if shutil.which("powershell") else "PowerShell ontbreekt"

        def venster():
            v = _versie_van("webview")
            return (v != "niet geïnstalleerd"), f"pywebview {v}" if v != "niet geïnstalleerd" else \
                "pywebview ontbreekt: de app opent dan in een los Edge-venster"

        testen = [("NOS-nieuws", nos), ("Regionale omroep", regio), ("Het weer", weer),
                  ("Weerwaarschuwingen", waarsch), ("Teletekst", tt), ("Voetbaluitslagen", uitslagen),
                  ("Regenradar", radar), ("Natuurlijke stemmen", stemmen), ("Stem van de computer", windows_stem),
                  ("Eigen programmavenster", venster)]
        with ThreadPoolExecutor(max_workers=6) as ex:
            res = list(ex.map(lambda t: test(*t), testen))
        goed = sum(1 for r in res if r["ok"])
        LOG.info("Controle: %d van %d werken. %s", goed, len(res),
                 "; ".join(f"{r['naam']}={'ok' if r['ok'] else ('n.v.t.' if r['ok'] is None else 'FOUT')}" for r in res))
        self.laatste_controle = res
        return {"resultaten": res, "versie": VERSIE, "platform": platform.platform()}

    # ---- rapport maken
    def rapport_tekst(self, omschrijving=""):
        inst = dict(self.inst)
        for k in ("lat", "lon"):
            if isinstance(inst.get(k), float):
                inst[k] = round(inst[k], 1)
        r = [f"RAPPORT  Nieuws voor Iedereen {VERSIE}",
             f"Gemaakt: {datetime.now():%d-%m-%Y %H:%M}",
             f"Computer: {platform.platform()}  Python {platform.python_version()}"
             + ("  (.exe)" if getattr(sys, "frozen", False) else ""),
             f"pywebview: {_versie_van('webview')}   natuurlijke stemmen: {'ja' if EDGE_OK else 'nee'}",
             f"Internet: {'ja' if getattr(self, 'online', True) else 'nee'}",
             "", "WAT GING ER MIS (volgens de gebruiker)", omschrijving.strip() or "(niet ingevuld)", "",
             "BRONNEN"]
        for s in self.bron_status.values():
            r.append(f"  {'OK  ' if s['ok'] else 'FOUT'}  {s['naam']}  ({s['tijd']})  {s['detail']}")
        if getattr(self, "laatste_controle", None):
            r += ["", "LAATSTE CONTROLE"]
            for c in self.laatste_controle:
                r.append(f"  {'OK  ' if c['ok'] else ('n.v.t.' if c['ok'] is None else 'FOUT')}  {c['naam']}: {c['detail']}")
        r += ["", "INSTELLINGEN", json.dumps(inst, ensure_ascii=False, indent=1), "", "LOGBOEK (laatste regels)"]
        r += [x.rstrip("\n") for x in laatste_regels(200)]
        return "\n".join(r)

    def api_rapport(self, q, b):
        tekst = self.rapport_tekst(str(b.get("tekst", ""))[:3000])
        naam = f"NieuwsVoorIedereen-rapport-{datetime.now():%Y%m%d-%H%M}.txt"
        pad = os.path.join(bureaublad(), naam)
        try:
            with open(pad, "w", encoding="utf-8") as fh:
                fh.write(tekst)
        except OSError:
            pad = os.path.join(data_map(), naam)
            with open(pad, "w", encoding="utf-8") as fh:
                fh.write(tekst)
        LOG.info("Rapport gemaakt: %s", pad)
        uit = {"ok": True, "pad": pad, "map": os.path.basename(os.path.dirname(pad)),
               "bureaublad": os.path.dirname(pad) == bureaublad() and bureaublad() != data_map()}
        if b.get("actie") == "mail":
            kort_ = tekst[:1400] + ("\n\n(...ingekort, het hele rapport staat in het bestand)" if len(tekst) > 1400 else "")
            body = (f"Hallo,\n\nIk heb een probleem met Nieuws voor Iedereen.\n\n{str(b.get('tekst', '')).strip()}\n\n"
                    f"Het volledige rapport staat op mijn computer in: {pad}\n\n---\n{kort_}")
            adres = "mailto:" + urllib.parse.quote(self.inst.get("hulp_email", "")) + "?" + urllib.parse.urlencode(
                {"subject": "Probleem met Nieuws voor Iedereen", "body": body}, quote_via=urllib.parse.quote)
            try:
                open_extern(adres)
            except Exception as e:
                uit.update(ok=False, fout=str(e))
        return uit

    def api_logmap(self, q, b):
        try:
            open_extern(data_map())
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "fout": str(e)}

    # ---- internetverbinding
    def api_verbinding(self, q, b):
        try:
            self._haal(self.rubriek_info("algemeen"))
            self.zet_online(True)
        except Exception:
            self.zet_online(False)
        return self.api_status(q, b)

    def zet_online(self, aan):
        if aan:
            self.laatst_online = time.time()
        if aan != getattr(self, "online", True):
            LOG.info("Internet is %s", "weer beschikbaar" if aan else "weggevallen")
        self.online = aan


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
UPDATE_GITHUB = ""


def _github_release(repo):
    """Haalt de nieuwste release van GitHub op en zet die om naar hetzelfde formaat als UPDATE_URL."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo):
        raise ValueError("Ongeldige GitHub-naam")
    data, _ = haal_op(f"https://api.github.com/repos/{repo}/releases/latest", timeout=10)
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
        tekst = f"Code {niveau}: {soort}" + (f" in {gebied}" if gebied else "")
        if begin and begin > nu:
            tekst += f", vanaf {tijd_tekst(begin)}"
        if eind:
            tekst += f", tot {tijd_tekst(eind)}"
        uit.append({"niveau": niveau, "soort": soort, "gebied": gebied, "tekst": tekst + ".",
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


def toon_windows_melding(titel, tekst):
    if not sys.platform.startswith("win"):
        return False
    xml = ("<toast><visual><binding template=\"ToastGeneric\">"
           f"<text>{htmlmod.escape(titel)}</text><text>{htmlmod.escape(tekst)}</text>"
           "</binding></visual></toast>")
    fd, pad = tempfile.mkstemp(suffix=".xml", prefix="nieuws_melding_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(xml)
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                          TOAST_SCRIPT.replace("__PAD__", pad.replace("'", "''"))],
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
        return lijst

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

        def meld(titel, tekst):
            if len(self.meld_tijden) < 4 and toon_windows_melding(titel, tekst):
                self.meld_tijden.append(nu)

        for w in self.waarschuwingen(vers=True):
            k = "w:" + w["sleutel"]
            if k not in self.gemeld:
                self.gemeld.add(k)
                if w["niveau"] in ("oranje", "rood") or self.inst.get("lat") is not None:
                    meld("Weerwaarschuwing", w["tekst"])
        plaats = self._plaats()
        themas = self.aanbeveler.themas(self.inst)
        for it in nieuw_lijst:
            if it["id"] in self.gemeld:
                continue
            self.gemeld.add(it["id"])
            lokaal = plaats and (plaats[1].search(it["titel"]) or plaats[1].search((it.get("tekst") or "")[:600]))
            score, _ = self.aanbeveler.score(it, themas, None)
            if lokaal:
                meld(f"Nieuws over {plaats[0]}", it["titel"])
            elif score >= 9:
                meld("Nieuws voor u", it["titel"])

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
        try:
            w.toggle_fullscreen()
            VENSTER["vol"] = not VENSTER.get("vol", False)
            return {"ok": True, "aan": VENSTER["vol"]}
        except Exception as fout:
            LOG.warning("Volledig scherm lukte niet: %s", fout)
            return {"ok": False}

    def api_afsluiten(self, q, b):
        """Sluit het programma netjes af (na de vraag 'Weet u het zeker?' in het scherm)."""
        w, proces = VENSTER.get("w"), VENSTER.get("proces")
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
        except Exception:
            return {"ingesteld": True, "versie": VERSIE, "fout": True}
        nieuwer = versie_tuple(info.get("versie")) > versie_tuple(VERSIE)
        if nieuwer:
            self.update_info = info
        return {"ingesteld": True, "versie": VERSIE, "nieuw": nieuwer, "nieuwe_versie": info.get("versie", ""),
                "notities": str(info.get("notities", ""))[:500]}

    def api_bijwerken(self, q, b):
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
        subprocess.Popen([pad, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Timer(2.0, lambda: os._exit(0)).start()
        return {"ok": True}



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
            if not re.fullmatch(r"[a-z]{2,20}", les):
                raise ValueError("Onbekende les")
            if les not in klaar:
                klaar.append(les)
                self.archief.meta("schaaktraining", json.dumps(klaar))
        return {"klaar": klaar}

    # ---------------------------------------------------------------- lopend spel bewaren
    def api_spelbewaar(self, q, b):
        """Een lopend spel bewaren, zodat u na het afsluiten verder kunt spelen."""
        soort = str((b or {}).get("soort") or q.get("soort") or "")
        if soort not in ("schaken", "dammen", "patience"):
            raise ValueError("Onbekend spel")
        sleutel = "spel_" + soort
        if b is not None and "spel" in b:
            spel = b.get("spel")
            tekst = json.dumps(spel) if spel else ""
            if len(tekst) > 3_000_000:
                raise ValueError("Spel te groot")
            self.archief.meta(sleutel, tekst)
            return {"ok": True}
        try:
            return {"spel": json.loads(self.archief.meta(sleutel) or "null")}
        except Exception:
            return {"spel": None}

    # ---------------------------------------------------------------- spelresultaten
    def api_spelstats(self, q, b):
        """Houdt per spelsoort, sterkte en klok bij hoe vaak er gewonnen en verloren is (voor advies)."""
        try:
            stats = json.loads(self.archief.meta("spelstats") or "{}")
        except Exception:
            stats = {}
        if b and b.get("sleutel"):
            sleutel, uitslag = str(b["sleutel"]), b.get("uitslag")
            if not re.fullmatch(r"(schaken|dammen)\|(makkelijk|gemiddeld|moeilijk)\|(0|1|5|10|15|20)", sleutel) or uitslag not in ("w", "v", "r"):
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

# ==========================================================================
# Landen: nieuws, regio, radio, tv en voetbal per land
#   De namen hieronder staan in het Nederlands; de app vertaalt ze op het scherm.
#   Kies een land in Instellingen (of in het welkomstscherm).
# ==========================================================================

_NL_STAND = {
    "rubrieken": list(RUBRIEKEN), "omroepen": dict(OMROEPEN), "provincies": dict(PROVINCIE_NAAR_OMROEP),
    "radio": list(RADIOZENDERS), "groepen": list(ZENDER_GROEPEN), "kijk": dict(KIJK_ADRESSEN),
}
_BBC = "https://feeds.bbci.co.uk/"
_TS = "https://www.tagesschau.de/"
_FI = "https://www.francetvinfo.fr/"


def _f3(slug):
    """France 3 regio: de app probeert deze adressen tot er één werkt."""
    return [f"https://france3-regions.franceinfo.fr/{slug}/rss", f"https://france3-regions.francetvinfo.fr/{slug}/rss",
            f"https://france3-regions.franceinfo.fr/{slug}/rss.xml"]


def _ts(slug):
    return [f"{_TS}inland/regional/{slug}/index~rss2.xml"]


LANDEN = {
    "NL": {"naam": "Nederland", "bron": "NOS", "tz": "Europe/Amsterdam", "meteoalarm": "netherlands",
           "teletekst": True, "verkeer": True, "radar": True, "radiocode": "NL",
           "voetbal_eigen": ["ned.1", "ned.2", "ned.cup"], "landnaam": "Nederland",
           "tv": [["npo1", "1", "NPO 1", "Journaal, quizzen, sport en grote evenementen", "#E4572E"],
                  ["npo2", "2", "NPO 2", "Achtergronden, documentaires en cultuur", "#3E5BA9"],
                  ["npo3", "3", "NPO 3", "Series, humor en programma’s voor jongeren", "#2E9E5B"]],
           "tv_meer": [["npolive", "Alle zenders van NPO"], ["noslive", "NOS Live: live nieuws en sport"]],
           "tv_uitleg": "Kijken via NPO Start kan alleen in Nederland. De eerste keer vraagt NPO misschien of u cookies accepteert."},
    "GB": {"naam": "Verenigd Koninkrijk", "bron": "BBC", "tz": "Europe/London", "meteoalarm": "united-kingdom",
           "radiocode": "GB", "voetbal_eigen": ["eng.1", "eng.2", "eng.fa", "eng.league_cup", "sco.1"], "landnaam": "Engeland",
           "rubrieken": [
               ("algemeen", "Laatste nieuws", [_BBC + "news/rss.xml"]),
               ("binnenland", "Binnenland", [_BBC + "news/uk/rss.xml"]),
               ("buitenland", "Buitenland", [_BBC + "news/world/rss.xml"]),
               ("politiek", "Politiek", [_BBC + "news/politics/rss.xml"]),
               ("economie", "Economie", [_BBC + "news/business/rss.xml"]),
               ("sport", "Sport", [_BBC + "sport/rss.xml"]),
               ("voetbal", "Voetbal", [_BBC + "sport/football/rss.xml"]),
               ("cultuur", "Cultuur & media", [_BBC + "news/entertainment_and_arts/rss.xml"]),
               ("gezondheid", "Gezondheid", [_BBC + "news/health/rss.xml"]),
               ("tech", "Technologie", [_BBC + "news/technology/rss.xml"]),
               ("wetenschap", "Wetenschap", [_BBC + "news/science_and_environment/rss.xml"])],
           "omroepen": {"bbcengland": ("BBC England", "Engeland", [_BBC + "news/england/rss.xml"]),
                        "bbclondon": ("BBC London", "Londen", [_BBC + "news/england/london/rss.xml"]),
                        "bbcscotland": ("BBC Scotland", "Schotland", [_BBC + "news/scotland/rss.xml"]),
                        "bbcwales": ("BBC Wales", "Wales", [_BBC + "news/wales/rss.xml"]),
                        "bbcni": ("BBC Northern Ireland", "Noord-Ierland", [_BBC + "news/northern_ireland/rss.xml"])},
           "provincies": {"england": "bbcengland", "scotland": "bbcscotland", "wales": "bbcwales",
                          "northernireland": "bbcni", "greaterlondon": "bbclondon", "london": "bbclondon"},
           "radio": [
               {"id": "bbc4", "kort": "R4", "naam": "BBC Radio 4", "sub": "Nieuws, praatprogramma’s en hoorspelen", "groep": "nieuws", "kleur": "#7B1FA2", "zoek": "BBC Radio 4", "url": ""},
               {"id": "bbc5", "kort": "5L", "naam": "BBC Radio 5 Live", "sub": "Nieuws en live sport", "groep": "nieuws", "kleur": "#00838F", "zoek": "BBC Radio 5 Live", "url": ""},
               {"id": "lbc", "kort": "LBC", "naam": "LBC", "sub": "Nieuws en praatradio", "groep": "nieuws", "kleur": "#1565C0", "zoek": "LBC", "url": "https://media-ssl.musicradio.com/LBCUK"},
               {"id": "bbc2", "kort": "R2", "naam": "BBC Radio 2", "sub": "Bekende hits en gezelligheid", "groep": "hits", "kleur": "#E65100", "zoek": "BBC Radio 2", "url": ""},
               {"id": "bbc1", "kort": "R1", "naam": "BBC Radio 1", "sub": "De hits van nu", "groep": "hits", "kleur": "#C2185B", "zoek": "BBC Radio 1", "url": ""},
               {"id": "heart", "kort": "♥", "naam": "Heart", "sub": "Vrolijke hits", "groep": "hits", "kleur": "#D50000", "zoek": "Heart UK", "url": "https://media-ssl.musicradio.com/HeartUK"},
               {"id": "smooth", "kort": "S", "naam": "Smooth Radio", "sub": "Rustige hits van vroeger en nu", "groep": "vroeger", "kleur": "#4A148C", "zoek": "Smooth Radio", "url": "https://media-ssl.musicradio.com/SmoothUK"},
               {"id": "ghr", "kort": "GH", "naam": "Greatest Hits Radio", "sub": "De grootste hits van vroeger", "groep": "vroeger", "kleur": "#F9A825", "zoek": "Greatest Hits Radio", "url": ""},
               {"id": "absolute", "kort": "A", "naam": "Absolute Radio", "sub": "Rock en pop", "groep": "vroeger", "kleur": "#B71C1C", "zoek": "Absolute Radio", "url": ""},
               {"id": "bbc3", "kort": "R3", "naam": "BBC Radio 3", "sub": "Klassieke muziek", "groep": "rustig", "kleur": "#AD1457", "zoek": "BBC Radio 3", "url": ""},
               {"id": "classicfm", "kort": "CFM", "naam": "Classic FM", "sub": "Klassieke muziek, rustig", "groep": "rustig", "kleur": "#283593", "zoek": "Classic FM", "url": "https://media-ssl.musicradio.com/ClassicFM"}],
           "groepen": [("nieuws", "Nieuws, praat en sport"), ("hits", "Hits en popmuziek"), ("vroeger", "Muziek van vroeger"),
                       ("rustig", "Klassiek, jazz en rustige muziek")],
           "kijk": {"bbcone": ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone"),
                    "bbctwo": ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo"),
                    "itv1": ("ITV1", "https://www.itv.com/watch?channel=itv"),
                    "ch4": ("Channel 4", "https://www.channel4.com/now/c4"),
                    "bbcnews": ("BBC News", "https://www.bbc.co.uk/iplayer/live/bbcnews"),
                    "bbcsport": ("BBC Sport", "https://www.bbc.co.uk/sport")},
           "tv": [["bbcone", "1", "BBC One", "Nieuws, drama, quizzen en grote evenementen", "#C62828"],
                  ["bbctwo", "2", "BBC Two", "Documentaires, natuur en cultuur", "#6A1B9A"],
                  ["itv1", "ITV", "ITV1", "Series, spelprogramma’s en sport", "#00897B"],
                  ["ch4", "4", "Channel 4", "Documentaires, comedy en series", "#37474F"]],
           "tv_meer": [["bbcnews", "BBC News: live nieuws"], ["bbcsport", "BBC Sport"]],
           "tv_uitleg": "Voor BBC iPlayer heeft u een tv-licentie nodig en het werkt alleen in het Verenigd Koninkrijk. De eerste keer moet u misschien inloggen."},
    "DE": {"naam": "Duitsland", "bron": "tagesschau", "tz": "Europe/Berlin", "meteoalarm": "germany",
           "radiocode": "DE", "voetbal_eigen": ["ger.1", "ger.2", "ger.dfb_pokal"], "landnaam": "Duitsland",
           "rubrieken": [
               ("algemeen", "Laatste nieuws", [_TS + "index~rss2.xml", _TS + "infoservices/alle-meldungen-100~rss2.xml"]),
               ("binnenland", "Binnenland", [_TS + "inland/index~rss2.xml"]),
               ("buitenland", "Buitenland", [_TS + "ausland/index~rss2.xml"]),
               ("politiek", "Politiek", [_TS + "inland/innenpolitik/index~rss2.xml"]),
               ("economie", "Economie", [_TS + "wirtschaft/index~rss2.xml"]),
               ("sport", "Sport", ["https://www.sportschau.de/index~rss2.xml"]),
               ("voetbal", "Voetbal", ["https://www.sportschau.de/fussball/index~rss2.xml"]),
               ("gezondheid", "Gezondheid", [_TS + "wissen/gesundheit/index~rss2.xml"]),
               ("tech", "Technologie", [_TS + "wissen/technologie/index~rss2.xml", _TS + "wissen/index~rss2.xml"]),
               ("wetenschap", "Wetenschap", [_TS + "wissen/index~rss2.xml"])],
           "omroepen": {
               "bw": ("SWR Baden-Württemberg", "Baden-Württemberg", _ts("badenwuerttemberg")),
               "by": ("BR Bayern", "Beieren", _ts("bayern")), "be": ("rbb Berlin", "Berlijn", _ts("berlin")),
               "bb": ("rbb Brandenburg", "Brandenburg", _ts("brandenburg")), "hb": ("Radio Bremen", "Bremen", _ts("bremen")),
               "hh": ("NDR Hamburg", "Hamburg", _ts("hamburg")), "he": ("hr Hessen", "Hessen", _ts("hessen")),
               "mv": ("NDR Mecklenburg-Vorpommern", "Mecklenburg-Voor-Pommeren", _ts("mecklenburgvorpommern")),
               "ni": ("NDR Niedersachsen", "Nedersaksen", _ts("niedersachsen")),
               "nw": ("WDR Nordrhein-Westfalen", "Noordrijn-Westfalen", _ts("nordrheinwestfalen")),
               "rp": ("SWR Rheinland-Pfalz", "Rijnland-Palts", _ts("rheinlandpfalz")), "sl": ("SR Saarland", "Saarland", _ts("saarland")),
               "sn": ("MDR Sachsen", "Saksen", _ts("sachsen")), "st": ("MDR Sachsen-Anhalt", "Saksen-Anhalt", _ts("sachsenanhalt")),
               "sh": ("NDR Schleswig-Holstein", "Sleeswijk-Holstein", _ts("schleswigholstein")),
               "th": ("MDR Thüringen", "Thüringen", _ts("thueringen"))},
           "provincies": {"badenwurttemberg": "bw", "badenwuerttemberg": "bw", "bayern": "by", "bavaria": "by", "berlin": "be",
                          "brandenburg": "bb", "bremen": "hb", "hamburg": "hh", "hessen": "he", "hesse": "he",
                          "mecklenburgvorpommern": "mv", "mecklenburgwesternpomerania": "mv", "niedersachsen": "ni",
                          "lowersaxony": "ni", "nordrheinwestfalen": "nw", "northrhinewestphalia": "nw", "rheinlandpfalz": "rp",
                          "rhinelandpalatinate": "rp", "saarland": "sl", "sachsen": "sn", "saxony": "sn", "sachsenanhalt": "st",
                          "saxonyanhalt": "st", "schleswigholstein": "sh", "thuringen": "th", "thueringen": "th", "thuringia": "th"},
           "radio": [
               {"id": "dlf", "kort": "DLF", "naam": "Deutschlandfunk", "sub": "Nieuws, achtergronden en gesprekken", "groep": "nieuws", "kleur": "#1565C0", "zoek": "Deutschlandfunk", "url": "https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3"},
               {"id": "wdr2", "kort": "W2", "naam": "WDR 2", "sub": "Nieuws, hits en live voetbal", "groep": "nieuws", "kleur": "#0D47A1", "zoek": "WDR 2", "url": "https://wdr-wdr2-rheinland.icecastssl.wdr.de/wdr/wdr2/rheinland/mp3/128/stream.mp3"},
               {"id": "ndr2", "kort": "N2", "naam": "NDR 2", "sub": "Hits en nieuws uit het noorden", "groep": "hits", "kleur": "#283593", "zoek": "NDR 2", "url": "https://icecast.ndr.de/ndr/ndr2/hamburg/mp3/128/stream.mp3"},
               {"id": "swr3", "kort": "S3", "naam": "SWR3", "sub": "Pop en hits", "groep": "hits", "kleur": "#E65100", "zoek": "SWR3", "url": "https://liveradio.swr.de/sw282p3/swr3/play.mp3"},
               {"id": "antenne", "kort": "AB", "naam": "Antenne Bayern", "sub": "Hits en goed humeur", "groep": "hits", "kleur": "#C62828", "zoek": "Antenne Bayern", "url": "https://stream.antenne.de/antenne"},
               {"id": "1live", "kort": "1L", "naam": "1LIVE", "sub": "De hits van nu", "groep": "hits", "kleur": "#AD1457", "zoek": "1LIVE", "url": "https://wdr-1live-live.icecastssl.wdr.de/wdr/1live/live/mp3/128/stream.mp3"},
               {"id": "bayern1", "kort": "B1", "naam": "Bayern 1", "sub": "Oldies en muziek van vroeger", "groep": "vroeger", "kleur": "#00897B", "zoek": "Bayern 1", "url": ""},
               {"id": "paloma", "kort": "♪", "naam": "Radio Paloma", "sub": "Schlager en Volksmusik", "groep": "vroeger", "kleur": "#6A1B9A", "zoek": "Radio Paloma", "url": ""},
               {"id": "dlfkultur", "kort": "DK", "naam": "Deutschlandfunk Kultur", "sub": "Cultuur, gesprekken en muziek", "groep": "rustig", "kleur": "#4E342E", "zoek": "Deutschlandfunk Kultur", "url": "https://st02.sslstream.dlf.de/dlf/02/128/mp3/stream.mp3"},
               {"id": "klassik", "kort": "K", "naam": "Klassik Radio", "sub": "Klassieke muziek en filmmuziek", "groep": "rustig", "kleur": "#37474F", "zoek": "Klassik Radio", "url": ""}],
           "groepen": [("nieuws", "Nieuws, praat en sport"), ("hits", "Hits en popmuziek"), ("vroeger", "Schlager en muziek van vroeger"),
                       ("rustig", "Klassiek, jazz en rustige muziek")],
           "teletekst_extern": "ardtext",
           "kijk": {"ardtext": ("ARD Text", "https://www.ard-text.de/"),
                    "daserste": ("Das Erste", "https://www.daserste.de/live/index.html"),
                    "zdf": ("ZDF", "https://www.zdf.de/live-tv"),
                    "ts24": ("tagesschau24", "https://www.tagesschau.de/multimedia/livestreams"),
                    "ardlive": ("ARD Mediathek", "https://www.ardmediathek.de/live"),
                    "sportschau": ("Sportschau", "https://www.sportschau.de/")},
           "tv": [["daserste", "1", "Das Erste", "Tagesschau, Tatort, sport en shows", "#1565C0"],
                  ["zdf", "2", "ZDF", "Heute-journaal, series en sport", "#EF6C00"],
                  ["ts24", "24", "tagesschau24", "De hele dag nieuws", "#263238"]],
           "tv_meer": [["ardlive", "Alle zenders van ARD"], ["sportschau", "Sportschau: live sport"]],
           "tv_uitleg": "Sommige programma’s zijn alleen in Duitsland te zien. De eerste keer vraagt de zender misschien of u cookies accepteert."},
    "FR": {"naam": "Frankrijk", "bron": "franceinfo", "tz": "Europe/Paris", "meteoalarm": "france",
           "radiocode": "FR", "voetbal_eigen": ["fra.1", "fra.2", "fra.coupe_de_france"], "landnaam": "Frankrijk",
           "rubrieken": [
               ("algemeen", "Laatste nieuws", [_FI + "titres.rss"]),
               ("binnenland", "Binnenland", [_FI + "france.rss"]),
               ("buitenland", "Buitenland", [_FI + "monde.rss"]),
               ("politiek", "Politiek", [_FI + "politique.rss"]),
               ("economie", "Economie", [_FI + "economie.rss"]),
               ("sport", "Sport", [_FI + "sports.rss"]),
               ("voetbal", "Voetbal", [_FI + "sports/foot.rss"]),
               ("cultuur", "Cultuur & media", [_FI + "culture.rss"]),
               ("gezondheid", "Gezondheid", [_FI + "sante.rss"]),
               ("tech", "Technologie", [_FI + "internet.rss"]),
               ("wetenschap", "Wetenschap", [_FI + "sciences.rss"])],
           "omroepen": {
               "ara": ("ICI Auvergne-Rhône-Alpes", "Auvergne-Rhône-Alpes", _f3("auvergne-rhone-alpes")),
               "bfc": ("ICI Bourgogne-Franche-Comté", "Bourgogne-Franche-Comté", _f3("bourgogne-franche-comte")),
               "bre": ("ICI Bretagne", "Bretagne", _f3("bretagne")),
               "cvl": ("ICI Centre-Val de Loire", "Centre-Val de Loire", _f3("centre-val-de-loire")),
               "cor": ("ICI Corse", "Corsica", _f3("corse")), "ges": ("ICI Grand Est", "Grand Est", _f3("grand-est")),
               "hdf": ("ICI Hauts-de-France", "Hauts-de-France", _f3("hauts-de-france")),
               "idf": ("ICI Paris Île-de-France", "Île-de-France", _f3("paris-ile-de-france")),
               "nor": ("ICI Normandie", "Normandië", _f3("normandie")),
               "naq": ("ICI Nouvelle-Aquitaine", "Nouvelle-Aquitaine", _f3("nouvelle-aquitaine")),
               "occ": ("ICI Occitanie", "Occitanië", _f3("occitanie")),
               "pdl": ("ICI Pays de la Loire", "Pays de la Loire", _f3("pays-de-la-loire")),
               "pac": ("ICI Provence-Alpes-Côte d’Azur", "Provence-Alpes-Côte d’Azur", _f3("provence-alpes-cote-d-azur"))},
           "provincies": {"auvergnerhonealpes": "ara", "bourgognefranchecomte": "bfc", "bretagne": "bre", "brittany": "bre",
                          "centrevaldeloire": "cvl", "corse": "cor", "corsica": "cor", "grandest": "ges",
                          "hautsdefrance": "hdf", "iledefrance": "idf", "normandie": "nor", "normandy": "nor",
                          "nouvelleaquitaine": "naq", "occitanie": "occ", "paysdelaloire": "pdl",
                          "provencealpescotedazur": "pac"},
           "radio": [
               {"id": "inter", "kort": "In", "naam": "France Inter", "sub": "Nieuws, gesprekken en humor", "groep": "nieuws", "kleur": "#C62828", "zoek": "France Inter", "url": "https://icecast.radiofrance.fr/franceinter-midfi.mp3"},
               {"id": "franceinfo", "kort": "fi", "naam": "franceinfo", "sub": "De hele dag nieuws", "groep": "nieuws", "kleur": "#F9A825", "zoek": "franceinfo", "url": "https://icecast.radiofrance.fr/franceinfo-midfi.mp3"},
               {"id": "rtl", "kort": "RTL", "naam": "RTL", "sub": "Nieuws, praatprogramma’s en sport", "groep": "nieuws", "kleur": "#B71C1C", "zoek": "RTL", "url": ""},
               {"id": "nostalgie", "kort": "N", "naam": "Nostalgie", "sub": "De mooiste liedjes van vroeger", "groep": "vroeger", "kleur": "#4A148C", "zoek": "Nostalgie", "url": "https://scdn.nrjaudio.fm/adwz2/fr/30601/mp3_128.mp3"},
               {"id": "cherie", "kort": "C", "naam": "Chérie FM", "sub": "Rustige hits en chansons", "groep": "vroeger", "kleur": "#AD1457", "zoek": "Chérie FM", "url": "https://scdn.nrjaudio.fm/adwz2/fr/30201/mp3_128.mp3"},
               {"id": "rfm", "kort": "RFM", "naam": "RFM", "sub": "Hits van vroeger en nu", "groep": "hits", "kleur": "#1565C0", "zoek": "RFM", "url": ""},
               {"id": "fip", "kort": "FIP", "naam": "FIP", "sub": "Verrassende mix van muziek", "groep": "rustig", "kleur": "#E91E63", "zoek": "FIP", "url": "https://icecast.radiofrance.fr/fip-midfi.mp3"},
               {"id": "culture", "kort": "Cu", "naam": "France Culture", "sub": "Cultuur en gesprekken", "groep": "rustig", "kleur": "#6A1B9A", "zoek": "France Culture", "url": "https://icecast.radiofrance.fr/franceculture-midfi.mp3"},
               {"id": "musique", "kort": "Mu", "naam": "France Musique", "sub": "Klassiek en jazz", "groep": "rustig", "kleur": "#00838F", "zoek": "France Musique", "url": "https://icecast.radiofrance.fr/francemusique-midfi.mp3"},
               {"id": "classique", "kort": "RC", "naam": "Radio Classique", "sub": "Klassieke muziek", "groep": "rustig", "kleur": "#37474F", "zoek": "Radio Classique", "url": ""}],
           "groepen": [("nieuws", "Nieuws, praat en sport"), ("hits", "Hits en popmuziek"), ("vroeger", "Chansons en muziek van vroeger"),
                       ("rustig", "Klassiek, jazz en rustige muziek")],
           "kijk": {"france2": ("France 2", "https://www.france.tv/france-2/direct.html"),
                    "france3": ("France 3", "https://www.france.tv/france-3/direct.html"),
                    "tf1": ("TF1", "https://www.tf1.fr/tf1/direct"),
                    "france5": ("France 5", "https://www.france.tv/france-5/direct.html"),
                    "arte": ("Arte", "https://www.arte.tv/fr/direct/"),
                    "franceinfotv": ("franceinfo", "https://www.france.tv/franceinfo/direct.html")},
           "tv": [["france2", "2", "France 2", "Journaal, series en grote evenementen", "#C62828"],
                  ["france3", "3", "France 3", "Regionaal nieuws en ontspanning", "#1565C0"],
                  ["tf1", "1", "TF1", "Journaal, shows en sport", "#0D47A1"],
                  ["france5", "5", "France 5", "Documentaires en gesprekken", "#2E7D32"]],
           "tv_meer": [["franceinfotv", "franceinfo: de hele dag nieuws"], ["arte", "Arte: cultuur en documentaires"]],
           "tv_uitleg": "Sommige programma’s zijn alleen in Frankrijk te zien. De eerste keer vraagt de zender misschien of u cookies accepteert."},
}
LANDEN["NL"].update(_NL_STAND)
LAND = dict(LANDEN["NL"], code="NL")
TALEN = {"nl": "Nederlands", "en": "English", "de": "Deutsch", "fr": "Français"}


def zet_land(code):
    """Zet alle lijsten (nieuws, regio, radio, tv) op het gekozen land."""
    code = code if code in LANDEN else "NL"
    L = LANDEN[code]
    LAND.clear()
    LAND.update(L, code=code)
    RUBRIEKEN[:] = L["rubrieken"]
    RUBRIEK_NAMEN.clear()
    RUBRIEK_NAMEN.update({r: n for r, n, _ in RUBRIEKEN})
    RUBRIEK_NAMEN["regio"] = "Regio"
    OMROEPEN.clear()
    OMROEPEN.update(L["omroepen"])
    PROVINCIE_NAAR_OMROEP.clear()
    PROVINCIE_NAAR_OMROEP.update(L["provincies"])
    RADIOZENDERS[:] = L["radio"]
    ZENDER_GROEPEN[:] = L["groepen"]
    KIJK_ADRESSEN.clear()
    KIJK_ADRESSEN.update(L["kijk"])
    for rid in ("gezondheid", "wetenschap"):
        RUBRIEK_KLEUR.setdefault(rid, "#00838F" if rid == "gezondheid" else "#5E35B1")
    eigen = set(L["voetbal_eigen"])
    VOETBAL_COMPETITIES.sort(key=lambda c: (c[0] not in eigen, L["voetbal_eigen"].index(c[0]) if c[0] in eigen else 0))
    NEDERLANDSE_COMPETITIES.clear()
    NEDERLANDSE_COMPETITIES.update(n for c, n in VOETBAL_COMPETITIES if c in eigen)
    return code


# Competities die in andere landen belangrijk zijn (ESPN-codes)
for _c, _n in [("eng.2", "Championship"), ("eng.fa", "FA Cup"), ("eng.league_cup", "League Cup"), ("sco.1", "Scottish Premiership"),
               ("ger.2", "2. Bundesliga"), ("ger.dfb_pokal", "DFB-Pokal"), ("fra.2", "Ligue 2"),
               ("fra.coupe_de_france", "Coupe de France")]:
    if not any(c == _c for c, _ in VOETBAL_COMPETITIES):
        VOETBAL_COMPETITIES.append((_c, _n))


def uitslag_comps():
    """De uitslagenbalk op de voorpagina: de eigen competitie en de Europese bekers."""
    eerste = LAND["voetbal_eigen"][0]
    return [c for c in VOETBAL_COMPETITIES if c[0] == eerste] + \
        [c for c in VOETBAL_COMPETITIES if c[0] in ("uefa.champions", "uefa.europa", "uefa.europa.conf")]

# ==========================================================================
# De dienst: alles wat de app achter de schermen doet
# ==========================================================================

UITSLAG_COMPETITIES = [("ned.1", "Eredivisie"), ("uefa.champions", "Champions League"),
                       ("uefa.europa", "Europa League"), ("uefa.europa.conf", "Conference League")]
STATUS_NL = {"FT": "Afgelopen", "HT": "Rust", "AET": "Na verlenging", "Pen": "Na strafschoppen",
             "Postponed": "Uitgesteld", "Canceled": "Afgelast", "Abandoned": "Gestaakt"}


def _espn_scorebord(code):
    try:
        data, _ = haal_op(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard", timeout=8)
        return json.loads(data.decode("utf-8"))
    except Exception:
        return None


def haal_uitslagen(foto_url, competities=None, limiet=14, details=False):
    """Voetbaluitslagen van vandaag (gratis, onofficiële bron van ESPN). Lukt het niet, dan blijft de lijst leeg."""
    competities = competities or UITSLAG_COMPETITIES
    nu = datetime.now().astimezone()
    uit = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultaten = list(pool.map(lambda c: (c[0], c[1], _espn_scorebord(c[0])), competities))
    for code, naam, data in resultaten:
        if not data:
            continue
        for ev in data.get("events") or []:
            try:
                comp = (ev.get("competitions") or [{}])[0]
                st = comp.get("status") or ev.get("status") or {}
                typ = st.get("type") or {}
                staat = typ.get("state", "pre")
                teams = sorted(comp.get("competitors") or [], key=lambda c: c.get("homeAway") != "home")
                if len(teams) != 2:
                    continue
                datum = lees_datum(ev.get("date"))
                if not datum or abs((datum - nu).total_seconds()) > 3 * 86400:
                    continue
                if details and staat == "pre" and datum.date() != nu.date():
                    continue
                if staat == "in":
                    kort_ = typ.get("shortDetail") or st.get("displayClock") or "Bezig"
                    status = STATUS_NL.get(kort_, kort_)
                elif staat == "post":
                    kort_ = typ.get("shortDetail") or "FT"
                    status = STATUS_NL.get(kort_, "Afgelopen")
                elif datum.date() == nu.date():
                    status = f"{datum:%H:%M}"
                else:
                    status = f"{DAGEN[datum.weekday()][:2]} {datum:%H:%M}"
                ploegen, ids = [], []
                for c in teams:
                    t = c.get("team") or {}
                    naam_t = t.get("shortDisplayName") or t.get("displayName") or "?"
                    naam_t = LANDEN_NL.get(naam_t, naam_t)
                    ids.append(str(t.get("id", "")))
                    ploegen.append({"naam": naam_t,
                                    "afk": t.get("abbreviation") or naam_t[:3].upper(),
                                    "logo": foto_url(t.get("logo") or ""),
                                    "score": str(c.get("score", "")) if staat != "pre" else ""})
                w = {"id": str(ev.get("id", "")), "code": code, "competitie": naam, "status": status, "live": staat == "in",
                     "staat": staat, "ts": datum.timestamp(), "thuis": ploegen[0], "uit": ploegen[1]}
                if details:
                    goals = []
                    for d in comp.get("details") or []:
                        if not d.get("scoringPlay"):
                            continue
                        spelers = d.get("athletesInvolved") or []
                        team_id = str((d.get("team") or {}).get("id", ""))
                        goals.append({"minuut": ((d.get("clock") or {}).get("displayValue") or "").strip(),
                                      "speler": (spelers[0].get("shortName") or spelers[0].get("displayName")) if spelers else "",
                                      "kant": "thuis" if team_id == ids[0] else "uit",
                                      "soort": "eigen" if d.get("ownGoal") else ("pen" if d.get("penaltyKick") else "")})
                    w["doelpunten"] = goals
                uit.append(w)
            except Exception:
                continue
    volgorde = {"in": 0, "post": 1, "pre": 2}
    uit.sort(key=lambda w: (volgorde.get(w["staat"], 3), -w["ts"] if w["staat"] == "post" else w["ts"]))
    return uit[:limiet]


def moment_tekst(d):
    if not d:
        return ""
    nu = datetime.now(d.tzinfo)
    if d.date() == nu.date():
        return f"Vandaag om {d:%H:%M}"
    if d.date() == (nu - timedelta(days=1)).date():
        return f"Gisteren om {d:%H:%M}"
    return f"{DAGEN[d.weekday()].capitalize()} {d.day} {MAANDEN[d.month - 1]} om {d:%H:%M}"


def aantal_tekst(n):
    return "1 bericht" if n == 1 else f"{duizend(n)} berichten"


def duizend(n):
    return f"{n:,}".replace(",", ".")


def beeld_type(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"GIF8":
        return "image/gif"
    return "application/octet-stream"


class Dienst(MediaMixin, ExtraMixin, SpraakMixin, LogboekMixin):
    def __init__(self):
        self.token = secrets.token_urlsafe(18)
        self.inst = laad_instellingen()
        zet_land(self.inst.get("land", "NL"))
        UITSLAG_COMPETITIES[:] = uitslag_comps()
        self.archief = Archief(os.path.join(data_map(), "archief.db"))
        self.aanbeveler = Aanbeveler(self.archief)
        self.voorlezer = Voorlezer()
        self.lock = threading.RLock()
        self.cache, self.werkende_url = {}, {}
        self.weer, self.weer_tijd = None, 0
        self.versie, self.bijgewerkt = 0, None
        self.laatste_ping = time.time()
        self._wek = threading.Event()
        self.foto_map = os.path.join(data_map(), "afbeeldingen")
        os.makedirs(self.foto_map, exist_ok=True)
        self.uitslagen = (0, [], 0)
        try:
            self.vorig_bezoek = float(self.archief.meta("laatste_bezoek") or 0) or time.time() - 86400
        except ValueError:
            self.vorig_bezoek = time.time() - 86400
        self.gezien = {}
        self.archief.meta("laatste_bezoek", time.time())
        self._extra_init()
        self._spraak_init()
        self._logboek_init()
        self.online, self.laatst_online = True, 0

    # ---------------------------------------------------- achtergrondwerk

    def start_achtergrond(self):
        threading.Thread(target=self._lus, daemon=True).start()

    def _lus(self):
        try:
            self.archief.opruimen()
            self._fotos_opruimen()
        except Exception:
            pass
        while True:
            try:
                self.verzamel_alles()
                self.ververs_weer()
                self.controleer_meldingen()
            except Exception:
                LOG.exception("Fout in de achtergrondlus")
            m = self.inst.get("verversen_minuten") or 0
            wacht = m * 60 if m else 6 * 3600
            if not self.online:
                wacht = 60  # zonder internet: elke minuut opnieuw proberen
            self._wek.wait(wacht)
            self._wek.clear()

    def _fotos_opruimen(self, dagen=45):
        houden = {hashlib.sha1(u.encode("utf-8")).hexdigest() + ".img" for u in self.archief.bewaarde_fotos()}
        grens = time.time() - dagen * 86400
        for naam in os.listdir(self.foto_map):
            pad = os.path.join(self.foto_map, naam)
            try:
                if naam not in houden and os.path.getmtime(pad) < grens:
                    os.remove(pad)
            except OSError:
                pass

    def huidige_omroep(self):
        keuze = self.inst.get("omroep", "auto")
        if keuze != "auto" and keuze in OMROEPEN:
            return keuze
        return omroep_voor_provincie(self.inst.get("provincie"), self.inst.get("lat"))

    def rubriek_info(self, rid):
        if rid == "regio":
            oid = self.huidige_omroep()
            if not oid:
                return None
            naam, _, domein = OMROEPEN[oid]
            urls = omroep_urls(domein)
            if oid in self.werkende_url:
                urls = [self.werkende_url[oid]] + [u for u in urls if u != self.werkende_url[oid]]
            return {"id": rid, "naam": naam, "urls": urls, "bron": naam, "sleutel": "regio:" + oid, "oid": oid}
        for r_id, naam, urls in RUBRIEKEN:
            if r_id == rid:
                return {"id": rid, "naam": naam, "urls": urls, "bron": LAND.get("bron", "NOS"), "sleutel": rid}
        return None

    def _haal(self, info):
        try:
            items, url = haal_feed(info["urls"], info["bron"], info["id"])
        except Exception as e:
            self.bron(info["sleutel"], info["naam"], False, e)
            raise
        self.bron(info["sleutel"], info["naam"], True, f"{len(items)} berichten")
        self.archief.bewaar_items(items)
        with self.lock:
            self.cache[info["sleutel"]] = {"tijd": time.time(), "items": items}
            if "oid" in info:
                self.werkende_url[info["oid"]] = url
        return items

    def verzamel_alles(self):
        infos = [self.rubriek_info(r) for r, _, _ in RUBRIEKEN] + [self.rubriek_info("regio")]

        def een(info):
            try:
                return bool(self._haal(info))
            except Exception:
                return False

        with ThreadPoolExecutor(max_workers=4) as ex:
            gelukt = list(ex.map(een, [i for i in infos if i]))
        self.zet_online(any(gelukt))
        if any(gelukt):
            with self.lock:
                self.versie += 1
                self.bijgewerkt = datetime.now()

    def ververs_weer(self):
        lat, lon = self.inst.get("lat"), self.inst.get("lon")
        if lat is None or lon is None:
            return
        try:
            self.weer, self.weer_tijd = haal_weer(lat, lon), time.time()
            self.bron("weer", "Het weer", True, self.inst.get("woonplaats", ""))
        except Exception as e:
            self.bron("weer", "Het weer", False, e)

    # ---------------------------------------------------- hulpjes

    def _plaats(self):
        p = (self.inst.get("woonplaats") or "").strip()
        return (p, re.compile(r"\b" + re.escape(p) + r"\b", re.I)) if len(p) > 2 else None

    def foto_url(self, url):
        if not url or not self.inst.get("afbeeldingen", True) or not re.match(r"https?://", url):
            return ""
        return "/img?t=" + self.token + "&u=" + urllib.parse.quote(url, safe="")

    @staticmethod
    def in_stad(it, plaats):
        """Gaat dit bericht over de eigen woonplaats? (kop of begin van de tekst)"""
        return bool(plaats) and bool(plaats[1].search(it.get("titel", "")) or plaats[1].search((it.get("tekst") or "")[:700]))

    def stad_eerst(self, items):
        """Regionaal nieuws: eerst de eigen stad, dan de rest van de regio. Of alleen de eigen stad."""
        plaats = self._plaats()
        if not plaats:
            return items, 0
        eigen = [it for it in items if self.in_stad(it, plaats)]
        rest = [it for it in items if not self.in_stad(it, plaats)]
        if self.inst.get("regio_alleen_stad") and eigen:
            return eigen, len(eigen)
        return eigen + rest, len(eigen)

    def regio_sub(self, n, n_eigen, omroep):
        plaats = self._plaats()
        if not plaats:
            return f"Nieuws uit uw regio ({omroep})"
        if n_eigen and n > n_eigen:
            return f"Eerst nieuws uit {plaats[0]}, daarna uit de rest van de regio ({omroep})"
        if n_eigen:
            return f"Alleen nieuws uit {plaats[0]} ({omroep})"
        return f"Nu geen nieuws over {plaats[0]}, daarom het nieuws uit de hele regio ({omroep})"

    def rubriek_label(self, it):
        if it.get("rubriek") == "regio":
            return "Dichtbij huis"
        return RUBRIEK_NAMEN.get(it.get("rubriek"), it.get("bron") or "Nieuws")

    def item_json(self, it, plaats=None):
        rid = it.get("rubriek") or ""
        reden = it.get("reden", "")
        thuis = self.in_stad(it, plaats)
        if not reden and thuis and rid != "regio":
            reden = "Over " + plaats[0]
        return {"id": it["id"], "titel": it["titel"], "samenvatting": kort(it.get("tekst", ""), 230),
                "foto": self.foto_url(it.get("foto")), "rubriek": rid, "thuis": rid == "regio" and thuis,
                "rubriek_naam": plaats[0] if (rid == "regio" and thuis) else self.rubriek_label(it),
                "kleur": RUBRIEK_KLEUR.get(rid, "#1D4A87"), "bron": it.get("bron", ""),
                "wanneer": wanneer(it.get("datum")), "gelezen": it["id"] in self.archief.gelezen,
                "tijd": f"{it['datum']:%H:%M}" if it.get("datum") else "",
                "nieuw": bool(it.get("datum")) and it["datum"].timestamp() > self.vorig_bezoek,
                "bewaard": it["id"] in self.archief.bewaard, "reden": reden,
                "live": bool(re.search(r"^\s*live\b|liveblog|\blive:", it.get("titel", ""), re.I)),
                "moment": moment_tekst(it.get("datum"))}

    def lijst_json(self, items, limiet=60):
        plaats = self._plaats()
        return [self.item_json(it, plaats) for it in items[:limiet]]

    def weer_kort(self):
        if self.inst.get("lat") is None:
            return {"tekst": "Woonplaats instellen", "heeft": False}
        if self.weer and "current" in self.weer:
            c = self.weer["current"]
            return {"tekst": f"{round(c.get('temperature_2m', 0))}°  {self.inst.get('woonplaats', '')}",
                    "temp": round(c.get("temperature_2m", 0)), "code": int(c.get("weather_code") or 0),
                    "dag": bool(c.get("is_day", 1)), "heeft": True}
        return {"tekst": self.inst.get("woonplaats", ""), "heeft": True}

    def menu(self):
        actief = self.inst.get("rubrieken") or ["algemeen"]
        n = len(self.archief.bewaard)
        voor_u = [{"id": "home", "naam": "Voorpagina", "icoon": "home"},
                  {"id": "netbinnen", "naam": "Net binnen", "icoon": "klok"},
                  {"id": "aanbevolen", "naam": "Aanbevolen voor u", "icoon": "hart"},
                  {"id": "bewaard", "naam": "Bewaard", "icoon": "bladwijzer", "aantal": n},
                  {"id": "zoeken", "naam": "Oud nieuws zoeken", "icoon": "zoek"}]
        nieuws = []
        oid = self.huidige_omroep()
        for rid, naam, _ in RUBRIEKEN:
            if rid in actief:
                nieuws.append({"id": rid, "naam": naam, "kleur": RUBRIEK_KLEUR[rid]})
                if rid == "algemeen" and "regio" in actief:
                    nieuws.append({"id": "regio", "naam": "Dichtbij huis",
                                   "kleur": RUBRIEK_KLEUR["regio"]})
        if "regio" in actief and "algemeen" not in actief:
            nieuws.insert(0, {"id": "regio", "naam": "Dichtbij huis",
                              "kleur": RUBRIEK_KLEUR["regio"]})
        secties = [{"kop": "Voor u", "items": voor_u}, {"kop": "Nieuws", "items": nieuws}]
        meer = [{"id": "voetbal", "naam": "Voetbal live", "icoon": "bal"},
                {"id": "kijken", "naam": "Tv kijken", "icoon": "tv"},
                {"id": "luisteren", "naam": "Radio en voorlezen", "icoon": "radio"},
                {"id": "teletekst", "naam": "Teletekst", "icoon": "teletekst"},
                {"id": "puzzels", "naam": "Spellen en puzzels", "icoon": "puzzel"},
                {"id": "verkeer", "naam": "Files en verkeer", "icoon": "auto"}]
        if "weer" in actief:
            meer.insert(0, {"id": "weer", "naam": "Het weer", "icoon": "weer"})
        secties.append({"kop": "Meer", "items": meer})
        return secties

    # ---------------------------------------------------- API

    def body_klasse(self):
        """De kleuren staan meteen goed als het scherm opent (geen witte of zwarte flits)."""
        i = self.inst
        donker = i.get("thema") == "donker" or (i.get("thema") == "auto" and bool(systeem_donker()))
        klassen = ["donker"] if donker else []
        if i.get("animaties", True):
            klassen.append("anim")
        if i.get("hoog_contrast"):
            klassen.append("contrast")
        return " ".join(klassen)

    def api_start(self, q, b):
        self.zenders_bijwerken()
        return {"inst": self.inst, "menu": self.menu(), "weer_kort": self.weer_kort(), "versie": self.versie,
                "systeem_donker": systeem_donker(), "eigen_venster": VENSTER.get("w") is not None,
                "interesses": [{"id": t, "naam": n} for t, n, _ in INTERESSES],
                "woonplaats": self.inst.get("woonplaats", ""),
                "rubrieken": [{"id": "regio", "naam": "Nieuws uit uw regio"}] +
                             [{"id": r, "naam": n} for r, n, _ in RUBRIEKEN] + [{"id": "weer", "naam": "Het weer"}],
                "omroepen": [{"id": "auto", "naam": "Automatisch, op basis van uw woonplaats"}] +
                            [{"id": o, "naam": f"{v[0]} ({v[1]})"} for o, v in OMROEPEN.items()],
                "omroep_nu": OMROEPEN[self.huidige_omroep()][0] if self.huidige_omroep() else "",
                "zenders": self.zenderlijst(), "versie_app": VERSIE, "update_ingesteld": bool(UPDATE_URL or UPDATE_GITHUB),
                "windows": sys.platform.startswith("win"), "stemmen": stemmen_voor(self.inst.get("taal", "nl")), "edge": EDGE_OK,
                "land": {"code": LAND["code"], "naam": LAND["naam"], "bron": LAND["bron"], "teletekst": bool(LAND.get("teletekst")), "teletekst_extern": LAND.get("teletekst_extern", ""),
                         "verkeer": bool(LAND.get("verkeer")), "radar": bool(LAND.get("radar")), "tv": LAND["tv"],
                         "tv_meer": LAND["tv_meer"], "tv_uitleg": LAND["tv_uitleg"]},
                "landen": [{"code": c, "naam": v["naam"]} for c, v in LANDEN.items()],
                "talen": [{"code": c, "naam": n} for c, n in TALEN.items()]}

    def api_status(self, q, b):
        self.laatste_ping = time.time()
        laatst = ""
        if self.laatst_online:
            d = datetime.fromtimestamp(self.laatst_online)
            laatst = f"{d:%H:%M}" if d.date() == datetime.now().date() else f"{d.day} {MAANDEN[d.month - 1]} om {d:%H:%M}"
        # Net binnen: de nieuwste berichten van het afgelopen uur, en nieuwe berichten per onderwerp
        laatste = [it for it in self.archief.recent(1, 6) if it["id"] not in self.archief.gelezen][:3]
        tellers = {}
        with self.lock:
            for sleutel, c in self.cache.items():
                rid = "regio" if sleutel.startswith("regio") else sleutel
                grens = max(self.vorig_bezoek, self.gezien.get(rid, 0))
                tellers[rid] = sum(1 for it in c["items"] if it.get("datum") and it["datum"].timestamp() > grens
                                   and it["id"] not in self.archief.gelezen)
        return {"versie": self.versie, "weer_kort": self.weer_kort(), "online": self.online, "laatst_ok": laatst,
                "laatste": self.lijst_json(laatste), "tellers": tellers, "systeem_donker": systeem_donker(),
                "bijgewerkt": f"{self.bijgewerkt:%H:%M}" if self.bijgewerkt else ""}

    def api_rubriek(self, q, b):
        rid = q.get("id", "algemeen")
        self.gezien["regio" if rid == "regio" else rid] = time.time()
        info = self.rubriek_info(rid)
        if info is None:
            return {"geen_woonplaats": True, "naam": "Nieuws uit uw regio", "items": []}
        with self.lock:
            c = self.cache.get(info["sleutel"])
        vers = c and time.time() - c["tijd"] < (self.inst.get("verversen_minuten") or 15) * 60
        offline = False
        if not c or (q.get("vers") == "1") or not vers:
            try:
                self._haal(info)
                self.zet_online(True)
            except Exception:
                offline = True
                self.zet_online(False)
        with self.lock:
            c = self.cache.get(info["sleutel"])
        if c:
            items, tijd = c["items"], c["tijd"]
        else:
            items = (self.archief.recent(48, 60) if rid == "algemeen"
                     else self.archief.per_rubriek(rid, 60))
            tijd = None
            if not items:
                raise RuntimeError("geen verbinding")
        sub = aantal_tekst(len(items))
        naam = info["naam"]
        if rid == "regio":
            items, n_eigen = self.stad_eerst(items)
            naam, sub, tijd = "Dichtbij huis", self.regio_sub(len(items), n_eigen, info["naam"]), None
        if tijd:
            sub += f", bijgewerkt om {datetime.fromtimestamp(tijd):%H:%M}"
        return {"naam": naam, "sub": sub, "items": self.lijst_json(items), "offline": offline}

    def api_aanbevolen(self, q, b):
        namen = [n for n, _ in self.aanbeveler.themas(self.inst)]
        if self.archief.statistiek()[0] == 0:
            return {"wacht": True, "items": [], "interesses": namen}
        items = self.aanbeveler.aanbevelingen(self.inst, self._plaats())
        return {"items": self.lijst_json(items), "interesses": namen}

    def _items_voor(self, rid, netwerk=True):
        info = self.rubriek_info(rid)
        if info is None:
            return []
        with self.lock:
            c = self.cache.get(info["sleutel"])
        if c:
            return c["items"]
        if netwerk:
            try:
                return self._haal(info)
            except Exception:
                pass
        return self.archief.recent(48, 40) if rid == "algemeen" else self.archief.per_rubriek(rid, 40)

    def _net_binnen(self, n):
        return self.archief.recent(48, n)

    def api_home(self, q, b):
        alg = self._items_voor("algemeen")
        carrousel = [it for it in alg if it.get("foto")][:10] or alg[:10]
        plaats = self._plaats()
        secties = []
        if self.archief.statistiek()[0]:
            aanb = [a for a in self.aanbeveler.aanbevelingen(self.inst, plaats, limiet=12)
                    if a.get("reden") != "Belangrijk nieuws"][:4]
            if aanb:
                secties.append({"id": "aanbevolen", "titel": "Voor u", "sub": "Gekozen op basis van uw interesses",
                                "items": self.lijst_json(aanb)})
        actief = self.inst.get("rubrieken") or []
        oid = self.huidige_omroep()
        if oid and "regio" in actief:
            regio, n_eigen = self.stad_eerst(self._items_voor("regio", netwerk=False))
            if regio:
                sub = self.regio_sub(len(regio), n_eigen, OMROEPEN[oid][0])
                secties.append({"id": "regio", "titel": "Dichtbij huis", "sub": sub,
                                "items": self.lijst_json(regio[:4])})
        for rid, titel in (("sport", "Sport"), ("opmerkelijk", "Opmerkelijk"), ("economie", "Economie")):
            if rid in actief:
                lijst = self._items_voor(rid, netwerk=False)[:4]
                if lijst:
                    secties.append({"id": rid, "titel": titel, "sub": "", "items": self.lijst_json(lijst)})
        net = self.lijst_json(self._net_binnen(8))
        return {"carrousel": self.lijst_json(carrousel), "net_binnen": net, "secties": secties,
                "waarschuwingen": self.waarschuwingen(),
                "aantal_nieuw": sum(1 for x in self.lijst_json(self._net_binnen(200), 200) if x["nieuw"])}

    def api_netbinnen(self, q, b):
        items = self.lijst_json(self._net_binnen(100), 100)
        n = sum(1 for x in items if x["nieuw"])
        sub = (f"{aantal_tekst(n)} sinds uw vorige bezoek" if n else "Geen nieuwe berichten sinds uw vorige bezoek")
        return {"items": items, "sub": sub}

    def api_uitslagen(self, q, b):
        if not self.inst.get("uitslagen", True):
            return {"wedstrijden": []}
        tijd, lijst, ttl = self.uitslagen
        if time.time() - tijd > ttl:
            lijst = haal_uitslagen(self.foto_url)
            self.bron("uitslagen", "Voetbaluitslagen", True, f"{len(lijst)} wedstrijden")
            ttl = 60 if any(w["live"] for w in lijst) else 600
            self.uitslagen = (time.time(), lijst, ttl)
        return {"wedstrijden": lijst}

    def api_bewaard(self, q, b):
        return {"items": self.lijst_json(self.archief.bewaarde(), 1000)}

    def api_zoek(self, q, b):
        if q.get("q"):
            items = self.archief.zoek(q["q"])
            titel = f"{aantal_tekst(len(items))} gevonden voor ‘{q['q']}’"
        elif q.get("dag"):
            items = self.archief.per_dag(q["dag"])
            titel = f"Het nieuws van {datum_lang(datetime.fromisoformat(q['dag']))}"
        elif q.get("periode"):
            items = self.archief.tussen(time.time() - int(q["periode"]) * 86400, time.time())
            titel = "Het nieuws van de afgelopen week"
        elif q.get("thema"):
            thema = next((t for t in INTERESSES if t[0] == q["thema"]), None)
            rx = maak_regex(thema[2]) if thema else None
            items = [it for it in self.archief.recent(24 * 30, 6000)
                     if rx and (rx.search(it["titel"]) or rx.search(it["tekst"][:700]))][:150]
            titel = f"{thema[1] if thema else ''}: berichten uit de afgelopen maand"
        else:
            items, titel = [], ""
        return {"titel": titel, "items": self.lijst_json(items, 150)}

    def api_archief(self, q, b):
        n, eerste = self.archief.statistiek()
        dagen = []
        for dag, aantal in self.archief.dagen(42):
            try:
                d = datetime.fromisoformat(dag)
            except (TypeError, ValueError):
                continue
            dagen.append({"dag": dag, "naam": DAGEN[d.weekday()].capitalize(),
                          "datum": f"{d.day} {MAANDEN[d.month - 1]}", "aantal": aantal_tekst(aantal)})
        tekst = (f"Er staan {duizend(n)} berichten in uw archief, vanaf {datum_lang(eerste)}." if eerste else
                 "Het archief is nog leeg. Al het nieuws dat de app ophaalt, wordt hier vanzelf bewaard.")
        return {"tekst": tekst, "dagen": dagen}

    def _artikel_of_fout(self, aid):
        it = self.archief.artikel(aid)
        if not it:
            raise RuntimeError("Dit artikel is niet gevonden.")
        return it

    def api_artikel(self, q, b):
        it = self._artikel_of_fout(q.get("id", ""))
        self.archief.markeer_gelezen(it["id"])
        j = self.item_json(it, self._plaats())
        j["alineas"] = [a for a in (it.get("tekst") or "").split("\n\n") if a.strip()]
        j["meer_laden"] = bool(it.get("link")) and len(it.get("tekst") or "") < 600
        j["foto_groot"] = j["foto"]
        verwant = self.aanbeveler.gerelateerd(it)
        return {"item": j, "verwant": self.lijst_json(verwant)}

    def api_artikeltekst(self, q, b):
        it = self._artikel_of_fout(q.get("id", ""))
        tekst = it.get("tekst") or ""
        if it.get("link"):
            try:
                nieuw = haal_artikeltekst(it["link"])
                if len(nieuw) > len(tekst) * 1.2:
                    self.archief.werk_tekst_bij(it["id"], nieuw)
                    tekst = nieuw
            except Exception:
                pass
        return {"alineas": [a for a in tekst.split("\n\n") if a.strip()]}

    def api_bewaar(self, q, b):
        it = self._artikel_of_fout(b.get("id", ""))
        aan = bool(b.get("aan"))
        self.archief.zet_bewaard(it, aan)
        if aan:
            self.aanbeveler.leer(it, 2.0)
        return {"bewaard": aan, "menu": self.menu()}

    def api_beoordeel(self, q, b):
        it = self._artikel_of_fout(b.get("id", ""))
        self.aanbeveler.leer(it, 2.5 if b.get("goed") else -3.0)
        return {"ok": True}

    def api_leer(self, q, b):
        it = self.archief.artikel(b.get("id", ""))
        if it:
            self.aanbeveler.leer(it, 1.0)
        return {"ok": True}

    def api_weer(self, q, b):
        if self.inst.get("lat") is None:
            return {"geen_woonplaats": True}
        if not self.weer or time.time() - self.weer_tijd > 20 * 60:
            self.ververs_weer()
        w = self.weer
        if not w or "current" not in w:
            raise RuntimeError("Het weer kon niet worden opgehaald.")
        c, d, h = w["current"], w.get("daily", {}), w.get("hourly", {})
        _, omschr = weer_omschrijving(c.get("weather_code"), c.get("is_day", 1))
        temp = round(c.get("temperature_2m", 0))
        nu = {"code": int(c.get("weather_code") or 0), "dag": bool(c.get("is_day", 1)), "temp": temp,
              "omschr": omschr, "gevoel": round(c.get("apparent_temperature", temp)),
              "bft": beaufort(c.get("wind_speed_10m")), "richting": windrichting(c.get("wind_direction_10m")),
              "kmh": round(c.get("wind_speed_10m") or 0)}
        try:
            nu["zon_op"] = f"{datetime.fromisoformat(d['sunrise'][0]):%H:%M}"
            nu["zon_onder"] = f"{datetime.fromisoformat(d['sunset'][0]):%H:%M}"
        except Exception:
            nu["zon_op"] = nu["zon_onder"] = ""
        # De komende 24 uur
        uren = []
        tijden = h.get("time") or []
        begin = (c.get("time") or datetime.now().strftime("%Y-%m-%dT%H:%M"))[:13] + ":00"
        try:
            i0 = tijden.index(begin)
        except ValueError:
            i0 = next((i for i, t in enumerate(tijden) if t >= begin), 0)
        vorige_dag = None
        for i in range(i0, min(i0 + 25, len(tijden))):
            try:
                t = datetime.fromisoformat(tijden[i])
                dagwissel = ""
                if vorige_dag is not None and t.date() != vorige_dag:
                    dagwissel = DAGEN[t.weekday()].capitalize()
                vorige_dag = t.date()
                uren.append({"tijd": "Nu" if i == i0 else f"{t:%H}:00", "dagwissel": dagwissel,
                             "code": int(h["weather_code"][i] or 0), "dag": bool(h.get("is_day", [1] * 999)[i]),
                             "temp": round(h["temperature_2m"][i]),
                             "regen": (h.get("precipitation_probability") or [None] * 999)[i]})
            except Exception:
                continue
        dagen = []
        for i, dag in enumerate(d.get("time", [])):
            try:
                datum = datetime.fromisoformat(dag)
                naam = ("Vandaag" if i == 0 else "Morgen" if i == 1 else DAGEN[datum.weekday()].capitalize())
                _, o = weer_omschrijving(d["weather_code"][i])
                dagen.append({"naam": naam, "datum": f"{datum.day} {MAANDEN[datum.month - 1]}",
                              "code": int(d["weather_code"][i] or 0), "omschr": o,
                              "min": round(d["temperature_2m_min"][i]), "max": round(d["temperature_2m_max"][i]),
                              "regen": (d.get("precipitation_probability_max") or [None] * 10)[i]})
            except Exception:
                continue
        spraak = [f"Het weer in {self.inst.get('woonplaats', '')}.", f"Het is nu {temp} graden. {omschr}.",
                  f"Het voelt als {nu['gevoel']} graden.",
                  f"Er staat windkracht {nu['bft']} uit het {nu['richting']}."]
        for dg in dagen[:2]:
            spraak.append(f"{dg['naam']}: {dg['omschr'].lower()}, tussen de {dg['min']} en {dg['max']} graden"
                          + (f", kans op regen {dg['regen']} procent." if dg["regen"] is not None else "."))
        regen = self._regen_twee_uur(w, c)
        if regen:
            spraak.insert(2, regen["tekst"])
        return {"plaats": self.inst.get("woonplaats", ""), "nu": nu, "uren": uren, "dagen": dagen,
                "regen2u": regen, "waarschuwingen": self.waarschuwingen(), "spraak": " ".join(spraak)}

    def _regen_twee_uur(self, w, c):
        m = w.get("minutely_15") or {}
        tijden, mm = m.get("time") or [], m.get("precipitation") or []
        if not tijden or len(mm) != len(tijden):
            return None
        nu = (c.get("time") or datetime.now().strftime("%Y-%m-%dT%H:%M"))[:16]
        start = next((i for i, t in enumerate(tijden) if t >= nu), None)
        if start is None:
            return None
        if start > 0 and tijden[start] > nu:
            start -= 1
        reeks = [{"tijd": tijden[i][11:16], "mm": round(float(mm[i] or 0), 1)}
                 for i in range(start, min(start + 9, len(tijden)))]
        if not reeks:
            return None
        nat = [r["mm"] >= 0.1 for r in reeks]
        if not any(nat):
            tekst = "De komende twee uur blijft het droog."
        elif nat[0]:
            droog = next((r["tijd"] for r, n in zip(reeks, nat) if not n), None)
            tekst = f"Het regent nu. Vanaf {droog} wordt het droog." if droog else "Het blijft de komende twee uur regenen."
        else:
            tekst = f"Vanaf ongeveer {reeks[nat.index(True)]['tijd']} gaat het regenen."
        return {"reeks": reeks, "tekst": tekst, "max": max(r["mm"] for r in reeks)}

    def api_plaats(self, q, b):
        res = zoek_plaats(q.get("q", ""))
        for r in res:
            oid = omroep_voor_provincie(r["provincie"], r["lat"])
            r["omroep"] = OMROEPEN[oid][0] if oid else ""
        return {"resultaten": res}

    def api_instellingen(self, q, b):
        oud = dict(self.inst)
        nieuw = dict(self.inst)
        for k, standaard in STANDAARD_INSTELLINGEN.items():
            if k not in b:
                continue
            v = b[k]
            if k in ("lat", "lon"):
                nieuw[k] = float(v) if isinstance(v, (int, float)) else None
            elif isinstance(standaard, bool):
                nieuw[k] = bool(v)
            elif isinstance(standaard, int):
                try:
                    nieuw[k] = int(v)
                except (TypeError, ValueError):
                    pass
            elif isinstance(standaard, list):
                if isinstance(v, list):
                    nieuw[k] = [str(x) for x in v][:50]
            elif isinstance(v, str) or v is None:
                nieuw[k] = (v or "")[:300]
        nieuw["tekstgrootte"] = max(12, min(40, nieuw["tekstgrootte"]))
        if not nieuw["rubrieken"]:
            nieuw["rubrieken"] = ["algemeen"]
        if nieuw.get("land") not in LANDEN:
            nieuw["land"] = oud.get("land", "NL")
        if nieuw.get("taal") not in TALEN:
            nieuw["taal"] = oud.get("taal", "nl")
        land_anders = nieuw.get("land") != oud.get("land")
        if nieuw.get("taal") != oud.get("taal") and not str(nieuw.get("stem", "")).lower().startswith(nieuw["taal"] + "-") and nieuw.get("stem") != "windows":
            nieuw["stem"] = STANDAARD_STEM.get(nieuw["taal"], STEMMEN[0]["id"])
        if land_anders:
            nieuw.update({"woonplaats": "", "provincie": "", "lat": None, "lon": None, "omroep": "auto"})
        self.inst = nieuw
        bewaar_instellingen(nieuw)
        if land_anders:
            self.wissel_land(nieuw["land"])
        if any(nieuw.get(x) != oud.get(x) for x in ("lat", "lon", "omroep")):
            with self.lock:
                self.cache = {s: v for s, v in self.cache.items() if not s.startswith("regio")}
            self.weer = None
            self.waarsch = (0, [])
            self.ververs_weer()
            self._wek.set()
        elif nieuw.get("verversen_minuten") != oud.get("verversen_minuten"):
            self._wek.set()
        return self.api_start(q, b)

    def wissel_land(self, code):
        """Ander land gekozen: nieuwe bronnen, en het oude nieuws (behalve bewaarde berichten) weg."""
        zet_land(code)
        UITSLAG_COMPETITIES[:] = uitslag_comps()
        with self.lock:
            self.cache = {}
            self.versie += 1
        self.archief.wis_niet_bewaard()
        self.zender_extra = {}
        self.voetbal_cache = (0, [], 0)
        self.weer = None
        self.waarsch = (0, [])
        self.werkende_url = {}
        self._wek.set()

    def api_wis(self, q, b):
        self.archief.wis_geschiedenis()
        with self.aanbeveler.lock:
            self.aanbeveler.profiel = {}
        return {"ok": True}

    def api_voorlezen(self, q, b):
        return {"ok": self.voorlezer.lees(str(b.get("tekst", ""))[:20000], self.inst.get("voorleessnelheid", "normaal"),
                                          self.inst.get("taal", "nl"))}

    def api_spraakstatus(self, q, b):
        return {"bezig": self.voorlezer.bezig()}

    def api_stop(self, q, b):
        self.voorlezer.stop()
        return {"ok": True}

    def afbeelding(self, url):
        if not re.match(r"https?://", url or ""):
            raise ValueError("ongeldig adres")
        pad = os.path.join(self.foto_map, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".img")
        if os.path.exists(pad):
            with open(pad, "rb") as fh:
                data = fh.read()
        else:
            data, _ = haal_op(url, timeout=12, max_bytes=6_000_000)
            if beeld_type(data) == "application/octet-stream":
                raise ValueError("geen afbeelding")
            try:
                with open(pad, "wb") as fh:
                    fh.write(data)
            except OSError:
                pass
        return data, beeld_type(data)


# ==========================================================================
# De kleine webserver (alleen bereikbaar op deze computer)
# ==========================================================================

class Verzoek(BaseHTTPRequestHandler):
    dienst = None
    server_version = "NieuwsVoorIedereen"

    def log_message(self, *args):
        pass  # niets naar het scherm schrijven (de .exe heeft geen console)

    def _stuur(self, code, data, soort="application/json; charset=utf-8", cache="no-store"):
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        elif isinstance(data, str):
            data = data.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", soort)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_GET(self):
        self._verwerk("GET")

    def do_POST(self):
        self._verwerk("POST")

    def _verwerk(self, methode):
        d = self.dienst
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path == "/":
                if q.get("t") != d.token:
                    return self._stuur(403, "Geen toegang", "text/plain; charset=utf-8")
                return self._stuur(200, PAGINA.replace("__TOKEN__", d.token).replace("__BODYKLASSE__", d.body_klasse()),
                                   "text/html; charset=utf-8")
            if u.path == "/favicon.ico":
                return self._stuur(204, b"", "image/x-icon")
            if u.path == "/spraak":
                if q.get("t") != d.token:
                    return self._stuur(403, b"", "text/plain")
                try:
                    return self._stuur(200, d.spraakbestand(q.get("f", "")), "audio/mpeg", "max-age=86400")
                except Exception:
                    return self._stuur(404, b"", "text/plain")
            if u.path == "/img":
                if q.get("t") != d.token:
                    return self._stuur(403, b"", "text/plain")
                try:
                    data, soort = d.afbeelding(q.get("u", ""))
                except Exception:
                    return self._stuur(404, b"", "text/plain")
                return self._stuur(200, data, soort, "max-age=604800")
            naam = u.path[5:] if u.path.startswith("/api/") else ""
            if not re.fullmatch(r"[a-z]+", naam) or self.headers.get("X-Token") != d.token:
                return self._stuur(403, {"fout": "Geen toegang"})
            fn = getattr(d, "api_" + naam, None)
            if fn is None:
                return self._stuur(404, {"fout": "Onbekend"})
            body = {}
            if methode == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    body = json.loads(self.rfile.read(min(n, 2_000_000)).decode("utf-8") or "{}")
            self._stuur(200, fn(q, body))
        except Exception as e:
            LOG.error("Fout bij %s:\n%s", u.path, traceback.format_exc())
            self._stuur(500, {"fout": str(e) or e.__class__.__name__})


# ==========================================================================
# Het venster
# ==========================================================================

def vind_browser():
    kandidaten = []
    if sys.platform.startswith("win"):
        for basis in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                      os.environ.get("LOCALAPPDATA")):
            if basis:
                kandidaten += [os.path.join(basis, "Microsoft", "Edge", "Application", "msedge.exe"),
                               os.path.join(basis, "Google", "Chrome", "Application", "chrome.exe")]
    elif sys.platform == "darwin":
        kandidaten += ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                       "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    for naam in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(naam)
        if p:
            kandidaten.append(p)
    return next((k for k in kandidaten if k and os.path.exists(k)), None)


# Teksten van het venster zelf, zoals de vraag bij het kruisje rechtsboven
VERTALING = {
    "global.quitConfirmation": "Weet u zeker dat u Nieuws voor Iedereen wilt afsluiten?",
    "global.ok": "OK", "global.quit": "Afsluiten", "global.cancel": "Annuleren",
    "global.saveFile": "Bestand opslaan", "windows.fileFilter.allFiles": "Alle bestanden",
    "windows.fileFilter.otherFiles": "Andere bestanden",
}


VENSTER_TALEN = {
    "en": ("News for Everyone", {"global.quitConfirmation": "Are you sure you want to close News for Everyone?", "global.quit": "Close",
           "global.cancel": "Cancel", "global.saveFile": "Save file", "windows.fileFilter.allFiles": "All files",
           "windows.fileFilter.otherFiles": "Other files"}),
    "de": ("Nachrichten für alle", {"global.quitConfirmation": "Möchten Sie Nachrichten für alle wirklich beenden?", "global.quit": "Beenden",
           "global.cancel": "Abbrechen", "global.saveFile": "Datei speichern", "windows.fileFilter.allFiles": "Alle Dateien",
           "windows.fileFilter.otherFiles": "Andere Dateien"}),
    "fr": ("Actualités pour tous", {"global.quitConfirmation": "Voulez-vous vraiment quitter Actualités pour tous ?", "global.quit": "Quitter",
           "global.cancel": "Annuler", "global.saveFile": "Enregistrer le fichier", "windows.fileFilter.allFiles": "Tous les fichiers",
           "windows.fileFilter.otherFiles": "Autres fichiers"}),
}


def pywebview_versie():
    try:
        from importlib.metadata import version
        return tuple(int(x) for x in re.findall(r"\d+", version("pywebview"))[:2])
    except Exception:
        return (0, 0)


def bij_sluiten():
    """Kruisje of Alt+F4: niet meteen sluiten, maar in de app vragen of het zeker is.
    Reageert het scherm niet (binnen 3 seconden), dan mag het venster gewoon dicht."""
    w = VENSTER.get("w")
    if w is None or VENSTER.get("mag_dicht"):
        return True
    nu = time.time()
    if VENSTER.get("gevraagd") and not VENSTER.get("antwoord") and nu - VENSTER["gevraagd"] > 3:
        return True
    VENSTER["gevraagd"], VENSTER["antwoord"] = nu, False

    def vraag():
        try:
            w.evaluate_js("vraagAfsluiten(); true")
            VENSTER["antwoord"] = True
        except Exception:
            LOG.exception("Afsluitvraag tonen lukte niet")
    threading.Thread(target=vraag, daemon=True).start()
    return False


def open_venster(url, dienst):
    """Probeert eerst een eigen venster (pywebview), anders Edge/Chrome zonder tabbladen."""
    try:
        import webview
    except Exception:
        webview = None
    if webview is not None:
        try:
            eigen_vraag = pywebview_versie() >= (5, 0)
            titel, extra = VENSTER_TALEN.get(dienst.inst.get("taal", "nl"), (APP_NAAM, {}))
            teksten = {**VERTALING, **extra}
            try:
                VENSTER["w"] = webview.create_window(titel, url, maximized=True, min_size=(1000, 680),
                                                     background_color="#1D4A87", text_select=True,
                                                     confirm_close=not eigen_vraag)
            except TypeError:
                VENSTER["w"] = webview.create_window(titel, url, width=1400, height=900)
                eigen_vraag = False
            if eigen_vraag:
                try:
                    VENSTER["w"].events.closing += bij_sluiten
                except Exception:
                    LOG.exception("Eigen afsluitvraag kon niet worden ingesteld")
                    VENSTER["w"].confirm_close = True
            LOG.info("Venster: pywebview %s (eigen afsluitvraag: %s)", ".".join(map(str, pywebview_versie())), eigen_vraag)
            try:
                webview.start(localization=teksten)
            except TypeError:
                webview.start()
            return
        except Exception:
            LOG.exception("pywebview kon niet starten, ik probeer Edge of Chrome")

    begin = time.time()
    exe = vind_browser()
    LOG.info("Venster: %s", exe or "standaardbrowser")
    if exe:
        try:
            profiel = os.path.join(data_map(), "venster")
            p = VENSTER["proces"] = subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profiel}", "--no-first-run",
                                  "--no-default-browser-check", "--start-maximized", "--disable-features=Translate"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.wait()
            if time.time() - begin > 15:
                return
        except Exception:
            pass
    else:
        import webbrowser
        webbrowser.open(url)
    # Blijf draaien zolang het venster nog contact maakt
    dienst.laatste_ping = time.time()
    while time.time() - dienst.laatste_ping < 150:
        time.sleep(5)


def main():
    start_logboek()
    try:
        _main()
    except Exception:
        LOG.exception("De app is gestopt door een fout")
        raise


def _main():
    dienst = Dienst()
    Verzoek.dienst = dienst
    server = ThreadingHTTPServer(("127.0.0.1", 0), Verzoek)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dienst.start_achtergrond()
    url = f"http://127.0.0.1:{server.server_address[1]}/?t={dienst.token}"
    if "--alleen-server" in sys.argv:  # handig om te testen
        print(url, flush=True)
        while True:
            time.sleep(3600)
    try:
        open_venster(url, dienst)
    finally:
        dienst.voorlezer.stop()
        server.shutdown()
        dienst.archief.sluit()


if __name__ == "__main__":
    main()
