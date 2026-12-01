#!/usr/bin/env python3
"""Gold Forever – stündliche Auktionshaus-Sammlung (Blizzard Game Data API, WoW: Forever).

Ablauf: OAuth-Token holen -> Ruleset + Häuser finden -> Auktionen je Haus holen ->
je Item kompakt zusammenfassen -> Verkäufe aus dem Vergleich zur Vorstunde schätzen.

Nur Python-Standardbibliothek. Zugangsdaten kommen aus den Umgebungsvariablen
BLIZZARD_CLIENT_ID / BLIZZARD_CLIENT_SECRET (GitHub-Secrets).

Ausgaben (siehe README.md):
  daten/haeuser.json                 Ruleset- und Haus-Übersicht (Entdeckung)
  daten/status.json                  letzter Lauf je Haus
  daten/<haus>/aktuell.csv           neueste Stunde
  daten/<haus>/<JJJJ-MM-TT>.csv      alle Stunden eines Tages (UTC)
  zustand/<haus>.json.gz             Auktionsliste der Vorstunde (nicht im Git, Actions-Cache)
"""
import base64
import csv
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime

BASIS = os.path.dirname(os.path.abspath(__file__))
KONFIG = json.load(open(os.path.join(BASIS, "konfig.json"), encoding="utf-8"))
DATEN = os.path.join(BASIS, "daten")
ZUSTAND = os.path.join(BASIS, "zustand")

REGION = KONFIG.get("region", "eu")
NAMESPACE = KONFIG.get("namespace", f"dynamic-forever-{REGION}")
API = f"https://{REGION}.api.blizzard.com"

SPALTEN = [
    "zeit_utc", "item_id", "stueck", "auktionen", "stueck_ohne_sofortkauf",
    "min", "p10", "p25", "median", "stueck_bis_5pct",
    "weg_lang", "weg_mittel", "weg_kurz", "teilverkauf", "verkauf_schaetzung", "neu_stueck",
    "umgestellt", "verkauf_preis_median", "verkauf_preis_min", "verkauf_umsatz",
    "zurueckgezogen",
    # ab 29.11.2026: Gebote (Gebots-Snipes) und Varianten (Ausrüstung mit Zufallswerten)
    "gebot_min", "gebot_kurz_stueck", "gebot_kurz_min", "varianten",
]
GESPEICHERT_TIME_LEFT = {"SHORT": "S", "MEDIUM": "M", "LONG": "L", "VERY_LONG": "V"}


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- HTTP

def http(url, daten=None, kopf=None, versuche=4):
    kopf = dict(kopf or {})
    kopf.setdefault("Accept-Encoding", "gzip")
    kopf.setdefault("User-Agent", "gold-forever-daten/1.0")
    for n in range(versuche):
        try:
            req = urllib.request.Request(url, data=daten, headers=kopf)
            with urllib.request.urlopen(req, timeout=120) as r:
                roh = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    roh = gzip.decompress(roh)
                return r.status, dict(r.headers), roh
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < versuche - 1:
                time.sleep(5 * (n + 1))
                continue
            return e.code, dict(e.headers or {}), e.read() or b""
        except (urllib.error.URLError, TimeoutError) as e:
            if n < versuche - 1:
                time.sleep(5 * (n + 1))
                continue
            raise RuntimeError(f"Netzwerkfehler {url}: {e}")


def token_holen():
    cid = os.environ.get("BLIZZARD_CLIENT_ID", "").strip()
    sec = os.environ.get("BLIZZARD_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        sys.exit("FEHLER: BLIZZARD_CLIENT_ID / BLIZZARD_CLIENT_SECRET fehlen (Repo-Secrets prüfen).")
    auth = base64.b64encode(f"{cid}:{sec}".encode()).decode()
    status, _, roh = http(
        "https://oauth.battle.net/token",
        daten=b"grant_type=client_credentials",
        kopf={"Authorization": f"Basic {auth}", "Content-Type": "application/x-www-form-urlencoded"},
    )
    if status != 200:
        sys.exit(f"FEHLER: Token-Abruf HTTP {status}: {roh[:300]!r} (Client-ID/Secret prüfen)")
    return json.loads(roh)["access_token"]


class Api:
    def __init__(self, token):
        self.token = token

    def get(self, pfad, namespace=NAMESPACE, erlaubt_404=False):
        q = urllib.parse.urlencode({"namespace": namespace, "locale": KONFIG.get("locale", "de_DE")})
        url = f"{API}{pfad}?{q}"
        status, kopf, roh = http(url, kopf={"Authorization": f"Bearer {self.token}"})
        if status == 404 and erlaubt_404:
            return None, kopf
        if status != 200:
            raise RuntimeError(f"HTTP {status} für {pfad}: {roh[:200]!r}")
        return json.loads(roh), kopf


def name_text(n):
    if isinstance(n, dict):
        return n.get("de_DE") or n.get("en_GB") or n.get("en_US") or next(iter(n.values()), "")
    return n or ""


# ---------------------------------------------------------------- Entdeckung

def ruleset_waehlen(api):
    idx, _ = api.get("/data/wow/ruleset/index")
    rulesets = []
    for r in idx.get("rulesets", idx.get("ruleset", [])) or []:
        rulesets.append({"id": r.get("id"), "name": name_text(r.get("name"))})
    gewuenscht = KONFIG.get("ruleset", "auto")
    if gewuenscht != "auto":
        return int(gewuenscht), rulesets
    for r in rulesets:  # PvP, aber nicht Rollenspiel-PvP
        n = r["name"].lower()
        if "pvp" in n.replace(" ", "") and "rolle" not in n and "role" not in n:
            return r["id"], rulesets
    return 1, rulesets


def haeuser_waehlen(api, ruleset):
    idx, _ = api.get(f"/data/wow/ruleset/{ruleset}/auctions/")  # Schrägstrich ist Pflicht
    alle = [{"id": h.get("id"), "name": name_text(h.get("name")), "key": h.get("key")}
            for h in idx.get("auctions", [])]
    wahl = KONFIG.get("haeuser", "Horde")
    if isinstance(wahl, list):
        gewaehlt = [h for h in alle if h["id"] in wahl]
    else:
        gewaehlt = [h for h in alle if wahl.lower() in h["name"].lower()]
    return alle, gewaehlt


# ---------------------------------------------------------------- Abruf

def auktionen_holen(api, ruleset, haus_id):
    """Liefert (liste, last_modified, rohstoff_items, item_felder).
    Eintrag: (id, item, menge, stueckpreis|None, time_left, gebot_je_stueck|None, variante).
    variante = Zufallswerte der Ausrüstung (bonus_lists, z. B. „des Adlers“) als Text „b12721“ bzw. „b1-b2“, sonst "".
    (modifiers Typ 28 = Stufe beim Fund und context unterscheiden sich je Fund und zählen nicht als Variante.)"""
    daten, kopf = api.get(f"/data/wow/ruleset/{ruleset}/auctions/{haus_id}")
    lm = kopf.get("Last-Modified") or kopf.get("last-modified") or ""
    liste = []
    felder = {"anzahl": 0, "item": {}, "auktion": {}, "beispiele": [], "stufen": {}}
    for a in daten.get("auctions") or []:
        menge = int(a.get("quantity") or 1)
        if a.get("unit_price") is not None:
            preis = int(a["unit_price"])
        elif a.get("buyout"):
            preis = int(a["buyout"]) // max(menge, 1)
        else:
            preis = None  # nur Gebot
        gebot = int(a["bid"]) // max(menge, 1) if a.get("bid") else None
        it = a.get("item") or {}
        extra = {k: v for k, v in it.items() if k != "id"}
        bl = it.get("bonus_lists") or []
        variante = "-".join(f"b{b}" for b in sorted(bl)) if bl else ""
        # Bestandsaufnahme: welche Felder liefert die API (für Ausrüstung/Engine B)?
        felder["anzahl"] += 1
        for k in it:
            felder["item"][k] = felder["item"].get(k, 0) + 1
        for k in a:
            felder["auktion"][k] = felder["auktion"].get(k, 0) + 1
        for m in it.get("modifiers") or []:
            if m.get("type") == 28:
                felder["stufen"][a["id"]] = m.get("value")
        if extra and len(felder["beispiele"]) < 10:
            felder["beispiele"].append(a)
        liste.append((a["id"], it["id"], menge, preis, a.get("time_left", ""), gebot, variante))
    com = daten.get("commodities")
    if isinstance(com, list):
        com_liste = com
    elif com:  # Verweis -> eigener Abruf
        cd, _ = api.get(f"/data/wow/ruleset/{ruleset}/auctions/{haus_id}/commodities", erlaubt_404=True)
        com_liste = (cd or {}).get("auctions") or []
    else:
        com_liste = []
    rohstoffe = set()
    for a in com_liste:
        rohstoffe.add(a["item"]["id"])
        liste.append((a["id"], a["item"]["id"], int(a.get("quantity") or 1),
                      int(a["unit_price"]), a.get("time_left", ""), None, ""))
    return liste, lm, rohstoffe, felder


# ---------------------------------------------------------------- Auswertung

def gewichtetes_perzentil(paare, p):
    """paare: sortierte Liste (preis, menge). Mengengewichtet."""
    gesamt = sum(m for _, m in paare)
    ziel = gesamt * p
    lauf = 0
    for preis, m in paare:
        lauf += m
        if lauf >= ziel:
            return preis
    return paare[-1][0]


def zusammenfassen(liste, vorher, zeit, luecke, rohstoffe=None, verkauf_aus=None):
    """vorher: {auktion_id: (item, menge, time_left[, stueckpreis])} der Vorstunde.
    verkauf_aus: optionales dict, bekommt {item: [[stueckpreis, menge], ...]} der geschätzten Verkäufe (für die Leiter)."""
    items = {}
    for a in liste:
        aid, item, menge, preis, tl = a[:5]
        gebot = a[5] if len(a) > 5 else None
        variante = a[6] if len(a) > 6 else ""
        e = items.setdefault(item, {"stueck": 0, "auktionen": 0, "ohne": 0, "preise": [],
                                    "gebot_min": None, "gk_stueck": 0, "gk_min": None, "var": set()})
        e["stueck"] += menge
        e["auktionen"] += 1
        e["var"].add(variante)
        if preis is None:
            e["ohne"] += menge
        else:
            e["preise"].append((preis, menge))
        if gebot is not None:
            if e["gebot_min"] is None or gebot < e["gebot_min"]:
                e["gebot_min"] = gebot
            if preis is None and tl in ("SHORT", "MEDIUM"):  # reine Gebots-Auktion, endet bald
                e["gk_stueck"] += menge
                if e["gk_min"] is None or gebot < e["gk_min"]:
                    e["gk_min"] = gebot

    # Verkaufsschätzung aus dem Vergleich mit der Vorstunde
    # Zurückgezogen + neu eingestellt (Unterbieten) darf nicht als Verkauf zählen:
    # Verschwundene Auktion und neue Auktion desselben Items mit gleicher Stückzahl
    # gelten als Paar "umgestellt" (zuerst gegen LONG, dann MEDIUM, dann SHORT).
    weg = {}
    neu = {}
    verkpreise = {}  # item -> [[stueckpreis, menge], ...] der geschätzten Verkäufe
    if vorher is not None and not luecke:
        jetzt_ids = {a[0]: a for a in liste}
        # Käufer bekommen bei Rohstoffen (Commodities) immer zuerst die billigsten Stücke:
        # Verschwindet eine Auktion, während eine billigere aus der Vorstunde noch steht, war es kein Verkauf,
        # sondern ein Zurückziehen (z. B. Händler stellt mit anderer Stapelgröße neu ein).
        billigst_geblieben = {}  # item -> günstigster Stückpreis einer Auktion, die beide Stunden da ist
        for aid, v in vorher.items():
            if aid in jetzt_ids and len(v) > 3 and v[3] is not None and v[0] in (rohstoffe or ()):
                b = billigst_geblieben.get(v[0])
                if b is None or v[3] < b:
                    billigst_geblieben[v[0]] = v[3]
        verschwunden = {}  # item -> {menge: {"L": n, "M": n, "S": n}}
        for aid, v in vorher.items():
            item, menge, tl = v[0], v[1], v[2]
            vpreis = v[3] if len(v) > 3 else None
            akt = jetzt_ids.get(aid)
            w = weg.setdefault(item, {"L": 0, "M": 0, "S": 0, "T": 0, "U": 0, "Z": 0})
            if akt is None and tl not in ("S", "M") and vpreis is not None \
                    and billigst_geblieben.get(item) is not None and vpreis > billigst_geblieben[item]:
                w["Z"] += menge  # teurer als ein gebliebenes Angebot -> zurückgezogen, nicht verkauft
                continue
            if akt is None:
                klasse = "S" if tl == "S" else ("M" if tl == "M" else "L")
                w[klasse] += menge
                k = verschwunden.setdefault(item, {}).setdefault(menge, {"L": 0, "M": 0, "S": 0})
                k[klasse] += 1
                if klasse == "L" and vpreis is not None:  # Preis der (wahrscheinlich) verkauften Auktion
                    verkpreise.setdefault(item, []).append([vpreis, menge])
            elif akt[2] < menge:  # Teilverkauf (Rohstoffe)
                w["T"] += menge - akt[2]
                if vpreis is not None:
                    verkpreise.setdefault(item, []).append([vpreis, menge - akt[2]])
        for a in liste:
            aid, item, menge = a[:3]
            if aid not in vorher:
                neu[item] = neu.get(item, 0) + menge
                k = verschwunden.get(item, {}).get(menge)
                if k:
                    for klasse in ("L", "M", "S"):
                        if k[klasse]:
                            k[klasse] -= 1
                            w = weg[item]
                            w[klasse] -= menge
                            w["U"] += menge
                            if klasse == "L":  # umgestellt statt verkauft: einen Preis-Eintrag gleicher Menge entfernen
                                vp = verkpreise.get(item, [])
                                for j, (pr, mg) in enumerate(vp):
                                    if mg == menge:
                                        vp.pop(j)
                                        break
                            break

    # Filter „zurückgezogen“ geht nur, wenn die Vorstunde schon Preise hat (Zustand ab 17.11.2026)
    mit_preis = vorher is not None and any(len(v) > 3 for v in vorher.values())
    zeilen = []
    for item in sorted(set(items) | set(weg)):
        e = items.get(item, {"stueck": 0, "auktionen": 0, "ohne": 0, "preise": [],
                             "gebot_min": None, "gk_stueck": 0, "gk_min": None, "var": set()})
        p = sorted(e["preise"])
        w = weg.get(item, {"L": 0, "M": 0, "S": 0, "T": 0, "U": 0, "Z": 0})
        # MEDIUM (30 Min–2 Std) enthält auch Ablauf von 2-Std-Auktionen -> nicht mitzählen
        schaetz = w["L"] + w["T"] if (vorher is not None and not luecke) else ""
        if p:
            mn = p[0][0]
            bis5 = sum(m for pr, m in p if pr <= mn * 1.05)
            werte = [mn, gewichtetes_perzentil(p, .10), gewichtetes_perzentil(p, .25),
                     gewichtetes_perzentil(p, .50), bis5]
        else:
            werte = ["", "", "", "", 0]
        hat_vergleich = vorher is not None and not luecke
        vp = sorted(tuple(x) for x in verkpreise.get(item, []) if x[1] > 0)
        if hat_vergleich and vp:
            vk = [gewichtetes_perzentil(vp, .50), vp[0][0], sum(pr * mg for pr, mg in vp)]
        else:
            vk = ["", "", ""]
        zeilen.append([zeit, item, e["stueck"], e["auktionen"], e["ohne"], *werte,
                       w["L"] if hat_vergleich else "", w["M"] if hat_vergleich else "",
                       w["S"] if hat_vergleich else "", w["T"] if hat_vergleich else "",
                       schaetz, neu.get(item, 0) if hat_vergleich else "",
                       w["U"] if hat_vergleich else "", *vk, w.get("Z", 0) if (hat_vergleich and mit_preis) else "",
                       e["gebot_min"] if e["gebot_min"] is not None else "", e["gk_stueck"],
                       e["gk_min"] if e["gk_min"] is not None else "",
                       len(e["var"] - {""}) if e["var"] else 0])
    if verkauf_aus is not None and vorher is not None and not luecke:
        verkauf_aus.update(verkpreise)
    return zeilen


# ---------------------------------------------------------------- Orderbuch-Leiter (E4/L7, Alex 01.12.2026 14:21)

LEITER_SPALTEN = ["zeit_utc", "item_id", "stufen", "wand_preis", "wand_menge", "unter_wand", "bis10pct", "bis20pct",
                  "vk_bis5pct", "vk_5_15pct", "vk_15_30pct", "vk_ueber30pct"]


def leiter_auswahl(haus_id, min_vt=20):
    """Items mit >= min_vt geschätzten Verkäufen/Tag (kennzahlen.json); None = alle (ohne Kennzahlen, z. B. im Test)."""
    pfad = os.path.join(DATEN, str(haus_id), "kennzahlen.json")
    if not os.path.exists(pfad):
        return None
    try:
        it = json.load(open(pfad, encoding="utf-8")).get("items", {})
        return {int(k) for k, v in it.items() if (v.get("vt") or 0) >= min_vt}
    except Exception:
        return None


def leiter_zeilen(liste, verkpreise, vorher, zeit, auswahl=None):
    """Je Item: 10 günstigste Preisstufen (preis:menge), Wand, Tiefe bis +10/+20 %, und welche Preisstufen verkauft
    wurden (Abstand zum günstigsten Preis der Vorstunde). Ohne Vorstunde bleiben die Verkaufs-Spalten leer."""
    stufen = {}
    for a in liste:
        if a[3] is None or (auswahl is not None and a[1] not in auswahl):
            continue
        d = stufen.setdefault(a[1], {})
        d[a[3]] = d.get(a[3], 0) + a[2]
    vor_min = {}
    if vorher is not None:
        for v in vorher.values():
            if len(v) > 3 and v[3] is not None and (auswahl is None or v[0] in auswahl):
                if v[0] not in vor_min or v[3] < vor_min[v[0]]:
                    vor_min[v[0]] = v[3]
    zeilen = []
    for item in sorted(set(stufen) | set(verkpreise or {})):
        if auswahl is not None and item not in auswahl:
            continue
        lv = sorted(stufen.get(item, {}).items())
        mn = lv[0][0] if lv else None
        top = lv[:10]
        wp = wm = uw = ""
        if len(top) >= 3:
            mengen = sorted(m for _, m in top)
            med = mengen[len(mengen) // 2]
            k = max(range(len(top)), key=lambda j: top[j][1])
            if top[k][1] >= max(20, 3 * med) and k > 0:
                wp, wm, uw = top[k][0], top[k][1], sum(m for _, m in top[:k])
        b10 = sum(m for p, m in lv if mn and p <= mn * 1.10) if lv else 0
        b20 = sum(m for p, m in lv if mn and p <= mn * 1.20) if lv else 0
        vk = ["", "", "", ""]
        if verkpreise is not None and vorher is not None:
            ref = vor_min.get(item) or mn
            vk = [0, 0, 0, 0]
            for p, m in verkpreise.get(item, []):
                if not ref or m <= 0:
                    continue
                r = p / ref
                vk[0 if r <= 1.05 else 1 if r <= 1.15 else 2 if r <= 1.30 else 3] += m
        zeilen.append([zeit, item, " ".join(f"{p}:{m}" for p, m in top), wp, wm, uw, b10, b20, *vk])
    return zeilen


def leiter_schreiben(haus_id, zeilen, tag):
    ordner = os.path.join(DATEN, str(haus_id), "leiter")
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, f"{tag}.csv")
    neu = not os.path.exists(pfad)
    with open(pfad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if neu:
            w.writerow(LEITER_SPALTEN)
        w.writerows(zeilen)


# ---------------------------------------------------------------- Zustand / Dateien

def zustand_laden(haus_id):
    pfad = os.path.join(ZUSTAND, f"{haus_id}.json.gz")
    if not os.path.exists(pfad):
        return None
    with gzip.open(pfad, "rt", encoding="utf-8") as f:
        z = json.load(f)
    z["auktionen"] = {int(k): tuple(v) for k, v in z["auktionen"].items()}
    return z


def zustand_speichern(haus_id, liste, zeit, lm):
    os.makedirs(ZUSTAND, exist_ok=True)
    z = {"zeit": zeit, "last_modified": lm,
         "auktionen": {str(a[0]): [a[1], a[2], GESPEICHERT_TIME_LEFT.get(a[4], "?"), a[3]]
                       + ([a[5], a[6]] if len(a) > 6 and (a[5] is not None or a[6]) else [])
                       for a in liste}}
    with gzip.open(os.path.join(ZUSTAND, f"{haus_id}.json.gz"), "wt", encoding="utf-8") as f:
        json.dump(z, f, separators=(",", ":"))


def csv_schreiben(haus_id, zeilen, tag):
    ordner = os.path.join(DATEN, str(haus_id))
    os.makedirs(ordner, exist_ok=True)
    tagdatei = os.path.join(ordner, f"{tag}.csv")
    neu = not os.path.exists(tagdatei)
    if not neu:  # Spalten geändert -> bestehende Zeilen auffüllen
        with open(tagdatei, newline="", encoding="utf-8") as f:
            alt = list(csv.reader(f))
        if alt and alt[0] != SPALTEN:
            with open(tagdatei, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(SPALTEN)
                w.writerows(z + [""] * (len(SPALTEN) - len(z)) for z in alt[1:])
    with open(tagdatei, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if neu:
            w.writerow(SPALTEN)
        w.writerows(zeilen)
    with open(os.path.join(ordner, "aktuell.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(SPALTEN)
        w.writerows(zeilen)


VAR_SPALTEN = ["zeit_utc", "item_id", "variante", "stueck", "auktionen", "min", "zweit", "median",
               "stufe_min", "stufe_max", "weg_lang", "verkauf_preis_min"]


def varianten_zeilen(liste, vorher, zeit, luecke, stufen):
    """Ausrüstung je Item-ID + Zufallswerte (bonus_lists): Angebot, Preise, Fundstufen, wohl verkauft.
    stufen: {auktion_id: stufe} (modifiers Typ 28). Nur Auktionen mit Variante."""
    grp = {}
    for a in liste:
        if len(a) < 7 or not a[6] or a[3] is None:
            continue
        g = grp.setdefault((a[1], a[6]), {"st": 0, "n": 0, "p": [], "lv": [], "weg": 0, "wp": None})
        g["st"] += a[2]
        g["n"] += 1
        g["p"].append((a[3], a[2]))
        if a[0] in stufen:
            g["lv"].append(stufen[a[0]])
    if vorher is not None and not luecke:
        jetzt = {a[0] for a in liste}
        for aid, v in vorher.items():
            if aid in jetzt or len(v) < 6 or not v[5] or v[2] not in ("L", "V"):
                continue
            g = grp.setdefault((v[0], v[5]), {"st": 0, "n": 0, "p": [], "lv": [], "weg": 0, "wp": None})
            g["weg"] += v[1]
            if v[3] is not None and (g["wp"] is None or v[3] < g["wp"]):
                g["wp"] = v[3]
    zeilen = []
    for (item, var), g in sorted(grp.items()):
        p = sorted(g["p"])
        einzel = sorted(pr for pr, m in p for _ in range(min(m, 2)))  # zweitbilligstes Stück (Ausreißer-Suche)
        zeilen.append([zeit, item, var, g["st"], g["n"], p[0][0] if p else "",
                       einzel[1] if len(einzel) > 1 else "",
                       gewichtetes_perzentil(p, .5) if p else "",
                       min(g["lv"]) if g["lv"] else "", max(g["lv"]) if g["lv"] else "",
                       g["weg"] if (vorher is not None and not luecke) else "",
                       g["wp"] if g["wp"] is not None else ""])
    return zeilen


def varianten_schreiben(haus_id, zeilen, tag, tagesdatei=True):
    ordner = os.path.join(DATEN, str(haus_id), "varianten")
    os.makedirs(ordner, exist_ok=True)
    with open(os.path.join(ordner, "aktuell.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(VAR_SPALTEN)
        w.writerows(zeilen)
    if tagesdatei:
        pfad = os.path.join(ordner, f"{tag}.csv")
        neu = not os.path.exists(pfad)
        with open(pfad, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if neu:
                w.writerow(VAR_SPALTEN)
            w.writerows(zeilen)


def json_schreiben(pfad, obj):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- Hauptablauf

def main():
    jetzt = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    zeit = jetzt.strftime("%Y-%m-%dT%H:%MZ")
    tag = jetzt.strftime("%Y-%m-%d")
    api = Api(token_holen())

    ruleset, rulesets = ruleset_waehlen(api)
    alle, gewaehlt = haeuser_waehlen(api, ruleset)
    log(f"Ruleset {ruleset}; {len(alle)} Häuser, gewählt: {[h['id'] for h in gewaehlt]}")
    if not gewaehlt:
        sys.exit("FEHLER: kein Haus passt zu konfig.json 'haeuser'.")

    statuspfad = os.path.join(DATEN, "status.json")
    status = json.load(open(statuspfad, encoding="utf-8")) if os.path.exists(statuspfad) else {}
    status["letzter_lauf"] = zeit
    status["ruleset"] = ruleset
    status.setdefault("haeuser", {})
    uebersicht = {"stand": zeit, "namespace": NAMESPACE, "rulesets": rulesets,
                  "ruleset_gewaehlt": ruleset, "haeuser": []}
    fehler = 0

    for h in gewaehlt:
        hid = h["id"]
        try:
            liste, lm, rohstoffe, felder = auktionen_holen(api, ruleset, hid)
        except Exception as e:  # ein Haus darf die anderen nicht blockieren
            fehler += 1
            log(f"Haus {hid}: FEHLER {e}")
            status["haeuser"][str(hid)] = {**status["haeuser"].get(str(hid), {}), "fehler": str(e)[:200], "zeit": zeit}
            continue
        vorher = zustand_laden(hid)
        if vorher and lm and vorher.get("last_modified") == lm:
            log(f"Haus {hid}: Daten unverändert seit {lm} – übersprungen")
            status["haeuser"].setdefault(str(hid), {}).update({"zeit": zeit, "hinweis": "unverändert"})
            continue
        luecke = True
        if vorher:
            # Abstand der Blizzard-Datenstände (Last-Modified), sonst der Laufzeiten
            try:
                abstand = parsedate_to_datetime(lm) - parsedate_to_datetime(vorher["last_modified"])
            except (TypeError, ValueError, KeyError):
                alt = dt.datetime.strptime(vorher["zeit"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
                abstand = jetzt - alt
            luecke = abstand > dt.timedelta(minutes=KONFIG.get("max_abstand_min", 75))
            if luecke:
                log(f"Haus {hid}: Abstand zum Vorstand {abstand} – keine Verkaufsschätzung")
        verk = {}
        zeilen = zusammenfassen(liste, vorher["auktionen"] if vorher else None, zeit, luecke, rohstoffe, verkauf_aus=verk)
        csv_schreiben(hid, zeilen, tag)
        if hid in KONFIG.get("leiter_tag", [113]):
            try:  # Orderbuch-Leiter (E4) – Fehler stoppen die Sammlung nie
                lz = leiter_zeilen(liste, verk if (vorher and not luecke) else None,
                                   vorher["auktionen"] if (vorher and not luecke) else None, zeit, leiter_auswahl(hid))
                leiter_schreiben(hid, lz, tag)
            except Exception as e:
                log(f"Haus {hid}: Leiter-Fehler {e}")
        try:  # Ausrüstung je Variante; Tagesdatei nur fürs eigene Haus (Speicherplatz)
            vz = varianten_zeilen(liste, vorher["auktionen"] if vorher else None, zeit, luecke,
                                  felder.get("stufen", {}))
            varianten_schreiben(hid, vz, tag, tagesdatei=(hid in KONFIG.get("varianten_tag", [113])))
        except Exception as e:
            log(f"Haus {hid}: Varianten-Fehler {e}")
        zustand_speichern(hid, liste, zeit, lm)
        stueck = sum(a[2] for a in liste)
        verkauft = sum(z[14] for z in zeilen if z[14] != "")
        status["haeuser"][str(hid)] = {"name": h["name"], "zeit": zeit, "last_modified": lm,
                                      "auktionen": len(liste), "stueck": stueck,
                                      "items": len(zeilen), "verkauf_schaetzung": verkauft if not luecke else None}
        felder_kurz = {k: v for k, v in felder.items() if k != "stufen"}
        uebersicht["haeuser"].append({**h, "auktionen": len(liste), "items": len(zeilen), "stueck": stueck,
                                      "item_felder": felder_kurz})
        log(f"Haus {hid} ({h['name']}): {len(liste)} Auktionen, {len(zeilen)} Items, "
            f"Verkauf geschätzt {verkauft if not luecke else '– (erste Stunde/Lücke)'}")

    uebersicht["alle_haeuser"] = alle
    json_schreiben(os.path.join(DATEN, "haeuser.json"), uebersicht)
    json_schreiben(statuspfad, status)
    if fehler == len(gewaehlt):
        sys.exit("FEHLER: kein Haus abrufbar.")


if __name__ == "__main__":
    main()
