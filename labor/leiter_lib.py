"""Gemeinsame Hilfen für die Leiter-Labore (#160, 07.12.): Stunden-Leitern aus daten/113/leiter/*.csv,
Kennzahlen (vp = 7-Tage-Verkaufspreis, vt = Verkäufe/Tag, vpmin = schlechtester Tag) und die Regel „an der Reihe“
(wie labor/vor_wand.py): ein eigenes Angebot zum Preis P gilt als verkauft, sobald das billigste fremde Angebot später > P ist."""
import csv, glob, json, os
from datetime import datetime

D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
GEBUEHR = 0.95


def kennzahlen():
    return {int(k): v for k, v in json.load(open(os.path.join(D, "kennzahlen.json"))).get("items", {}).items()}


def leitern(min_vt=20):
    """{item: [(stunde, [(p, q), ...], wand_preis|None, unter_wand|None), ...]} nach Zeit sortiert"""
    K = kennzahlen()
    S = {}
    for f in sorted(glob.glob(os.path.join(D, "leiter", "*.csv"))):
        for r in csv.DictReader(open(f)):
            i = int(r["item_id"])
            if not r["stufen"] or (K.get(i, {}).get("vt") or 0) < min_vt:
                continue
            t = datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600
            lv = [tuple(map(int, x.split(":"))) for x in r["stufen"].split()]
            S.setdefault(i, []).append((t, lv, int(r["wand_preis"]) if r["wand_preis"] else None,
                                        int(r["unter_wand"]) if r["unter_wand"] else None))
    for s in S.values():
        s.sort(key=lambda x: x[0])
    return S, K


def verkauft_nach(s, i, preis, max_h):
    """Stunden bis „an der Reihe“ (billigstes > preis) innerhalb max_h, sonst None"""
    t0 = s[i][0]
    for t, lv, *_ in s[i + 1:]:
        if t - t0 > max_h:
            return None
        if lv and lv[0][0] > preis:
            return t - t0
    return None


def billigstes_bei(s, i, h):
    """billigstes Angebot ~h Stunden nach Index i (letzte Leiter davor), sonst None"""
    t0, best = s[i][0], None
    for t, lv, *_ in s[i + 1:]:
        if t - t0 > h:
            break
        if lv:
            best = lv[0][0]
    return best


def hat_zukunft(s, i, h):
    return s[-1][0] - s[i][0] >= h


def tag(t):
    return datetime.utcfromtimestamp(t * 3600).strftime("%Y-%m-%d")


def lern_pruef(tage):
    """Walk-Forward: erste Hälfte der Tage = Lernen, zweite = Prüfen"""
    tage = sorted(set(tage))
    h = len(tage) // 2
    return set(tage[:h]), set(tage[h:])
