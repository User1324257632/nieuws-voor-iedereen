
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
    # harde crashes (buiten Python om) komen in crash.txt terecht, zodat we kunnen zien wat er misging
    try:
        import faulthandler
        pad = os.path.join(data_map(), "crash.txt")
        if os.path.exists(pad) and os.path.getsize(pad) > 200_000:
            os.remove(pad)
        CRASH["fh"] = open(pad, "a", encoding="utf-8")
        CRASH["fh"].write(f"--- gestart {time.strftime('%Y-%m-%d %H:%M:%S')} (pid {os.getpid()})\n")
        CRASH["fh"].flush()
        faulthandler.enable(file=CRASH["fh"], all_threads=True)
    except Exception:
        pass
    return LOGBOEK_PAD


CRASH = {}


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

