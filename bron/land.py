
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
