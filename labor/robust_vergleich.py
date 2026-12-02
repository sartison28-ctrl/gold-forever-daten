"""Labor #68: Wächter-Fenster alt (Mindestpreis) gegen neu (robuster Preis p25 + Rückblick im Hoch-Fenster).
Neutraler Prüfer für beide: je Tag (letzte 6 fertigen Tage) im Kauf-Fenster zu p10 kaufen, wenn <= kaufBis (Menge: 15g, höchstens
die Stück bis +5 %), im nächsten Verkaufs-Fenster (≤ 24 Std.) verkaufen, soweit echte Verkäufe >= Ziel (je Stunde ≤ 25 % des
Absatzes), Rest danach zum echten Verkaufspreis der folgenden 12 Std. Gebühr 5 %. Dazu: passt das Fenster zu p25 und Verkäufen?"""
import sys, json, importlib.util, datetime as dt
import numpy as np, warnings; warnings.simplefilter("ignore")
sys.path.insert(0, '.')
import prognose as PG, fokus as FK, waechter as NEU
spec = importlib.util.spec_from_file_location("waechter_alt", sys.argv[1] if len(sys.argv) > 1 else "/tmp/wa/waechter_alt.py")
ALT = importlib.util.module_from_spec(spec); spec.loader.exec_module(ALT)
ORD = 'daten/113'
kenn = json.load(open(f'{ORD}/kennzahlen.json'))['items']; stamm = json.load(open(f'{ORD}/basis/stamm.json'))
H, ids, A = PG.laden(ORD); F = PG.F; L = {int(x): i for i, x in enumerate(ids)}
lok = [t.replace(tzinfo=dt.timezone.utc).astimezone(FK.BERLIN) for t in H]
hb = np.array([t.hour for t in lok]); tag = np.array([t.strftime('%Y-%m-%d') for t in lok]); tage = sorted(set(tag))
test = tage[-7:-1]


def fen(a, b): return [(a + k) % 24 for k in range(((b - a) % 24) or 24)]


def handel(iid, kauf_fen, verk_fen, kaufBis, ziel):
    i = L.get(iid)
    if i is None: return []
    kp = np.fmax(A[i, :, F['p10']], A[i, :, F['min']] * 1.02); b5 = A[i, :, F['stueck_bis_5pct']]
    vs, vp = A[i, :, F['verkauf_schaetzung']], A[i, :, F['verkauf_preis_median']]
    erg = []
    for d in test:
        idx = [h for h in np.where((tag == d) & np.isin(hb, kauf_fen))[0] if np.isfinite(kp[h]) and kp[h] <= kaufBis]
        if not idx: continue
        h0 = idx[0]; n = int(min(150000 / kp[h0], max(1, np.nan_to_num(b5[h0], nan=1))))
        rest, erl = n, 0.0
        for h in range(h0 + 1, min(h0 + 25, len(H))):
            if hb[h] in verk_fen and vs[h] > 0 and np.isfinite(vp[h]) and vp[h] >= ziel:
                m = min(rest, max(1, int(vs[h] * 0.25))); rest -= m; erl += m * ziel * 0.95
            if rest <= 0: break
        if rest > 0:   # nach dem Fenster: echter Verkaufspreis der nächsten 12 Std.
            fut = vp[h0 + 1:min(h0 + 37, len(H))][(vs[h0 + 1:min(h0 + 37, len(H))] > 0)]
            fut = fut[np.isfinite(fut)]
            erl += rest * (float(np.median(fut)) if len(fut) else kp[h0] * 0.8) * 0.95
        erg.append(erl - n * kp[h0])
    return erg


def passt(iid, kf, vf):
    i = L.get(iid)
    if i is None: return None
    p = A[i, :, F['p25']].astype(float); rel = np.full(len(p), np.nan)
    for d in tage:
        m = tag == d
        if np.isfinite(p[m]).sum() >= 4: rel[m] = p[m] / np.nanmedian(p[m])
    return np.nanmean(rel[np.isin(hb, vf)]) - np.nanmean(rel[np.isin(hb, kf)])


def bewerten(name, mod):
    ids_th = {int(k) for k, v in kenn.items() if k.isdigit() and (v.get('vt') or 0) >= 50}
    reihen, jetzt = mod.laden(ORD, ids_th)
    th = mod.tageshoch(reihen, jetzt, kenn, stamm)
    zy, _ = mod.zyklen(reihen, jetzt, kenn)
    for q, liste, kk, vk, zk in (('Tageshoch', th, 'th', 'hh', 'hoch'), ('Zyklen', zy, 'kh', 'vh', 'verkauf')):
        alle, vert = [], 0
        for x in liste:
            if not x.get(vk): continue
            kf, vf = fen(*x[kk]), fen(*x[vk])
            d = passt(x['id'], kf, vf)
            if d is not None and d < 0: vert += 1
            alle += handel(x['id'], kf, vf, x['kaufBis'], x[zk])
        g = np.array(alle) if alle else np.array([0.0])
        print(f"{name:4s} {q:9s}: {len(liste):3d} Items, Fenster laut p25 vertauscht {vert:2d} | {len(alle):3d} Käufe in 6 Tagen, "
              f"mit Gewinn {np.mean(g > 0) * 100 if alle else 0:3.0f} %, Summe {g.sum() / 1e4:+6.1f}g, Ø {g.mean() / 100:+6.1f}s, Verluste {(g < 0).sum()} ({g[g < 0].sum() / 1e4:+.1f}g)")
    return th, zy


th_a, zy_a = bewerten('ALT', ALT)
th_n, zy_n = bewerten('NEU', NEU)
na = {x['id']: x for x in th_a}; nn = {x['id']: x for x in th_n}
print(f"\nTageshoch: {len(set(na) & set(nn))} in beiden, {len(set(na) - set(nn))} nur alt, {len(set(nn) - set(na))} nur neu")
for iid in sorted(set(na) | set(nn), key=lambda k: stamm.get(str(k), {}).get('n', '')):
    a, n = na.get(iid), nn.get(iid)
    if a and n and (a['th'] != n['th'] or a['hh'] != n['hh']) or (a is None) != (n is None):
        f = lambda x: f"Kauf {x['th'][0]:02d}-{x['th'][1]:02d} bis {x['kaufBis']}c, Verk {x['hh'][0]:02d}-{x['hh'][1]:02d} ~{x['hoch']}c, {x['quote']} %" if x else "–"
        print(f"  {stamm.get(str(iid), {}).get('n', iid)[:24]:24s} alt: {f(a):48s} neu: {f(n)}")
