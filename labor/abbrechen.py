"""#160 Regel „abbrechen“ (Alex 06.12. 22:11: Kriecherfleisch „Abbrechen“ mit −14s). Heute: eigenes Angebot unterboten →
abbrechen & neu einstellen bei Markt-Fall seit Tagen oder > 30 % über dem Markt, sonst warten.
Je Item/Stunde (Leitern, vt ≥ 20/Tag): eigenes Angebot P = billigstes × (1 + u), u = 3/10/20/30/50 % (so weit wurdest du unterboten).
  warten:    verkauft zu P, wenn „an der Reihe“ in der Restlaufzeit (12 Std.); sonst läuft ab → neu zum billigsten − 1c, Anzahlung erneut.
  abbrechen: Anzahlung weg, sofort neu zum billigsten − 1c (an der Reihe in 24 Std.?), sonst noch einmal neu wie oben.
Erlös nach Gebühr und Anzahlung (2 % vom Einstellpreis je Einstellen, wie GF.FENSTER.anzMax) in % vom Markt (billigstes) – Fenster 36 Std.,
nicht verkauft = 0. Gruppe „Markt fällt“ = billigstes heute ≥ 10 % unter dem vor 24 Std. Walk-Forward über die Tage."""
from collections import defaultdict
import leiter_lib as L

ANZ = 0.02
S, K = L.leitern()


def nachher(s, i, h0, preis_fn, fenster):
    """nach h0 Stunden neu einstellen zum dann billigsten − 1c; verkauft innerhalb fenster? -> Erlös"""
    j = next((k for k in range(i, len(s)) if s[k][0] - s[i][0] >= h0 and s[k][1]), None)
    if j is None:
        return 0.0, 0.0
    p = preis_fn(s[j][1])
    h = L.verkauft_nach(s, j, p, fenster)
    return (p * L.GEBUEHR if h is not None else 0.0), p * ANZ


G = defaultdict(lambda: [0, 0.0, 0.0, 0, 0])            # n, warten, abbrechen, warten verkauft, abbrechen verkauft
WF = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0]))
for item, s in S.items():
    for i, (t, lv, *_) in enumerate(s):
        if not lv or not L.hat_zukunft(s, i, 36):
            continue
        m = lv[0][0]
        if m < 20:
            continue
        vor = next((x for x in reversed(s[:i]) if 22 <= t - x[0] <= 26 and x[1]), None)
        faellt = bool(vor and m <= vor[1][0][0] * 0.90)
        for u in (0.03, 0.10, 0.20, 0.30, 0.50):
            P = int(m * (1 + u))
            # warten
            h = L.verkauft_nach(s, i, P, 12)
            if h is not None:
                w, wv = P * L.GEBUEHR, 1
            else:
                e, a = nachher(s, i, 12, lambda lv2: lv2[0][0] - 1, 24); w, wv = e - a, int(e > 0)
            # abbrechen (Anzahlung des alten Angebots ist weg, neues kostet wieder)
            a_neu = m - 1
            h2 = L.verkauft_nach(s, i, a_neu, 24)
            if h2 is not None:
                ab, av = a_neu * L.GEBUEHR - a_neu * ANZ, 1
            else:
                e, a = nachher(s, i, 24, lambda lv2: lv2[0][0] - 1, 12); ab, av = e - a - a_neu * ANZ, int(e > 0)
            g = f"{'Markt fällt' if faellt else 'Markt ruhig':11s} · {int(u*100):2d} % unterboten"
            x = G[g]; x[0] += 1; x[1] += w / m; x[2] += ab / m; x[3] += wv; x[4] += av
            y = WF[g][L.tag(t)]; y[0] += 1; y[1] += w / m; y[2] += ab / m
print(f"{'Fall':30s} {'Fälle':>6} {'warten':>8} {'abbrechen':>9} {'verkauft w/a':>13}   (Erlös in % vom Marktpreis, 36 Std.)")
for g in sorted(G):
    n, w, a, wv, av = G[g]
    if n < 30:
        continue
    besser = "abbrechen" if a > w * 1.01 else "warten" if w > a * 1.01 else "gleich"
    print(f"{g:30s} {n:6d} {w/n*100:7.0f}% {a/n*100:8.0f}% {wv/n*100:6.0f}%/{av/n*100:3.0f}%   → {besser}")
tage = {d for g in WF for d in WF[g]}
lern, pruef = L.lern_pruef(tage)
diff, npf, wahl = 0.0, 0, {}
for g, T in WF.items():
    lw = sum(v[1] for d, v in T.items() if d in lern); la = sum(v[2] for d, v in T.items() if d in lern)
    wahl[g] = "abbrechen" if la > lw else "warten"
    pw = sum(v[1] for d, v in T.items() if d in pruef); pa = sum(v[2] for d, v in T.items() if d in pruef)
    npf += sum(v[0] for d, v in T.items() if d in pruef)
    # heutige Regel: abbrechen bei Markt-Fall oder > 30 % über Markt
    heute_ab = g.startswith("Markt fällt") or int(g.split("·")[1].split("%")[0]) > 30
    diff += (pa if wahl[g] == "abbrechen" else pw) - (pa if heute_ab else pw)
ab_g = sorted(g for g, v in wahl.items() if v == "abbrechen")
print(f"Walk-Forward (Lernen {min(lern)}–{max(lern)}, Prüfen {min(pruef)}–{max(pruef)}): abbrechen gewählt bei {len(ab_g)} von {len(wahl)} Fällen "
      f"({'; '.join(x.replace('  ', ' ') for x in ab_g[:4])}{' …' if len(ab_g) > 4 else ''}) · im Prüfteil {diff/max(1,npf)*100:+.1f} Prozentpunkte je Fall gegen die heutige Regel ({npf} Fälle)")
print("Schwächen: Anzahlung pauschal 2 % (echte hängt vom Händlerpreis ab); „an der Reihe“ optimistisch; Restlaufzeit pauschal 12 Std.; noch keine echten eigenen Angebote (E| ab 3.2.7) als Gegenprobe")
