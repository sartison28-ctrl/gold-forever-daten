#!/usr/bin/env python3
"""Gold Forever – Handy-Meldung, wann verkauft werden soll (#66/#67, 01.12.2026). Nur Standardbibliothek.

Der Verkaufsplan entsteht im Addon (2.95, GoldForeverDB.pushS: beim Ausloggen und bei /reload). Der PC (GF_Daten_Auto.ps1)
schickt ihn an das ntfy-Thema <NTFY_TOPIC>-plan. Dieser stündliche Lauf holt ihn dort ab (bewahrt ihn im Zustand auf,
ntfy hält Nachrichten nur 12 Std.), vergleicht mit dem aktuellen Preis der Stunde (GoldForever_Daten.lua, items[id][2])
und meldet an NTFY_TOPIC – auch wenn der PC aus ist:
  Tageshoch beginnt (Rhythmus) · Hoch vorbei: zum üblichen Preis einstellen (Rhythmus) · 24 Std. vorbei (Prognose) · Ziel erreicht (alle 12 Std.
  höchstens einmal) · Jahrmarkt/Raid läuft. Hinweis, wenn der Marktpreis nach Gebühr unter dem Einkauf liegt.
Satz im Plan: id ^ n ^ ziel ^ art ^ ab ^ frist ^ hhVon ^ hhBis ^ char ^ name ^ ek, Sätze mit ~ getrennt.
Ohne Secret NTFY_TOPIC: nichts holen, nichts senden.
"""
import json, os, re, sys, time, urllib.request

HAUS = os.environ.get("GF_HAUS", "113")
ORDNER = os.path.join("daten", HAUS)
ZUSTAND = os.environ.get("GF_ZUSTAND", "zustand")
FRISCH = 12 * 3600          # nichts melden, was schon über 12 Std. vorbei ist
ZIEL_WIEDER = 12 * 3600
PLAN_MAX_ALTER = 4 * 86400  # älterer Plan: Ware vermutlich längst verkauft


def geld(c):
    """#85: ohne Null-Teile (5s statt 5s 0c); ab 1g ohne Kupfer"""
    c = int(c); g, s, k = c // 10000, c // 100 % 100, c % 100
    if g:
        return f"{g}g {s}s" if s else f"{g}g"
    return (f"{s}s {k}c" if k else f"{s}s") if s else f"{k}c"


def plan_holen(topic, pfad):
    """neuesten Plan vom ntfy-Thema holen (Teile GFPLAN|t|i|k|text), im Zustand speichern; sonst gespeicherten nehmen"""
    alt = None
    if os.path.exists(pfad):
        try:
            alt = json.load(open(pfad, encoding="utf-8"))
        except ValueError:
            alt = None
    if topic:
        try:
            url = f"https://ntfy.sh/{topic}-plan/json?poll=1&since=12h"
            roh = urllib.request.urlopen(url, timeout=20).read().decode("utf-8")
            teile = {}
            for z in roh.splitlines():
                try:
                    m = json.loads(z).get("message") or ""
                except ValueError:
                    continue
                p = m.split("|", 4)
                if len(p) == 5 and p[0] == "GFPLAN":
                    t, i, k = int(p[1]), int(p[2]), int(p[3])
                    teile.setdefault((t, k), {})[i] = p[4]
            ganz = [(t, k, d) for (t, k), d in teile.items() if len(d) == k]
            if ganz:
                t, k, d = max(ganz)
                if not alt or t > alt.get("t", 0):
                    alt = {"t": t, "s": "".join(d[i] for i in range(1, k + 1))}
                    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
                    json.dump(alt, open(pfad, "w", encoding="utf-8"))
        except Exception as e:  # Abruf darf den Lauf nie stören
            print("Plan-Abruf ging nicht:", e)
    return alt


def preise(pfad):
    if not os.path.exists(pfad):
        return {}
    roh = open(pfad, encoding="utf-8").read()
    # items[id] = {name, preis jetzt, üblicher Verkaufspreis 7 Tage (vp), …}
    return {int(i): (int(p), int(v) if v.isdigit() else 0) for i, p, v in re.findall(r'\[(\d+)\]=\{"[^"]*",(\d+),(\d+|nil)', roh)}


def meldungen(plan, preis, state, jetzt):
    nachr, neu = [], {}

    def melde(key, text, wieder=0, gruppe="jetzt", z1=None, z2=None):
        a = state.get(key, 0)
        if a == 0 or (wieder > 0 and jetzt - a >= wieder):
            # #85 (Alex 02.12. 20:44): je Meldung Gruppe + zwei Zeilen für die übersichtliche Handy-Ansicht
            nachr.append(dict(text=text, gruppe=gruppe, z1=z1 or text, z2=z2)); neu[key] = jetzt

    for satz in plan.split("~"):
        f = satz.split("^")
        if len(f) < 10:
            continue
        iid, ziel, art, ab, frist, h2 = f[0], int(f[2] or 0), f[3], int(f[4] or 0), int(f[5] or 0), f[7]
        ek = int(f[10]) if len(f) >= 11 and f[10] else 0
        ah_preis = int(f[11]) if len(f) >= 12 and f[11] else 0   # 3.1.1 (#137): eigener AH-Preis
        ah_n = int(f[12]) if len(f) >= 13 and f[12] else 0
        wer = f"{f[9]} {f[1]}× ({f[8]})"
        p, vp = preis.get(int(iid), (0, 0))
        # #137 (Alex 05.12. 19:33): „Info, wenn ich wahrscheinlich verkauft habe – dein Preis ist überboten“: liegt das billigste
        # Angebot der Stunde ÜBER deinem Einstellpreis, ist alles zu deinem Preis weg (auch deins) -> wahrscheinlich verkauft
        if ah_preis and ah_n and p and p > ah_preis:
            gew = f" · ≈ +{geld(int((ah_preis * 0.95 - ek) * ah_n))}" if ek and ah_preis * 0.95 > ek else ""
            melde(f"v:{iid}:{ah_preis}", f"Wahrscheinlich verkauft: {f[9]} {ah_n}× zu {geld(ah_preis)} (billigstes jetzt {geld(p)}){gew}",
                  gruppe="verkauft", z1=f"{f[9]} {ah_n}× zu {geld(ah_preis)}", z2=f"billigstes Angebot jetzt {geld(p)} – deins ist weg{gew}")
            continue
        # #139 (Addon 3.1.4): wegen der Anzahlung wird wieder gehalten und im Fenster eingestellt – Erinnerungen „im Hoch verkaufen“ /
        # „Hoch vorbei“ / „Ziel erreicht“ wieder an. Nur Ware, die schon ganz im AH liegt, bekommt keine Erinnerung mehr.
        n_ges = int(f[1] or 0)
        if ah_n and ah_n >= n_ges:
            continue
        markt = f" (jetzt {geld(p)})" if p else ""
        warn = f" · ⚠ unter EK {geld(ek)}" if p and ek and int(p * 0.95) < ek else ""
        unter = f" – unter deinem Einkauf {geld(ek)}, trotzdem raus oder selbst entscheiden" if p and ek and int(p * 0.95) < ek else ""
        if art == "rhythmus":
            if frist and jetzt >= frist:
                if jetzt - frist < FRISCH:
                    # #68 (2.95.1): nach dem Hoch nicht verramschen – zum üblichen Verkaufspreis (7 Tage), ~12 Std. laufen lassen
                    soll = max(p, min(vp, ziel or vp)) if vp else p
                    unter2 = f" – unter deinem Einkauf {geld(ek)}, selbst entscheiden" if soll and ek and int(soll * 0.95) < ek else ""
                    melde(f"f:{iid}:{frist}", f"Hoch vorbei: {wer} für ~{geld(soll)} einstellen (üblicher Preis), ~12 Std. laufen lassen{markt}{unter2}",
                          gruppe="frist", z1=wer, z2=f"Hoch vorbei → ~{geld(soll)} einstellen, 12 Std." + (f" · jetzt {geld(p)}" if p else "")
                          + (f" · ⚠ unter EK {geld(ek)}" if unter2 else ""))
            elif ab and jetzt >= ab:
                melde(f"r:{iid}:{ab}", f"Tageshoch: {wer} jetzt verkaufen, Ziel ~{geld(ziel)}, bis {h2} Uhr{markt}",
                      gruppe="jetzt", z1=wer, z2=f"Hoch bis {h2} Uhr · Ziel ~{geld(ziel)}" + (f" · jetzt {geld(p)}" if p else ""))
        elif art == "prognose":
            if frist and jetzt >= frist and jetzt - frist < FRISCH:
                melde(f"p:{iid}:{frist}", f"24 Std. vorbei: {wer} zum Marktpreis raus{markt}{unter}",
                      gruppe="frist", z1=wer, z2="24 Std. vorbei → zum Marktpreis" + (f" ({geld(p)})" if p else "") + warn)
        elif art == "event":
            if ab and jetzt >= ab:
                melde(f"e:{iid}:{ab}", f"Jahrmarkt läuft: {wer} jetzt einstellen{markt}",
                      gruppe="vorrat", z1=wer, z2="Jahrmarkt läuft → einstellen" + (f" · jetzt {geld(p)}" if p else ""))
        elif art == "raid":
            if ab and jetzt >= ab:
                melde(f"d:{iid}:{ab}", f"Raid läuft: {wer} jetzt einstellen{markt}",
                      gruppe="vorrat", z1=wer, z2="Raid läuft → einstellen" + (f" · jetzt {geld(p)}" if p else ""))
        # 07.12. 22:00 (Alex, Großer Trank des Heilers 852 % vom Niveau, 600× – „da hätten alle Alarmglocken läuten müssen“):
        # Preisspitze bei JEDER eigenen Ware (auch Raid/Event – die bekamen bisher keine Meldung): billigstes Angebot ≥ 150 % vom
        # üblichen 7-Tage-Verkaufspreis (#51, gleiche Schwelle wie im Addon) und über EK → eigene, laute Meldung, alle 3 Std. erneut
        if vp and p and p >= vp * 1.5 and int(p * 0.95) > ek and (not ziel or p >= ziel):
            gew = f" · ≈ +{geld(int((p * 0.95 - ek) * (n_ges - ah_n)))}" if ek else ""
            melde(f"s:{iid}", f"PREISSPITZE: {wer} – billigstes Angebot {geld(p)} = {int(p / vp * 100)} % vom üblichen {geld(vp)} → jetzt einstellen{gew}",
                  3 * 3600, gruppe="spitze", z1=wer, z2=f"{int(p / vp * 100)} % vom üblichen ({geld(vp)}) · jetzt {geld(p)}{gew}")
            continue
        # #42/#68: Ausreißer-Sperre – liegt das billigste Angebot > 130 % über dem echten 7-Tage-Verkaufspreis, ist nur das
        # Billige weggekauft (Kicherfangunterkiefer 22s64 bei echten ~13s) -> für „Ziel erreicht“ höchstens 115 % vom VK
        pz = min(p, int(vp * 1.15)) if vp and p > vp * 1.3 else p
        if art not in ("event", "raid") and ziel > 0 and pz >= ziel:
            melde(f"z:{iid}", f"Ziel erreicht: {wer} steht bei {geld(pz)} (Ziel {geld(ziel)})", ZIEL_WIEDER,
                  gruppe="ziel", z1=wer, z2=f"jetzt {geld(pz)} · Ziel {geld(ziel)}")
    return nachr, neu


GRUPPEN = (("spitze", "🚨 PREISSPITZE – JETZT VERKAUFEN"), ("verkauft", "💰 WAHRSCHEINLICH VERKAUFT"), ("ziel", "🎯 ZIEL ERREICHT"), ("jetzt", "⏱ JETZT IM HOCH"), ("vorrat", "📦 VORRAT – EVENT LÄUFT"), ("frist", "⌛ FRIST VORBEI"))


def nachricht(nachr, stand):
    """#85 (Alex 02.12. 20:44): gleicher Aufbau wie die Kauf-Meldung – Titel, nach Anlass gruppiert, je Ware 2 Zeilen"""
    zeilen = []
    for k, kopf in GRUPPEN:
        g = [m for m in nachr if m["gruppe"] == k]
        if not g:
            continue
        zeilen.append(f"{kopf} ({len(g)})")
        for m in g:
            zeilen.append(f"• {m['z1']}")
            if m.get("z2"):
                zeilen.append(f"   {m['z2']}")
        zeilen.append("")
    zeilen.append(f"Plan vom {time.strftime('%d.%m. %H:%M', time.localtime(stand))} · im AH: Gold Forever › Verkaufen")
    nv = sum(1 for m in nachr if m["gruppe"] == "verkauft")
    titel = (f"{nv}× wahrscheinlich verkauft" if nv == len(nachr) else f"{len(nachr)}× Verkauf") if nv else f"{len(nachr)}× verkaufen"
    return titel, "\n".join(zeilen)


def senden(topic, nachr, stand):
    titel, text = nachricht(nachr, stand)
    body = json.dumps({"topic": topic, "title": titel, "tags": ["moneybag"], "priority": 4, "message": text}).encode("utf-8")
    req = urllib.request.Request("https://ntfy.sh", data=body, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def main():
    os.environ.setdefault("TZ", "Europe/Berlin"); time.tzset()
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    jetzt = int(os.environ.get("GF_JETZT") or time.time())
    plan = plan_holen(topic, os.path.join(ZUSTAND, "verkauf_plan.json"))
    if not plan or not plan.get("s"):
        print("Kein Verkaufsplan (Addon 2.95 + Ausloggen/reload + PC-Aufgabe)."); return
    if jetzt - plan["t"] > PLAN_MAX_ALTER:
        print("Plan zu alt:", time.strftime("%d.%m. %H:%M", time.localtime(plan["t"]))); return
    stp = os.path.join(ZUSTAND, "verkauf_gesendet.json")
    state = json.load(open(stp, encoding="utf-8")) if os.path.exists(stp) else {}
    nachr, neu = meldungen(plan["s"], preise(os.path.join(ORDNER, "GoldForever_Daten.lua")), state, jetzt)
    for t in nachr:
        print("MELDUNG", t["text"])
    if nachr and topic:
        try:
            senden(topic, nachr, plan["t"]); state.update(neu)
        except Exception as e:
            print("Senden ging nicht:", e)
    elif nachr:
        print("ohne NTFY_TOPIC nur Log")
        if os.environ.get("GF_TROCKEN"): state.update(neu)   # Test: so tun, als wäre gesendet
    state = {k: v for k, v in state.items() if jetzt - v < 7 * 86400}
    os.makedirs(ZUSTAND, exist_ok=True)
    json.dump(state, open(stp, "w", encoding="utf-8"))
    print(f"VERKAUFEN {len(nachr)} Meldung(en), Plan vom {time.strftime('%d.%m. %H:%M', time.localtime(plan['t']))}")


if __name__ == "__main__":
    main()
