"""Einmalige Bestandsaufnahme. Ausschließlich Größen und Zähler ausgeben."""
import base64
import collections
import gzip
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request


class KeinUmleiten(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def laden(url, auth, body=None):
    req = urllib.request.Request(url, data=body, headers={
        "Authorization": auth, "Accept-Encoding": "gzip"})
    with urllib.request.build_opener(KeinUmleiten).open(req, timeout=60) as r:
        raw = r.read(128 * 1024**2 + 1)
        if len(raw) > 128 * 1024**2:
            raise ValueError("Antwort zu groß")
        wire = len(raw)
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return json.loads(raw), wire


def zugang():
    cid = os.environ["BLIZZARD_CLIENT_ID"].strip()
    secret = os.environ["BLIZZARD_CLIENT_SECRET"].strip()
    if not cid or not secret:
        raise ValueError("Zugang fehlt")
    auth = base64.b64encode((cid + ":" + secret).encode()).decode()
    tok, _ = laden("https://oauth.battle.net/token", "Basic " + auth,
                   b"grant_type=client_credentials")
    return "Bearer " + tok["access_token"]


def nummer(n):
    if type(n) is not int or n < 1:
        raise ValueError("ID oder Menge fehlt")
    return n


def ids(rows):
    return sorted({nummer(r["id"]) for r in rows})


def verbuende(rows):
    result = set()
    for r in rows:
        path = urllib.parse.urlsplit(r["href"]).path
        m = re.fullmatch(r"/data/wow/connected-realm/([1-9][0-9]*)/?", path)
        if not m:
            raise ValueError("Unbekannter Verbund")
        result.add(int(m[1]))
    return sorted(result)


def messen(rows):
    # Pro Stück in Kupfer. Stapelpreise bleiben als Bruch exakt erhalten.
    from fractions import Fraction
    levels = collections.defaultdict(collections.Counter)
    bids = 0
    for row in rows:
        qty = nummer(row.get("quantity", 1))
        item = nummer(row["item"]["id"])
        if row.get("unit_price"):
            price = Fraction(nummer(row["unit_price"]))
        elif row.get("buyout"):
            price = Fraction(nummer(row["buyout"]), qty)
        else:
            bids += 1
            continue
        levels[item][price] += qty
    sample = [[i, [[p.numerator, p.denominator, q] for p, q in sorted(v.items())[:10]]]
              for i, v in sorted(levels.items())]
    size = len(gzip.compress(json.dumps(sample, separators=(",", ":")).encode(), mtime=0))
    return dict(auktionen=len(rows), nur_gebot=bids, artikel_mit_preis=len(sample),
                mehrere_stufen=sum(len(v) > 1 for v in levels.values()), leiter_gz_bytes=size)


def lauf(get, melden):
    fehler = 0
    for region in ("eu", "us", "kr", "tw"):
        for spiel in ("forever", "retail"):
            profil = spiel + "/" + region
            def hole(path):
                return get(region, spiel, "/data/wow/" + path)
            def probe(key, path):
                data, size = hole(path)
                rows = data["auctions"]
                com = data.get("commodities")
                if isinstance(com, list):
                    rows = rows + com
                elif com:
                    extra, add = hole(path + "/commodities")
                    rows = rows + extra["auctions"]
                    size += add
                melden(key, **messen(rows), empfang_bytes=size)
            def versuch(key, fn):
                nonlocal fehler
                try:
                    return fn()
                except Exception as exc:
                    if getattr(exc, "code", None) in (401, 429):
                        raise
                    melden(key, fehler=getattr(exc, "code", type(exc).__name__))
                    fehler += 1
            if spiel == "forever":
                def regeln():
                    d, _ = hole("ruleset/index")
                    return ids(d.get("rulesets") or d["ruleset"])
                runs = versuch(profil, regeln)
                if runs is None:
                    continue
                melden(profil, regeln=runs)
                sampled = False
                for rule in runs:
                    key = f"{profil}/{rule}"
                    path = f"ruleset/{rule}/auctions/"
                    houses = versuch(key, lambda: ids(hole(path)[0]["auctions"]))
                    if houses is None:
                        continue
                    melden(key, haeuser=houses)
                    auswahl = houses[:1] if not sampled else []
                    if region == "eu" and rule == 1:
                        # Zusätzlich die bisher nicht überwachten Märkte im Heimprofil prüfen.
                        auswahl += [h for h in houses if h not in {110, 111, 113, 114, 116}
                                    and h not in auswahl][:10]
                    for house in auswahl:
                        sampled = True
                        name = key + "/" + str(house)
                        versuch(name, lambda: probe(name, path + str(house)))
            else:
                realms = versuch(profil, lambda: verbuende(
                    hole("connected-realm/index")[0]["connected_realms"]))
                if realms is not None:
                    melden(profil, anzahl_verbuende=len(realms))
                if realms:
                    name = profil + "/verbund/" + str(realms[0])
                    versuch(name, lambda: probe(name, f"connected-realm/{realms[0]}/auctions"))
                name = profil + "/rohstoffe"
                versuch(name, lambda: probe(name, "auctions/commodities"))
    return fehler


def main():
    auth = zugang()
    count = 0
    def get(region, spiel, path):
        nonlocal count
        count += 1
        if count > 64:
            raise RuntimeError("Limit")
        time.sleep(0.5)
        ns = ("dynamic-forever-" if spiel == "forever" else "dynamic-") + region
        url = f"https://{region}.api.blizzard.com{path}?namespace={ns}"
        return laden(url, auth)
    def melden(profil, **values):
        print("GFPROBE", json.dumps(dict(profil=profil, **values)), flush=True)
    errors = lauf(get, melden)
    melden("Ende", fehler=errors, anfragen=count)
    return int(bool(errors))


if __name__ == "__main__":
    try:
        code = main()
    except Exception as e:
        print("Abbruch", type(e).__name__, getattr(e, "code", ""))
        code = 1
    raise SystemExit(code)
