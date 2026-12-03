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

import base64
import ctypes
import hashlib
import html as htmlmod
import json
import math
import os
import random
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
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_NAAM = "Nieuws voor Iedereen"
VERSIE = "10.12"

