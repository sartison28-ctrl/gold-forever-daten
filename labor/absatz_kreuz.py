"""Labor #86 (Alex 02.12. 22:05): Absatz-Trend als Zusatz-Indikator – MA7/MA25 auf die VERKÄUFE (4-Std.-Kerzen),
wie der Kern es heute nur für den Preis macht. Frage: Folgt auf ein Absatz-Kreuz nach oben (Preis noch flach) öfter
ein Preisanstieg als ohne? Und auf ein Absatz-Kreuz nach unten (Preis hoch) öfter ein Fall?

Ereignis-Studie ohne angepasste Parameter (nichts wird auf die Daten optimiert), nur Items ≥ 50 Verkäufe/Tag.
Ergebnis je Signal gegen die Vergleichsgruppe „gleiche Lage, kein Signal“:
  r24/r48 = Preis (p25-Kerze) 24 bzw. 48 Std. später gegen jetzt, hoch48 = bester Kerzenpreis in den 48 Std. danach.
Aufruf: python3 labor/absatz_kreuz.py [daten/113]
"""
import sys
import numpy as np
sys.path.insert(0, ".")
import prognose as PG

ordner = sys.argv[1] if len(sys.argv) > 1 else "daten/113"
H, ids, A = PG.laden(ordner)
F = PG.F
P = A[:, :, F["p25"]].astype(np.float64)
V = A[:, :, F["verkauf_schaetzung"]].astype(np.float64)
nI, n = P.shape
K = n // 4
close = np.full((nI, K), np.nan)
vol = np.full((nI, K), np.nan)
for k in range(K):
    seg = P[:, k * 4:(k + 1) * 4]
    for j in range(3, -1, -1):
        m = np.isnan(close[:, k]); close[m, k] = seg[m, j]
    vs = V[:, k * 4:(k + 1) * 4]
    cnt = np.isfinite(vs).sum(axis=1)
    vol[:, k] = np.where(cnt >= 2, np.nansum(vs, axis=1) * 4 / np.maximum(cnt, 1), np.nan)   # auf 4 Std. hochgerechnet


def ma(x, w):
    out = np.full_like(x, np.nan)
    for k in range(x.shape[1]):
        with np.errstate(all="ignore"):
            out[:, k] = np.nanmean(x[:, max(0, k - w + 1):k + 1], axis=1)
    return out


c7, c25, v7, v25 = ma(close, 7), ma(close, 25), ma(vol, 7), ma(vol, 25)
vt = np.nanmean(vol, axis=1) * 6   # Verkäufe/Tag (grob)
gut = vt >= 50


def zukunft(i, k, s):
    if k + s >= K:
        return np.nan
    a, b = close[i, k], np.nanmedian(close[i, k + s - 1:k + s + 2])
    return b / a - 1 if a and np.isfinite(a) and np.isfinite(b) else np.nan


def hoch(i, k, s=12):
    if k + 1 >= K:
        return np.nan
    a = close[i, k]; seg = close[i, k + 1:min(K, k + 1 + s)]
    return np.nanmax(seg) / a - 1 if a and np.isfinite(a) and np.isfinite(seg).any() else np.nan


gruppen = {"auf: Absatz-Kreuz hoch, Preis flach": [], "auf: Vergleich – Preis flach, kein Kreuz": [],
           "auf: Absatz-Kreuz hoch + Preis-Kreuz hoch": [], "auf: nur Preis-Kreuz hoch (heute im Kern)": [],
           "ab: Absatz-Kreuz runter, Preis hoch": [], "ab: Vergleich – Preis hoch, kein Kreuz": []}
for i in np.where(gut)[0]:
    for k in range(26, K - 12):
        if not (np.isfinite(c7[i, k]) and np.isfinite(c25[i, k]) and np.isfinite(v7[i, k]) and np.isfinite(v25[i, k])
                and np.isfinite(v7[i, k - 1]) and np.isfinite(v25[i, k - 1]) and np.isfinite(close[i, k])):
            continue
        vauf = v7[i, k] > v25[i, k] and v7[i, k - 1] <= v25[i, k - 1]
        vab = v7[i, k] < v25[i, k] and v7[i, k - 1] >= v25[i, k - 1]
        pauf = c7[i, k] > c25[i, k] and c7[i, k - 1] <= c25[i, k - 1]
        flach = abs(c7[i, k] / c25[i, k] - 1) < 0.03
        hochp = c7[i, k] > c25[i, k] * 1.03
        e = (zukunft(i, k, 6), zukunft(i, k, 12), hoch(i, k))
        if vauf and flach: gruppen["auf: Absatz-Kreuz hoch, Preis flach"].append(e)
        elif flach and not vauf: gruppen["auf: Vergleich – Preis flach, kein Kreuz"].append(e)
        if vauf and pauf: gruppen["auf: Absatz-Kreuz hoch + Preis-Kreuz hoch"].append(e)
        elif pauf: gruppen["auf: nur Preis-Kreuz hoch (heute im Kern)"].append(e)
        if vab and hochp: gruppen["ab: Absatz-Kreuz runter, Preis hoch"].append(e)
        elif hochp and not vab: gruppen["ab: Vergleich – Preis hoch, kein Kreuz"].append(e)

print(f"Daten {H[0]:%d.%m.} – {H[-1]:%d.%m. %H}h UTC · {gut.sum()} Items ≥ 50 Verkäufe/Tag · {K} Kerzen à 4 Std.")
print(f"{'Gruppe':48} {'Fälle':>7} {'r24 Med':>8} {'r48 Med':>8} {'r48 ≥+10%':>10} {'r48 ≤−10%':>10} {'Hoch48 Med':>10}")
for g, L in gruppen.items():
    a = np.array([x for x in L if np.isfinite(x[1])])
    if len(a) == 0:
        print(f"{g:48} {0:>7}"); continue
    print(f"{g:48} {len(a):>7} {np.median(a[:, 0]) * 100:>7.1f}% {np.median(a[:, 1]) * 100:>7.1f}% "
          f"{(a[:, 1] >= 0.10).mean() * 100:>9.0f}% {(a[:, 1] <= -0.10).mean() * 100:>9.0f}% {np.nanmedian(a[:, 2]) * 100:>9.1f}%")
