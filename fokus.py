"""Fokus Massenware (#62, Alex 01.12.2026 20:35): wenige Items im Tagesrhythmus handeln.

Je Item (Stapelware, >= 300 Verkäufe/Tag) aus den Stundendaten:
- Tagesprofil (Berlin-Zeit) des relativen p25-Preises -> 3-Std.-Fenster Tagestief (kaufen) und Tageshoch (verkaufen)
- Ziel = Median der p25-Preise im Hoch-Fenster der letzten 3 fertigen Tage, höchstens 115 % vom echten Verkaufspreis
  (Robuste Preise wie #42), Kaufgrenze = Ziel × 0,95 / 1,08 (nach AH-Gebühr mind. +8 %; Labor #63: 1,08 vor 1,05/1,10)
- ehrlicher Rückblick wie Tageshoch (waechter.py): je Tag kaufen zur ersten Stunde im Tief-Fenster, deren p10-Preis
  (billigste 10 % des Angebots – so bekommt man eine echte Menge, nicht nur 1–2 Stück zum Mindestpreis) unter der Grenze lag, Erfolg = in den 24 Std. danach >= 2 Stunden mit echten
  Verkäufen >= Ziel. Misserfolg zählt mit dem echten Verkaufspreis der 24 Std. danach (auch als Verlust).
- Erwartung je Stück = Mittel aller Fälle (Treffer und Fehlschläge), Risiko aus Quote und Preisniveau (Raid-Welle)
Rangfolge: erwarteter Gewinn bei 15g Einsatz (höchstens 30 Taschenplätze à 20 Stück, höchstens 20 % des Tagesabsatzes),
gewichtet mit dem Risiko. Das Addon rechnet Menge und Gewinn mit dem eigenen Einsatz und der echten Stapelgröße nach.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np

BERLIN = ZoneInfo("Europe/Berlin")
FOK = dict(min_vt=300, gebuehr=0.95, marge=1.08, deckel=1.15, absatz=0.20, budget=150000, plaetze=30, stapel=20,
           min_faelle=7, kauf_aufschlag=1.02, top=10, ziel_vk=False, anteil=None)
RISIKO_GEWICHT = {"niedrig": 1.0, "mittel": 0.7, "hoch": 0.4}


def _fenster(prof):
    w = [np.nanmean([prof[(h + k) % 24] for k in range(3)]) for h in range(24)]
    return int(np.nanargmin(w)), int(np.nanargmax(w))


def fokus(H, ids, A, F, stamm=None, raid_ids=(), par=FOK, diag=None):
    stamm = stamm or {}
    diag = {} if diag is None else diag
    lok = [t.replace(tzinfo=dt.timezone.utc).astimezone(BERLIN) if t.tzinfo is None else t.astimezone(BERLIN) for t in H]
    hb = np.array([t.hour for t in lok])
    tag = np.array([t.strftime("%Y-%m-%d") for t in lok])
    tage = sorted(set(tag))
    heute = tage[-1]
    n = len(H)
    out = []
    for i in range(len(ids)):
        iid = int(ids[i])
        st = stamm.get(str(iid)) or {}
        # nur Handwerkswaren (Kräuter, Leder, Stoff, Fleisch, Erz …): Massenware im Sinne von Alex; Raid-Katalog bleibt beim
        # Raid-Vorrat (der hält bis zum Raid – Fokus will am nächsten Tag verkaufen, das würde sich beißen)
        if st.get("k") != "Handwerkswaren" or iid in raid_ids:
            continue
        p = A[i, :, F["p25"]].astype(float)
        mn = A[i, :, F["min"]].astype(float)   # MINDESTPREIS-OK: Kaufpreis-Untergrenze (Mindestpreis +2 %), Kauf zu p10
        p10 = A[i, :, F["p10"]].astype(float)
        kp = np.fmax(p10, mn * par["kauf_aufschlag"])   # Kaufpreis für eine echte Menge: billigste 10 % des Angebots
        b5 = A[i, :, F["stueck_bis_5pct"]].astype(float)
        vs = A[i, :, F["verkauf_schaetzung"]].astype(float)
        vpm = A[i, :, F["verkauf_preis_median"]].astype(float)
        last7 = np.arange(n) >= n - 168
        nv = np.sum(np.isfinite(vs[last7]))
        vt = np.nansum(vs[last7]) / max(1, nv) * 24
        if not np.isfinite(vt) or vt < par["min_vt"] or np.sum(np.isfinite(p)) < 24 * 7:
            continue
        rel = np.full(n, np.nan)
        for d in tage:
            m = tag == d
            med = np.nanmedian(p[m]) if np.isfinite(p[m]).any() else np.nan
            if np.isfinite(med) and med > 0:
                rel[m] = p[m] / med
        prof = np.array([np.nanmedian(rel[hb == h]) if np.isfinite(rel[hb == h]).any() else np.nan for h in range(24)])
        if not np.isfinite(prof).all():
            continue
        lo, hi = _fenster(prof)
        # #68: Verkaufs-Fenster aus ECHTEN Verkäufen (wann Käufer am meisten zahlen) – gleiche Regel wie Tageshoch im Wächter
        vrel = np.full(n, np.nan)
        for d in tage:
            m = (tag == d) & (vs > 0) & np.isfinite(vpm)
            if m.sum() >= 4:
                vrel[m] = vpm[m] / np.nanmedian(vpm[m])
        vprof = np.array([np.nanmean(vrel[hb == h]) if np.isfinite(vrel[hb == h]).any() else np.nan for h in range(24)])
        if np.isfinite(vprof).sum() >= 12:
            w3 = [np.nanmean([vprof[(h + k) % 24] for k in range(3)]) for h in range(24)]
            hi = int(np.nanargmax(w3))
        tief = np.isin(hb, [(lo + k) % 24 for k in range(3)])
        hoch = np.isin(hb, [(hi + k) % 24 for k in range(3)])
        # Ziel je Tag = Median p25 im Hoch-Fenster dieses Tages
        hoch_tag = {d: np.nanmedian(p[(tag == d) & hoch]) for d in tage if np.isfinite(p[(tag == d) & hoch]).any()}
        if par.get("ziel_vk"):   # #148 G: Ziel aus ECHTEN Verkäufen im Hoch-Fenster statt aus Angebotspreisen (p25)
            hoch_tag = {d: np.nanmedian(vpm[(tag == d) & hoch & (vs > 0)]) for d in tage if np.isfinite(vpm[(tag == d) & hoch & (vs > 0)]).any()}
        vk_tag = {d: np.nanmedian(vpm[(tag == d) & (vs > 0)]) for d in tage if np.isfinite(vpm[(tag == d) & (vs > 0)]).any()}
        fertig = [d for d in tage if d != heute]
        # ehrlicher Rückblick
        faelle, gut, erg = 0, 0, []
        for j in range(3, len(tage)):
            vor = [d for d in tage[j - 3:j] if d in hoch_tag]
            vkv = [vk_tag[d] for d in tage[j - 3:j] if d in vk_tag]
            if len(vor) < 2 or not vkv:
                continue
            ziel = float(np.median([hoch_tag[d] for d in vor]))
            ziel = min(ziel, float(np.median(vkv)) * par["deckel"])
            kg = ziel * par["gebuehr"] / par["marge"]
            idx = np.where((tag == tage[j]) & tief & np.isfinite(kp) & (kp <= kg))[0]
            if not len(idx):
                continue
            k0 = idx[0]
            if k0 + 24 >= n:
                continue        # Ergebnis noch offen
            kauf = kp[k0]
            fut = slice(k0 + 1, k0 + 25)
            v = vpm[fut][(vs[fut] > 0) & np.isfinite(vpm[fut])]
            faelle += 1
            if par.get("anteil"):   # #148 G: ehrlich – nur der eigene Anteil am Absatz zum Ziel geht zum Ziel weg, Rest zum Median
                vv, vn = vpm[fut], vs[fut]; ok = (vn > 0) & np.isfinite(vv)
                n_eig = max(1.0, min(par["budget"] / max(kauf, 1), vt * par["absatz"]))
                zum_ziel = min(n_eig, float(np.nansum(vn[ok & (vv >= ziel)])) * par["anteil"])
                rest = float(np.median(vv[ok])) if ok.any() else kauf * 0.9
                stk = (zum_ziel * ziel + (n_eig - zum_ziel) * min(rest, ziel)) / n_eig
                if zum_ziel >= n_eig * 0.5: gut += 1
                erg.append(stk * par["gebuehr"] - kauf)
            elif np.sum(v >= ziel) >= 2:
                gut += 1
                erg.append(ziel * par["gebuehr"] - kauf)
            else:
                ref = float(np.median(v)) if len(v) else kauf * 0.9
                erg.append(min(ref, ziel) * par["gebuehr"] - kauf)
        if faelle < par["min_faelle"]:
            diag[iid] = "nur %d Fälle mit Preis unter Grenze" % faelle
            continue
        e_stk = float(np.mean(erg))
        quote = gut / faelle
        if e_stk <= 0:
            diag[iid] = "Rückblick im Mittel Verlust (%d/%d, %.0fc/Stk)" % (gut, faelle, e_stk)
            continue
        diag[iid] = "ok %d/%d, %.0fc/Stk" % (gut, faelle, e_stk)
        # Plan für heute
        vor = [d for d in fertig[-3:] if d in hoch_tag]
        vkv = [vk_tag[d] for d in fertig[-7:] if d in vk_tag]
        if len(vor) < 2 or not vkv:
            continue
        ziel = min(float(np.median([hoch_tag[d] for d in vor])), float(np.median(vkv)) * par["deckel"])
        kb = ziel * par["gebuehr"] / par["marge"]
        # Preisniveau jetzt (letzte 3 Std.) gegen 14 Tage – Raid-/Ereignis-Welle = Risiko
        letzt = p[-3:][np.isfinite(p[-3:])]
        basis = p[-14 * 24:][np.isfinite(p[-14 * 24:])]
        lv = float(np.median(letzt) / np.median(basis)) if len(letzt) and len(basis) else 1.0
        if quote < 0.7 or lv > 1.30:
            ri = "hoch"
        elif quote < 0.85 or lv > 1.15:
            ri = "mittel"
        else:
            ri = "niedrig"
        angebot = np.nanmedian(b5[tief & last7]) if np.isfinite(b5[tief & last7]).any() else 0
        mx = int(min(vt * par["absatz"], max(angebot, 1) * 3))
        menge = int(min(par["budget"] / kb, mx, par["plaetze"] * par["stapel"]))
        if menge < 1:
            continue
        g = menge * e_stk
        out.append(dict(id=iid, kb=int(kb), z=int(ziel), th=[lo, (lo + 3) % 24], hh=[hi, (hi + 3) % 24],
                        q=round(quote * 100), n=faelle, e=round(e_stk, 1), lv=round(lv * 100), ri=ri, mx=mx,
                        vt=int(vt), raid=iid in raid_ids, g=int(g), s=round(g * RISIKO_GEWICHT[ri])))
    out.sort(key=lambda x: -x["s"])
    return out[:par["top"]]
