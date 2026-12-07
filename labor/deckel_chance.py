"""#173 (Alex 07.12. 09:19, Trank des Zauberschlags: GF stellt für 3s82 ein, billigstes 4s99 – „wie hoch ist die Chance, bei
3,82s und bei 4,99s verkauft zu werden?“). Fälle aus den Stunden-Leitern: billigstes Angebot > 130 % vom üblichen VK (Ausreißer-
Deckel greift), vt ≥ 20/Tag. Zwei Wege für dieselbe Ware (Menge = 10 % bzw. 40 % vom Tagesabsatz):
  D: Deckel  = üblicher VK × 1,15 − 1c (heute in GF)
  M: Markt   = billigstes − 1c
  Mitte      = halb zwischen beiden
Verkauf (beide stehen vorn): je Stunde verkauft sich der Stundenabsatz (vt/24) an den, der vorn steht; ein Angebot verliert den Platz,
sobald ein fremdes Angebot darunter auftaucht (billigstes der Leiter < eigener Preis), dann zählt nur noch „an der Reihe“
(billigstes später wieder > eigener Preis). Erlös nach Gebühr in % vom Deckel-Weg, unverkaufter Rest nach 24/48 Std. = 0.
Walk-Forward: Wahl D/M je Aufschlags-Gruppe auf den ersten Tagen, Prüfung auf den späteren."""
from collections import defaultdict
import leiter_lib as L

S, K = L.leitern()


def verkauf(s, i, preis, menge, vt, h_max):
    """verkaufte Stück in h_max Stunden"""
    t0, rest, vorn, letzt = s[i][0], menge, True, s[i][0]
    for t, lv, *_ in s[i + 1:]:
        if t - t0 > h_max or rest <= 0:
            break
        if lv and lv[0][0] < preis:
            vorn = False
        elif lv and lv[0][0] > preis:
            vorn = True
        if vorn:
            rest -= vt / 24 * (t - letzt)
        letzt = t
    return menge - max(0, rest)


G = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]))   # gruppe -> tag -> [n, D24, M24, D48, M48]
for item, s in S.items():
    k = K.get(item, {}); vp, vt = k.get("vp") or 0, k.get("vt") or 0
    if vp <= 0 or vt < 20:
        continue
    letzt = -99
    for i, (t, lv, *_) in enumerate(s):
        if not lv or lv[0][0] <= vp * 1.30 or t - letzt < 6 or not L.hat_zukunft(s, i, 48):
            continue
        letzt = t
        d, m = int(vp * 1.15) - 1, lv[0][0] - 1
        if d <= 0:
            continue
        auf = lv[0][0] / vp
        for anteil in (0.10, 0.40):
            menge = max(1, int(vt * anteil))
            g = f"{'130–150' if auf < 1.5 else '150–200' if auf < 2 else '≥200'} % vom VK · Menge {int(anteil*100)} %"
            x = G[g][L.tag(t)]; x[0] += 1
            basis = menge * d
            mi = (d + m) // 2
            for j, h in ((1, 24), (3, 48)):
                x[j] += verkauf(s, i, d, menge, vt, h) * d / basis
                x[j + 1] += verkauf(s, i, m, menge, vt, h) * m / basis
            x[5] += verkauf(s, i, mi, menge, vt, 24) * mi / basis; x[6] += verkauf(s, i, mi, menge, vt, 48) * mi / basis
print(f"{'Fall (billigstes über üblich)':32s} {'Fälle':>6} {'D 24h':>6} {'M 24h':>6} {'D 48h':>6} {'M 48h':>6} {'Mitte48':>7}   (Erlös in % vom Deckel-Weg, wenn alles verkauft = 100 %)")
for g in sorted(G):
    T = G[g]; n = sum(v[0] for v in T.values())
    if n < 20:
        continue
    s_ = [sum(v[j] for v in T.values()) / n * 100 for j in (1, 2, 3, 4, 6)]
    print(f"{g:32s} {n:6d} {s_[0]:5.0f}% {s_[1]:5.0f}% {s_[2]:5.0f}% {s_[3]:5.0f}% {s_[4]:6.0f}%   → {'Markt' if s_[3] > s_[2] * 1.02 else 'Deckel' if s_[2] > s_[3] * 1.02 else 'gleich'}")
tage = {d for g in G for d in G[g]}
lern, pruef = L.lern_pruef(tage)
diff = npf = 0
wahl = {}
for g, T in G.items():
    wahl[g] = "M" if sum(v[4] for d, v in T.items() if d in lern) > sum(v[3] for d, v in T.items() if d in lern) else "D"
    for d, v in T.items():
        if d in pruef:
            diff += (v[4] if wahl[g] == "M" else v[3]) - v[3]; npf += v[0]
print(f"Walk-Forward (Lernen {min(lern)}–{max(lern)}, Prüfen {min(pruef)}–{max(pruef)}): Markt-Preis gewählt in {sum(1 for v in wahl.values() if v == 'M')} von {len(wahl)} Gruppen · "
      f"Prüfteil {diff/max(1,npf)*100:+.1f} Prozentpunkte je Fall gegen den Deckel ({npf} Fälle)")
print("Schwächen: üblicher VK = heutiger 7-Tage-Wert (nicht der damalige); Käufer kaufen hier immer beim Vordersten; nur 6–7 Tage Leitern; Gegenprobe mit echten eigenen Angeboten (E|) folgt")
