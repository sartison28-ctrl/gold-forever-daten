"""#90 (Alex 03.12. 00:39): Ausreißer-Deckel (Einstellpreis max. 115 % vom 7-Tage-VK, ab 130 %) – deckelt er auch echte
Markt-Anstiege? Fälle: billigstes Angebot > 130 % vom üblichen Verkaufspreis (Median verkauf_preis_median der 7 Tage davor).
Ausgang: wurde in den nächsten 8 Std. zu >= 97 % dieses Preises verkauft (Stunden-Median der Verkäufe)? Trennmerkmal:
Tiefe = Stück bis +5 % über dem billigsten Angebot, im Verhältnis zum Tagesabsatz, und Anzahl Auktionen."""
import csv, glob, datetime as dt, collections, statistics as S
from zoneinfo import ZoneInfo
B = ZoneInfo('Europe/Berlin')
D = collections.defaultdict(list)
for f in sorted(glob.glob('daten/113/2026-*.csv')):
    for r in csv.DictReader(open(f)):
        g = lambda k: (float(r[k]) if r.get(k) not in (None, '') else None)
        t = dt.datetime.strptime(r['zeit_utc'], '%Y-%m-%dT%H:%MZ').replace(tzinfo=dt.timezone.utc)
        D[int(r['item_id'])].append((t, g('min'), g('stueck_bis_5pct'), g('verkauf_schaetzung'), g('verkauf_preis_median'), g('auktionen'), g('stueck')))
faelle = []
for id_, L in D.items():
    L.sort()
    for k, (t, m, q5, vs, vp, a, q) in enumerate(L):
        if not m or q5 is None:
            continue
        vor = [x for x in L[:k] if t - x[0] <= dt.timedelta(days=7)]
        preise = [x[4] for x in vor if x[3] and x[4]]
        absatz = sum(x[3] for x in vor if x[3]) / 7
        if len(preise) < 20 or absatz < 50:
            continue
        ueb = S.median(preise)
        if m <= ueb * 1.30 or m > ueb * 5:
            continue
        nach = [x for x in L[k + 1:] if x[0] - t <= dt.timedelta(hours=8)]
        if len(nach) < 4:
            continue
        verk = sum(x[3] for x in nach if x[3] and x[4] and x[4] >= m * 0.97)
        faelle.append(dict(id=id_, t=t, m=m, ueb=ueb, tiefe=q5 / absatz, q5=q5, a=a or 0, ok=verk >= min(20, absatz * 0.05), verk=verk))
# je Item höchstens ein Fall je 12 Std. (sonst zählt eine Spitze zehnfach)
eins, letzt = [], {}
for f in sorted(faelle, key=lambda f: f['t']):
    if f['id'] in letzt and f['t'] - letzt[f['id']] < dt.timedelta(hours=12):
        continue
    letzt[f['id']] = f['t']; eins.append(f)
print(f"Fälle (Angebot > 130 % vom üblichen VK, Absatz >= 50/Tag): {len(eins)}, davon zum Preis verkauft: {sum(f['ok'] for f in eins)}")
for nm, sel in (("alle", lambda f: True),
                ("Tiefe < 5 % Tagesabsatz", lambda f: f['tiefe'] < 0.05),
                ("Tiefe 5–15 %", lambda f: 0.05 <= f['tiefe'] < 0.15),
                ("Tiefe 15–30 %", lambda f: 0.15 <= f['tiefe'] < 0.30),
                ("Tiefe >= 30 %", lambda f: f['tiefe'] >= 0.30)):
    g = [f for f in eins if sel(f)]
    if g:
        print(f"  {nm:26s} {len(g):4d} Fälle · zum Preis verkauft {sum(f['ok'] for f in g) / len(g) * 100:4.0f} %")
for kz in (0.10, 0.15, 0.20, 0.30):
    g = [f for f in eins if f['tiefe'] >= kz]; r = [f for f in eins if f['tiefe'] < kz]
    print(f"Regel Tiefe >= {kz:.0%}: Deckel aus bei {len(g)} Fällen (davon richtig {sum(f['ok'] for f in g)}), "
          f"Deckel bleibt bei {len(r)} (davon richtig {sum(not f['ok'] for f in r)})")
import json
st = json.load(open('daten/113/basis/stamm.json'))
for nmid in (8391, 10560):
    for f in eins:
        if f['id'] == nmid:
            print(f"  {st.get(str(nmid), {}).get('n', nmid)} {f['t'].astimezone(B):%d.%m %H:%M} Angebot {f['m']/100:.2f}s, üblich {f['ueb']/100:.2f}s, "
                  f"Tiefe {f['q5']:.0f} Stk = {f['tiefe']:.0%} Tagesabsatz -> {'verkauft' if f['ok'] else 'NICHT verkauft'} ({f['verk']:.0f})")
