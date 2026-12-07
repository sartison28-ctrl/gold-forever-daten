"""Labor Flut-Frühwarnung (DATENKATALOG ⚠️ teilverkauf/neu_stueck/umgestellt, Termin 07.12.; Wächter 07.12.2026).

Frage: Sagt viel NEUER Nachschub in einer Stunde (neu_stueck im Verhältnis zum Angebot / zum Tagesabsatz)
einen Preisrückgang (min, median) in den nächsten 24 Std. voraus? Und Umsteller (umgestellt) = Unterbieter-Druck?

Messung je Item-Stunde (Items mit ≥ 30 Verkäufen/Tag, Angebot ≥ 50 Stk.):
  neu_anteil = neu_stueck / stueck · Ergebnis = min(t+20..28h) / min(t) − 1 und Anteil Fälle mit ≥ 8 % Rückgang.
Walk-Forward: Grenze für „Flut-Warnung“ auf der älteren Hälfte gewählt (bester Abstand fällt-Quote Warnung vs. Rest),
auf der neueren Hälfte geprüft. Nur Beobachtung, keine Regel – kein Vorschlag (Regel 17: Gegenprobe gegen Bilanz fehlt).
Aufruf: python3 labor/flut_frueh.py [--daten daten/113]
"""
import argparse, csv, glob, os, statistics as st, datetime as dt
from collections import defaultdict
ap = argparse.ArgumentParser(); ap.add_argument("--daten", default=os.path.join(os.path.dirname(__file__), "..", "daten", "113"))
a = ap.parse_args()
reihe = defaultdict(list)
for f in sorted(glob.glob(os.path.join(a.daten, "2026-*.csv"))):
    for r in csv.DictReader(open(f)):
        try:
            m = int(r["min"] or 0); s = int(r["stueck"] or 0)
        except ValueError:
            continue
        if m <= 0: continue
        t = dt.datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ")
        reihe[int(r["item_id"])].append((t, m, s, int(r["neu_stueck"] or 0), int(r["umgestellt"] or 0), int(r["verkauf_schaetzung"] or 0)))
faelle = []
for i, R in reihe.items():
    if len(R) < 72: continue
    tage = max(1, (R[-1][0] - R[0][0]).total_seconds() / 86400)
    vt = sum(x[5] for x in R) / tage
    if vt < 30: continue
    for k, (t, m, s, neu, um, _) in enumerate(R):
        if s < 50: continue
        spaet = [x[1] for x in R[k+1:k+40] if dt.timedelta(hours=20) <= x[0] - t <= dt.timedelta(hours=28)]
        if not spaet: continue
        d = st.median(spaet) / m - 1
        faelle.append((t, neu / s, um / max(1, s), neu / vt, d))
faelle.sort()
mitte = faelle[len(faelle)//2][0]
alt = [f for f in faelle if f[0] < mitte]; neu = [f for f in faelle if f[0] >= mitte]
def gruppe(F, idx, gr):
    a = [f[4] for f in F if f[idx] >= gr]; b = [f[4] for f in F if f[idx] < gr]
    q = lambda L: (sum(1 for x in L if x <= -0.08) / len(L) * 100) if L else 0
    return len(a), q(a), (st.median(a)*100 if a else 0), len(b), q(b), (st.median(b)*100 if b else 0)
print(f"Fälle {len(faelle)} (Items ≥ 30 Verk./Tag), Teilung {mitte:%d.%m. %H:%M} UTC")
for name, idx, grenzen in (("neu_stueck / Angebot", 1, (0.1, 0.2, 0.3, 0.5)), ("neu_stueck / Tagesabsatz", 3, (0.25, 0.5, 1, 2)), ("umgestellt / Angebot", 2, (0.05, 0.1, 0.2, 0.3))):
    print(f"\n{name}:  Grenze | Warnung n · fällt≥8 % · Median 24h | Rest n · fällt≥8 % · Median")
    best = None
    for g in grenzen:
        n1, q1, m1, n2, q2, m2 = gruppe(alt, idx, g)
        if n1 >= 50 and (best is None or q1 - q2 > best[1]): best = (g, q1 - q2)
        N1, Q1, M1, N2, Q2, M2 = gruppe(faelle, idx, g)
        print(f"   ≥ {g:<5} | {N1:6} · {Q1:4.0f} % · {M1:+5.1f} % | {N2:6} · {Q2:4.0f} % · {M2:+5.1f} %")
    if best:
        n1, q1, m1, n2, q2, m2 = gruppe(neu, idx, best[0])
        print(f"   Walk-Forward: gewählt auf älterer Hälfte ≥ {best[0]} (Abstand {best[1]:+.0f} Pp) · neuere Hälfte: Warnung {n1} Fälle {q1:.0f} % fallen (Median {m1:+.1f} %) gegen Rest {q2:.0f} % ({m2:+.1f} %)")
