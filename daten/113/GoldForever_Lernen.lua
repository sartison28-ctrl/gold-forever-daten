-- Gold Forever Lern-Datei (Wochenanalyse, Claude) – stand = Zeitpunkt der Analyse (UTC). Nicht von Hand bearbeiten.
-- kaufH/verkH = billigstes/teuerstes 4-Std.-Fenster je Item (GitHub-Stundendaten 15.–23.11., p10 je Stunde relativ zum Tagesmedian, Ortszeit).
-- Quelle: claude/wochenanalyse-2026-11-23.md + Investment Alex 23.11. (Instabiler Ausloeser). Gilt bis zur naechsten Analyse (Mo 30.11.).
GoldForeverLernen = {stand = "2026-11-23T18:50Z", t = 1795459800, standText = "Mo 23.11.",
waechter = { t = 1796075611, text = "30.11. 22:55" },
regel = {
  -- 2.81 (Backtest 27.11.): Rabatt-Staffel, Preissturz bei liquiden Items = Kaufchance (Wochenanalyse stellt nach)
  kauf = { minPreis = 100, minStueck = 25, minProzent = 15, minGewinn = 10000, maxStueck = 250, maxBewaehrt = 400, trend = -15,
    grenze = 15, tief = 30, tiefUmsatz = 50, sturz = 25, sturzUmsatz = 200, mengeMax = 2, minUmsatz = 20, wenigUmsatz = 50, wenigRabatt = 25 },
  invest = { basis = 1, trendAnteil = 25, trendKp = 95 },
  verkauf = { ladenStd = 12, ladenEinst = 3, frist = 24, verlustMax = 10 }, -- 2.84: Ladenhueter-Regel (Analyse Verkaufen 27.11., OK Alex) -- 2.81: Grenzen vom aktuellen Niveau, kleiner Einstieg bei Trend
  trend = { m0 = 120, tr3 = 10 }, -- 2.80: Trend-Item automatisch (24 Std. >= 120 % vom 7-Tage-Median und 3-Tage-Trend >= +10 %)
  sniper = { margeFels = 10, felsSpanne = 110, felsUmsatz = 5000, spanneFisch = 125 },
  waechter = { zyklusQuote = 40 }, -- 29.11. 22:20: Zyklus-Quote jetzt ehrlich (Preis <= kaufBis UND Verkauf >= Ziel), Prüfstand Variante G
  dip = { flut = 225, tiefs = 1, erh = 50, minGewinn = 1000, fall = 4, rabatt = 15, minUmsatz = 10 }, -- 29.11. 22:30 Kombi-Suche (Prüfen 260 statt 188 Käufe, 96g statt 71g, Quote 91,9 %, Verl. −5,7g statt −5,0g)
},
aenderungen = {
  { t = 1796078293, k = "item/plan (W6)", alt = "264085 bewaehrt + Plan immer · 5631 vorsicht · 2319 trend steigt", neu = "264085 neutral, Plan-Eintrag weg · 5631 ohne Vorsicht · 2319 ohne Trend", erwartung = "Instabiler Auslöser verkauft mit Gewinn statt aufs Ziel zu warten (Woche: 6 Verkäufe -58s); Wuttrank wieder kaufbar", beleg = "Wochenanalyse 30.11.: 264085 10/15 (67 %), 6 Abbrüche; 5631 8/10 (+60s); N4 verworfen (Hoch -12 %)", von = "LOGIK nach „ja alle“ (W1–W8) von Alex 30.11. 23:33" },
  { t = 1796077500, k = "dip.flut/minUmsatz", alt = "flut 200 · minUmsatz 20", neu = "flut 225 · minUmsatz 10", erwartung = "Labor Prüfen zusammen: 518 statt 463 Käufe, 540g statt 473g, Quote 90,7 %, Verluste -47g statt -41g", beleg = "Wächter 30.11. V1+V2, Kombination LOGIK 23:05", von = "LOGIK nach „ja V1, V2“ von Alex 23:22" },
  { t = 1795991400, k = "dip.erh/tiefs", alt = "erh 70 · tiefs 2", neu = "erh 50 · tiefs 1", erwartung = "Prüfen 260 statt 188 Käufe, +96g statt +71g, Quote 91,9 %, Verluste −5,7g statt −5,0g", beleg = "Labor-Kombination 29.11. 22:30 (80 Kombinationen)", von = "LOGIK auf Wunsch Alex" },
  { t = 1795990800, k = "waechter.zyklusQuote", alt = 70, neu = 40, erwartung = "Zyklen kaufbar: Treffer je Fenster-Scan 9 % -> 19 %, ca. 3g -> 6g/Tag", beleg = "Prüfstand zyk3 29.11. 22:15 (7 Testtage, kaufBis = Median der Stunden-Mindestpreise)", von = "LOGIK auf Wunsch Alex" },
  { t = 1795982044, k = "dip.*", alt = "flut 175 · tiefs 3 · erh 80 · minGewinn 2000 · fall 3", neu = "flut 200 · tiefs 2 · erh 70 · minGewinn 1000 · fall 4", erwartung = "Prüfen 181 statt 96 Käufe, +67g statt +54g, Quote 92,8 %, Verluste −5,1g statt −3,6g", beleg = "Labor 29.11. 20:55 (Kombination)", von = "LOGIK auf Wunsch Alex" },
  { t = 1795967370, k = "dip.flut", alt = 150, neu = 175, erwartung = "Lernen +10g 91s 56c, Prüfen +4g 57s 96c, Quote 92.2 %", beleg = "Labor 29.11.", von = "Wächter" },
},
-- 2.81: Bericht (Waechter/Analyse) – Addon zeigt ihn einmal im Chat, /gf bericht zeigt alles
bericht = { t = 1796076327, von = "Wochenanalyse", text = "Mo 30.11.",
  gut = "Woche 62g 5s realisiert (Flip 18g 14s, Sniper 12g 16s, eigene Ware 11g 18s, Dip 10g 60s, Invest 5g 52s); Dip 22/22 und Flip 32/34 mit Gewinn; 2.89-Käufe: alle 6 fertig verkauften mit Gewinn",
  schlecht = "Zyklus-Kauf Essenz des Feuers 14 Stk. liegt unter Einkauf (-63s); Instabiler Auslöser nur 10/15 mit Gewinn; 35 von 48 Vorschlägen nicht gekauft, obwohl der Preis danach stieg",
  tun = "Vorschläge W1-W8 im Chat beantworten (z. B. ja W1, W2) - ohne Antwort bleibt alles; Ware unten einstellen, nicht nachkaufen",
  item = {
    [13724] = "Angereicherter Manakeks: 184 Stk. im AH zu 13s 51c - so lassen, nicht unter 12s 9c (Einkauf 11s 48c), Ziel 16s 83c ist zu hoch",
    [7078] = "Essenz des Feuers: 14 Stk. (Zyklus, gekauft 1g 4s 99c), Markt 1g 5s 75c - halten bis Preis über 1g 10s 52c, nicht nachkaufen",
    [249429] = "Makellose Schuppe: 30 Stk. (gekauft 14s 99c), Markt 13s 97c - halten, Gewinnschwelle 15s 78c",
    [10514] = "Mithrilschrapnellbombe: 122 Stk. im AH zu 14s 96c - Ziel war 9s 89c, bei Bedarf bis 9s 50c senken (Einkauf 7s 99c)",
    [8394] = "Basiliskengehirn: 26 Stk. im AH zu 1g 53s 7c - über 115 % vom Wochenpreis (1g 17s 85c) - wenn es nicht weggeht, auf höchstens 1g 35s senken, nicht unter 95s 3c",
  },
},
-- s = bewaehrt | vorsicht (aus allen Geschaeften der Woche)
item = {
  [8170] = { s = "bewaehrt", g = "Leder" },        -- Unverwuestliches Leder +30g 13s, 230/230 Treffer
  [4338] = { s = "bewaehrt", g = "Stoffe" },       -- Magiestoff +4g 76s, 31/31
  [4304] = { s = "bewaehrt", g = "Leder" },        -- Dickes Leder +4g 29s, 35/35, Aufwaertstrend
  [7067] = { s = "bewaehrt", g = "Woche" },        -- Elementarerde +2g 82s, Di -> Sa
  [8167] = { s = "vorsicht" },   -- Schildkroetenschuppe (Absturz, 0/3)
  [277501] = { s = "vorsicht" }, -- Schriftrolle der Durchdringung: Grosser Frost (-65 %)
  [279982] = { s = "vorsicht" },
  [4480] = { s = "vorsicht" },
  [250069] = { s = "vorsicht" },
  [18255] = { s = "vorsicht" },  -- Runn-Tum-Knolle
  [248688] = { s = "vorsicht" }, -- Abgefangene Kiste: Textilien des Gesellen
  [13889] = { s = "vorsicht" },  -- Roher Weissschuppenlachs
  [249274] = { s = "vorsicht" }, -- Wuergerebe (faellt die ganze Woche)
  [6358] = { s = "vorsicht" },   -- Oeliges Schwarzmaul (faellt)
  [14047] = { s = "vorsicht" },  -- Runenstoff (faellt)
  [1015] = { s = "vorsicht", g = "Wächter 27.11.: geflutet (2,2x üblich), Preis fällt", bis = 1795967531 }, -- Magere Wolfflanke
  [13447] = { s = "vorsicht", g = "Wächter 27.11.: Einbruch (79 % vom 7-Tage-Median, Trend -21 %)" }, -- Elixier der Weisen
  [13930] = { s = "vorsicht", g = "Wächter 27.11.: geflutet (2,1x üblich), Preis fällt", bis = 1795967531 }, -- Rotkiemenfilet
  [213546] = { s = "vorsicht", g = "Wächter 27.11.: geflutet (2,2x üblich), Preis fällt", bis = 1795967531 }, -- Schriftrolle: SCHUBIDU
  [248686] = { s = "vorsicht", g = "Wächter 27.11.: 2 Verluste in Folge" }, -- Abgefangene Kiste: Kräuter des Gesellen
},
plan = {
  stand = "Analyse Mo 23.11.", kaufH = { 19, 1 }, verkH = { 10, 14 },
  items = {
    { id = 7067, g = "Woche", kauf = "Di Mi", verk = "Sa So", kp = 88, vp = 112, max = 400, kaufH = { 18, 22 }, verkH = { 23, 3 } },
    { id = 2592, g = "Woche", kauf = "Di Mi Do", verk = "Fr", kp = 85, vp = 110, max = 250, kaufH = { 23, 3 }, verkH = { 13, 17 } },
    { id = 2319, g = "Woche", kauf = "Di Mi", verk = "Fr", kp = 85, vp = 110, max = 250, kaufH = { 23, 3 }, verkH = { 12, 16 } },
    { id = 8839, g = "Woche", trend = "steigt", kauf = "Di Mi", verk = "Sa So", kp = 90, vp = 110, max = 150, kaufH = { 21, 1 }, verkH = { 14, 18 } },
    { id = 13465, g = "Woche", kauf = "Fr", verk = "Di", kp = 90, vp = 112, max = 150, kaufH = { 14, 18 }, verkH = { 0, 4 } },
    { id = 13463, g = "Woche", kauf = "Fr", verk = "Di", kp = 90, vp = 110, max = 150, kaufH = { 6, 10 }, verkH = { 22, 2 } },
  },
},
}
