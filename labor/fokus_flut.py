"""#88 (Alex 03.12. 00:29 „ja, klär das ab“): Fokus-Käufe bei geflutetem Markt – lohnen sie sich oder hat die Wächter-Sperre recht?
Je Tag Top 5 Fokus nur aus Daten bis 18 Uhr (wie fokus_test.py), Kauf im Tief-Fenster wenn p10 <= Grenze, Ergebnis über echte
Verkäufe der nächsten 24 Std. Zusätzlich: Bestand im AH zur Kaufstunde / üblicher Bestand (Median der 7 Tage davor).
Wächter sperrt ab 200 %, Kaufen-Bremse ab 150 %."""
import sys, json, datetime as dt
sys.path.insert(0, '.')
import numpy as np
import prognose as PG, fokus as FK

H, ids, A = PG.laden('daten/113', max_tage=21)
sel = PG.auswahl(A); A = A[sel]; ids = ids[sel]
st = json.load(open('daten/113/basis/stamm.json')); kat = json.load(open('daten/113/basis/gf_katalog.json'))
raid = {int(k) for k in kat.get('raid', {})}
F = PG.F
lok = [t.replace(tzinfo=dt.timezone.utc).astimezone(FK.BERLIN) for t in H]
L = list(ids)


def handeln(i, h0, x, budget=150000):
    kb = x['kb']
    kp = np.fmax(A[i, :, F['p10']], A[i, :, F['min']] * 1.02)
    vs, vpm, q = A[i, :, F['verkauf_schaetzung']], A[i, :, F['verkauf_preis_median']], A[i, :, F['stueck']]
    for h in range(h0, min(h0 + 12, len(H) - 25)):
        if lok[h].hour in [(x['th'][0] + k) % 24 for k in range(3)] and np.isfinite(kp[h]) and kp[h] <= kb:
            n = int(min(budget / kb, x['mx'], FK.FOK['plaetze'] * 20))
            fut = slice(h + 1, h + 25)
            v = vpm[fut][(vs[fut] > 0) & np.isfinite(vpm[fut])]
            vk = x['z'] if np.sum(v >= x['z']) >= 2 else (min(float(np.median(v)), x['z']) if len(v) else kp[h] * 0.9)
            vor = q[max(0, h - 168):h]; vor = vor[np.isfinite(vor)]
            flut = float(q[h] / np.median(vor) * 100) if len(vor) and np.median(vor) > 0 and np.isfinite(q[h]) else np.nan
            return dict(n=n, ein=kp[h] * n, gew=(vk * 0.95 - kp[h]) * n, ziel=vk >= x['z'], flut=flut, id=x['id'], tag=lok[h].strftime('%d.%m'))
    return None


faelle = []
tage = sorted({t.strftime('%Y-%m-%d') for t in lok})
for tag in tage:
    if not ('2026-11-24' <= tag <= '2026-12-01'):
        continue
    h0 = next((h for h in range(len(H)) if lok[h].strftime('%Y-%m-%d') == tag and lok[h].hour == 18), None)
    if h0 is None:
        continue
    r = FK.fokus(H[:h0], ids, A[:, :h0], F, st, raid)
    for x in r[:5]:
        f = handeln(L.index(x['id']), h0, x)
        if f:
            faelle.append(f)


def zeile(nm, g):
    if not g:
        print(f"{nm:28s}  0 Käufe"); return
    gew = sum(f['gew'] for f in g) / 1e4; ein = sum(f['ein'] for f in g) / 1e4
    print(f"{nm:28s} {len(g):3d} Käufe · Einsatz {ein:6.0f}g · Ergebnis {gew:+6.1f}g ({gew / ein * 100:+5.1f} %) · "
          f"Ziel erreicht {sum(f['ziel'] for f in g) / len(g) * 100:3.0f} % · Verluste {sum(f['gew'] < 0 for f in g)}")


print(f"Fokus-Käufe 24.11.–01.12.: {len(faelle)}")
zeile("alle", faelle)
zeile("Bestand < 150 % (normal)", [f for f in faelle if f['flut'] < 150])
zeile("150–200 % (Kaufen-Bremse)", [f for f in faelle if 150 <= f['flut'] < 200])
zeile(">= 200 % (Wächter sperrt)", [f for f in faelle if f['flut'] >= 200])
print("geflutete Fälle (>= 150 %):")
for f in sorted(faelle, key=lambda f: -f['flut']):
    if f['flut'] >= 150:
        print(f"  {f['tag']} {st[str(f['id'])]['n'][:24]:24s} Bestand {f['flut']:4.0f} %  {f['gew'] / 1e4:+5.1f}g  {'Ziel' if f['ziel'] else 'unter Ziel'}")
