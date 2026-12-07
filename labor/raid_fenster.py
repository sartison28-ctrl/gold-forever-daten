"""Regel „raid_fenster“ (#186/#188, Alex 07.12. 17:03: „bau das so um und der nächste Wochenlauf soll das überprüfen und ggf. anpassen“).

Addon 3.2.13: Raid-Ware im Wochen-Zyklus – Mo/Di einkaufen, Verkauf Mi–So (Mi = Tag vor dem Raid/EU-Reset, Wochenende raiden
viele), Dienstag nur bei Preisspitze ≥ 150 %. Dieses Labor misst je Woche über alle Raid-Items des Katalogs (Tagesmedian des
billigsten Angebots):
  1. Kauftag: welcher Wochentag ist der billigste (mittlerer Rang, Anteil „billigster Tag“)
  2. Kauf Mo → Verkauf Di/Mi/Do/Fr/Sa/So: Median-Rendite nach 5 % Gebühr und Anteil mit Gewinn, je Woche
  3. Walk-Forward: bester Verkaufstag aus den älteren Wochen gewählt, an der jüngsten Woche geprüft – gegen das jetzige „Mi“
  4. Dienstag-Signal: Di ≥ Mi abhängig von Umsatz Di > 1,2× Mo
Vorschlag nur, wenn der WF-Tag in der Prüfwoche ≥ 3 Prozentpunkte besser ist als Mi UND in ≥ 2 Wochen vorn (Regel 17:
Gegenprobe an echten Raid-Verkäufen macht die Wochenanalyse mit labor/verkauf_nachher.py, Quelle raid).
Schwäche: vor dem 10.12.2026 gab es keine Raids – bis dahin misst es nur das allgemeine Wochenmuster.
Aufruf: python3 labor/raid_fenster.py [daten/113] [--wochen 6]"""
import argparse, csv, datetime as dt, glob, json, os, statistics as st
from collections import defaultdict

ap = argparse.ArgumentParser(); ap.add_argument("daten", nargs="?", default=os.path.join(os.path.dirname(__file__), "..", "daten", "113"))
ap.add_argument("--wochen", type=int, default=6); a = ap.parse_args()
kat = json.load(open(os.path.join(a.daten, "basis", "gf_katalog.json"), encoding="utf-8"))
ids = set(map(str, kat.get("raid", {}))) | set(map(str, kat.get("raidZutat", {}) or {}))
heute = dt.date.today()
mo0 = heute - dt.timedelta(days=heute.weekday())          # Montag dieser Woche
montage = [mo0 - dt.timedelta(weeks=k) for k in range(a.wochen, 0, -1)]  # nur volle Wochen
P, V = defaultdict(dict), defaultdict(dict)
for f in sorted(glob.glob(os.path.join(a.daten, "20*.csv"))):
    try: d = dt.date.fromisoformat(os.path.basename(f)[:10])
    except ValueError: continue
    if d < montage[0]: continue
    by, vk = defaultdict(list), defaultdict(float)
    with open(f, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["item_id"] in ids:
                try: by[r["item_id"]].append(int(r["min"])); vk[r["item_id"]] += float(r.get("verkauf_schaetzung") or 0)
                except (ValueError, TypeError): pass
    for i, l in by.items():
        if l: P[i][d] = st.median(l); V[i][d] = vk[i]
NM = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
tag = lambda m, k: m + dt.timedelta(days=k)
wochen = [m for m in montage if any(m in P[i] and tag(m, 6) in P[i] for i in P)]
print(f"raid_fenster: {len(P)} Raid-Items, Wochen ab {', '.join(m.strftime('%d.%m.') for m in wochen)}")
rang = defaultdict(list)
for i in P:
    for m in wochen:
        w = [(k, P[i].get(tag(m, k))) for k in range(7)]
        if any(v is None for _, v in w): continue
        for r, (k, _) in enumerate(sorted(w, key=lambda x: x[1])): rang[k].append(r)
if rang[0]:
    print("Kauftag (mittlerer Rang, 0 = billigster):", " · ".join(f"{NM[k]} {st.mean(rang[k]):.2f} ({sum(1 for r in rang[k] if r == 0) / len(rang[k]) * 100:.0f} %)" for k in range(7)))
R = defaultdict(dict)
for k in range(1, 7):
    for m in wochen:
        r = [P[i][tag(m, k)] * 0.95 / P[i][m] - 1 for i in P if m in P[i] and tag(m, k) in P[i]]
        if len(r) >= 10: R[k][m] = st.median(r)
for k in range(1, 7):
    if R[k]: print(f"Kauf Mo → Verkauf {NM[k]}:", " | ".join(f"{m:%d.%m.} {v * 100:+.1f} %" for m, v in R[k].items()))
if len(wochen) >= 2:
    lern, pruef = wochen[:-1], wochen[-1]
    best = max(range(1, 7), key=lambda k: st.mean([R[k].get(m, -9) for m in lern]))
    vorne = sum(1 for m in wochen if R[best].get(m, -9) >= R[2].get(m, -9))
    d = (R[best].get(pruef, 0) - R[2].get(pruef, 0)) * 100
    print(f"Walk-Forward: bester Tag auf {len(lern)} älteren Wochen = {NM[best]}; Prüfwoche {pruef:%d.%m.}: {NM[best]} {R[best].get(pruef, 0) * 100:+.1f} % gegen Mi {R[2].get(pruef, 0) * 100:+.1f} % ({d:+.1f} Pp), vorn in {vorne}/{len(wochen)} Wochen")
    if best != 2 and d >= 3 and vorne >= 2:
        print(f"EMPFEHLUNG: Verkaufsstart {NM[best]} statt Mi (Prüfwoche {d:+.1f} Pp)")
    else:
        print("Ergebnis: Mi bleibt (kein Tag in der Prüfwoche ≥ 3 Pp besser und in ≥ 2 Wochen vorn)")
gr = defaultdict(lambda: [0, 0])
for i in P:
    for m in wochen:
        mo, di, mi = P[i].get(m), P[i].get(tag(m, 1)), P[i].get(tag(m, 2))
        if None in (mo, di, mi): continue
        s = "Umsatz Di > 1,2× Mo" if V[i].get(m) and V[i].get(tag(m, 1), 0) > V[i][m] * 1.2 else "Umsatz Di normal"
        gr[s][0] += 1; gr[s][1] += di >= mi
print("Dienstag-Signal:", " · ".join(f"{k}: Di ≥ Mi in {w / n * 100:.0f} % (n={n})" for k, (n, w) in sorted(gr.items())))
