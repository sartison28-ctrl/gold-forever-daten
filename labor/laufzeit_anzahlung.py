#!/usr/bin/env python3
# KOPIE aus gold-forever-addon/analyse/pruefstand/labor_laufzeit_anzahlung.py (dort führend) – für den Regel-Prüfer auf GitHub (#160). Bei Änderungen beide gleich halten.
"""#139 (LOGIK, Alex 05.12. 19:54 „unbedingt mit einplanen“): labor_laufzeit.py MIT Anzahlung. WoW Forever: Anzahlung je Stück =
Händlerpreis × 5 % (2 Std.) / 20 % (8 Std.) / 60 % (24 Std.) – geprüft an 101 echten Einträgen aus Alex' einstellLog. Verkaufte Stücke
bekommen ihre Anzahlung zurück, unverkaufte verlieren sie; jede neue Runde zahlt neu. Notverkauf nach 48 Std. ohne Anzahlung.
Zusätzlich MIX-Regeln: 24 Std., wenn Anzahlung(24 Std.) <= T % vom Fensterpreis, sonst Fensterpreis 8 Std. (abends online).
Aufruf: python3 labor_laufzeit_anzahlung.py <daten/113>
-- ursprünglich: Labor Laufzeit (UI-Konto, #135, 05.12.2026): 8 Std. + Unterbieten (heute) gegen 24 Std. + Fensterpreis (Wunsch Alex).

Regeln wie ah_sim.py / labor.py: Entscheidungen sehen nur die Vergangenheit. Ein Angebot verkauft in einer Stunde, wenn
dort echte Verkäufe stattfanden (verkauf_preis_median >= Angebotspreis); Menge je Stunde = Anteil der geschätzten Verkäufe.
Ware = 5 % Tagesabsatz (1..200), EK = billigstes Angebot beim Start (Kauf im Tief). Nach 48 Std. Rest-Notverkauf zum
dann billigsten Angebot. Gebühr 5 %. Anzahlung nicht gerechnet (WoW Forever: ab 1 Kupfer, geht bei Nichtverkauf verloren).

Strategien:
  ALT-8-online   8 Std., Preis = billigstes Angebot − 1c, nach Ablauf sofort neu (immer online)
  ALT-8-schlaf   wie oben, aber 0–8 Uhr niemand da: Ablauf in der Nacht -> erst 8 Uhr neu einstellen
  NEU-24         24 Std., Preis = üblicher Verkaufspreis im besten 3-Std.-Fenster der nächsten 24 Std.
                 (Median der letzten 7 Tage je Uhrzeit), nie unter EK ÷ 0,95 + 3 %, nie unter dem jetzigen Billigsten
  NEU-24+5 / -5  Fensterpreis ± 5 %
  NEU-8          Fensterpreis, aber 8 Std. (Kontrolle: bringt die Laufzeit oder der Preis den Unterschied?)
Aufruf: python3 labor_laufzeit.py <daten/113>
"""
import glob, json, os, sys
import numpy as np, pandas as pd
RATE = {2: 0.05, 8: 0.20, 24: 0.60}

D = sys.argv[1] if len(sys.argv) > 1 else "."
cols = ["zeit_utc", "item_id", "min", "verkauf_schaetzung", "verkauf_preis_median"]
dfs = [pd.read_csv(f, usecols=lambda c: c in cols) for f in sorted(glob.glob(f"{D}/20[0-9][0-9]-[01][0-9]-[0-3][0-9].csv"))]
df = pd.concat(dfs, ignore_index=True)
if "verkauf_preis_median" not in df: df["verkauf_preis_median"] = np.nan
df["t"] = pd.to_datetime(df["zeit_utc"], format="%Y-%m-%dT%H:%MZ").dt.floor("h")
df = df.drop_duplicates(["item_id", "t"]).sort_values(["item_id", "t"])
_st = json.load(open(os.path.join(D, "basis", "stamm.json"))); _st = _st.get("items", _st)
VK = {int(k): (v or {}).get("vk") or 0 for k, v in _st.items() if k.isdigit()}
H = pd.date_range(df.t.min(), df.t.max(), freq="h")
LOKAL = ((H + pd.Timedelta(hours=1)).hour).to_numpy()
ANTEIL = 0.5  # vom stündlichen Absatz bekommt ein Angebot an der Spitze höchstens die Hälfte

def strategien():
    # online = Stunden (Ortszeit), in denen jemand neu einstellen kann
    TAG, ABEND = set(range(8, 24)), set(range(17, 24))
    return {"ALT-8-online": ("unter", 8, None, 1.0), "ALT-8-schlaf": ("unter", 8, TAG, 1.0),
            "NEU-24": ("fenster", 24, TAG, 1.0), "NEU-24+5": ("fenster", 24, TAG, 1.05),
            "NEU-24-5": ("fenster", 24, TAG, 0.95), "NEU-8": ("fenster", 8, TAG, 1.0),
            "ALT-8-abends": ("unter", 8, ABEND, 1.0),
            # wie GF heute: halten, bis das billigste Angebot das Ziel (Fensterpreis beim Kauf) erreicht – nur wenn online –,
            # dann 8 Std. zu max(billigstes − 1c, 90 % vom üblichen Preis) einstellen (GF.einstellen)
            "GF-heute-tag": ("gf", 8, TAG, 1.0), "GF-heute-abends": ("gf", 8, ABEND, 1.0), "NEU-8-abends": ("fenster", 8, ABEND, 1.0), "NEU-24-abends": ("fenster", 24, ABEND, 1.0),
            "MIX2-abends": ("fenster", 24, ABEND, 1.0, 0.02), "MIX5-abends": ("fenster", 24, ABEND, 1.0, 0.05),
            "MIX10-abends": ("fenster", 24, ABEND, 1.0, 0.10), "MIX20-abends": ("fenster", 24, ABEND, 1.0, 0.20),
            "MIXGF1-abends": ("mixgf", 24, ABEND, 1.0, 0.01), "MIXGF2-abends": ("mixgf", 24, ABEND, 1.0, 0.02),
            "MIXGF5-abends": ("mixgf", 24, ABEND, 1.0, 0.05)}

def stundenmedian(vpm):
    # M[k, h] = Median der letzten 7 Werte zur Uhrzeit h, die VOR Stunde k lagen (nur Vergangenheit)
    M = np.full((len(vpm), 24), np.nan)
    for h in range(24):
        idx = np.where(LOKAL == h)[0]
        r = pd.Series(vpm[idx]).rolling(7, min_periods=3).median().to_numpy()
        stand = np.nan; z = 0
        for k in range(len(vpm)):
            while z < len(idx) and idx[z] < k: stand = r[z]; z += 1
            M[k, h] = stand
    return M

def fensterpreis(M, k, faktor):
    med = M[k]
    if np.sum(~np.isnan(med)) < 12: return None
    best = None
    for s in range(24):
        w = [med[(LOKAL[k] + s + d) % 24] for d in range(3)]
        w = [x for x in w if not np.isnan(x)]
        if len(w) >= 2:
            m = sum(w) / len(w)
            if best is None or m > best: best = m
    return best * faktor if best else None

def lauf(mn, vs, vpm, M, k, art, dauer, schlaf, faktor, vk=0, mix=None):
    ek = mn[k]
    verlust = 0.0
    if art == "mixgf":   # 24 Std. sofort nur bei kleiner Anzahlung, sonst wie GF bisher (halten, im Fenster 8 Std.)
        fp0 = fensterpreis(M, k, 1.0)
        if fp0 is None: return None
        if RATE[24] * vk <= mix * fp0: art, mix = "fenster", None
        else: art, dauer, mix = "gf", 8, None
    if np.isnan(ek) or ek <= 0: return None
    tag = np.nansum(vs[max(0, k - 168):k]) / 7
    if tag < 20: return None
    q = int(min(200, max(1, tag * 0.05))); rest = q; erl = 0.0
    schwelle = ek / 0.95 * 1.03
    j = k; ende = k + 48
    if art == "gf":
        ziel = fensterpreis(M, k, 1.0)
        if ziel is None: return None
        ziel = max(ziel, schwelle)
        lo = max(0, k - 168); R = np.nanmedian(vpm[lo:k]) if np.any(~np.isnan(vpm[lo:k])) else ek
    while j < ende and rest > 0:
        if art == "gf":
            # halten: erst einstellen, wenn online UND Markt am Ziel
            while j < ende and not (LOKAL[j] in schlaf and not np.isnan(mn[j]) and mn[j] >= ziel): j += 1
            if j >= ende: break
            p = max(mn[j] - 1, R * 0.9)
        elif art == "unter":
            p = (mn[j] if not np.isnan(mn[j]) else ek) - 1
        else:
            p = fensterpreis(M, j, faktor)
            if p is None: return None
            if not np.isnan(mn[j]): p = max(p, mn[j] - 1)
            p = max(p, schwelle)
        d_jetzt = dauer
        if mix is not None:   # MIX: 24 Std. nur, wenn die Anzahlung klein ist; sonst 8 Std.
            d_jetzt = 24 if RATE[24] * vk <= mix * p else 8
        bis = min(j + d_jetzt, ende)
        vorher = rest
        while j < bis and rest > 0:
            if not np.isnan(vpm[j]) and vpm[j] >= p and vs[j] > 0:
                n = min(rest, max(1, int(vs[j] * ANTEIL))); rest -= n; erl += n * p * 0.95
            j += 1
        verlust += RATE.get(d_jetzt, 0.2) * vk * rest   # Anzahlung der unverkauften Stücke dieser Runde ist weg
        if rest > 0 and schlaf and art != "gf":
            while j < ende and LOKAL[j] not in schlaf: j += 1   # niemand da, der neu einstellt
    if rest > 0:
        last = next((mn[x] for x in range(min(ende, len(mn)) - 1, k, -1) if not np.isnan(mn[x])), ek)
        erl += rest * last * 0.95
    return (erl - q * ek - verlust), q * ek, rest == 0

def main():
    S = strategien(); erg = {s: [0.0, 0.0, 0, 0] for s in S}
    abends = {s: [0.0, 0.0, 0, 0] for s in S}
    dip = {s: [0.0, 0.0, 0, 0] for s in S}  # nur Kauf im Tief: billigstes Angebot >= 15 % unter 7-Tage-Verkaufspreis (wie GF-Dip)
    for item, g in df.groupby("item_id"):
        if len(g) < 200: continue
        g = g.set_index("t").reindex(H)
        mn, vs, vpm = g["min"].to_numpy(float), g["verkauf_schaetzung"].fillna(0).to_numpy(float), g["verkauf_preis_median"].to_numpy(float)
        if np.nansum(vs) / max(1, len(H) / 24) < 20: continue
        M = stundenmedian(vpm)
        for k in range(168, len(H) - 48, 6):
            vk = VK.get(int(item), 0)
            r = {s: lauf(mn, vs, vpm, M, k, *S[s][:4], vk=vk, mix=(S[s][4] if len(S[s]) > 4 else None)) for s in S}
            if any(v is None for v in r.values()): continue
            ref = np.nanmedian(vpm[k - 168:k]) if np.any(~np.isnan(vpm[k - 168:k])) else np.nan
            istDip = not np.isnan(ref) and mn[k] <= ref * 0.85
            for s, (gw, eins, ganz) in r.items():
                L = [erg[s]] + ([abends[s]] if LOKAL[k] in (18, 19, 20, 21, 22, 23, 0) else []) + ([dip[s]] if istDip else [])
                for E in L:
                    E[0] += gw; E[1] += eins; E[2] += ganz; E[3] += 1
    for titel, E in (("alle Startzeiten", erg), ("Start abends 18–0 Uhr", abends), ("nur Kauf im Tief (Dip ≥ 15 %)", dip)):
        print(f"\n{titel}  (Fälle je Strategie: {E['NEU-24'][3]})")
        print(f"{'Strategie':14s} {'Gewinn/Einsatz':>15s} {'ganz verkauft':>14s}")
        for s, (gw, eins, ganz, n) in E.items():
            print(f"{s:14s} {100*gw/eins:14.1f} % {100*ganz/n:13.0f} %")

if __name__ == "__main__":
    main()
