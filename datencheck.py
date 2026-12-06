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
ges = "fehler" if any(p["stufe"] == "fehler" for p in P) else ("warnung" if any(p["stufe"] == "warnung" for p in P) else "ok")
json.dump({"stand": jetzt.strftime("%Y-%m-%dT%H:%MZ"), "gesamt": ges, "pruefungen": P}, open(os.path.join(D, "gesundheit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"Datencheck {ges}: " + " · ".join(f"{p['name']} {p['stufe']}" for p in P if p["stufe"] != "ok") if ges != "ok" else "Datencheck ok")
