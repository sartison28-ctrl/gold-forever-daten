-- Gold Forever Lern-Datei (Wochenanalyse, Claude) – stand = Zeitpunkt der Analyse (UTC). Nicht von Hand bearbeiten.
-- kaufH/verkH = billigstes/teuerstes 4-Std.-Fenster je Item (GitHub-Stundendaten 15.–23.11., p10 je Stunde relativ zum Tagesmedian, Ortszeit).
-- Quelle: claude/wochenanalyse-2026-11-23.md + Investment Alex 23.11. (Instabiler Ausloeser). Gilt bis zur naechsten Analyse (Mo 30.11.).
GoldForeverLernen = {stand = "2026-11-23T18:50Z", t = 1795459800, standText = "Mo 23.11.",
waechter = { t = 1795881225, text = "28.11. 16:53" },
regel = {
  -- 2.81 (Backtest 27.11.): Rabatt-Staffel, Preissturz bei liquiden Items = Kaufchance (Wochenanalyse stellt nach)
  kauf = { minPreis = 100, minStueck = 25, minProzent = 15, minGewinn = 10000, maxStueck = 250, maxBewaehrt = 400, trend = -15,
    grenze = 15, tief = 30, tiefUmsatz = 50, sturz = 25, sturzUmsatz = 200, mengeMax = 2, minUmsatz = 20, wenigUmsatz = 50, wenigRabatt = 25 },
  invest = { basis = 1, trendAnteil = 25, trendKp = 95 },
  verkauf = { ladenStd = 12, ladenEinst = 3, frist = 24, verlustMax = 10 }, -- 2.84: Ladenhueter-Regel (Analyse Verkaufen 27.11., OK Alex) -- 2.81: Grenzen vom aktuellen Niveau, kleiner Einstieg bei Trend
  trend = { m0 = 120, tr3 = 10 }, -- 2.80: Trend-Item automatisch (24 Std. >= 120 % vom 7-Tage-Median und 3-Tage-Trend >= +10 %)
  sniper = { margeFels = 10, felsSpanne = 110, felsUmsatz = 5000, spanneFisch = 125 },
},
-- 2.81: Bericht (Waechter/Analyse) – Addon zeigt ihn einmal im Chat, /gf bericht zeigt alles
bericht = { t = 1795881225, von = "Wächter", text = "Sa 28.11.",
  gut = "10g 67s Gewinn seit gestern (Magiestoff +5g 61s, Kryoschlag-Schriftrolle +3g 22s); 7 Tage 71g 71s, 155 von 174 Verkäufen im Plus",
  schlecht = "Wächter senkt Ziele auf Momentpreis (Magiestoff 3s 20c, Wolfsfleisch 2s 52c) – zu tief · Schrapnellbombe steht zu 1g 77s 87c · 150 Bergsilberweisling nicht im Bestand",
  tun = "18-21 Uhr Dickes Leder bis 5s 70c · 21-24 Uhr Unverwüstliches Leder bis 17s 49c · So 7 Uhr Kriegsbärenleder und Alteraclochkäse suchen · Schrapnellbombe neu einstellen",
  item = {
    [4304] = "Zyklus: heute 18-21 Uhr kaufen bis 5s 70c, verkaufen 12-15 Uhr ab 8s 32c (Quote 90 %)",
    [8170] = "Zyklus: heute 21-24 Uhr kaufen bis 17s 49c, So 9-12 Uhr verkaufen ab 21s 81c (Quote 80 %); Markt 2x voll – halbe Menge",
    [4234] = "Zyklus: 21-24 Uhr nur wenn bis 2s 0c, verkaufen 15-18 Uhr ab 3s 38c (Quote 100 %)",
    [264088] = "Ladenhüter: steht zu 1g 77s 87c, Markt 77s 97c – für 77s 96c neu einstellen (gekauft 60s 88c)",
    [264085] = "Investment halten bis Raid-Verkauf 8.-10.12.; echter VK 69s, nicht über 79s 35c planen",
    [13465] = "150 Stk. (gekauft 11s 49c) nicht in Taschen/AH – Bank/Post prüfen; Verkauf Di, 12s 63c bis 14s 4c",
    [12203] = "AH 3s 72c passt (echter VK 3s 58c) – Wächter-Ziel 2s 52c zu tief, nicht nachgeben",
    [3390] = "Markt 5,7x geflutet – 29 im AH zu 14s 7c reichen, nicht weiter herstellen",
    [15419] = "verpasst: 93 Stk. zu 35s um 7 Uhr (echter VK 61s 99c) – morgens suchen, kaufen bis 50s",
    [8932] = "verpasst: 542 Stk. zu 2s 94c um 7 Uhr (echter VK 5s 76c) – morgens suchen, kaufen bis 4s 50c",
  },
},
-- s = bewaehrt | vorsicht (aus allen Geschaeften der Woche)
item = {
  [8170] = { s = "bewaehrt", g = "Leder" },        -- Unverwuestliches Leder +30g 13s, 230/230 Treffer
  [4338] = { s = "bewaehrt", g = "Stoffe" },       -- Magiestoff +4g 76s, 31/31
  [4304] = { s = "bewaehrt", g = "Leder" },        -- Dickes Leder +4g 29s, 35/35, Aufwaertstrend
  [7067] = { s = "bewaehrt", g = "Woche" },        -- Elementarerde +2g 82s, Di -> Sa
  [264085] = { s = "bewaehrt", g = "Verfügungen" }, -- Handwerksverfuegung: Instabiler Ausloeser 50s -> 82-84s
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
  [5631] = { s = "vorsicht", g = "Wächter 27.11.: 2 Verluste in Folge" }, -- Wuttrank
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
    { id = 2319, g = "Woche", trend = "steigt", kauf = "Di Mi", verk = "Fr", kp = 85, vp = 110, max = 250, kaufH = { 23, 3 }, verkH = { 12, 16 } },
    { id = 8839, g = "Woche", trend = "steigt", kauf = "Di Mi", verk = "Sa So", kp = 90, vp = 110, max = 150, kaufH = { 21, 1 }, verkH = { 14, 18 } },
    { id = 13465, g = "Woche", kauf = "Fr", verk = "Di", kp = 90, vp = 112, max = 150, kaufH = { 14, 18 }, verkH = { 0, 4 } },
    { id = 13463, g = "Woche", kauf = "Fr", verk = "Di", kp = 90, vp = 110, max = 150, kaufH = { 6, 10 }, verkH = { 22, 2 } },
    { id = 264085, g = "Verfügungen", kauf = "immer", verk = "immer", kp = 65, vp = 95, max = 20 },
  },
},
}
