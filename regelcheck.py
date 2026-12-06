#!/usr/bin/env python3
"""Regel-Prüfer des schlauen Systems (#154, Alex 06.12. 21:47 „ja“: „das Hirn soll ohne Claude laufen“). Einmal am Tag in der Action
(nach 00 UTC, Sperre 20 Std.): rechnet die Regeln mit reinem Daten-Labor (ohne Spielstand) nach und trägt Datum + Ergebnis ins
Regel-Register daten/113/basis/regeln.json ein; zeigt das Labor eine deutlich bessere Einstellung, schreibt er einen Vorschlag
(erscheint im Spiel unter /gf lernen, Alex sagt /gf ja). Ändert NIE Addon-Code oder Regelwerte (Regel 11).
Regeln mit Spielstand-Labor (Fristen, Fokus …) prüft weiter der Wächter. Ergebnis-Texte: daten/113/regelcheck.json"""
import json, os, re, subprocess, sys, datetime as dt
D = os.path.join("daten", "113"); REG = os.path.join(D, "basis", "regeln.json"); OUT = os.path.join(D, "regelcheck.json")
jetzt = dt.datetime.now(dt.timezone.utc)
alt = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
if "--jetzt" not in sys.argv and alt.get("stand") and (jetzt.timestamp() - alt["stand"]) < 20 * 3600:
    print("Regel-Prüfer: heute schon gelaufen"); sys.exit(0)

def lauf(skript):
    try:
        return subprocess.run([sys.executable, os.path.join("labor", skript)], capture_output=True, text=True, timeout=1500).stdout
    except Exception as e:
        return f"FEHLER {e}"

def reset(txt):
    zeilen = re.findall(r"f = ([\d.]+):\s+(\d+) % verkauft", txt)
    if not zeilen: return None, None
    E = {float(f): int(p) / 100 * float(f) + (1 - int(p) / 100) for f, p in zeilen}
    best = max(E, key=E.get); jetzt_f = 2.0
    erg = "Erlös je Stück (Rest später zum VK): " + ", ".join(f"{f:g}× → {e:.2f}" for f, e in sorted(E.items()))
    vor = (f"Reset-Deckel {jetzt_f:g}× → {best:g}× VK ({E[best]/E[jetzt_f]*100-100:+.0f} % je Stück)"
           if jetzt_f in E and best != jetzt_f and E[best] >= E[jetzt_f] * 1.03 else "")
    return erg, vor

def vorwand(txt):
    # über ALLE Fälle vergleichen (nicht nur die angehobenen – eine strengere Schwelle hebt weniger Fälle an)
    m = re.findall(r"^\s*(\d)h\s*(≥\d+%)?\s+\d+\s+\d+%\s+[+-]?\d+%\s+(\d+)%\s+(\d+)%\s+(\d+)%\s+(\d+)%", txt, re.M)
    if not m: return None, None
    R = {f"{h}h {g or '–'}".strip(): (int(b24) - int(a24), int(b48) - int(a48)) for h, g, a24, b24, a48, b48 in m}
    jetzt_k = "2h ≥10%"; best = max(R, key=lambda k: (R[k][0] + R[k][1], R[k][0]))
    erg = "alle Fälle, Erlös B−A in Prozentpunkten (24/48 Std.): " + ", ".join(f"{k} {v[0]:+d}/{v[1]:+d}" for k, v in R.items())
    vor = (f"vor die Wand: {jetzt_k} → {best}" if jetzt_k in R and best != jetzt_k and sum(R[best]) >= sum(R[jetzt_k]) + 2 and R[best][0] >= 0 else "")
    return erg, vor

def einzel(txt):
    m = re.search(r"Median ([+-][\d.]+) %.*\n.*Median ([+-][\d.]+) %", txt)
    return (f"Markt nach Einzel-Unterbieter {m.group(1)} % gegen {m.group(2)} % ohne" if m else None), ""

PRUEF = {"reset_deckel": ("reset_halt.py", reset), "vor_wand": ("vor_wand.py", vorwand), "unterboten_einzel": ("einzel_unterbieter.py", einzel)}
d = json.load(open(REG, encoding="utf-8"))
texte = {}
for r in d["regeln"]:
    if r["id"] not in PRUEF: continue
    skript, fn = PRUEF[r["id"]]
    txt = lauf(skript); texte[r["id"]] = txt[-3000:]
    erg, vor = fn(txt)
    if erg is None:
        r["pruefer"] = f"{jetzt:%Y-%m-%d}: Labor lieferte kein Ergebnis"; continue
    r["geprueft"] = f"{jetzt:%Y-%m-%d}"; r["ergebnis"] = f"Regel-Prüfer {jetzt:%d.%m.}: {erg}"
    if vor and not r.get("ja"): r["vorschlag"] = vor
json.dump(d, open(REG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"stand": int(jetzt.timestamp()), "texte": texte}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("Regel-Prüfer:", ", ".join(f"{k} geprüft" for k in texte))
