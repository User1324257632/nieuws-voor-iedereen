"""
Bouwt nieuws_app.py uit de losse bronbestanden in deze map.

    python bouw.py

Volgorde van het eindbestand:
  kop.py      - uitleg, imports en versienummer
  basis.py    - nieuwsbronnen, instellingen, feeds lezen, weer, archief, aanbevelingen, voorlezen (Windows-stem)
  pagina.html - het scherm; hierin worden ingevoegd:
                iconen.js, extra.js, extra.css, geluid.js (geluidjes), beweging.js/.css (animaties),
                welkom.js/.css (welkomstrondleiding), media.js/.css (radio, tv, voetbal),
                spellen.js/.css (schaken en dammen), schaakles.js (partij terugkijken en
                leren schaken) en logo.svg
  spraak.py   - natuurlijke stemmen en tekst uitspreekbaar maken
  logboek.py  - foutenlogboek, rapport en controle van de bronnen
  extra.py    - Teletekst, weerwaarschuwingen, meldingen, delen, updates
  media.py    - radiozenders, tv kijken en live voetbal
  land.py     - landen en talen
  woorden.py  - woordenlijsten voor het woordspel (ingepakt)
  staart.py   - de dienst (API), de kleine webserver en het venster
"""
import os
import re
import urllib.parse

MAP = os.path.dirname(os.path.abspath(__file__))


def lees(naam):
    with open(os.path.join(MAP, naam), encoding="utf-8") as fh:
        return fh.read()


html = lees("pagina.html")
for plek, bestand in (("__ICONEN__", "iconen.js"), ("__EXTRA_JS__", "extra.js"), ("__EXTRA_CSS__", "extra.css"),
                      ("__GELUID_JS__", "geluid.js"), ("__BEWEGING_JS__", "beweging.js"), ("__BEWEGING_CSS__", "beweging.css"),
                      ("__WELKOM_JS__", "welkom.js"), ("__WELKOM_CSS__", "welkom.css"),
                      ("__MEDIA_JS__", "media.js"), ("__MEDIA_CSS__", "media.css"),
                      ("__SPELLEN_JS__", "spellen.js"), ("__SPELLEN_CSS__", "spellen.css"),
                      ("__SCHAAKLES_JS__", "schaakles.js"), ("__PATIENCE_JS__", "patience.js"), ("__WOORDSPEL_JS__", "woordspel.js"), ("__RADAR_JS__", "radar.js"), ("__I18N_DATA__", "i18n_data.js"), ("__I18N_JS__", "i18n.js")):
    assert plek in html, plek
    html = html.replace(plek, lees(bestand))
logo = lees("logo.svg")
logo_inline = re.sub(r"<title>.*?</title>", "", logo).replace(' role="img" aria-label="Nieuws voor Iedereen"', "")
logo_inline = logo_inline.replace('<svg xmlns="http://www.w3.org/2000/svg"', '<svg class="logoicoon" aria-hidden="true"')
html = html.replace("__LOGO__", logo_inline).replace("__FAVICON__", "data:image/svg+xml," + urllib.parse.quote(logo))
assert "'''" not in html, "De pagina mag geen ''' bevatten"
pagina = ("\n# ==========================================================================\n"
          "# Het scherm (HTML, CSS en JavaScript)\n"
          "# ==========================================================================\n\n"
          "PAGINA = r'''" + html + "'''\n")
uit = (lees("kop.py") + "\n" + lees("basis.py") + pagina + lees("spraak.py") + lees("logboek.py")
       + lees("extra.py") + lees("media.py") + lees("land.py") + lees("woorden.py") + lees("systeemvak.py") + lees("staart.py"))
doel = os.path.join(MAP, "nieuws_app.py")
with open(doel, "w", encoding="utf-8") as fh:
    fh.write(uit)
print(f"Klaar: {doel} ({uit.count(chr(10))} regels)")
