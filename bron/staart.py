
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
        VENSTER["leeg"] = False          # de app zelf staat (weer) in het venster
        self.zenders_bijwerken()
        return {"inst": self.inst, "menu": self.menu(), "weer_kort": self.weer_kort(), "versie": self.versie,
                "systeem_donker": systeem_donker(), "eigen_venster": VENSTER.get("w") is not None,
                "update_klaar": (getattr(self, "update_klaar", None) or {}).get("versie", ""),
                "volledig": bool(VENSTER.get("vol")), "systeemvak": bool(SYSTEEMVAK.get("vak") and SYSTEEMVAK["vak"].werkt),
                "achtergrond_uitgelegd": bool(self.archief.meta("achtergrond_uitgelegd")),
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
                "laatste": self.lijst_json(laatste), "tellers": tellers, "systeem_donker": systeem_donker(), **self.status_spel(),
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
        j["oordeel"] = self.oordelen().get(it["id"])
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

    GEWICHT_OORDEEL = {"meer": 2.5, "minder": -3.0}

    def oordelen(self):
        try:
            return json.loads(self.archief.meta("oordelen") or "{}")
        except Exception:
            return {}

    def api_beoordeel(self, q, b):
        """Meer of minder van dit soort. Blijft bij het artikel bewaard; nog eens klikken maakt het ongedaan."""
        it = self._artikel_of_fout(b.get("id", ""))
        nieuw = "meer" if b.get("goed") else "minder"
        alle = self.oordelen()
        oud = alle.get(it["id"])
        if oud:                                   # het vorige oordeel eerst terugdraaien
            self.aanbeveler.leer(it, -self.GEWICHT_OORDEEL[oud])
        if oud == nieuw:
            alle.pop(it["id"], None)
            oordeel = None
        else:
            self.aanbeveler.leer(it, self.GEWICHT_OORDEEL[nieuw])
            alle[it["id"]] = oordeel = nieuw
        if len(alle) > 3000:
            alle = dict(list(alle.items())[-3000:])
        self.archief.meta("oordelen", json.dumps(alle))
        return {"ok": True, "oordeel": oordeel}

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
            elif isinstance(standaard, dict):
                if isinstance(v, dict):
                    nieuw[k] = {"versie": str(v.get("versie", ""))[:20], "tekst": str(v.get("tekst", ""))[:1500]}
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
        if nieuw.get("tv_modus") != oud.get("tv_modus"):
            threading.Thread(target=zet_tv_scherm, args=(bool(nieuw.get("tv_modus")),), daemon=True).start()
        if nieuw.get("achtergrond") != oud.get("achtergrond") or nieuw.get("opstarten") != oud.get("opstarten"):
            zet_automatisch_starten(bool(nieuw.get("achtergrond") and nieuw.get("opstarten")))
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
            if u.path == "/slaap":
                # heel lichte pagina terwijl de app op de achtergrond staat (in plaats van about:blank,
                # zodat het venster daarna altijd weer netjes de app kan laden)
                if q.get("t") != d.token:
                    return self._stuur(403, b"", "text/plain")
                return self._stuur(200, SLAAP_PAGINA.replace("__TOKEN__", d.token), "text/html; charset=utf-8")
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


# ---------------------------------------------------------------- op de achtergrond blijven
ACHTERGROND_TEKST = {
    "nl": ("Nieuws voor Iedereen blijft aan voor meldingen. Klik rechtsonder op het pictogram (bij het pijltje) om de app weer te openen.",
           "Openen", "Helemaal afsluiten", "Nieuws voor Iedereen: klik om te openen"),
    "en": ("News for Everyone stays on for notifications. Click the icon at the bottom right (by the arrow) to open the app again.",
           "Open", "Quit completely", "News for Everyone: click to open"),
    "de": ("Nachrichten für alle bleibt für Meldungen aktiv. Klicken Sie unten rechts auf das Symbol (beim Pfeil), um die App wieder zu öffnen.",
           "Öffnen", "Ganz beenden", "Nachrichten für alle: zum Öffnen klicken"),
    "fr": ("Actualités pour tous reste active pour les notifications. Cliquez sur l’icône en bas à droite (près de la flèche) pour rouvrir l’application.",
           "Ouvrir", "Quitter complètement", "Actualités pour tous : cliquez pour ouvrir"),
}


def achtergrond_mogelijk(dienst):
    vak = SYSTEEMVAK.get("vak")
    return bool(dienst.inst.get("achtergrond", True) and vak is not None and vak.werkt and VENSTER.get("w") is not None)


def naar_achtergrond():
    """Venster dicht, app blijft heel zuinig draaien: de pagina wordt leeggemaakt en het venster verborgen."""
    w = VENSTER.get("w")
    if w is None:
        return
    if VENSTER.get("vol"):             # volledig scherm onthouden, en netjes uitzetten zolang het venster weg is
        try:
            w.toggle_fullscreen()
            VENSTER["vol"], VENSTER["vol_terug"] = False, True
        except Exception:
            pass
    try:
        w.hide()
    except Exception:
        LOG.exception("Venster verbergen lukte niet")
    try:
        w.load_url(slaap_url())          # bijna lege pagina: geen radio, geen klok, geen animaties
        VENSTER["leeg"] = True
    except Exception:
        LOG.exception("Pagina leegmaken lukte niet")
    dienst = Verzoek.dienst
    if dienst is not None and not dienst.archief.meta("achtergrond_uitgelegd"):
        dienst.archief.meta("achtergrond_uitgelegd", "1")
        tekst = ACHTERGROND_TEKST.get(dienst.inst.get("taal", "nl"), ACHTERGROND_TEKST["nl"])[0]
        toon_windows_melding(APP_NAAM, tekst)


SLAAP_PAGINA = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Nieuws voor Iedereen</title>
<style>html,body{margin:0;height:100%;background:#1D4A87}</style></head><body><script>
/* komt het venster weer in beeld (na verborgen te zijn geweest), dan meteen de app zelf laden */
let wasWeg = document.visibilityState !== "visible";
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible"){ wasWeg = true; return; }
  if (wasWeg && !window._weg){ window._weg = true; location.replace("/?t=__TOKEN__&wakker=1"); }
});
</script></body></html>"""

TOON_SLOT = threading.Lock()


def slaap_url():
    return VENSTER["url"].split("?")[0].rstrip("/") + "/slaap?" + VENSTER["url"].split("?", 1)[1]


def _native_tonen():
    """Noodroute: het venster rechtstreeks via Windows tevoorschijn halen."""
    if not sys.platform.startswith("win"):
        return
    try:
        u32 = ctypes.windll.user32
        u32.FindWindowW.restype = ctypes.c_void_p
        u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        hwnd = u32.FindWindowW(None, VENSTER.get("titel") or APP_NAAM)
        if hwnd:
            u32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            u32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            u32.ShowWindow(hwnd, 3)          # SW_SHOWMAXIMIZED
            u32.SetForegroundWindow(hwnd)
    except Exception:
        LOG.exception("Venster via Windows tonen lukte niet")


def toon_venster(doel=None):
    """Het venster (weer) laten zien, eventueel meteen met een bepaald artikel of spel.
    Elke stap apart beveiligd: lukt er één niet, dan gaan de andere gewoon door. Nooit twee tegelijk
    (een dubbelklik op het pictogram gaf eerder drie keer tegelijk deze route)."""
    w = VENSTER.get("w")
    dienst = Verzoek.dienst
    if dienst is not None and doel:
        dienst.open_doel = doel          # de app opent dit vanzelf bij de eerstvolgende status-vraag
    if w is None:
        return
    if not TOON_SLOT.acquire(blocking=False):
        return
    try:
        was_leeg = VENSTER.get("leeg")
        LOG.info("Venster tonen (stond op de achtergrond: %s)", bool(was_leeg))
        # 1. eerst zichtbaar maken (de slaappagina laadt dan zelf de app)
        try:
            w.show()
        except Exception:
            LOG.exception("Venster tonen lukte niet")
            _native_tonen()
        try:
            w.maximize()
        except Exception:
            LOG.exception("Venster groot maken lukte niet")
        # 2. volledig scherm terug als dat aan stond (of in de tv-stand)
        if dienst is not None and dienst.inst.get("tv_modus") and not VENSTER.get("vol"):
            VENSTER["vol_terug"] = True
        if VENSTER.pop("vol_terug", False) and not VENSTER.get("vol"):
            try:
                w.toggle_fullscreen()
                VENSTER["vol"] = True
            except Exception:
                LOG.exception("Volledig scherm terugzetten lukte niet")
        # 3. even naar voren halen
        try:
            w.on_top = True
            time.sleep(1.0)
            w.on_top = False
        except Exception:
            pass
        # 4. heeft de slaappagina de app niet zelf geladen? Dan alsnog vanuit hier
        if was_leeg:
            for _ in range(20):
                if not VENSTER.get("leeg"):
                    break
                time.sleep(0.1)
            if VENSTER.get("leeg"):
                try:
                    w.load_url(VENSTER["url"] + "&wakker=1")
                except Exception:
                    LOG.exception("App opnieuw laden lukte niet")
        elif doel:
            try:
                w.evaluate_js("statusNu(); true")
            except Exception:
                pass
    finally:
        TOON_SLOT.release()


def zet_tv_scherm(aan):
    """Tv-stand aan: meteen volledig scherm. Uit: weer een gewoon (groot) venster."""
    w = VENSTER.get("w")
    if w is None:
        return
    try:
        if bool(VENSTER.get("vol")) != aan:
            w.toggle_fullscreen()
            VENSTER["vol"] = aan
    except Exception:
        LOG.exception("Volledig scherm voor de tv-stand lukte niet")


def echt_stoppen():
    """Via het menu bij het pictogram: de app helemaal afsluiten."""
    VENSTER["mag_dicht"] = True
    vak = SYSTEEMVAK.get("vak")
    if vak is not None:
        vak.stop()
    w = VENSTER.get("w")
    try:
        if w is not None:
            w.confirm_close = False
            w.destroy()
            time.sleep(5)
    except Exception:
        pass
    os._exit(0)


def zet_automatisch_starten(aan):
    """Bij het aanzetten van de computer op de achtergrond starten (alleen de echte .exe)."""
    if not (sys.platform.startswith("win") and getattr(sys, "frozen", False)):
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
            if aan:
                winreg.SetValueEx(k, "NieuwsVoorIedereen", 0, winreg.REG_SZ, f'"{sys.executable}" --achtergrond')
            else:
                try:
                    winreg.DeleteValue(k, "NieuwsVoorIedereen")
                except FileNotFoundError:
                    pass
    except Exception:
        LOG.exception("Automatisch starten instellen lukte niet")


def bij_sluiten():
    """Kruisje of Alt+F4: met meldingen op de achtergrond gaat het venster gewoon dicht en blijft de app
    rechtsonder klaarstaan. Anders: in de app vragen of het zeker is.
    Reageert het scherm niet (binnen 3 seconden), dan mag het venster gewoon dicht."""
    w = VENSTER.get("w")
    if w is None or VENSTER.get("mag_dicht"):
        return True
    if Verzoek.dienst is not None and Verzoek.dienst.inst.get("tv_modus"):
        # tv-stand: de app blijft altijd open (uitzetten kan bij Instellingen)
        threading.Thread(target=lambda: w.evaluate_js("tvNietSluiten(); true"), daemon=True).start()
        return False
    if Verzoek.dienst is not None and achtergrond_mogelijk(Verzoek.dienst):
        if not Verzoek.dienst.archief.meta("achtergrond_uitgelegd") and not VENSTER.get("leeg"):
            # de eerste keer: in de app met een tekening laten zien wat er gebeurt
            nu = time.time()
            if not (VENSTER.get("uitleg_gevraagd") and nu - VENSTER["uitleg_gevraagd"] > 3 and not VENSTER.get("uitleg_antwoord")):
                VENSTER["uitleg_gevraagd"], VENSTER["uitleg_antwoord"] = nu, False

                def uitleg():
                    try:
                        w.evaluate_js("achtergrondUitleg(); true")
                        VENSTER["uitleg_antwoord"] = True
                    except Exception:
                        LOG.exception("Uitleg tonen lukte niet")
                threading.Thread(target=uitleg, daemon=True).start()
                return False
        threading.Thread(target=naar_achtergrond, daemon=True).start()
        return False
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
            # het pictogram rechtsonder, met eigen meldingen
            taal_teksten = ACHTERGROND_TEKST.get(dienst.inst.get("taal", "nl"), ACHTERGROND_TEKST["nl"])
            vak = Systeemvak(taal_teksten[3], lambda: toon_venster(), echt_stoppen, lambda doel: toon_venster(doel))
            vak.menu_teksten = (taal_teksten[1], taal_teksten[2])
            if vak.start():
                SYSTEEMVAK["vak"] = vak
            tv = bool(dienst.inst.get("tv_modus"))
            verborgen = "--achtergrond" in sys.argv and SYSTEEMVAK.get("vak") is not None and not tv
            if tv:
                VENSTER["vol"] = True
            if verborgen:
                VENSTER["leeg"] = True
            VENSTER["titel"] = titel
            try:
                VENSTER["w"] = webview.create_window(titel, slaap_url() if verborgen else url, maximized=True, min_size=(1000, 680),
                                                     background_color="#1D4A87", text_select=True,
                                                     confirm_close=not eigen_vraag and not tv, hidden=verborgen, fullscreen=tv)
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


def _vraag_toon(d):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # nooit via een proxy naar onszelf
    req = urllib.request.Request(f"http://127.0.0.1:{int(d['poort'])}/api/toon", data=b"{}", method="POST",
                                 headers={"X-Token": str(d["token"]), "Content-Type": "application/json"})
    with opener.open(req, timeout=4) as r:
        return r.status == 200


def _proces_leeft(pid):
    if not sys.platform.startswith("win"):
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, int(pid))        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        ok = k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle(ctypes.c_void_p(h))
        return bool(ok) and code.value == 259               # STILL_ACTIVE
    except Exception:
        return True


ENKEL = {"mutex": None}


def _pak_slot():
    """Eén app tegelijk: een Windows-'mutex' met een vaste naam. Geeft False als een andere app hem al heeft."""
    if not sys.platform.startswith("win"):
        return True
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        h = k32.CreateMutexW(None, False, "Local\\NieuwsVoorIedereen-een-app")
        al = k32.GetLastError() == 183                       # ERROR_ALREADY_EXISTS
        ENKEL["mutex"] = h                                   # openhouden zolang de app draait
        return not al
    except Exception:
        return True


def al_open():
    """Draait de app al (bijvoorbeeld op de achtergrond)? Dan dat venster tonen en hier stoppen.
    Reageert de andere app niet, dan wordt die opgeruimd en start deze gewoon."""
    vrij = _pak_slot()
    pad = os.path.join(data_map(), "draait.json")
    try:
        with open(pad, encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception:
        d = None
    if vrij and not (d and d.get("pid") and int(d["pid"]) != os.getpid() and _proces_leeft(int(d["pid"]))):
        return False                                         # er draait niets anders
    for poging in range(5 if not vrij else 2):
        if d:
            try:
                if _vraag_toon(d):
                    return True
            except Exception:
                pass
        time.sleep(1.5)
        try:                                                 # misschien was de andere app net aan het opstarten
            with open(pad, encoding="utf-8") as fh:
                d = json.load(fh)
        except Exception:
            pass
    # de andere app reageert niet: die hangt. Opruimen, zodat deze het overneemt.
    if d and d.get("pid") and int(d["pid"]) != os.getpid():
        LOG.warning("Andere app (pid %s) reageerde niet; die wordt gestopt", d["pid"])
        try:
            subprocess.run(["taskkill", "/PID", str(int(d["pid"])), "/F"], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            pass
    return False


def _main():
    if "--alleen-server" not in sys.argv and al_open():
        LOG.info("De app draaide al; dat venster is getoond")
        return
    dienst = Dienst()
    Verzoek.dienst = dienst
    server = ThreadingHTTPServer(("127.0.0.1", 0), Verzoek)
    server.daemon_threads = True
    KLIK.update(poort=server.server_address[1], token=dienst.token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dienst.start_achtergrond()
    url = f"http://127.0.0.1:{server.server_address[1]}/?t={dienst.token}"
    VENSTER["url"] = url
    draait = os.path.join(data_map(), "draait.json")
    try:
        with open(draait, "w", encoding="utf-8") as fh:
            json.dump({"poort": server.server_address[1], "token": dienst.token, "pid": os.getpid()}, fh)
    except OSError:
        pass
    zet_automatisch_starten(bool(dienst.inst.get("achtergrond", True) and dienst.inst.get("opstarten", True)))
    if "--alleen-server" in sys.argv:  # handig om te testen
        print(url, flush=True)
        while True:
            time.sleep(3600)
    try:
        open_venster(url, dienst)
    finally:
        vak = SYSTEEMVAK.get("vak")
        if vak is not None:
            vak.stop()
        try:
            os.remove(draait)
        except OSError:
            pass
        dienst.voorlezer.stop()
        server.shutdown()
        dienst.archief.sluit()


if __name__ == "__main__":
    main()
