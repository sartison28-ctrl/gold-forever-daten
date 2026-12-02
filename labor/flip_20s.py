"""Labor #78 (Alex 02.12. 12:30): echte Flips (billigste Stufen kaufen, knapp unter der nächsten Stufe neu einstellen)
mit Gewinn-Untergrenze 50s gegen 20s. Daten: Preisleitern (daten/113/leiter, 12 Stände 01.12. 13:42Z – 02.12. 11:19Z)
+ echte Verkäufe der Stundendaten danach. Vernünftig: Rendite ≥ 15 %, Einsatz ≤ 30g, Item verkauft ≥ 50/Tag,
Menge ≤ 25 % vom Tagesabsatz, je Item höchstens ein Flip in 6 Std., Verkauf nur, wenn danach echte Käufer ≥ Preis zahlten."""
import csv, glob, json, datetime as dt
from collections import defaultdict
K = json.load(open('daten/113/kennzahlen.json'))['items']
S = json.load(open('daten/113/basis/stamm.json'))
def t(s): return dt.datetime.strptime(s, '%Y-%m-%dT%H:%MZ')
L = defaultdict(list)
for f in sorted(glob.glob('daten/113/leiter/*.csv')):
    for r in csv.DictReader(open(f)):
        st = [tuple(map(int, x.split(':'))) for x in r['stufen'].split()]
        L[t(r['zeit_utc'])].append((int(r['item_id']), sorted(st)))
V = defaultdict(list)   # Verkäufe je Item: (zeit, stück, medianpreis)
for f in sorted(glob.glob('daten/113/2026-12-0[12].csv')):
    for r in csv.DictReader(open(f)):
        if r.get('verkauf_schaetzung') and r.get('verkauf_preis_median'):
            V[int(r['item_id'])].append((t(r['zeit_utc']), float(r['verkauf_schaetzung']), float(r['verkauf_preis_median'])))
ENDE = max(x[0] for v in V.values() for x in v)

def flips(grenze, rendite=0.15, einsatz_max=300000, vt_min=50, anteil=0.25, beweis=False):
    letzt, out = {}, []
    for zeit in sorted(L):
        for iid, st in L[zeit]:
            k = K.get(str(iid), {}); vt = k.get('vt') or 0
            if vt < vt_min or len(st) < 2: continue
            if iid in letzt and (zeit - letzt[iid]).total_seconds() < 6 * 3600: continue
            best = None; menge = kosten = 0
            for j in range(len(st) - 1):
                p, q = st[j]; menge += q; kosten += p * q
                vk = st[j + 1][0] - 1
                vp = k.get('vp') or 0
                if not vp or vk > vp: break          # nächste Stufe über dem üblichen Verkaufspreis = kein echter Markt
                if menge > vt * anteil: break
                if beweis:   # Käufer haben in den 24 Std. davor mindestens so viele Stück zu diesem Preis gekauft
                    vor = sum(n for z, n, pm in V.get(iid, []) if zeit - dt.timedelta(hours=24) < z <= zeit and pm >= vk * 0.98)
                    if vor < menge: break
                gew = menge * vk * 0.95 - kosten
                if kosten <= einsatz_max and gew >= grenze and gew >= kosten * rendite and (not best or gew > best[0]):
                    best = (gew, menge, kosten, vk)
            if not best: continue
            gew, menge, kosten, vk = best
            # echte Käufer danach (24 Std.): Stück in Stunden, deren Verkaufs-Median ≥ unser Preis
            weg = sum(n for z, n, pm in V.get(iid, []) if zeit < z <= zeit + dt.timedelta(hours=24) and pm >= vk * 0.98)
            offen = (ENDE - zeit).total_seconds() < 12 * 3600
            verkauft = min(menge, weg)
            # was nicht verkauft wird: Wert zum Einkauf (kein Gewinn, kein Verlust außer Gebühr) – vorsichtig: −5 %
            ergebnis = verkauft * vk * 0.95 - kosten * verkauft / menge - (menge - verkauft) * (kosten / menge) * 0.05
            out.append(dict(zeit=zeit, id=iid, name=(S.get(str(iid)) or {}).get('n', iid), menge=menge, kosten=kosten, vk=vk,
                            plan=gew, verkauft=verkauft, erg=ergebnis, offen=offen, vt=vt))
            letzt[iid] = zeit
    return out
def g(c): return '%.2fg' % (c / 10000)
import sys
for grenze, bw in ((5000, False), (2000, False), (5000, True), (2000, True)):
    F = flips(grenze, beweis=bw)
    print('\n### Beweis-Regel (Käufer zahlten den Preis in den 24 Std. davor):', bw)
    fertig = [x for x in F if not x['offen']]
    voll = sum(1 for x in fertig if x['verkauft'] >= x['menge'])
    print('\n=== Untergrenze %s: %d Flips in %s Std. (davon %d noch offen)' % (g(grenze), len(F), round((max(L) - min(L)).total_seconds() / 3600), len(F) - len(fertig)))
    print('  geplant %s · echt (nur geprüfte) %s aus %d Flips · ganz verkauft %d/%d · Einsatz gesamt %s' % (
        g(sum(x['plan'] for x in F)), g(sum(x['erg'] for x in fertig)), len(fertig), voll, len(fertig), g(sum(x['kosten'] for x in F))))
    for x in sorted(fertig, key=lambda x: -x['erg'])[:8]:
        print('   %s %-32s %4d× Einsatz %-7s → %-7s geplant %-7s echt %-7s (%d/%d weg, %d/Tag)' % (x['zeit'].strftime('%d.%m %H:%M'), str(x['name'])[:32], x['menge'], g(x['kosten']), g(x['vk']), g(x['plan']), g(x['erg']), x['verkauft'], x['menge'], x['vt']))
    schlecht = [x for x in fertig if x['erg'] < 0]
    print('  mit Verlust: %d, zusammen %s' % (len(schlecht), g(sum(x['erg'] for x in schlecht))))
