"""Labor #62 (Alex 01.12.2026 20:40): Kaufen in drei Bereichen – je eigene Kriterien, ehrlich mit echten Stundendaten.

1 Flip     : billigste Stufe aufkaufen (Mindestpreis deutlich unter p25), sofort zum Marktpreis neu einstellen, Frist kurz
2 Rhythmus : Fokus-Auswahl (fokus.py, nur Daten bis 18 Uhr), im Tagestief kaufen, im Tageshoch verkaufen, Frist 12–24 Std.
3 Halten   : Prognose-Kern (Dip zum 7-T-Niveau, Ratsche, Zeitlimit) – Haltedauer gemessen, Zeitlimit 72 Std. gegen länger

Verkauf überall gleich ehrlich: nur in Stunden mit echten Verkäufen, deren Median-Preis >= Angebotspreis, je Stunde höchstens
25 % der geschätzten Verkäufe; nach der Frist Rest zum Mindestpreis −1 % (auch nur so schnell, wie der Markt abnimmt).
Kauf: Flip zum Mindestpreis +2,5 % (nur die Stück bis +5 %), sonst p10 (echte Menge). Gebühr 5 %.
"""
import sys, json, datetime as dt
sys.path.insert(0, '.')
import numpy as np
import prognose as PG, fokus as FK

H, ids, A = PG.laden('daten/113', max_tage=21)
sel = PG.auswahl(A); A = A[sel]; ids = ids[sel]
F = PG.F
st = json.load(open('daten/113/basis/stamm.json')); kat = json.load(open('daten/113/basis/gf_katalog.json'))
raid = {int(k) for k in kat.get('raid', {})}
lok = [t.replace(tzinfo=dt.timezone.utc).astimezone(FK.BERLIN) for t in H]
N = len(H)
L = list(ids)
KLASSE = np.array([(st.get(str(int(i))) or {}).get('k') for i in ids])
STAPEL = ~np.isin(KLASSE, ["Rüstung", "Waffe", "Rezept", "Behälter", "Schlüssel", "Köcher", "Projektil"])
MN, P10, P25 = A[:, :, F['min']], A[:, :, F['p10']], A[:, :, F['p25']]
B5, VS, VPM = A[:, :, F['stueck_bis_5pct']], A[:, :, F['verkauf_schaetzung']], A[:, :, F['verkauf_preis_median']]
TEST_AB = next(h for h in range(N) if lok[h].strftime('%Y-%m-%d') == '2026-11-25')   # Lernzeit davor (wie Walk-Forward)
ENDE = N - 1


def verkaufe(i, h0, n, preis, frist, anteil=0.25):
    """Ehrlicher Verkauf ab h0+1: bis Frist zum Preis (wenn echte Verkäufe >= Preis), danach Mindestpreis −1 %.
    Liefert Erlös nach Gebühr, Stunde des letzten Verkaufs, Rest (unverkauft bis Datenende)."""
    rest, erl, ende = n, 0.0, None
    for h in range(h0 + 1, ENDE + 1):
        vs, vpm = VS[i, h], VPM[i, h]
        if not (np.isfinite(vs) and vs > 0):
            continue
        m = min(rest, max(1, int(vs * anteil)))
        if h - h0 <= frist:
            if np.isfinite(vpm) and vpm >= preis:
                rest -= m; erl += m * preis * 0.95
        else:
            mn = MN[i, h]
            if np.isfinite(mn):
                rest -= m; erl += m * mn * 0.99 * 0.95
        if rest <= 0:
            return erl, h, 0
    return erl, ENDE, rest


def ergebnis(name, t):
    if not t:
        print(f"{name:52s}  keine Trades"); return
    g = np.array([x['g'] for x in t]); e = np.array([x['e'] for x in t]); d = np.array([x['d'] for x in t])
    tage = (ENDE - TEST_AB) / 24
    bind = np.sum(e * np.maximum(d, 1) / 24)                         # Gold × Tage gebunden
    print(f"{name:52s} {len(t):4d} Trades ({len(t)/tage:5.1f}/Tag) | Treffer {np.mean(g > 0)*100:3.0f} % | "
          f"Ø {np.mean(g)/100:6.1f}s | Median {np.median(g)/100:6.1f}s | Summe {g.sum()/1e4:+6.1f}g | Einsatz Ø {np.mean(e)/1e4:5.1f}g | "
          f"Halten Ø {np.mean(d):4.0f} Std. | je Gold·Tag {g.sum()/max(bind,1)*100:+5.1f} % | Verluste {np.sum(g<0)} ({g[g<0].sum()/1e4:+.1f}g)"
          f"{' | offen ' + str(sum(x['rest'] > 0 for x in t)) if any(x['rest'] > 0 for x in t) else ''}")


def mit_budget(t, budget):
    """Mengen auf Einsatz-Grenze je Trade kürzen (Gewinn anteilig)"""
    out = []
    for x in t:
        f = min(1.0, budget / max(x['e'], 1))
        out.append(dict(x, g=x['g'] * f, e=x['e'] * f))
    return out


# ================================================================ 1 FLIP
def flip(rabatt, aufpreis, frist, min_gew, budget=None, nur_hw=False):
    t = []
    for i in range(len(ids)):
        if not STAPEL[i] or (nur_hw and KLASSE[i] != 'Handwerkswaren'):
            continue
        frei = TEST_AB
        for h in range(TEST_AB, ENDE - 1):
            if h < frei:
                continue
            mn, p25, b5 = MN[i, h], P25[i, h], B5[i, h]
            if not (np.isfinite(mn) and np.isfinite(p25) and np.isfinite(b5) and mn > 0):
                continue
            if mn > p25 * rabatt:
                continue
            # Verkaufspreis: knapp unter p25, nie über 115 % vom echten VK der letzten 7 Tage
            vk7 = VPM[i, max(0, h - 168):h + 1]; vk7 = vk7[np.isfinite(vk7)]
            if not len(vk7):
                continue
            ziel = min(p25 * aufpreis, float(np.median(vk7)) * 1.15)
            kauf = mn * 1.025
            n = int(b5)
            if budget:
                n = min(n, int(budget / kauf))
            if n < 1 or (ziel * 0.95 - kauf) * n < min_gew:
                continue
            erl, he, rest = verkaufe(i, h, n, ziel, frist)
            # unverkaufter Rest (Datenende) vorsichtig mit halbem Kaufpreis
            t.append(dict(i=i, h=h, g=erl - n * kauf + rest * kauf * 0.5, e=n * kauf, d=he - h, rest=rest))
            frei = he + 1
    return t


# ================================================================ 2 RHYTHMUS / FOKUS
_AUSW = {}


def auswahl_tag(tag):
    if tag not in _AUSW:
        h0 = next(h for h in range(N) if lok[h].strftime('%Y-%m-%d') == tag and lok[h].hour == 18)
        par = dict(FK.FOK); par['top'] = 40
        _AUSW[tag] = (h0, FK.fokus(H[:h0], ids, A[:, :h0], F, st, raid, par))
    return _AUSW[tag]


def rhythmus(marge, frist, top=5, ohne_hoch=True, budget=150000, verkauf='hoch'):
    t = []
    tage = sorted({x.strftime('%Y-%m-%d') for x in lok[TEST_AB:]})
    for tag in tage:
        try:
            h0, r = auswahl_tag(tag)
        except StopIteration:
            continue
        if h0 + 36 > ENDE:
            continue
        liste = [x for x in r if not (ohne_hoch and x['ri'] == 'hoch')][:top]
        for x in liste:
            i = L.index(x['id'])
            kb = x['z'] * 0.95 / marge
            kp = np.fmax(P10[i], MN[i] * 1.02)
            fenster = [(x['th'][0] + k) % 24 for k in range(3)]
            for h in range(h0, h0 + 12):
                if lok[h].hour in fenster and np.isfinite(kp[h]) and kp[h] <= kb:
                    n = int(min(budget / kb, x['mx'], 600))
                    if n < 1:
                        break
                    ziel = x['z'] if verkauf == 'hoch' else x['z'] * 0.97
                    erl, he, rest = verkaufe(i, h, n, ziel, frist)
                    g = erl - n * kp[h] + (rest * kp[h] * 0.5 if rest else 0)
                    t.append(dict(i=i, h=h, g=g, e=n * kp[h], d=he - h, rest=rest))
                    break
    return t


# ================================================================ 3 HALTEN (Prognose-Kern)
def halten(zeit, budget=None):
    M = PG.merkmale(H, A)
    kal = PG.kalibrieren(A, M, 0, TEST_AB)
    par = dict(PG.PAR); par['zeit'] = zeit
    t = []
    for i in range(len(ids)):
        if not STAPEL[i]:
            continue
        frei = TEST_AB
        for h in range(TEST_AB, ENDE - 1):
            if h < frei:
                continue
            e = PG.einstieg(i, h, A, M, par)
            if not e:
                continue
            pw, r, nf = PG.bewerten(i, kal)
            if PG.einsatz_anteil(pw, r) <= 0:
                continue
            kauf = e[0] * 1.025
            n = int(min(np.nan_to_num(B5[i, h], nan=1), M['vt'][i, h]))
            if budget:
                n = min(n, int(budget / kauf))
            if n < 1:
                continue
            rest, erl, he = n, 0.0, None
            for hh in range(h + 1, ENDE + 1):
                vs, vpm, mn = VS[i, hh], VPM[i, hh], MN[i, hh]
                if not (np.isfinite(vs) and vs > 0):
                    continue
                m = min(rest, max(1, int(vs * 0.25)))
                zl = PG.ziel_jetzt(e[0], e[2], M['niveau'][i, hh], par)
                alt = hh - h
                raus = alt >= zeit or (zl is None and alt >= par['neu_ab'] and np.isfinite(M['z'][i, hh]) and M['z'][i, hh] > -1)
                if raus and np.isfinite(mn):
                    rest -= m; erl += m * mn * 0.99 * 0.95
                elif zl is not None and np.isfinite(vpm) and vpm >= zl:
                    rest -= m; erl += m * zl * 0.95
                if rest <= 0:
                    he = hh; break
            he = he or ENDE
            t.append(dict(i=i, h=h, g=erl - n * kauf + (rest * kauf * 0.5 if rest else 0), e=n * kauf, d=he - h, rest=rest))
            frei = he + 1
    return t


if __name__ == '__main__':
    teil = sys.argv[1] if len(sys.argv) > 1 else 'alle'
    print(f"Testzeit {lok[TEST_AB]:%d.%m. %H Uhr} bis {lok[ENDE]:%d.%m. %H Uhr} ({(ENDE-TEST_AB)/24:.1f} Tage), {len(ids)} Items\n")
    if teil in ('alle', 'flip'):
        print("=== 1 FLIP (billigste Stufe aufkaufen, sofort neu einstellen) ===")
        for rab in (0.70, 0.80, 0.85):
            for auf in (0.97,):
                for frist in (6, 12, 24):
                    ergebnis(f"Min ≤ {rab:.0%} p25, VK {auf:.0%} p25, Frist {frist} Std., ≥ 20s", flip(rab, auf, frist, 2000))
        print("-- Mindestgewinn je Trade (Rabatt 80 %, Frist 12 Std.)")
        for mg in (0, 5000, 10000, 50000):
            ergebnis(f"   ≥ {mg/100:.0f}s Gewinn je Trade", flip(0.80, 0.97, 12, mg))
        print("-- Verkaufspreis (Rabatt 80 %, Frist 12)")
        for auf in (0.90, 1.00):
            ergebnis(f"   VK {auf:.0%} p25", flip(0.80, auf, 12, 2000))
        print("-- Einsatz je Trade höchstens 10g / nur Handwerkswaren")
        ergebnis("   Rabatt 80 %, Frist 12, ≤ 10g", flip(0.80, 0.97, 12, 2000, budget=100000))
        ergebnis("   Rabatt 80 %, Frist 12, nur Handwerkswaren", flip(0.80, 0.97, 12, 2000, nur_hw=True))
        print()
    if teil in ('alle', 'rhythmus'):
        print("=== 2 TAGESRHYTHMUS / FOKUS (Top 5 je Abend, 15g je Item) ===")
        for marge in (1.05, 1.08, 1.10):
            for frist in (12, 16, 24):
                ergebnis(f"Grenze Ziel×0,95/{marge}, Frist {frist} Std.", rhythmus(marge, frist))
        print("-- Varianten (Grenze 1,05, Frist 16)")
        ergebnis("   mit Risiko 'hoch'", rhythmus(1.05, 16, ohne_hoch=False))
        ergebnis("   Top 10 statt 5", rhythmus(1.05, 16, top=10))
        ergebnis("   Top 3", rhythmus(1.05, 16, top=3))
        ergebnis("   Verkauf 3 % unter Ziel", rhythmus(1.05, 16, verkauf='leicht'))
        ergebnis("   Einsatz 10g je Item", rhythmus(1.05, 16, budget=100000))
        ergebnis("   Einsatz 20g je Item", rhythmus(1.05, 16, budget=200000))
        print()
    if teil in ('alle', 'halten'):
        print("=== 3 HALTEN (Prognose-Kern, Dip → Niveau, Ratsche) ===")
        for zeit in (48, 72, 120, 168):
            t = halten(zeit)
            ergebnis(f"Zeitlimit {zeit} Std.", t)
            if zeit == 72:
                d = np.array([x['d'] for x in t]); g = np.array([x['g'] for x in t])
                for a, b in ((0, 16), (16, 48), (48, 999)):
                    m = (d >= a) & (d < b)
                    print(f"      davon fertig nach {a}–{b if b < 999 else '…'} Std.: {m.sum()} Trades, Treffer {np.mean(g[m] > 0)*100 if m.any() else 0:.0f} %, "
                          f"Summe {g[m].sum()/1e4:+.1f}g")
        ergebnis("Zeitlimit 72 Std., Einsatz ≤ 10g", halten(72, budget=100000))
