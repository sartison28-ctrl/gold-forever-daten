"""Labor Fokus (#62): je Tag Top 5 nur aus Daten bis 18 Uhr Berlin wählen, dann mit echtem Verlauf handeln (15g je Item).
Vergleich: alte Tageshoch-Regel (Grenze Ziel×0,95/1,10, gleiche Auswahl-Basis aller Handwerkswaren mit Tageshoch-Treffer)."""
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

def handeln(i, h0, x, budget=150000, marge=None):
    """ab Stunde h0: kaufen im Tief-Fenster (nächste 12 Std.), wenn p10 <= Grenze; Ergebnis über echte Verkäufe 24 Std."""
    kb = x['kb'] if marge is None else x['z'] * 0.95 / marge
    kp = np.fmax(A[i, :, F['p10']], A[i, :, F['min']] * 1.02)
    vs, vpm = A[i, :, F['verkauf_schaetzung']], A[i, :, F['verkauf_preis_median']]
    for h in range(h0, min(h0 + 12, len(H) - 25)):
        if lok[h].hour in [(x['th'][0] + k) % 24 for k in range(3)] and np.isfinite(kp[h]) and kp[h] <= kb:
            n = int(min(budget / kb, x['mx'], FK.FOK['plaetze'] * 20))
            fut = slice(h + 1, h + 25)
            v = vpm[fut][(vs[fut] > 0) & np.isfinite(vpm[fut])]
            if np.sum(v >= x['z']) >= 2:
                vk = x['z']
            else:
                vk = min(float(np.median(v)), x['z']) if len(v) else kp[h] * 0.9
            return n, kp[h] * n, (vk * 0.95 - kp[h]) * n
    return 0, 0, 0

ges = {'neu': [0, 0, 0, 0, 0], 'neu_niedrig': [0, 0, 0, 0, 0]}
tage = sorted({t.strftime('%Y-%m-%d') for t in lok})
for tag in tage:
    if not ('2026-11-24' <= tag <= '2026-11-30'):
        continue
    h0 = next(h for h in range(len(H)) if lok[h].strftime('%Y-%m-%d') == tag and lok[h].hour == 18)
    r = FK.fokus(H[:h0], ids, A[:, :h0], F, st, raid)
    zeile = []
    for nm, liste in (('neu', r[:5]), ('neu_niedrig', [x for x in r if x['ri'] != 'hoch'][:5])):
        for x in liste:
            n, ein, gew = handeln(L.index(x['id']), h0, x)
            g = ges[nm]; g[0] += 1 if n else 0; g[1] += ein; g[2] += gew; g[3] += 1 if gew < 0 else 0; g[4] += 1
            if nm == 'neu':
                zeile.append(f"{st[str(x['id'])]['n'][:14]} {'—' if not n else ('%+.1fg' % (gew / 1e4))}")
    print(tag, ' | '.join(zeile))
for nm, g in ges.items():
    print(f"{nm}: {g[4]} Pläne, {g[0]} gekauft, Einsatz {g[1]/1e4:.0f}g, Ergebnis {g[2]/1e4:+.1f}g, Verluste {g[3]}")

print("--- Varianten Kaufgrenze (gleiche Auswahl ohne 'hoch') ---")
for marge in (1.05, 1.08, 1.10):
    g = [0, 0, 0, 0, 0]
    for tag in tage:
        if not ('2026-11-25' <= tag <= '2026-11-30'):
            continue
        h0 = next(h for h in range(len(H)) if lok[h].strftime('%Y-%m-%d') == tag and lok[h].hour == 18)
        r = FK.fokus(H[:h0], ids, A[:, :h0], F, st, raid)
        for x in [x for x in r if x['ri'] != 'hoch'][:5]:
            n, ein, gew = handeln(L.index(x['id']), h0, x, marge=marge)
            g[0] += 1 if n else 0; g[1] += ein; g[2] += gew; g[3] += 1 if gew < 0 else 0; g[4] += 1
    print(f"Marge {marge}: {g[4]} Pläne, {g[0]} gekauft, Einsatz {g[1]/1e4:.0f}g, Ergebnis {g[2]/1e4:+.1f}g, Verluste {g[3]}")
