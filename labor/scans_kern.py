"""#86b / #148 H (Alex 06.12. 20:45 „alles umsetzen“): Bringen die eigenen Vollscans dem Prognose-Kern etwas?
(1) Übereinstimmung: Vollscan-min/Stück gegen GitHub-Stunde (Abstand <= 40 Min.) · (2) Lücken: wie viele fehlende GitHub-Stunden
deckt ein Vollscan ab · (3) Frische: Vorsprung des Scans gegenüber der letzten GitHub-Stunde (Minuten)."""
import csv, glob, os, datetime as dt, statistics as st
from collections import defaultdict
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
api = defaultdict(dict); stunden = set()
for f in sorted(glob.glob(os.path.join(D, "2026-1[12]-*.csv"))):
    if f[-14:-4] < "2026-11-27": continue
    for z in csv.DictReader(open(f)):
        t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ"); stunden.add(t)
        if z["min"]: api[t][int(z["item_id"])] = (int(z["min"]), int(z["stueck"] or 0))
T = sorted(stunden)
abw, stk, luecke, frisch, n_scan = [], [], 0, [], 0
for f in sorted(glob.glob(os.path.join(D, "scans", "voll_*.csv"))):
    S = defaultdict(dict)
    for z in csv.DictReader(open(f)):
        S[dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ")][int(z["item_id"])] = (int(z["min"] or 0), int(z["stueck"] or 0))
    for t, items in S.items():
        if len(items) < 1000: continue
        n_scan += 1
        nah = min(T, key=lambda x: abs((x - t).total_seconds()))
        vor = max((x for x in T if x <= t), default=None)
        if vor: frisch.append((t - vor).total_seconds() / 60)
        if not any(x.strftime("%Y%m%d%H") == t.strftime("%Y%m%d%H") for x in T): luecke += 1
        if abs((nah - t).total_seconds()) <= 40 * 60:
            for iid, (m, q) in items.items():
                a = api[nah].get(iid)
                if a and a[0] > 0 and m > 0: abw.append(abs(m / a[0] - 1)); stk.append(abs(q - a[1]) / max(1, a[1]))
print(f"Vollscans (>= 1000 Items) ab 27.11.: {n_scan}")
print(f"(1) Mindestpreis gleich (±2 %): {sum(1 for x in abw if x <= 0.02)/max(1,len(abw))*100:.0f} % · Median-Abweichung {st.median(abw)*100:.1f} % · Stück Median-Abweichung {st.median(stk)*100:.0f} % (n={len(abw)})")
print(f"(2) Scans in Stunden ohne GitHub-Daten: {luecke} von {n_scan}")
print(f"(3) Vorsprung zur letzten GitHub-Stunde: Median {st.median(frisch):.0f} Min.")
