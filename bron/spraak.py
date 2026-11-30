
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

