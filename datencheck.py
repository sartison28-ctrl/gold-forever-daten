#!/usr/bin/env python3
"""Regel 14 (Alex 06.12. 21:00: „was angelegt wird, wird auf Funktion geprüft“): Gesundheits-Check aller Sammlungen.
Läuft stündlich in der Action nach dem Sammeln; schreibt daten/113/gesundheit.json. Der tägliche Wächter liest es ganz oben.
Geprüft: Stunden je Tag (Haus 113), frische Daten je Haus, Leiter, Varianten, Scans (Upload vom PC), Prognose, Kennzahlen,
Datendatei. stufe: ok | warnung | fehler."""
import csv, datetime as dt, glob, json, os
D = os.path.join("daten", "113")
jetzt = dt.datetime.now(dt.timezone.utc)

def alter_std(pfad):
    """Alter aus dem INHALT (Dateizeit taugt nicht: der Checkout in der Action setzt sie auf jetzt)."""
    try:
        if pfad.endswith(".csv"):
            with open(pfad, encoding="utf-8") as f:
                letzte = None
                for z in csv.reader(f):
                    if z and z[0][:2] == "20": letzte = z[0]
            t = dt.datetime.strptime(letzte[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
        elif pfad.endswith(".json"):
            x = json.load(open(pfad, encoding="utf-8")); s = x.get("stand") or x.get("zeit")
            t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")) if not isinstance(s, (int, float)) else dt.datetime.fromtimestamp(s, dt.timezone.utc)
            if t.tzinfo is None: t = t.replace(tzinfo=dt.timezone.utc)
        else:
            import re
            m = re.search(r'\["stand"\]=(\d+)', open(pfad, encoding="utf-8").read(400))
            t = dt.datetime.fromtimestamp(int(m.group(1)), dt.timezone.utc)
        return (jetzt - t).total_seconds() / 3600
    except Exception:
        return None

def stunden(datei):
    try:
        with open(datei, newline="", encoding="utf-8") as f:
            return sorted({z["zeit_utc"][11:13] for z in csv.DictReader(f)})
    except OSError: return []

P = []
def pruef(name, stufe, text): P.append({"name": name, "stufe": stufe, "text": text})
# 1) Stunden je Tag (gestern vollständig, heute bis jetzt)
for tag in ((jetzt - dt.timedelta(days=1)).date(), jetzt.date()):
    h = stunden(os.path.join(D, f"{tag}.csv"))
    soll = 24 if tag < jetzt.date() else max(1, jetzt.hour)
    fehlt = soll - len([x for x in h if int(x) < soll])
    pruef(f"Stunden {tag}", "ok" if fehlt <= 1 else ("warnung" if fehlt <= 3 else "fehler"), f"{len(h)} von {soll} Stunden" + (f", fehlen {fehlt}" if fehlt > 0 else ""))
# 2) Häuser frisch
for f in sorted(glob.glob(os.path.join("daten", "1*", f"{jetzt.date()}.csv"))) or []:
    pass
try:
    st = json.load(open(os.path.join("daten", "status.json"), encoding="utf-8"))
    aktiv = {str(h) for h in json.load(open("konfig.json", encoding="utf-8")).get("haeuser", [])}
    for hid, x in (st.get("haeuser") or {}).items():
        if hid not in aktiv: continue
        z = x.get("zeit"); a = None
        if z: a = (jetzt - dt.datetime.strptime(z, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
        pruef(f"Haus {hid}", "fehler" if x.get("fehler") else ("ok" if a is not None and a < 2 else "warnung"), (x.get("fehler") or f"letzter Lauf vor {a:.1f} Std." if a is not None else "unbekannt"))
except Exception as e:
    pruef("status.json", "fehler", str(e)[:120])
# 3) Dateien frisch
for name, pfad, max_std in (("Leiter", sorted(glob.glob(os.path.join(D, "leiter", "*.csv")))[-1:] , 3),
                            ("Varianten", sorted(glob.glob(os.path.join(D, "varianten", "20*.csv")))[-1:], 3),
                            ("Prognose", [os.path.join(D, "prognose.json")], 3), ("Kennzahlen", [os.path.join(D, "kennzahlen.json")], 3),
                            ("Datendatei", [os.path.join(D, "GoldForever_Daten.lua")], 3),
                            ("Vollscan-Upload (PC)", sorted(glob.glob(os.path.join(D, "scans", "voll_*.csv")))[-1:], 30)):
    a = alter_std(pfad[0]) if pfad else None
    pruef(name, "fehler" if a is None else ("ok" if a <= max_std else "warnung"), "fehlt" if a is None else f"zuletzt vor {a:.1f} Std. (Grenze {max_std})")
# 4) Wachhund des schlauen Systems (#154, Alex 06.12. 21:35 „wie stellen wir sicher, dass es ständig läuft?“)
try:
    sl = json.load(open(os.path.join(D, "schlau.json"), encoding="utf-8"))
    a = (jetzt.timestamp() - sl.get("stand", 0)) / 3600
    pruef("Schlaues System (lernen.py)", "ok" if a < 3 else "fehler", f"Stand vor {a:.1f} Std.")
    b = (jetzt.timestamp() - (sl.get("buch_bis") or 0)) / 3600
    pruef("Bilanz-Buch vom PC", ("warnung" if not sl.get("buch_bis") else ("ok" if b < 48 else ("warnung" if b < 96 else "fehler"))),
          f"letztes Geschäft vor {b:.0f} Std." if sl.get("buch_bis") else "noch nie angekommen (Addon ≥ 3.2.0 + Ausloggen/Reload + PC an)")
    alt_r = [r for r in sl.get("regeln", []) if r.get("alter", 0) >= 2 * 7]
    pruef("Regel-Prüfungen", "ok" if not alt_r else "warnung", "alle im Plan" if not alt_r else ", ".join(r["name"] for r in alt_r[:4]) + " – überfällig")
except Exception as e:
    pruef("Schlaues System (lernen.py)", "fehler", "schlau.json fehlt/kaputt: " + str(e)[:80])
try:
    rc = json.load(open(os.path.join(D, "regelcheck.json"), encoding="utf-8"))
    a = (jetzt.timestamp() - rc.get("stand", 0)) / 3600
    pruef("Regel-Prüfer (nachts)", "ok" if a < 30 else "fehler", f"zuletzt vor {a:.0f} Std.")
except Exception:
    pruef("Regel-Prüfer (nachts)", "warnung", "noch nie gelaufen")
try:
    fj = json.load(open(os.path.join(D, "fehler.json"), encoding="utf-8"))
    neu = [x for x in fj.get("fehler", []) if jetzt.timestamp() - x.get("t", 0) < 86400]
    pruef("Lua-Fehler im Spiel (24 Std.)", "ok" if not neu else "warnung", "keine" if not neu else f"{len(neu)}: " + neu[0]["m"][:90])
except Exception:
    pass
# 3.2.7 (#163, Regel 14): kommen die neuen Spieldaten an? (Vorschläge, Bestand, Angebote, Sniper, Vermögen) – Schnappschuss-Zeit im Zustand
for datei, name in [("eigen_vorschl", "Vorschläge"), ("eigen_bestand", "Bestand"), ("eigen_angebote", "eigene Angebote"),
                    ("eigen_sniperlog", "Sniper-Protokoll"), ("eigen_vermoegen", "Vermögen-Verlauf")]:
    pf = os.path.join("zustand", datei + ".json")
    try:
        d = json.load(open(pf, encoding="utf-8"))
        tz = max((x.get("t") or 0) for x in d) if d else 0
    except (OSError, ValueError):
        tz = 0
    a = (jetzt.timestamp() - tz) / 3600 if tz else None
    pruef(f"{name} vom PC", "warnung" if a is None or a >= 48 else "ok",
          "noch nie angekommen (Addon ≥ 3.2.7 + Ausloggen/Reload + PC an)" if a is None else f"zuletzt vor {a:.0f} Std.")
ges = "fehler" if any(p["stufe"] == "fehler" for p in P) else ("warnung" if any(p["stufe"] == "warnung" for p in P) else "ok")
json.dump({"stand": jetzt.strftime("%Y-%m-%dT%H:%MZ"), "gesamt": ges, "pruefungen": P}, open(os.path.join(D, "gesundheit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"Datencheck {ges}: " + " · ".join(f"{p['name']} {p['stufe']}" for p in P if p["stufe"] != "ok") if ges != "ok" else "Datencheck ok")
# Handy-Meldung bei Fehler (höchstens alle 12 Std.; Thema nur aus dem Secret, nie im Repo)
topic = os.environ.get("NTFY_TOPIC", "").strip()
if ges == "fehler" and topic:
    zp = os.path.join("zustand", "alarm.json")
    z = json.load(open(zp, encoding="utf-8")) if os.path.exists(zp) else {}
    if jetzt.timestamp() - z.get("t", 0) > 12 * 3600:
        import urllib.request
        text = "\n".join(p["name"] + ": " + p["text"] for p in P if p["stufe"] == "fehler")[:900]
        try:
            urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + topic, data=text.encode("utf-8"), method="POST",
                headers={"Title": "Gold Forever: schlaues System stockt".encode("utf-8"), "Tags": "warning", "Priority": "high"}), timeout=20).read()
            os.makedirs("zustand", exist_ok=True); json.dump({"t": int(jetzt.timestamp())}, open(zp, "w", encoding="utf-8"))
        except Exception as e:
            print("Alarm nicht gesendet:", e)
