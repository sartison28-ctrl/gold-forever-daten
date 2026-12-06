"""#148 G (Alex 06.12. 20:45 „alles umsetzen“): Fokus bindet 63,6g – Ziele lagen 22–35 % über dem echten Verkaufspreis (Ziel aus
Angebots-p25 im Hoch-Fenster, Deckel 115 % VK), Kaufgrenze ≈ VK. Labor: je Tag (Daten bis 18 Uhr Berlin) Fokus-Auswahl mit
alt/neu, dann EHRLICH handeln: n = Einsatz 15g, zum Ziel geht nur der eigene Anteil (30 %) am Absatz >= Ziel in 24 Std., Rest zum
Verkaufs-Median (nie über Ziel). Varianten: Ziel aus Angebot (alt) / aus echten Verkäufen; Deckel 115 / 105 %; Rückblick alt/ehrlich."""
import sys, json, datetime as dt
sys.path.insert(0, '.')
import numpy as np
import prognose as PG, fokus as FK
H, ids, A = PG.laden('daten/113', max_tage=21)
sel = PG.auswahl(A); A = A[sel]; ids = ids[sel]
st = json.load(open('daten/113/basis/stamm.json')); kat = json.load(open('daten/113/basis/gf_katalog.json'))
raid = {int(k) for k in kat.get('raid', {})}; F = PG.F
lok = [t.replace(tzinfo=dt.timezone.utc).astimezone(FK.BERLIN) for t in H]; L = list(ids)
def handeln(i, h0, x, budget=150000, anteil=0.3):
    kp = np.fmax(A[i, :, F['p10']], A[i, :, F['min']] * 1.02)
    vs, vpm = A[i, :, F['verkauf_schaetzung']], A[i, :, F['verkauf_preis_median']]
    for h in range(h0, min(h0 + 12, len(H) - 25)):
        if lok[h].hour in [(x['th'][0] + k) % 24 for k in range(3)] and np.isfinite(kp[h]) and kp[h] <= x['kb']:
            n = int(min(budget / x['kb'], x['mx'], 600))
            fut = slice(h + 1, h + 25); ok = (vs[fut] > 0) & np.isfinite(vpm[fut])
            zz = min(n, float(np.nansum(vs[fut][ok & (vpm[fut] >= x['z'])])) * anteil)
            rest = float(np.median(vpm[fut][ok])) if ok.any() else kp[h] * 0.9
            erl = zz * x['z'] + (n - zz) * min(rest, x['z'])
            return n, kp[h] * n, erl * 0.95 - kp[h] * n, zz / n
    return None
VAR = {"alt (Angebot, 115 %)": {}, "Verkauf, 115 %": {"ziel_vk": True}, "Verkauf, 105 %": {"ziel_vk": True, "deckel": 1.05},
       "alt + ehrlicher Rückblick": {"anteil": 0.3}, "Verkauf 105 % + ehrlich": {"ziel_vk": True, "deckel": 1.05, "anteil": 0.3}}
tage = sorted({t.date() for t in lok})
for name, v in VAR.items():
    par = dict(FK.FOK, **v); ein = gew = 0; nk = 0; zq = []
    for d in tage[7:]:
        h0 = next((h for h, t in enumerate(lok) if t.date() == d and t.hour == 18), None)
        if h0 is None or h0 + 37 > len(H): continue
        for x in FK.fokus(H[:h0], ids, A[:, :h0], F, st, raid, par=par)[:5]:
            r = handeln(L.index(x['id']), h0, x)
            if r: nk += 1; ein += r[1]; gew += r[2]; zq.append(r[3])
    print(f"{name:28s} Käufe {nk:3d}  Einsatz {ein/10000:6.1f}g  Gewinn {gew/10000:+6.1f}g  Rendite {gew/max(1,ein)*100:+5.1f} %  Ø Anteil zum Ziel {np.mean(zq)*100 if zq else 0:4.0f} %")
