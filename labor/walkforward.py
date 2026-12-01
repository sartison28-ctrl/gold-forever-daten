#!/usr/bin/env python3
"""Walk-Forward-Test Prognose-Kern gegen heutige Dip-Logik (Auftrag #44/#45, L12 + E5).  UI-Konto in LOGIK-Rolle, 01.12.2026.

Beide Strategien spielen dasselbe Konto Stunde für Stunde durch, mit Gold-Limit:
  - Start-Gold GOLD (Kupfer, Standard 50g), kein Kauf über 50 % vom freien Gold, je Item ein offener Posten, 24 Std. Abstand
  - Kauf (E5): höchstens die Stückzahl bis +5 % über min, bezahlt wird min × 1,025 (Mittel im Band)
  - Verkauf (E5): je Stunde höchstens ANTEIL der geschätzten Verkäufe dieser Stunde, und nur wenn der Verkaufs-Median ≥ Preis;
    Notverkauf ebenso mengenbegrenzt zum min-Preis × 0,99
  - Ende: offene Ware zum p25 der letzten Stunde × 0,95 bewertet
ALT  = Dip-Regel wie labor.py (= GF.dipPruefen 2.89, Menge wie Addon) + alter Ausstieg (Ziel min(vp, 7T×1,15), nach 48 Std. Notverkauf)
NEU  = prognose.py: E2 Einstieg, E1 Ratsche/MA-Kreuz/neu bewertet/72 Std., E3 Einsatz nach Wahrscheinlichkeit aus dem LERNfenster

Aufruf: python3 labor/walkforward.py daten/113 [--lern-bis 2026-11-25] [--gold 500000] [--anteil 0.25]
"""
import os, sys, math, json, importlib.util, datetime as dt
import numpy as np
import warnings

warnings.simplefilter("ignore", RuntimeWarning)
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
import prognose as PG

spec = importlib.util.spec_from_file_location("labor", os.path.join(HIER, "labor.py"))
LB = importlib.util.module_from_spec(spec); spec.loader.exec_module(LB)
F = PG.F


def arg(name, std):
    return type(std)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else std


# ---------------------------------------------------------------- ALT: Dip-Kandidaten je Stunde (Formeln wie labor.py)

def alt_kandidaten(A, von, bis):
    mn_all, st_all = A[:, :, F["min"]].astype(float), A[:, :, F["stueck"]].astype(float)
    vs_all, vpm_all = A[:, :, F["verkauf_schaetzung"]].astype(float), A[:, :, F["verkauf_preis_median"]].astype(float)
    b5_all = A[:, :, F["stueck_bis_5pct"]].astype(float)
    P = dict(LB.DIP)
    kand = {}
    for i in range(A.shape[0]):
        mn, st, vs, vpm, b5 = mn_all[i], st_all[i], vs_all[i], vpm_all[i], b5_all[i]
        for h in range(von, bis):
            p = mn[h]
            if not np.isfinite(p) or p < 100:
                continue
            w0 = max(0, h - 168)
            sel = np.isfinite(vpm[w0:h + 1]) & np.isfinite(vs[w0:h + 1]) & (vs[w0:h + 1] > 0)
            if sel.sum() < 5:
                continue
            vp = LB.gew_median(list(zip(vpm[w0:h + 1][sel], vs[w0:h + 1][sel])))
            if not vp or p > vp * 0.92:
                continue
            m = []
            for k in range(14):
                seg = mn[max(0, h + 1 - 24 * (k + 1)):h + 1 - 24 * k]
                seg = seg[np.isfinite(seg)]
                m.append(float(np.median(seg)) if len(seg) else None)
            ms7 = [x for x in m[:7] if x is not None]
            if len(ms7) < 3:
                continue
            m7 = float(np.median(ms7))
            fall = 0
            for k in range(len(m) - 1):
                if m[k] is not None and m[k + 1] is not None and m[k] < m[k + 1]:
                    fall += 1
                else:
                    break
            dip = erh = 0; anf = None
            for j in range(max(0, h - 336), h + 1):
                x = mn[j]
                if not np.isfinite(x):
                    continue
                if anf is not None:
                    if x >= m7 * 0.95:
                        erh += 1; anf = None
                    elif j - anf > 12:
                        anf = None
                if anf is None and x <= m7 * 0.85:
                    dip += 1; anf = j
            if anf is not None and h - anf < 12:
                dip -= 1
            bs = st[w0:h + 1]; bs = bs[np.isfinite(bs)]
            sta = float(np.median(bs)) if len(bs) >= 24 else None
            flut = (st[h] / sta * 100) if (sta and np.isfinite(st[h])) else 100
            vt = float(np.nansum(vs[w0:h + 1]) / 7)
            tr3 = ((m[0] / m[3] - 1) * 100) if (m[0] and len(m) > 3 and m[3]) else 0
            ref = min(vp, m[0]) if (tr3 <= LB.P_TREND and m[0]) else vp
            ziel = min(ref, m7 * 1.15)
            k = dict(h=h, i=i, p=p, vp=ref, rabatt=(1 - p / ref) * 100, dip=dip, erh=erh, flut=flut, fall=fall, vt=vt,
                     ziel=ziel, da=(float(b5[h]) if np.isfinite(b5[h]) else 1.0), rend=(int(ziel * 0.95) - p) / p * 100)
            LB.GOLD = 500000
            if LB.pruefe(k, P) is None:
                kand.setdefault(h, []).append(k)
    return kand, P


# ---------------------------------------------------------------- Konto-Simulation

class Konto:
    def __init__(self, gold, A, anteil):
        self.gold, self.start, self.A, self.anteil = gold, gold, A, anteil
        self.pos, self.zu, self.letzt = [], [], {}
        self.gebunden = []
        self.tag = {}

    def kaufen(self, i, h, n, preis, **extra):
        if self.tag.get(h // 24, 0) >= MAX_TAG:
            return False
        if i in {p["i"] for p in self.pos} or h - self.letzt.get(i, -999) < 24:
            return False
        bez = preis * 1.025
        n = int(min(n, self.gold * 0.5 / bez))
        if n < 1:
            return False
        self.gold -= n * bez
        self.letzt[i] = h
        self.tag[h // 24] = self.tag.get(h // 24, 0) + 1
        self.pos.append(dict(i=i, h=h, n=n, rest=n, kauf=bez, preis=preis, erl=0.0, **extra))
        return True

    def verkaufen(self, pos, h, preis, not_=False):
        A = self.A
        vs = A[pos["i"], h, F["verkauf_schaetzung"]]
        vpm = A[pos["i"], h, F["verkauf_preis_median"]]
        if not (np.isfinite(vs) and vs > 0):
            return
        if not not_ and not (np.isfinite(vpm) and vpm >= preis):
            return
        m = min(pos["rest"], max(1, int(vs * self.anteil)))
        pos["rest"] -= m
        pos["erl"] += m * preis * PG.GEBUEHR
        self.gold += m * preis * PG.GEBUEHR
        if pos["rest"] <= 0:
            pos["ende"] = h
            self.zu.append(pos)

    def stunde_ende(self):
        self.pos = [p for p in self.pos if p["rest"] > 0]
        self.gebunden.append(sum(p["rest"] * p["kauf"] for p in self.pos))

    def bilanz(self, h_ende):
        A = self.A
        offen = 0.0   # vorsichtig: offene Ware höchstens zum Kaufpreis, sonst zum letzten min-Preis (kein Buchgewinn)
        for p in self.pos:
            seg = A[p["i"], :h_ende + 1, F["min"]]
            seg = seg[np.isfinite(seg)]
            offen += p["rest"] * min(p["kauf"], (float(seg[-1]) if len(seg) else 0) * PG.GEBUEHR)
        verkauft = sum(p["erl"] - (p["n"] - p["rest"]) * p["kauf"] for p in self.zu + self.pos)
        alle = self.zu + self.pos
        erg = [(p["erl"] + (0 if "ende" in p else 0)) - p["n"] * p["kauf"] for p in self.zu]
        return dict(realisiert=round(verkauft), kaeufe=len(alle), zu=len(self.zu), offen_posten=len(self.pos),
                    gewinn=round((self.gold + offen - self.start)), gold_ende=round(self.gold), ware_offen=round(offen),
                    quote=round(100 * np.mean([e > 0 for e in erg]), 1) if erg else 0,
                    verluste=round(sum(e for e in erg if e < 0)),
                    gebunden=round(float(np.mean(self.gebunden))) if self.gebunden else 0,
                    halten=round(float(np.mean([p["ende"] - p["h"] for p in self.zu])), 1) if self.zu else 0,
                    einsatz=round(sum(p["n"] * p["kauf"] for p in alle)))


def sim_alt(A, kand, P, von, bis, gold, anteil):
    k_ = Konto(gold, A, anteil)
    for h in range(von, bis):
        for p in list(k_.pos):
            if h - p["h"] <= 48:
                k_.verkaufen(p, h, p["ziel"])
            else:
                mn = A[p["i"], h, F["min"]]
                if np.isfinite(mn):
                    k_.verkaufen(p, h, float(mn) * 0.99, not_=True)
        for c in ([] if h >= KAUF_BIS else kand.get(h, [])) and sorted(kand.get(h, []), key=lambda c: -(c["ziel"] * 0.95 - c["p"]) * c["vt"]):
            LB.GOLD = int(k_.gold)
            n = LB.menge(c, P)
            k_.kaufen(c["i"], h, n, c["p"], ziel=c["ziel"])
        k_.stunde_ende()
    return k_.bilanz(bis - 1)


def sim_neu(A, M, kal, von, bis, gold, anteil, par=PG.PAR, mengen_deckel=1.0):
    k_ = Konto(gold, A, anteil)
    for h in range(von, bis):
        for p in list(k_.pos):
            i = p["i"]
            zl = PG.ziel_jetzt(p["preis"], p["ziel0"], M["niveau"][i, h], par)
            mn = A[i, h, F["min"]]
            vpm = A[i, h, F["verkauf_preis_median"]]
            alter = h - p["h"]
            if p.get("raus"):
                if np.isfinite(mn):
                    k_.verkaufen(p, h, float(mn) * 0.99, not_=True)
                continue
            if zl is not None:
                k_.verkaufen(p, h, zl)
                if p["rest"] <= 0:
                    continue
            if M["kreuz_hoch"][i, h] and np.isfinite(vpm) and vpm * PG.GEBUEHR >= p["preis"] * 1.03:
                k_.verkaufen(p, h, float(vpm))
                if p["rest"] > 0:
                    p["raus"] = True
                continue
            if (zl is None and alter >= par["neu_ab"] and np.isfinite(M["z"][i, h]) and M["z"][i, h] > -1.0) \
                    or alter >= par["zeit"]:
                p["raus"] = True
                if np.isfinite(mn):
                    k_.verkaufen(p, h, float(mn) * 0.99, not_=True)
        cands = []
        for i in (range(A.shape[0]) if h < KAUF_BIS else []):
            e = PG.einstieg(i, h, A, M, par)
            if not e:
                continue
            pw, r, nf = PG.bewerten(i, kal)
            f = PG.einsatz_anteil(pw, r)
            if f <= 0:
                continue
            n_mach = min(np.nan_to_num(A[i, h, F["stueck_bis_5pct"]], nan=1.0), M["vt"][i, h])
            cands.append((RANG(pw, r, n_mach, e[0]), i, e, f))
        for sc, i, e, f in sorted(cands, key=lambda x: -x[0]):
            vt = M["vt"][i, h]
            b5 = A[i, h, F["stueck_bis_5pct"]]
            n = min(k_.gold * f / (e[0] * 1.025), np.nan_to_num(b5, nan=1.0), vt * mengen_deckel)
            k_.kaufen(i, h, n, e[0], ziel0=e[2])
        k_.stunde_ende()
    return k_.bilanz(bis - 1)


RANG = lambda pw, r, n, preis: pw * r          # E3: Rang nach Wahrscheinlichkeit × Rendite (Entwurf 01.12.)
MAX_TAG = 10 ** 9    # Käufe je Tag (Hand-Klicks): --max-tag
KAUF_BIS = 10 ** 9   # Käufe nur bis 72 Std. vor Datenende, damit fast alle Posten ein Ergebnis haben


def geld(c):
    s = "-" if c < 0 else ""; c = abs(int(c))
    return f"{s}{c // 10000}g {(c // 100) % 100:02d}s"


def main():
    ordner = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "daten/113"
    lern_bis = dt.datetime.fromisoformat(arg("--lern-bis", "2026-11-25"))
    gold = arg("--gold", 500000)
    anteil = arg("--anteil", 0.25)
    H, ids, A = PG.laden(ordner)
    sel = PG.auswahl(A)
    A = A[sel]; ids = ids[sel]
    M = PG.merkmale(H, A)
    split = next(k for k, t in enumerate(H) if t >= lern_bis)
    bis = len(H)
    kal = PG.kalibrieren(A, M, 0, split)            # nur Lernfenster
    print(f"Lernen bis {H[split]:%d.%m. %H}h: {kal['n']} Pläne, Gewinn-Ausstieg {kal['g_p']:.0%}, Rendite {kal['g_r']:+.1%}")
    print(f"Prüfen {H[split]:%d.%m. %H}h – {H[bis - 1]:%d.%m. %H}h ({(bis - split) / 24:.1f} Tage), Gold {geld(gold)}, Verkaufsanteil {anteil:.0%}")
    global KAUF_BIS, MAX_TAG
    MAX_TAG = arg("--max-tag", 10 ** 9)
    KAUF_BIS = bis - 72 if "--offen" not in sys.argv else bis
    if "--pruef-bis" in sys.argv:
        bis = next(k for k, t in enumerate(H) if t >= dt.datetime.fromisoformat(arg("--pruef-bis", "")))
        KAUF_BIS = bis - 72
    print(f"Käufe bis {H[KAUF_BIS - 1]:%d.%m. %H}h, Verkäufe bis {H[bis - 1]:%d.%m. %H}h")
    kand, P = alt_kandidaten(A, split, bis)
    ergebnisse = {}
    ergebnisse["ALT Dip-Regel"] = sim_alt(A, kand, P, split, bis, gold, anteil)
    ergebnisse["NEU Prognose-Kern"] = sim_neu(A, M, kal, split, bis, gold, anteil)
    ergebnisse["NEU, Menge ≤ 60 % Tagesabsatz"] = sim_neu(A, M, kal, split, bis, gold, anteil, mengen_deckel=0.6)
    par1s = dict(PG.PAR, min_preis=100)
    ergebnisse["NEU, erst ab 1s"] = sim_neu(A, M, kal, split, bis, gold, anteil, par=par1s)
    tage = (bis - split) / 24
    for k, v in ergebnisse.items():
        print(f"- {k:32s} Vermögen {geld(v['gewinn']):>10s} (≈ {geld(v['gewinn'] / tage * 7)}/Woche), realisiert {geld(v['realisiert'])} · {v['kaeufe']} Käufe, "
              f"{v['zu']} fertig, Quote {v['quote']} %, Verluste {geld(v['verluste'])}, gebunden Ø {geld(v['gebunden'])}, "
              f"Halten Ø {v['halten']} Std., offen {v['offen_posten']} ({geld(v['ware_offen'])})")
    if "--json" in sys.argv:
        json.dump(dict(lern_bis=str(lern_bis), gold=gold, anteil=anteil, ergebnisse=ergebnisse),
                  open(sys.argv[sys.argv.index("--json") + 1], "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
