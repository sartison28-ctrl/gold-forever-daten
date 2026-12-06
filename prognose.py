#!/usr/bin/env python3
"""Gold Forever – Prognose-Kern (UI-Konto in LOGIK-Rolle, Auftrag Alex 01.12.2026, #44/#45).

Eine Wahrheit je Item, stündlich aus den GitHub-Stunden-CSV (daten/<haus>/JJJJ-MM-TT.csv):

  L1 robuster Preis   p25 der Stunde (nicht das laute min); Niveau = Median p25 über 7 Tage (ab 3 Tagen Daten)
  L2 Schwankung       sigma = robuste Streuung (MAD) von ln(p25/Niveau) · z = Abweichung in sigma
  L3 Erholungszeit    Halbwertszeit aus AR(1) der Abweichung (Stunden)
  L4 Regime           Tages-Autokorrelation: rueck / zufall / trend; Raid-Welle aus gf_katalog.json
  L6 Absatzkurve      Verkäufe/Tag, Verkaufs-Median relativ zum Niveau
  Saison              Tagesprofil je Item (Faktor je UTC-Stunde), Ereignisse (gf_katalog.json: Raidstart, Events)
  Trend-Kerzen        4-Std.-Kerzen, MA7/MA25: Kreuz nach oben = Verkaufs-Hinweis (Messung 01.12.: −28 % in 48 Std.)

Handelsplan (Dreifach-Schranke, dynamisch):
  E2 Einstieg   min <= 80 % vom Niveau, Bestand <= üblich, >= 20 Verkäufe/Tag, nicht im fallenden Trend ohne Rückschwung
  Ziel          Rückweg zum Niveau, höchstens +60 % (Start); E1 Ratsche: steigt mit dem Niveau (bis 2,5× Kauf),
                fällt nie unter das Startziel; liegt das neue Niveau unter Kauf+Gebühr → „neu bewertet“: raus
  Zeitlimit     72 Std. (#144/#148, wie Addon 3.1.6; #63 hatte 24); MA-Kreuz nach oben mit Gewinn → raus
  E3 Einsatz    nach erwartetem Gewinn × Wahrscheinlichkeit (aus dem Lernfenster, je Item geschrumpft zum Gesamtwert)

Aufruf:  python3 prognose.py daten/113 [--json daten/113/prognose.json]
"""
import os, sys, csv, glob, json, math, datetime as dt
import numpy as np
import warnings

warnings.simplefilter("ignore", RuntimeWarning)

FELDER = ["min", "p10", "p25", "median", "stueck", "stueck_bis_5pct", "verkauf_schaetzung", "verkauf_preis_median",   # MINDESTPREIS-OK: Feldliste, kein Entscheid
          "verkauf_preis_min"]
F = {k: i for i, k in enumerate(FELDER)}
GEBUEHR = 0.95

PAR = dict(
    niveau_std=168, niveau_min=72,   # Niveau: Median p25 über 7 Tage, gültig ab 3 Tagen Daten
    sigma_std=168,
    rabatt=0.80,                     # E2: min <= 80 % vom Niveau
    min_vt=20,                       # Verkäufe/Tag
    min_preis=10,                    # Kupfer (E3 prüft 1s-Untergrenze im Test)
    ziel_max=1.6, ratsche_max=2.5,
    min_rend=0.05,                   # Startziel mindestens +5 % nach Gebühr
    zeit=72, neu_ab=72,              # #148 B (Alex 06.12. 20:45): wie Addon 3.1.6 (#144) – Kalibrierung Gewinn-Ausstieg 53 % -> 81 %
    # vorher 24/12:            # Zeitlimit (#63 Alex 01.12. 21:02: 72 -> 24 Std., Labor drei_bereiche: 5× mehr je Gold·Tag), „neu bewertet“ frühestens nach 12 Std.
)


# ---------------------------------------------------------------- Laden

def laden(ordner, max_tage=None):
    """→ H (UTC-Stunden), ids (array), A (n_items, n_std, n_felder) float32 mit nan. max_tage: nur die letzten Tagesdateien."""
    dateien = sorted(glob.glob(os.path.join(ordner, "20*.csv")))
    if max_tage:
        dateien = dateien[-max_tage:]
    cache = os.path.join("/tmp", "gf_prog_" + os.path.basename(os.path.abspath(ordner)) + "_" + str(len(dateien)) + "_"
                         + str(int(os.path.getmtime(dateien[-1]))) + ".npz")
    if os.path.exists(cache):
        z = np.load(cache, allow_pickle=True)
        return list(z["H"]), z["ids"], z["A"]
    zeilen, stunden = [], set()
    for d in dateien:
        with open(d, newline="", encoding="utf-8") as f:
            r = csv.reader(f)
            kopf = next(r)
            ix = {k: kopf.index(k) for k in FELDER + ["zeit_utc", "item_id", "zurueckgezogen"] if k in kopf}
            for z in r:
                t = dt.datetime.strptime(z[ix["zeit_utc"]][:13], "%Y-%m-%dT%H")
                stunden.add(t)
                v = [float(z[ix[k]]) if (k in ix and z[ix[k]] != "") else np.nan for k in FELDER]
                if "zurueckgezogen" in ix and z[ix["zurueckgezogen"]] == "":   # Vorstunde unbekannt → keine Verkaufsschätzung
                    v[F["verkauf_schaetzung"]] = np.nan
                zeilen.append((t, int(z[ix["item_id"]]), v))
    H, t = [], min(stunden)
    while t <= max(stunden):
        H.append(t); t += dt.timedelta(hours=1)
    hix = {t: i for i, t in enumerate(H)}
    ids = sorted({z[1] for z in zeilen})
    iix = {k: i for i, k in enumerate(ids)}
    A = np.full((len(ids), len(H), len(FELDER)), np.nan, dtype=np.float32)
    for t, iid, v in zeilen:
        A[iix[iid], hix[t]] = v
    try:
        np.savez_compressed(cache, H=np.array(H, dtype=object), ids=np.array(ids), A=A)
    except OSError:
        pass
    return H, np.array(ids), A


def auswahl(A, min_vt=10):
    """Items mit genug Handel (Median Verkäufe/Tag über alle Tage) – spart Rechenzeit."""
    vs = A[:, :, F["verkauf_schaetzung"]]
    cnt = np.sum(np.isfinite(vs), axis=1)
    vt = np.nansum(vs, axis=1) / np.maximum(cnt, 1) * 24
    return np.where(vt >= min_vt)[0]


# ---------------------------------------------------------------- Merkmale (kausal: nur Vergangenheit)

def _roll(x, w, fn, mindest=1):
    out = np.full_like(x, np.nan)
    for h in range(x.shape[1]):
        seg = x[:, max(0, h - w + 1):h + 1]
        c = np.sum(np.isfinite(seg), axis=1)
        v = fn(seg, axis=1)
        out[:, h] = np.where(c >= mindest, v, np.nan)
    return out


def merkmale(H, A, par=PAR):
    P = A[:, :, F["p25"]].astype(np.float64)
    P[P <= 0] = np.nan
    lp = np.log(P)
    n = len(H)
    # Niveau erst gültig, wenn seit dem ersten Datenpunkt >= niveau_min Stunden vergangen sind
    niveau = _roll(lp, par["niveau_std"], np.nanmedian, mindest=12)
    erst = np.argmax(np.isfinite(lp), axis=1)
    alter = np.arange(n)[None, :] - erst[:, None]
    niveau[alter < par["niveau_min"]] = np.nan
    d = lp - niveau
    med = _roll(d, par["sigma_std"], np.nanmedian, mindest=12)
    sig = 1.4826 * _roll(np.abs(d - med), par["sigma_std"], np.nanmedian, mindest=12)
    sig = np.fmax(sig, 0.03)
    z = d / sig
    st = A[:, :, F["stueck"]].astype(np.float64)
    st_med = _roll(st, 168, np.nanmedian, mindest=12)
    vs = A[:, :, F["verkauf_schaetzung"]].astype(np.float64)
    cnt = _roll(np.isfinite(vs).astype(float), 168, np.sum)
    vt = _roll(np.nan_to_num(vs), 168, np.sum) / np.maximum(cnt, 1) * 24
    vt[cnt < 12] = np.nan
    # 4-Std.-Kerzen (Schluss = letzter p25 im Block) + MA7/MA25 über Kerzen, je Stunde fortgeschrieben (kausal)
    ma7 = np.full_like(P, np.nan); ma25 = np.full_like(P, np.nan); kreuz_hoch = np.zeros(P.shape, dtype=bool)
    K = n // 4
    close = np.full((P.shape[0], K), np.nan)
    for k in range(K):
        seg = P[:, k * 4:(k + 1) * 4]
        for j in range(3, -1, -1):
            m = np.isnan(close[:, k]); close[m, k] = seg[m, j]
    c7 = np.full_like(close, np.nan); c25 = np.full_like(close, np.nan)
    for k in range(K):
        c7[:, k] = np.nanmean(close[:, max(0, k - 6):k + 1], axis=1)
        c25[:, k] = np.nanmean(close[:, max(0, k - 24):k + 1], axis=1)
    for k in range(K):
        hs = slice((k + 1) * 4, min(n, (k + 2) * 4))   # Kerze k ist erst nach ihrem Ende bekannt
        ma7[:, hs] = c7[:, k:k + 1]; ma25[:, hs] = c25[:, k:k + 1]
        if k >= 25:
            kreuz_hoch[:, hs] = ((c7[:, k] > c25[:, k]) & (c7[:, k - 1] <= c25[:, k - 1]))[:, None]
    return dict(P=P, lp=lp, niveau=niveau, d=d, sig=sig, z=z, st=st, st_med=st_med, vt=vt,
                ma7=ma7, ma25=ma25, kreuz_hoch=kreuz_hoch)


def item_parameter(H, M, bis):
    """Je Item aus Stunden < bis: Halbwertszeit (h), Tages-Autokorrelation, Tagesprofil (ln-Faktor je UTC-Stunde)."""
    d = M["d"][:, :bis]
    nI = d.shape[0]
    hl = np.full(nI, np.nan); ac = np.full(nI, np.nan)
    for i in range(nI):
        a, b = d[i, :-1], d[i, 1:]
        ok = np.isfinite(a) & np.isfinite(b)
        if ok.sum() >= 48 and np.sum(a[ok] ** 2) > 0:
            beta = np.sum(a[ok] * b[ok]) / np.sum(a[ok] ** 2)
            hl[i] = -math.log(2) / math.log(beta) if 0 < beta < 1 else (1.0 if beta <= 0 else 999.0)
        lp = M["lp"][i, :bis]
        tage = np.array([np.nanmedian(lp[k:k + 24]) for k in range(0, bis - 23, 24)])
        tage = tage[np.isfinite(tage)]
        if len(tage) >= 6:
            r = np.diff(tage)
            if np.std(r[:-1]) > 0 and np.std(r[1:]) > 0:
                ac[i] = np.corrcoef(r[:-1], r[1:])[0, 1]
    stunde = np.array([t.hour for t in H[:bis]])
    prof = np.zeros((nI, 24))
    for s in range(24):
        sel = stunde == s
        m = np.nanmedian(d[:, sel], axis=1)
        c = np.sum(np.isfinite(d[:, sel]), axis=1)
        prof[:, s] = np.where(c >= 5, np.nan_to_num(m) * np.minimum(1, c / 10), 0)
    return dict(hl=hl, ac=ac, prof=prof)


def regime(ac, raid=False):
    if raid:
        return "raid"
    if np.isfinite(ac) and ac <= -0.1:
        return "rueck"
    if np.isfinite(ac) and ac >= 0.2:
        return "trend"
    return "zufall"


# ---------------------------------------------------------------- Handelsplan

def einstieg(i, h, A, M, par=PAR):
    """E2: Kauf-Kandidat?  → (kauf, niveau) oder None."""
    mn = A[i, h, F["min"]]   # MINDESTPREIS-OK: Einstieg: billigstes Angebot JETZT, Niveau/Ziel robust (p25)
    nv = M["niveau"][i, h]
    if not (np.isfinite(mn) and np.isfinite(nv)) or mn < par["min_preis"]:
        return None
    nvp = math.exp(nv)
    if mn > nvp * par["rabatt"]:
        return None
    vt = M["vt"][i, h]
    if not (np.isfinite(vt) and vt >= par["min_vt"]):
        return None
    st, sm = M["st"][i, h], M["st_med"][i, h]
    if np.isfinite(st) and np.isfinite(sm) and st > sm:      # Bestand über üblich → Flut, kein Kauf
        return None
    ziel = min(nvp, mn * par["ziel_max"])
    if ziel * GEBUEHR < mn * (1 + par["min_rend"]):
        return None
    return float(mn), nvp, ziel


def ziel_jetzt(kauf, ziel0, nv_jetzt, par=PAR):
    """E1 Ratsche: Ziel steigt mit dem Niveau, fällt nicht unter das Startziel; None = neu bewerten (Ziel unerreichbar)."""
    if not np.isfinite(nv_jetzt):
        return ziel0
    nvp = math.exp(nv_jetzt)
    if nvp >= ziel0:
        return max(ziel0, min(nvp, kauf * par["ratsche_max"]))
    if nvp * GEBUEHR >= kauf * 1.03:
        return ziel0          # Niveau fiel, Ziel bleibt (Rückschwung noch möglich, Zeitlimit greift)
    return None               # neues Niveau unter Kauf + Gebühr → Verlust begrenzen


def ausstieg(i, h, kauf, ziel0, A, M, par=PAR, bis=None):
    """Plan ohne Kapital-Grenze nachspielen → (art, stunden, erlös je Stück vor Gebühr) oder None (Ergebnis offen)."""
    n = A.shape[1] if bis is None else bis
    for j in range(h + 1, min(n, h + 1 + par["zeit"])):
        zl = ziel_jetzt(kauf, ziel0, M["niveau"][i, j], par)
        vpm, vs, mn = A[i, j, F["verkauf_preis_median"]], A[i, j, F["verkauf_schaetzung"]], A[i, j, F["min"]]   # MINDESTPREIS-OK: Notverkauf vorsichtig zum Mindestpreis bewertet
        if zl is not None and np.isfinite(vpm) and vs > 0 and vpm >= zl:
            return "ziel", j - h, zl
        if M["kreuz_hoch"][i, j] and np.isfinite(vpm) and vpm * GEBUEHR >= kauf * 1.03:
            return "kreuz", j - h, float(vpm)
        if zl is None and j - h >= par["neu_ab"] and np.isfinite(M["z"][i, j]) and M["z"][i, j] > -1.0 and np.isfinite(mn):
            return "neu", j - h, float(mn)
    if h + par["zeit"] >= n:
        return None
    for k in range(h + par["zeit"], h, -1):
        if np.isfinite(A[i, k, F["min"]]):   # MINDESTPREIS-OK: Zeitlimit-Ausstieg vorsichtig zum Mindestpreis
            return "zeit", par["zeit"], float(A[i, k, F["min"]])   # MINDESTPREIS-OK: Zeitlimit-Ausstieg vorsichtig zum Mindestpreis
    return None


def kalibrieren(A, M, von, bis, par=PAR):
    """Lernfenster: je Item Ergebnisse der Pläne (nur, was bis 'bis' feststeht)."""
    stat = {}
    for i in range(A.shape[0]):
        letzt = -999
        for h in range(von, bis):
            if h - letzt < 24:
                continue
            e = einstieg(i, h, A, M, par)
            if not e:
                continue
            r = ausstieg(i, h, e[0], e[2], A, M, par, bis=bis)
            if not r:
                continue
            letzt = h
            s = stat.setdefault(i, [])
            s.append((r[0], max(-0.5, min(1.0, r[2] * GEBUEHR / e[0] - 1))))   # Ausreißer kappen (−50 % … +100 %)
    alle = [x for s in stat.values() for x in s]
    g_r = float(np.mean([x[1] for x in alle])) if alle else 0.1
    g_p = float(np.mean([x[0] in ("ziel", "kreuz") for x in alle])) if alle else 0.7
    return dict(stat=stat, g_r=g_r, g_p=g_p, n=len(alle))


def bewerten(i, kal, k=5):
    """→ (Wahrscheinlichkeit Gewinn-Ausstieg, erwartete Rendite je Gold, Fälle des Items), geschrumpft (k Pseudo-Fälle)."""
    s = kal["stat"].get(i, [])
    n = len(s)
    p = (sum(x[0] in ("ziel", "kreuz") for x in s) + k * kal["g_p"]) / (n + k)
    r = (sum(x[1] for x in s) + k * kal["g_r"]) / (n + k)
    return p, r, n


def einsatz_anteil(p, r):
    """E3: Anteil vom Gold für einen Kauf (Grenze 50 % bleibt)."""
    if r <= 0 or p < 0.55:
        return 0.0
    if p >= 0.8 and r >= 0.20:
        return 0.50
    if p >= 0.7 and r >= 0.10:
        return 0.30
    return 0.15


# ---------------------------------------------------------------- Ausgabe (Daten fürs Addon, wird erst nach Alex' Ja gelesen)

def main():
    ordner = sys.argv[1] if len(sys.argv) > 1 else "daten/113"
    H, ids, A = laden(ordner, max_tage=int(os.environ.get("GF_PROGNOSE_TAGE", "21")))
    sel = auswahl(A)
    A = A[sel]; ids = ids[sel]
    M = merkmale(H, A)
    n = len(H)
    IP = item_parameter(H, M, n)
    kal = kalibrieren(A, M, 0, n)
    try:
        kat = json.load(open(os.path.join(ordner, "basis", "gf_katalog.json"), encoding="utf-8"))
    except Exception:
        kat = {}
    raid_ids = {int(k) for k in kat.get("raid", {})}
    # 2.93.6: nur Stapelware (wie Dip 2.88.5) – Ausrüstung/Rezepte/Taschen hier aussortieren, weil das Spiel seltene Items oft
    # noch nicht kennt und sie im Addon sonst nicht prüfen kann
    try:
        stamm = json.load(open(os.path.join(ordner, "basis", "stamm.json"), encoding="utf-8"))
    except Exception:
        stamm = {}
    kein_stapel = {"Rüstung", "Waffe", "Rezept", "Behälter", "Schlüssel", "Köcher"}
    h = n - 1
    while h > 0 and np.sum(np.isfinite(A[:, h, F["min"]])) < 100:   # letzte Stunde mit Daten   # MINDESTPREIS-OK: nur: gibt es Daten in der Stunde
        h -= 1
    items = {}
    for i in range(len(ids)):
        nv = M["niveau"][i, h]
        if not np.isfinite(nv):
            continue
        p, r, nf = bewerten(i, kal)
        e = einstieg(i, h, A, M)
        if e and (stamm.get(str(int(ids[i]))) or {}).get("k") in kein_stapel:
            e = None
        x = dict(nv=round(math.exp(nv)), sig=round(float(M["sig"][i, h]), 3), z=round(float(M["z"][i, h]), 2)
                 if np.isfinite(M["z"][i, h]) else None,
                 hl=round(float(IP["hl"][i]), 1) if np.isfinite(IP["hl"][i]) else None,
                 rg=regime(IP["ac"][i], int(ids[i]) in raid_ids),
                 vt=round(float(M["vt"][i, h])) if np.isfinite(M["vt"][i, h]) else None,
                 kh=bool(M["kreuz_hoch"][i, h]), p=round(p, 2), r=round(r, 3), nf=nf)
        if e:
            x.update(kauf=round(e[0]), ziel=round(e[2]), anteil=einsatz_anteil(p, r),
                     menge=int(min(np.nan_to_num(A[i, h, F["stueck_bis_5pct"]], nan=1), (x["vt"] or 0) * 1.0)))
        items[str(int(ids[i]))] = x
    # #62/#63 Fokus (Bereich Tagesrhythmus): Top-Massenware im Tagestief/Tageshoch, ehrlicher Rückblick (fokus.py)
    try:
        import fokus as FK
        fok = FK.fokus(H[:h + 1], ids, A[:, :h + 1], F, stamm, raid_ids)
    except Exception as e:  # Fokus darf die Prognose nie verhindern
        print("Fokus fehlgeschlagen:", e); fok = []
    aus = dict(stand=H[h].strftime("%Y-%m-%dT%H:00Z"), version=1, fokus=fok, par=PAR, kal=dict(n=kal["n"], p=round(kal["g_p"], 3),
               r=round(kal["g_r"], 3)), items=items)
    ziel = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    for v in items.values():   # erwartetes Gold je Plan (nur Info; Rangfolge nach p × r, Walk-Forward 01.12.: Rang nach Gold war 5–10× schlechter)
        if "kauf" in v:
            v["eg"] = round(v["r"] * v["menge"] * v["kauf"])
    kauf = sorted((v for v in items.values() if "kauf" in v), key=lambda v: -v["p"] * v["r"])
    print(f"Prognose {aus['stand']}: {len(items)} Items, {len(kauf)} Kauf-Pläne; Lernfälle {kal['n']}, "
          f"Gewinn-Ausstieg {kal['g_p']:.0%}, Rendite je Plan {kal['g_r']:+.1%}")
    if ziel:
        with open(ziel, "w", encoding="utf-8") as f:
            json.dump(aus, f, ensure_ascii=False, separators=(",", ":"), default=float)


if __name__ == "__main__":
    main()
