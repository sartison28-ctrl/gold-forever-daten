"""#160 Regel „reihenfolge“ (Feueröl: die 24-Std.-Verkaufsfrist griff VOR dem Halten bis zum Ziel). Im Verkaufsplan gewinnt die
erste passende Regel. Frage je Quelle (echte Käufe aus dem Bilanz-Buch, echter EK und Ziel): Was bringt mehr –
  F: Frist zuerst   = nach 24 Std. zum üblichen Preis raus (wenn das Ziel bis dahin nicht kam)
  H: Halten zuerst  = bis 72 Std. auf das Ziel warten, dann zum üblichen Preis (wie Prognose #144)
Gewinn nach Gebühr je Fall in % vom EK (gedeckelt ±100 %) und in Gold; Walk-Forward: Wahl je Quelle auf den älteren Käufen,
Prüfung auf den neueren.  Aufruf: python3 labor/reihenfolge.py <SV | zustand>"""
import json, os, subprocess, sys, tempfile, datetime as dt, statistics as st
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
ns = {"__file__": os.path.join(os.path.dirname(__file__), "prognose_ausstieg.py")}
exec(open(ns["__file__"], encoding="utf-8").read().split("ap = argparse")[0], ns); lauf = ns["lauf"]
LUA = r'''dofile(arg[1]); io.write("[") local k=0
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if x.art=="kauf" and x.id and (x.n or 0)>0 then k=k+1
io.write((k>1 and "," or "")..string.format('{"t":%d,"id":%d,"n":%d,"b":%d,"z":%d,"r":"%s"}',x.t,x.id,x.n,x.betrag or 0,x.ziel or 0,tostring(x.r or (x.v and "vorschlag") or "eigen"))) end end io.write("]")'''
if sys.argv[1] in ("zustand", "github") or os.path.isdir(sys.argv[1]):
    K = [{"t": x["t"], "id": x["id"], "n": x["n"], "b": x["betrag"], "z": x.get("ziel") or 0, "r": x.get("r") or "handkauf"}
         for x in E.zustand_sv(sys.argv[1] if os.path.isdir(sys.argv[1]) else "zustand")["buch"] if x["art"] == "kauf" and x["n"] > 0]
else:
    f = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False); f.write(LUA); f.close()
    K = json.loads(subprocess.run(["texlua", f.name, sys.argv[1]], capture_output=True, text=True, check=True).stdout)
jetzt = dt.datetime.now(dt.timezone.utc)
K = sorted((x for x in K if (jetzt - dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)).total_seconds() > 80 * 3600 and x["r"] not in E.VORRAT),
           key=lambda x: x["t"])
R = E.stunden_laden(os.path.join(os.path.dirname(__file__), "..", "daten", "113"), jetzt - dt.timedelta(days=30), {x["id"] for x in K})
F = defaultdict(list)   # quelle -> [(t, F%, H%, F gold, H gold)]
for x in K:
    ek = -x["b"] / x["n"]; z = x["z"] or ek * 1.15; t0 = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if ek <= 0:
        continue
    a, b = lauf(R.get(x["id"], []), t0, ek, z, 24, "üblich"), lauf(R.get(x["id"], []), t0, ek, z, 72, "üblich")
    if a and b:
        F[x["r"]].append((x["t"], max(-1, min(1, a[0] / ek)), max(-1, min(1, b[0] / ek)), a[0] * x["n"], b[0] * x["n"]))
print(f"{'Quelle':12s} {'Käufe':>5} {'F: Frist zuerst':>16} {'H: Halten zuerst':>17} {'Gold F':>8} {'Gold H':>8}  besser")
wf_d, wf_n, wahl = 0.0, 0, {}
for q, L in sorted(F.items(), key=lambda kv: -len(kv[1])):
    if len(L) < 5:
        continue
    mf, mh = st.mean(v[1] for v in L), st.mean(v[2] for v in L)
    gf, gh = sum(v[3] for v in L) / 1e4, sum(v[4] for v in L) / 1e4
    print(f"{q:12s} {len(L):5d} {mf*100:+15.1f}% {mh*100:+16.1f}% {gf:+7.1f}g {gh:+7.1f}g  {'H' if gh > gf else 'F'}")
    h = len(L) // 2
    lern, pruef = L[:h], L[h:]
    wahl[q] = "H" if sum(v[4] for v in lern) > sum(v[3] for v in lern) else "F"
    wf_d += sum((v[4] if wahl[q] == "H" else v[3]) - v[3] for v in pruef); wf_n += len(pruef)
print(f"Walk-Forward (ältere Hälfte je Quelle gewählt, neuere geprüft): Halten zuerst bei {sum(1 for v in wahl.values() if v == 'H')} von {len(wahl)} Quellen "
      f"({', '.join(q for q, v in wahl.items() if v == 'H') or '–'}) · Prüfteil {wf_d/1e4:+.1f}g gegen „Frist zuerst“ ({wf_n} Käufe)")
print("Schwächen: Ziel fehlt bei manchen Quellen (dann EK × 1,15); stündliche Verkaufsdaten statt echter Verkäufe; Raid/Vorrat ausgenommen")
