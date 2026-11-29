#!/usr/bin/env python3
"""Gold Forever – Handy-Meldung bei neuen Kaufchancen (LOGIK 2.88.9, 29.11.2026). Nur Standardbibliothek.

Läuft im stündlichen GitHub-Lauf nach kennzahlen.py. Prüft mit der Dip-Kauf-Regel des Addons (GF.dipPruefen, Werte aus
GoldForever_Lernen.lua regel.dip, Leitplanken wie GF.DIP_LEIT) die neueste Stunde und schickt NEUE Chancen per ntfy.sh
ans Handy. Kostet keine Claude-Tokens. Ohne Secret NTFY_TOPIC wird nichts gesendet (nur Ausgabe im Log).

Je Item höchstens eine Meldung in 12 Std. (Stand in daten/<haus>/melden.json). Nur Stapelware (keine Ausrüstung).
Preis = billigstes Angebot der Stunde (wie Labor/Addon); Menge = 2,5 % Tagesabsatz, höchstens so viel, wie nahe am
billigsten Preis angeboten wird (stueck_bis_5pct). Gold-Budget kennt nur das Addon – die Meldung ist ein Hinweis,
entscheiden und kaufen tut das Addon am AH.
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
    with open(os.path.join(ORDNER, "aktuell.csv"), encoding="utf-8") as f:
        for z in csv.DictReader(f):
            iid = z["item_id"]; e = kz["items"].get(iid); s = stamm.get(iid)
            if not e or not isinstance(s, dict) or s.get("k") in KEINE_STAPELWARE:
                continue
            try:
                p = int(z["min"]); stk = int(z["stueck"] or 0); da = int(z["stueck_bis_5pct"] or 0)
            except ValueError:
                continue
            ms = [x for x in (e.get("m") or [])[:7] if x is not None]
            vp, vt = e.get("vp") or 0, e.get("vt") or 0
            if len(ms) < 2 or not vp or vt < P["minUmsatz"] or p < 100:
                continue
            m, m0 = statistics.median(ms), (e.get("m") or [None])[0]
            ref = vp
            if (e.get("tr3") or 0) <= P["trendRef"] and m0 and m0 < ref:
                ref = m0
            kauf_bis = int(ref * (100 - P["rabatt"]) / 100)
            dip, erh = e.get("dip") or 0, e.get("erh") or 0
            if p > kauf_bis or dip < P["tiefs"] or erh * 100 < dip * P["erh"]:
                continue
            sta = e.get("sta")
            if sta and stk * 100 >= sta * P["flut"]:
                continue
            if (e.get("fall") or 0) >= P["fall"]:
                continue
            ziel = min(ref, int(m * 1.15))
            stueck = int(ziel * 0.95) - p
            if stueck * 100 < p * P["rend"]:
                continue
            menge = max(1, min(int(P["max"]), int(vt * P["anteil"] / 100)))
            if da and da < menge:
                menge = da
            gewinn = stueck * menge
            if gewinn < P["minGewinn"]:
                continue
            out.append(dict(id=iid, name=s.get("n") or iid, p=p, kauf_bis=kauf_bis, ziel=ziel, n=menge, gewinn=gewinn,
                            rabatt=int((1 - p / ref) * 100), erh=erh, dip=dip))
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
        for zy in W.get("zyklen") or []:
            iid = str(zy["id"]); kh = zy.get("kh") or [0, 0]
            if iid in schon or not (kh[0] <= h < kh[1]) or (zy.get("quote") or 0) < 70:
                continue
            z = akt.get(iid)
            if not z:
                continue
            try:
                p = int(z["min"]); da = int(z["stueck_bis_5pct"] or 0)
            except ValueError:
                continue
            if p > zy["kaufBis"] or p < 100:
                continue
            menge = max(1, min(int(zy.get("menge") or 1), da or 1))
            gewinn = int((zy["verkauf"] * 0.95 - p) * menge)
            if gewinn < P["minGewinn"]:
                continue
            s_ = stamm.get(iid) or {}
            out.append(dict(id=iid, name=(s_.get("n") if isinstance(s_, dict) else None) or iid, p=p, kauf_bis=zy["kaufBis"], ziel=zy["verkauf"],
                            n=menge, gewinn=gewinn, rabatt=0, erh=zy.get("treffer"), dip=zy.get("tage"), zyklus=True,
                            vh=zy.get("vh")))
    except Exception as e:
        print("melden: Zyklen nicht lesbar", e)
    out.sort(key=lambda x: -x["gewinn"])
    return out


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
        zeilen = [f"{'★ ' if x in neu else ''}{'Zyklus · ' if x.get('zyklus') else ''}{x['name']}: {x['n']}× bis {geld(x['kauf_bis'])} → {geld(x['ziel'])}"
                  f"{(' (Verkauf ' + str(x['vh'][0]) + '–' + str(x['vh'][1]) + ' Uhr)') if x.get('vh') else ''} (+{geld(x['gewinn'])})" for x in liste[:8]]
        if len(liste) > 8:
            zeilen.append(f"… und {len(liste) - 8} weitere")
        try:
            senden(topic, f"Gold Forever: {len(liste)} Kaufchancen, zusammen +{geld(summe)}",
                   "\n".join(zeilen) + "\nSchätzung ohne Gold-Limit. Im AH: Vollscan, dann Gold Forever › Kaufen.")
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
