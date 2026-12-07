#!/usr/bin/env python3
"""Regel-Prüfer des schlauen Systems (#154/#160, Alex 06.12. 22:34 „alles was möglich ist“). Eigener Workflow (regelcheck.yml),
einmal am Tag – stört die stündliche Sammlung nicht. Rechnet JEDE Regel des Registers, deren Labor mit GitHub-Daten läuft
(Stunden-CSV + Bilanz-Buch und Vorschläge vom PC aus dem Actions-Zustand), und trägt Datum + Ergebnis ins Register
daten/113/basis/regeln.json ein. Automatische Vorschläge nur, wo ein Auswerter festgelegt ist (Reset, vor die Wand); alle anderen
Ergebnisse bewertet der Wächter (Claude) und schreibt Vorschläge nach Regel 17. Ändert NIE Addon-Code oder Regelwerte (Regel 11).
Volltexte: daten/113/regelcheck.json.  Aufruf: python3 regelcheck.py [--jetzt] [--nur id,id]"""
import json, os, re, subprocess, sys, datetime as dt, time
D = os.path.join("daten", "113"); REG = os.path.join(D, "basis", "regeln.json"); OUT = os.path.join(D, "regelcheck.json")
jetzt = dt.datetime.now(dt.timezone.utc)
alt = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
if "--jetzt" not in sys.argv and alt.get("stand") and (jetzt.timestamp() - alt["stand"]) < 20 * 3600:
    print("Regel-Prüfer: heute schon gelaufen"); sys.exit(0)
NUR = set(sys.argv[sys.argv.index("--nur") + 1].split(",")) if "--nur" in sys.argv else None
HAT_BUCH = os.path.exists(os.path.join("zustand", "eigen_buch.json"))
HAT_VOR = os.path.exists(os.path.join("zustand", "eigen_vorschl.json"))

def lauf(args, env=None, timeout=900):
    t = time.time()
    try:
        r = subprocess.run([sys.executable] + args, capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})})
        return r.returncode, r.stdout + (("\nFEHLER " + r.stderr[-500:]) if r.returncode else ""), time.time() - t
    except subprocess.TimeoutExpired:
        return 1, "Zeitlimit", time.time() - t

def reset(txt):
    zeilen = re.findall(r"f = ([\d.]+):\s+(\d+) % verkauft", txt)
    if not zeilen: return None, ""
    E = {float(f): int(p) / 100 * float(f) + (1 - int(p) / 100) for f, p in zeilen}
    best = max(E, key=E.get); jf = 2.0
    erg = "Erlös je Stück (Rest später zum VK): " + ", ".join(f"{f:g}× → {e:.2f}" for f, e in sorted(E.items()))
    return erg, (f"Reset-Deckel {jf:g}× → {best:g}× VK ({E[best]/E[jf]*100-100:+.0f} % je Stück)" if jf in E and best != jf and E[best] >= E[jf] * 1.03 else "")

def vorwand(txt):
    m = re.findall(r"^\s*(\d)h\s*(≥\d+%)?\s+\d+\s+\d+%\s+[+-]?\d+%\s+(\d+)%\s+(\d+)%\s+(\d+)%\s+(\d+)%", txt, re.M)
    if not m: return None, ""
    R = {f"{h}h {g or '–'}".strip(): (int(b24) - int(a24), int(b48) - int(a48)) for h, g, a24, b24, a48, b48 in m}
    jk = "2h ≥10%"; best = max(R, key=lambda k: (R[k][0] + R[k][1], R[k][0]))
    erg = "alle Fälle, Erlös B−A in Prozentpunkten (24/48 Std.): " + ", ".join(f"{k} {v[0]:+d}/{v[1]:+d}" for k, v in R.items())
    return erg, (f"vor die Wand: {jk} → {best}" if jk in R and best != jk and sum(R[best]) >= sum(R[jk]) + 2 and R[best][0] >= 0 else "")

def kurz(txt):
    z = [l.strip() for l in txt.splitlines() if l.strip() and not l.startswith("FEHLER")]
    return " · ".join(z[-3:])[:400] if z else None, ""

def raidf(txt):
    erg, _ = kurz(txt)
    m = re.search(r"EMPFEHLUNG: (.+)", txt)
    return erg, (m.group(1) if m else "")

def dip(txt):
    m = re.search(r"EMPFEHLUNG:?\s*(.+)", txt)
    return (("labor.py: " + m.group(1).strip()[:300]) if m else kurz(txt)[0]), ""

def dauer(txt):
    teil = txt.split("nur Kauf im Tief")[-1]
    z = {n: float(g) for n, g in re.findall(r"^(\S+)\s+(-?[\d.]+) %\s+\d+ %", teil, re.M)}
    if not z: return None, ""
    best = max(z, key=z.get); gf = z.get("GF-heute-abends")
    return (f"Kauf im Tief, Gewinn/Einsatz: GF heute (abends) {gf:+.1f} %" if gf is not None else "GF heute ?") + f" · bestes {best} {z[best]:+.1f} %", ""

# id -> (Labor-Argumente, Auswerter, braucht)
PRUEF = {
    "reset_deckel": (["labor/reset_halt.py"], reset, ""),
    "vor_wand": (["labor/vor_wand.py"], vorwand, ""),
    "unterboten_einzel": (["labor/einzel_unterbieter.py"], kurz, ""),
    "prog_frist": (["labor/prognose_ausstieg.py", "zustand", "--quelle", "prognose", "--stunden", "400"], kurz, "vor"),
    "prog_ausstieg": (["labor/prognose_ausstieg.py", "zustand", "--quelle", "prognose", "--stunden", "400"], kurz, "vor"),
    "prog_trend": (["labor/prognose_trend.py", "zustand"], kurz, "vor"),
    "verkauf_fristen": (["labor/kauf_ausstieg.py", "zustand"], kurz, "buch"),
    "verlust_bremse": (["labor/verlust_frist.py", "zustand"], kurz, "vor"),
    "mitnehmen": (["labor/mitnehmen.py", "zustand"], kurz, "buch"),
    "fokus": (["labor/fokus_ehrlich.py"], kurz, ""),
    "einzelstueck": (["labor/einzelstueck2.py"], kurz, ""),
    "raid_halten": (["labor/absatz_kreuz.py", "daten/113"], kurz, ""),
    "prog_kern_kal": (["labor/prognose_frist_kal.py"], kurz, ""),
    "deckel": (["labor/deckel_tiefe.py"], kurz, ""),
    "wand_unter_ziel": (["labor/wand_unter_ziel.py"], kurz, ""),
    "abbrechen": (["labor/abbrechen.py"], kurz, ""),
    "reihenfolge": (["labor/reihenfolge.py", "zustand"], kurz, "buch"),
    "sniper": (["labor/sniper_marge.py", "zustand"], kurz, ""),
    "dip": (["labor/labor.py", "daten/113", "--aus", "/tmp/labor_rc"], dip, ""),
    "kauf_regel": (["labor/walkforward.py", "daten/113"], kurz, ""),
    "dauer": (["labor/laufzeit_anzahlung.py", "daten/113"], dauer, ""),
    "deckel_menge": (["labor/deckel_chance.py"], kurz, ""),
    "raid_fenster": (["labor/raid_fenster.py", "daten/113"], raidf, ""),
    "kapital": (["labor/kapital.py", "zustand"], kurz, "buch"),
}
d = json.load(open(REG, encoding="utf-8"))
texte, dauer = alt.get("texte", {}), {}
for r in d["regeln"]:
    rid = r["id"]
    if rid not in PRUEF or (NUR and rid not in NUR): continue
    args, fn, braucht = PRUEF[rid]
    if (braucht == "buch" and not HAT_BUCH) or (braucht == "vor" and not (HAT_BUCH and HAT_VOR)):
        r["pruefer"] = f"{jetzt:%Y-%m-%d}: wartet auf Daten vom PC ({'Bilanz-Buch' if braucht == 'buch' else 'Vorschläge'})"; continue
    rc, txt, sek = lauf(args, env={"NUR_RAID": "1"} if rid == "raid_halten" else None)
    texte[rid] = txt[-4000:]; dauer[rid] = round(sek)
    erg, vor = fn(txt) if rc == 0 else (None, "")
    if not erg:
        r["pruefer"] = f"{jetzt:%Y-%m-%d}: Labor ohne Ergebnis ({txt[-150:].strip()})"; continue
    r["geprueft"] = f"{jetzt:%Y-%m-%d}"; r["ergebnis"] = f"Regel-Prüfer {jetzt:%d.%m.}: {erg}"; r.pop("pruefer", None)
    if vor and not r.get("ja"): r["vorschlag"] = vor
json.dump(d, open(REG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"stand": int(jetzt.timestamp()), "texte": texte, "dauer_sek": dauer}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("Regel-Prüfer:", len(dauer), "Regeln gerechnet,", sum(dauer.values()), "Sek.:", ", ".join(f"{k} {v}s" for k, v in dauer.items()))
