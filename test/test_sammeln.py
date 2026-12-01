"""Offline-Test: simuliert die Forever-API und lässt sammeln.py zwei Stunden laufen.
Aufruf: python test/test_sammeln.py
"""
import csv
import importlib.util
import json
import os
import shutil
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
AUS = os.path.join(HIER, "ausgabe")

spec = importlib.util.spec_from_file_location("sammeln", os.path.join(WURZEL, "sammeln.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
shutil.rmtree(AUS, ignore_errors=True)
s.DATEN = os.path.join(AUS, "daten")
s.ZUSTAND = os.path.join(AUS, "zustand")
s.KONFIG["haeuser"] = "Horde"
s.KONFIG["leiter_tag"] = [111]  # Orderbuch-Leiter auch im Test-Haus
os.environ["BLIZZARD_CLIENT_ID"] = "x"
os.environ["BLIZZARD_CLIENT_SECRET"] = "y"

STUNDE = {"n": 0}


def auktionen():
    if STUNDE["n"] == 0:
        return [
            {"id": 1, "item": {"id": 13423}, "quantity": 20, "buyout": 2000, "time_left": "VERY_LONG"},
            {"id": 2, "item": {"id": 13423}, "quantity": 10, "buyout": 1050, "time_left": "LONG"},
            {"id": 3, "item": {"id": 13423}, "quantity": 5, "buyout": 1000, "time_left": "SHORT"},
            {"id": 4, "item": {"id": 720}, "quantity": 1, "bid": 500, "time_left": "MEDIUM"},
            {"id": 7, "item": {"id": 999}, "quantity": 5, "buyout": 500, "time_left": "VERY_LONG"},
        ], [{"id": 10, "item": {"id": 2589}, "quantity": 200, "unit_price": 30, "time_left": "LONG"},
             {"id": 20, "item": {"id": 3000}, "quantity": 50, "unit_price": 100, "time_left": "LONG"},
             {"id": 21, "item": {"id": 3000}, "quantity": 40, "unit_price": 150, "time_left": "LONG"}]
    return [
        {"id": 1, "item": {"id": 13423}, "quantity": 20, "buyout": 2000, "time_left": "VERY_LONG"},
        {"id": 5, "item": {"id": 13423}, "quantity": 8, "buyout": 880, "time_left": "VERY_LONG"},
        {"id": 8, "item": {"id": 999}, "quantity": 5, "buyout": 450, "time_left": "VERY_LONG"},
        {"id": 9, "item": {"id": 15000, "bonus_lists": [5]}, "quantity": 1, "bid": 300, "time_left": "SHORT"},
        {"id": 11, "item": {"id": 15000, "bonus_lists": [7], "modifiers": [{"type": 28, "value": 52}]}, "quantity": 1, "buyout": 900, "bid": 400, "time_left": "LONG"},
    ], [{"id": 10, "item": {"id": 2589}, "quantity": 150, "unit_price": 30, "time_left": "LONG"},
         {"id": 20, "item": {"id": 3000}, "quantity": 50, "unit_price": 100, "time_left": "LONG"},
         {"id": 22, "item": {"id": 3000}, "quantity": 20, "unit_price": 140, "time_left": "VERY_LONG"},
         {"id": 23, "item": {"id": 3000}, "quantity": 20, "unit_price": 140, "time_left": "VERY_LONG"}]


def fake_http(url, daten=None, kopf=None, versuche=4):
    if "oauth" in url:
        return 200, {}, b'{"access_token":"t"}'
    pfad = url.split("api.blizzard.com")[1].split("?")[0]
    if pfad == "/data/wow/ruleset/index":
        body = {"rulesets": [{"id": 1, "name": "PvP"}, {"id": 2, "name": "Normal"}, {"id": 15, "name": "Rollenspiel-PvP"}]}
    elif pfad == "/data/wow/ruleset/1/auctions/":
        body = {"auctions": [{"id": 110, "name": "Allianz-Auktionshaus"}, {"id": 111, "name": "Horde-Auktionshaus"}]}
    elif pfad == "/data/wow/ruleset/1/auctions/111":
        a, _ = auktionen()
        body = {"id": 111, "auctions": a, "commodities": {"href": "x"}}
    elif pfad == "/data/wow/ruleset/1/auctions/111/commodities":
        body = {"auctions": auktionen()[1]}
    else:
        return 404, {}, b"{}"
    return 200, {"Last-Modified": f"T{STUNDE['n']}"}, json.dumps(body).encode()


s.http = fake_http
s.main()
# eine Stunde später
z = s.zustand_laden(111)
z["zeit"] = "2000-01-01T00:00Z"
import datetime as dt
alt = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=60)).strftime("%Y-%m-%dT%H:%MZ")
z["zeit"] = alt
s.zustand_speichern(111, [(k, v[0], v[1], v[3] if len(v) > 3 else None, {"S": "SHORT", "M": "MEDIUM", "L": "LONG", "V": "VERY_LONG"}[v[2]])
                         for k, v in z["auktionen"].items()], alt, "T0")
STUNDE["n"] = 1
s.main()

zeilen = list(csv.DictReader(open(os.path.join(s.DATEN, "111", "aktuell.csv"))))
r = {z["item_id"]: z for z in zeilen}
for z in zeilen:
    print(z)
o = r["13423"]
assert o["stueck"] == "28" and o["min"] == "100" and o["median"] == "100", o
assert o["weg_lang"] == "10" and o["weg_kurz"] == "5" and o["verkauf_schaetzung"] == "10", o
assert o["neu_stueck"] == "8"
assert r["2589"]["teilverkauf"] == "50" and r["2589"]["verkauf_schaetzung"] == "50"
assert r["720"]["stueck"] == "0" and r["720"]["weg_mittel"] == "1"
u = r["999"]
assert u["umgestellt"] == "5" and u["weg_lang"] == "0" and u["verkauf_schaetzung"] == "0", u
assert o["umgestellt"] == "0"
print(json.load(open(os.path.join(s.DATEN, "status.json"))))
print("OK")
# Verkaufspreise (2026-11-17): verschwundene LONG-Auktion und Teilverkauf mit Preis der Vorstunde
assert o["verkauf_preis_median"] == "105" and o["verkauf_umsatz"] == "1050", o
k = r["2589"]
assert k["verkauf_preis_median"] == "30" and k["verkauf_preis_min"] == "30" and k["verkauf_umsatz"] == "1500", k
assert r["999"]["verkauf_preis_median"] == "", r["999"]  # umgestellt, kein Verkauf
print("OK Verkaufspreise")
z3 = r["3000"]
assert z3["verkauf_schaetzung"] == "0" and z3["zurueckgezogen"] == "40", z3
print("OK zurueckgezogen")
# Gebote und Varianten (2026-11-29)
g = r["15000"]
assert g["gebot_min"] == "300" and g["gebot_kurz_stueck"] == "1" and g["gebot_kurz_min"] == "300", g
assert g["varianten"] == "2" and g["min"] == "900" and g["stueck_ohne_sofortkauf"] == "1", g
assert r["13423"]["varianten"] == "0" and r["13423"]["gebot_min"] == "", r["13423"]
hf = json.load(open(os.path.join(s.DATEN, "haeuser.json")))["haeuser"][0]["item_felder"]
assert hf["item"].get("bonus_lists") == 2 and hf["auktion"].get("bid") == 2 and len(hf["beispiele"]) == 2, hf
print("OK Gebote/Varianten")
vz = list(csv.DictReader(open(os.path.join(s.DATEN, "111", "varianten", "aktuell.csv"))))
assert len(vz) == 1 and vz[0]["variante"] == "b7" and vz[0]["min"] == "900" and vz[0]["zweit"] == "" and vz[0]["stufe_min"] == "52", vz
print("OK Varianten-Datei")
# Orderbuch-Leiter (E4, 01.12.2026): Stufen, Tiefe, verkaufte Preisstufen relativ zum Vorstunden-Min
import glob
lf = glob.glob(os.path.join(s.DATEN, "111", "leiter", "*.csv"))
assert len(lf) == 1, lf
lz = list(csv.DictReader(open(lf[0])))
for z in lz:
    print(z)
l1 = {z["item_id"]: z for z in lz if z["vk_bis5pct"] != ""}
assert l1["13423"]["vk_bis5pct"] == "10" and l1["13423"]["stufen"].startswith("100:"), l1["13423"]
assert l1["2589"]["vk_bis5pct"] == "50", l1["2589"]
assert all(z["vk_bis5pct"] == "" for z in lz if z["zeit_utc"] == lz[0]["zeit_utc"]) or len({z["zeit_utc"] for z in lz}) == 1
print("OK Leiter")
