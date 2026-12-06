#!/usr/bin/env python3
"""Gold Forever – Handy-Meldung bei neuen Kaufchancen (LOGIK 2.88.9, 29.11.2026). Nur Standardbibliothek.

Läuft im stündlichen GitHub-Lauf nach kennzahlen.py. Prüft mit der Dip-Kauf-Regel des Addons (GF.dipPruefen, Werte aus
GoldForever_Lernen.lua regel.dip, Leitplanken wie GF.DIP_LEIT) die neueste Stunde und schickt NEUE Chancen per ntfy.sh
ans Handy. Kostet keine Claude-Tokens. Ohne Secret NTFY_TOPIC wird nichts gesendet (nur Ausgabe im Log).

Je Item höchstens eine Meldung in 12 Std. (Stand in daten/<haus>/melden.json). Nur Stapelware (keine Ausrüstung).
Preis = billigstes Angebot der Stunde (wie Labor/Addon). 2.90 W7 (ja Alex 30.11. 23:33): Menge wie das Addon 2.89 nach Gold
(25 %, bei bewährter Erholung bzw. Quote 50 %), höchstens 60 % vom Tagesabsatz und was nahe am billigsten Preis angeboten
wird (stueck_bis_5pct), nie weniger als die alte Probe-Menge. Das Gold kennt GitHub nicht: Richtwert GF_GOLD (Standard 40g,
= Gold aller Chars laut Wochenanalyse 30.11.). Zyklen mit derselben Quote (Lern-Datei regel.waechter.zyklusQuote) und Grenze
(max(kaufBis, Verkauf × 0,95 / 1,10)) wie das Addon, dazu die Tageshoch-Käufe (W1). Die Meldung bleibt ein Hinweis.
"""
import csv, json, os, re, statistics, sys, time, urllib.request

HAUS = os.environ.get("GF_HAUS", "113")
ORDNER = os.path.join("daten", HAUS)
DIP = dict(rabatt=15, tiefs=3, erh=80, flut=150, fall=3, rend=10, minGewinn=2000, minUmsatz=20, anteil=2.5, max=100, trendRef=-10)
LEIT = dict(rabatt=(8, 30), tiefs=(1, 6), erh=(50, 95), flut=(100, 300), fall=(2, 5), rend=(5, 25), minGewinn=(500, 5000),
            minUmsatz=(10, 200), anteil=(1, 10), max=(20, 400), trendRef=(-30, 0))
KEINE_STAPELWARE = ("Rüstung", "Waffe", "Rezept", "Behälter", "Schlüssel", "Köcher")
SPERRE = 12 * 3600
# Alex 29.11. 14:53: „nur Knaller … ab paar Gold Gewinn … am besten, wenn mehrere Vorschläge kommen“.
# Gemeldet wird nur, wenn alle Chancen der Stunde zusammen >= 3g bringen UND es mind. 2 sind (oder eine allein >= 2g),
# mindestens eine davon neu ist und die letzte Meldung >= 3 Std. her ist. Labor 22.–27.11.: etwa 2–3 Meldungen am Tag.
SUMME = int(float(os.environ.get("GF_MELDEN_GOLD", "3")) * 10000)
EINZEL = int(float(os.environ.get("GF_MELDEN_EINZEL", "2")) * 10000)
PAUSE = 3 * 3600
GOLD = int(float(os.environ.get("GF_GOLD", "40")) * 10000)


def zyklus_quote():
    pfad = os.path.join(ORDNER, "GoldForever_Lernen.lua")
    if os.path.exists(pfad):
        m = re.search(r"\bwaechter\s*=\s*\{[^}]*zyklusQuote\s*=\s*(\d+)", open(pfad, encoding="utf-8").read())
        if m:
            return int(m.group(1))
    return 40


def menge_gold(preis, vt, da, bewaehrt, alt):
    """2.89-Menge: Anteil vom Gold, höchstens 60 % Tagesabsatz und Angebot am Tiefpreis, mindestens die alte Probe-Menge."""
    n = int(GOLD * (50 if bewaehrt else 25) / 100 / max(1, preis))
    n = min(n, int(vt * 0.6)) if vt else n
    n = max(1, n, alt)
    if da and da < n:
        n = da
    return n


def regel():
    P = dict(DIP)
    pfad = os.path.join(ORDNER, "GoldForever_Lernen.lua")
    if os.path.exists(pfad):
        m = re.search(r"\bdip\s*=\s*\{([^}]*)\}", open(pfad, encoding="utf-8").read())
        if m:
            for k, v in re.findall(r"(\w+)\s*=\s*(-?[\d.]+)", m.group(1)):
                if k in P:
                    P[k] = max(LEIT[k][0], min(LEIT[k][1], float(v)))
    return P


def geld(c):
    c = int(round(c)); g, s, k = c // 10000, (c // 100) % 100, c % 100
    return (f"{g}g " if g else "") + (f"{s}s " if (s or g) else "") + f"{k}c"


def chancen():
    P = regel()
    kz = json.load(open(os.path.join(ORDNER, "kennzahlen.json"), encoding="utf-8"))
    stamm = json.load(open(os.path.join(ORDNER, "basis", "stamm.json"), encoding="utf-8"))
    out = []
    # #143 (Alex 06.12. 17:07 „ja natürlich, sonst bringt mir die ntfy-Meldung nichts“): dieselben Kandidaten wie das Addon.
    # Die alte Dip-Regel (GF.dipPruefen, 2.88) nutzt das Addon seit 2.93 nicht mehr für Kaufen – stattdessen das Kaufsignal des
    # Prognose-Kerns (prognose.json: kauf = Grenze, ziel, menge). Grenzen wie im Addon: ab 100 Verkäufen/Tag (#92), Preis jetzt
    # <= Grenze, Einsatz höchstens 30g, Gewinn je Karte >= 50s (sonst „unter 50s Gewinn“ ausgeblendet).
    PG = json.load(open(os.path.join(ORDNER, "prognose.json"), encoding="utf-8")).get("items", {})
    # Addon-Regeln, die ohne Spiel prüfbar sind (GF.kaufRegelGrund + Wächter-Blick): Mindestpreis 1s, je Stück >= 25c und
    # >= 15 %, kein fallender Preis (tr3 <= -15 % oder 3 Tage fallend), Wächter „geflutet“ / „fällt“
    try:
        WB = {str(b["id"]) for b in (json.load(open(os.path.join(ORDNER, "waechter.json"), encoding="utf-8")).get("blick") or [])
              if b.get("art") in ("flut", "faellt")}
    except Exception:
        WB = set()
    with open(os.path.join(ORDNER, "aktuell.csv"), encoding="utf-8") as f:
        for z in csv.DictReader(f):
            iid = z["item_id"]; g = PG.get(iid); s = stamm.get(iid)
            if not g or "kauf" not in g or not isinstance(s, dict) or s.get("k") in KEINE_STAPELWARE:
                continue
            if (g.get("vt") or 0) < 100:
                continue
            try:
                p = int(z["min"]); da = int(z["stueck_bis_5pct"] or 0)   # MINDESTPREIS-OK: billigstes Angebot JETZT, Menge aus stueck_bis_5pct
            except ValueError:
                continue
            kauf_bis, ziel = int(g["kauf"]), int(g["ziel"])
            if p < 100 or p > kauf_bis or ziel * 0.95 <= p or iid in WB:
                continue
            stk_gw = ziel * 0.95 - p
            if stk_gw < 25 or stk_gw < p * 0.15:
                continue
            e = kz["items"].get(iid) or {}
            if (e.get("tr3") or 0) <= -15 or (e.get("fall") or 0) >= 3:
                continue
            menge = int(g.get("menge") or 0)
            if da > 0:
                menge = min(menge, da)
            menge = min(menge, 300000 // p)          # höchstens 30g Einsatz
            gewinn = int((ziel * 0.95 - p) * menge)
            if menge <= 0 or gewinn < 5000:          # wie Addon: unter 50s Gewinn nicht zeigen
                continue
            out.append(dict(id=iid, name=s.get("n") or iid, p=p, kauf_bis=kauf_bis, ziel=ziel, n=menge, gewinn=gewinn,
                            rabatt=int((1 - p / ziel) * 100), prognose=True))
    # Zyklus-Käufe (Alex 29.11. 20:25: „wann kommen endlich mal Zyklus-Käufe“): liegt die aktuelle Stunde (deutsche Zeit) im
    # Kauffenster eines Wächter-Zyklus und der Preis ist bis „kaufBis“, zählt das auch als Chance. Verkauf im Verkaufsfenster.
    try:
        W = json.load(open(os.path.join(ORDNER, "waechter.json"), encoding="utf-8"))
        h = (time.gmtime().tm_hour + 1) % 24  # Europe/Berlin Winterzeit
        akt = {}
        with open(os.path.join(ORDNER, "aktuell.csv"), encoding="utf-8") as f:
            for z in csv.DictReader(f):
                akt[z["item_id"]] = z
        schon = {x["id"] for x in out}
        zq = zyklus_quote()
        for zy in W.get("zyklen") or []:
            iid = str(zy["id"]); kh = zy.get("kh") or [0, 0]
            if iid in schon or not (kh[0] <= h < kh[1]) or (zy.get("quote") or 0) < zq:
                continue
            z = akt.get(iid)
            if not z:
                continue
            try:
                p = int(z["min"]); da = int(z["stueck_bis_5pct"] or 0)   # MINDESTPREIS-OK: Kauf-Meldung: billigstes Angebot JETZT, Menge aus stueck_bis_5pct
            except ValueError:
                continue
            grenze = max(zy["kaufBis"], int(zy["verkauf"] * 0.95 / 1.10))
            if p > grenze or p < 100 or zy["verkauf"] * 0.95 < p * 1.10:
                continue
            vt = (kz["items"].get(iid) or {}).get("vt") or 0
            menge = menge_gold(grenze, max(vt, zy.get("menge") or 1), da, (zy.get("quote") or 0) >= 60, 1)
            gewinn = int((zy["verkauf"] * 0.95 - p) * menge)
            if gewinn < P["minGewinn"]:
                continue
            s_ = stamm.get(iid) or {}
            out.append(dict(id=iid, name=(s_.get("n") if isinstance(s_, dict) else None) or iid, p=p, kauf_bis=zy["kaufBis"], ziel=zy["verkauf"],
                            n=menge, gewinn=gewinn, rabatt=0, erh=zy.get("treffer"), dip=zy.get("tage"), zyklus=True,
                            vh=zy.get("vh")))
        # 2.90 W1: Massenware im Tageshoch (wie Addon: frischer Preis <= kaufBis, Ziel = Hoch, Menge nach Gold)
        schon = {x["id"] for x in out}
        for th in W.get("tageshoch") or []:
            iid = str(th["id"])
            z = akt.get(iid)
            if iid in schon or not z:
                continue
            try:
                p = int(z["min"]); da = int(z["stueck_bis_5pct"] or 0)   # MINDESTPREIS-OK: Kauf-Meldung: billigstes Angebot JETZT, Menge aus stueck_bis_5pct
            except ValueError:
                continue
            if p > th["kaufBis"] or p < 1 or th["hoch"] * 0.95 < p * 1.10:
                continue
            menge = menge_gold(th["kaufBis"], th.get("menge") or 0, da, (th.get("quote") or 0) >= 90, 1)
            gewinn = int((th["hoch"] * 0.95 - p) * menge)
            if gewinn < P["minGewinn"]:
                continue
            s_ = stamm.get(iid) or {}
            out.append(dict(id=iid, name=(s_.get("n") if isinstance(s_, dict) else None) or iid, p=p, kauf_bis=th["kaufBis"], ziel=th["hoch"],
                            n=menge, gewinn=gewinn, rabatt=0, erh=th.get("ok"), dip=th.get("faelle"), tageshoch=True, vh=th.get("hh")))
    except Exception as e:
        print("melden: Zyklen/Tageshoch nicht lesbar", e)
    out.sort(key=lambda x: -x["gewinn"])
    return out


def gk(c):
    """kurzer Betrag für die Handy-Meldung: ab 1g in Gold mit einer Stelle (5,5g), darunter Silber (45s)"""
    c = int(round(c))
    if abs(c) >= 10000:
        return f"{c / 10000:.1f}g".replace(".", ",")
    return f"{c // 100}s" if abs(c) >= 100 else f"{c}c"


def kurzname(n):
    """für die Top-Zeile: ohne „Schriftrolle:“-Vorsilbe, höchstens 2 Wörter"""
    n = str(n)
    if ":" in n:
        vor, nach = n.split(":", 1)
        n = nach.strip() or vor   # „Schriftrolle der Durchdringung: Großer Frost“ -> „Großer Frost“
    w = n.split()
    return " ".join(w[:2]) if len(" ".join(w[:2])) <= 22 else max(w, key=len)


def preis(c):
    """Preis ohne Null-Teile: 14s statt 14s 0c, 1g 2s statt 1g 2s 0c"""
    c = int(round(c)); g, s_, k = c // 10000, (c // 100) % 100, c % 100
    t = ([f"{g}g"] if g else []) + ([f"{s_}s"] if s_ else []) + ([f"{k}c"] if k or not (g or s_) else [])
    return " ".join(t)


GRUPPEN = (("dip", "📉 PROGNOSE – Preis kommt zurück"), ("zyklus", "🔁 ZYKLUS"), ("tageshoch", "☀ TAGESHOCH"))


def nachricht(liste, neu, max_items=8):
    """#85 (Alex 02.12. 20:44): übersichtlich – Titel, Top-Zeile, nach Quelle gruppiert, je Item 2 Zeilen"""
    summe = sum(x["gewinn"] for x in liste)
    titel = f"{len(liste)} Kaufchancen · +{gk(summe)}"
    zeilen = ["Top: " + " · ".join(f"{kurzname(x['name'])} +{gk(x['gewinn'])}" for x in liste[:3]), ""]
    zeigen = liste[:max_items]
    for k, kopf in GRUPPEN:
        g = [x for x in zeigen if (x.get("zyklus") and k == "zyklus") or (x.get("tageshoch") and k == "tageshoch")
             or (k == "dip" and not x.get("zyklus") and not x.get("tageshoch"))]
        if not g:
            continue
        zeilen.append(f"{kopf} ({len(g)})")
        for x in g:
            # #140 (Alex 06.12. 10:15): nur Item + möglicher Gewinn – Preise/Mengen sind beim Einloggen eh schon anders
            # #142 (Alex 06.12. 17:04): „mit wie viel g Einsatz“ – Einsatz = billigstes Angebot jetzt × Menge
            einsatz = int(x.get("p") or x.get("kauf_bis") or 0) * int(x.get("n") or 0)
            zeilen.append(f"• {'★ ' if x in neu else ''}{x['name']}  +{gk(x['gewinn'])} · Einsatz {gk(einsatz)}")
        zeilen.append("")
    rest = liste[max_items:]
    if rest:
        zeilen.append(f"+ {len(rest)} weitere (+{gk(sum(x['gewinn'] for x in rest))})")
    zeilen.append(("★ = neu · " if any(x in neu for x in zeigen) else "") + "ohne Gold-Limit gerechnet")
    zeilen.append("Im AH: Vollscan → Gold Forever › Kaufen")
    return titel, "\n".join(zeilen)


def senden(topic, titel, text):
    req = urllib.request.Request("https://ntfy.sh/" + topic, data=text.encode("utf-8"), method="POST",
                                 headers={"Title": titel.encode("utf-8"), "Tags": "moneybag", "Priority": "default"})
    urllib.request.urlopen(req, timeout=20).read()


def main():
    try:
        liste = chancen()
    except Exception as e:  # nie den Datenlauf stoppen
        print("melden: Fehler", e); return 0
    pfad = os.path.join(ORDNER, "melden.json")
    stand = json.load(open(pfad, encoding="utf-8")) if os.path.exists(pfad) else {}
    jetzt = int(time.time())
    items = {k: v for k, v in (stand.get("items") or {}).items() if jetzt - v < 2 * 86400}
    letzte = stand.get("letzte", 0)
    neu = [x for x in liste if jetzt - items.get(x["id"], 0) >= SPERRE]
    summe = sum(x["gewinn"] for x in liste)
    knaller = summe >= SUMME and (len(liste) >= 2 or (liste and liste[0]["gewinn"] >= EINZEL))
    print(f"melden: {len(liste)} Chancen, zusammen {geld(summe)}, neu {len(neu)}, Knaller {knaller}, letzte Meldung vor {(jetzt - letzte) // 60} Min.")
    for x in liste:
        print(f"  {x['name']}: {x['n']}× bis {geld(x['kauf_bis'])} (jetzt {geld(x['p'])}), Ziel {geld(x['ziel'])}, +{geld(x['gewinn'])}")
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if topic and knaller and neu and jetzt - letzte >= PAUSE:
        titel, text = nachricht(liste, neu)
        try:
            senden(topic, titel, text)
            for x in liste:
                items[x["id"]] = jetzt
            letzte = jetzt
        except Exception as e:
            print("melden: Senden ging nicht", e)
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump({"letzte": letzte, "items": items}, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
