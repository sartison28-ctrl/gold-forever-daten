"""Öffentliche Marktbeobachtung. Ein Durchlauf, keine Spieler- oder Zugangsdaten in der Ausgabe."""
import base64, datetime as dt, gzip, hashlib, json, os, re, sys, threading, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib import request, error, parse

REGIONS = ("eu", "us", "kr", "tw")
def utc():
    return int(time.time())

def positive(n):
    if type(n) is not int or n <= 0:
        raise ValueError("number")
    return n

def compact(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode()

def label(obj):
    s = obj.get("name", "")
    if isinstance(s, dict):
        s = s.get("en_US") or s.get("en_GB") or next(iter(s.values()), "")
    return s[:120] if isinstance(s, str) else ""

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class Api:
    def __init__(self):
        raw = ":".join(os.environ[k].strip() for k in ("BLIZZARD_CLIENT_ID","BLIZZARD_CLIENT_SECRET"))
        req = request.Request("https://oauth.battle.net/token", b"grant_type=client_credentials",
            {"Authorization":"Basic "+base64.b64encode(raw.encode()).decode()})
        with request.build_opener(NoRedirect).open(req, timeout=30) as r:
            self.auth = "Bearer " + json.load(r)["access_token"]
        self.lock = threading.Lock()
        self.next = self.calls = self.size = 0
        self.stop = False

    def get(self, region, game, path):
        ns = ("dynamic-forever-" if game == "forever" else "dynamic-") + region
        if region not in REGIONS or not re.fullmatch(r"[a-z0-9/-]+", path):
            raise ValueError("route")
        url = f"https://{region}.api.blizzard.com/data/wow/{path}?namespace={ns}&locale=en_US"
        for attempt in range(2):
            with self.lock:
                if self.stop or self.calls >= 1600:
                    raise RuntimeError("limit")
                time.sleep(max(0, self.next-time.monotonic()))
                self.next = time.monotonic()+0.36
                self.calls += 1
            q = request.Request(url, headers={"Authorization":self.auth, "Accept-Encoding":"gzip"})
            try:
                with request.build_opener(NoRedirect).open(q,timeout=45) as r:
                    buf = r.read(128*1024**2+1)
                    if len(buf)>128*1024**2:
                        raise ValueError("oversize")
                    with self.lock:
                        self.size += len(buf)
                    if r.headers.get("Content-Encoding") == "gzip":
                        buf = gzip.decompress(buf)
                    lm = r.headers.get("Last-Modified")
                    return json.loads(buf), int(parsedate_to_datetime(lm).timestamp()) if lm else None
            except error.HTTPError as e:
                if e.code in (401,403,429):
                    self.stop = True
                if attempt or e.code not in (500,502,503,504):
                    raise
            except (TimeoutError,error.URLError):
                if attempt:
                    raise
            time.sleep(2)

def ladder(rows):
    # Varianten getrennt. Stufen aus Gesamtpreis, Stück je Auktion und Auktionsanzahl.
    # Auch reine Gebote bleiben getrennt von Sofortkäufen.
    levels = {}
    for a in rows:
        item = a["item"]
        v = (positive(item["id"]), tuple(sorted(item.get("bonus_lists") or ())),
             item.get("pet_species_id",0), item.get("pet_level",0), item.get("pet_quality_id",0),
             item.get("pet_breed_id",0), tuple(sorted((m["type"],m["value"]) for m in item.get("modifiers",[]) if m["type"]!=28)))
        q = positive(a.get("quantity",1))
        cost = positive(a["unit_price"])*q if a.get("unit_price") else a.get("buyout",0) or 0
        if cost:
            positive(cost)
        if v not in levels:
            levels[v] = Counter()
        levels[v][(cost,q)] += 1
    return [[list(key),[[p,q,n] for (p,q),n in sorted(d.items(),key=lambda z:(z[0][0]/z[0][1],z[0]))]]
            for key,d in sorted(levels.items())]

def data_path(ref, pattern):
    path = parse.urlsplit(ref["href"]).path
    m = re.fullmatch("/data/wow/"+pattern, path)
    if not m:
        raise ValueError("unexpected_link")
    return m

def markets(api,region,game):
    get = lambda path:api.get(region,game,path)[0]
    root = game+"/"+region
    if game=="retail":
        yield root+"/rohstoffe","auctions/commodities",{}
        realms = get("connected-realm/index")["connected_realms"]
        for n in sorted({positive(int(data_path(x,r"connected-realm/(\d+)/?")[1])) for x in realms}):
            yield f"{root}/verbund/{n}",f"connected-realm/{n}/auctions",{}
        return
    index = get("ruleset/index")
    for rule in index.get("rulesets") or index["ruleset"]:
        i = positive(rule["id"])
        path = f"ruleset/{i}/auctions/"
        try:
            houses = get(path)["auctions"]
            if not houses:
                raise ValueError("no_index")
            for h in houses:
                j = positive(h["id"])
                yield f"{root}/{i}/{j}",path+str(j),{"regel":label(rule),"haus":label(h)}
        except Exception as e:
            yield f"{root}/{i}/index",None,{"fehler":getattr(e,"code",type(e).__name__)}

def read_market(get,path,meta):
    realm=path.startswith("connected-realm/")
    if realm:
        base=path.rsplit("/",1)[0]
        meta["schritt"]="verbund"
        try:
            info,_=get(base)
            meta["realms"]=sorted({positive(x["id"]) for x in info.get("realms",[])})
            ref=info.get("auctions")
            if ref:
                link=data_path(ref,base+r"/auctions(?:/[0-9]+)?/?")
                path=link[0][len("/data/wow/"):]
        except (error.HTTPError,ValueError,KeyError,TypeError) as e:
            if getattr(e,"code",404) != 404:
                raise
            meta["verbundinfo"]="unvollstaendig"
    meta["schritt"]="angebote"
    try:
        data,stamp=get(path)
    except error.HTTPError as e:
        if e.code!=404 or not realm:
            raise
        meta["schritt"]="angebote_alternativ"
        path=base+"/auctions"+("" if path.endswith("/") else "/")
        data,stamp=get(path)
        meta["alternativ"]=True
    rows=data.get("auctions")
    extra=data.get("commodities")
    meta["hauptliste"]=len(rows) if isinstance(rows,list) else None
    if realm:
        # Retail listet Rohstoffe einmal je Region. Niemals pro Verbund abrufen.
        if isinstance(extra,dict):
            suffix=parse.urlsplit(extra.get("href","")).path
            meta["rohstoffverweis"]="regional" if suffix=="/data/wow/auctions/commodities" else "anderer"
        elif extra:
            meta["rohstoffverweis"]="inline"
        extra=None
    if extra and isinstance(extra,dict):
        meta["schritt"]="rohstoffe"
        aux,extra_time=get(path.rstrip("/")+"/commodities")
        extra=aux.get("auctions")
        meta["rohstoffzeit"]=extra_time
        meta["nebenliste"]=len(extra) if isinstance(extra,list) else None
        if not isinstance(extra,list):
            meta["felder"]=sorted(k for k in aux if k in ("_links","auctions","commodities","id","name","code","detail"))
            if isinstance(aux.get("commodities"),list):
                extra=aux["commodities"]
            elif rows and isinstance(rows,list):
                meta["unvollstaendig"]=True
                extra=[]
            else:
                raise ValueError("missing_commodities")
    if rows is None and isinstance(extra,list) and extra:
        rows=[]
        meta["nur_rohstoffe"]=True
    if not isinstance(rows,list) or (extra is not None and not isinstance(extra,list)):
        meta["felder"]=sorted(k for k in data if k in ("_links","auctions","commodities","id","name","code","detail"))
        raise ValueError("missing_auctions")
    meta["schritt"]="aufbereitung"
    return rows+(extra or []) if extra else rows,stamp

def collect(api,out,missing=False):
    out.mkdir(parents=True,exist_ok=False)
    jobs,report = {},{}
    for r in REGIONS:
        for game in ("forever","retail"):
            try:
                for key,path,meta in markets(api,r,game):
                    if missing and path:
                        if game=="retail" and key.endswith("/rohstoffe"):
                            continue
                        if game=="forever":
                            targets={112,115,118}
                            if r in ("kr","tw"):
                                targets.update((119,120,121,123,124,125))
                            if int(key.split("/")[-1]) not in targets:
                                continue
                    if path is None:
                        report[key] = meta
                    else:
                        jobs[key]=(r,game,path,meta)
            except Exception as exc:
                report[game+"/"+r+"/index"]={"fehler":getattr(exc,"code",type(exc).__name__)}
    def one(key):
        region,game,path,meta=jobs[key]
        try:
            rows,stamp=read_market(lambda p:api.get(region,game,p),path,meta)
            seen=utc()
            if stamp and (stamp>seen+300 or stamp<seen-28*86400):
                raise ValueError("source_time")
            levels=ladder(rows)
            raw=compact(levels)
            data=gzip.compress(raw,compresslevel=3,mtime=0)
            target=out/(key+".json.gz")
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            meta.update(quelle=stamp, gesehen=seen, auktionen=len(rows), varianten=len(levels),
                        bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                        inhalt=hashlib.sha256(raw).hexdigest())
        except Exception as exc:
            meta["fehler"]=getattr(exc,"code",type(exc).__name__)
        return key,meta
    with ThreadPoolExecutor(max_workers=2) as pool:
        for key,meta in pool.map(one,jobs):
            report[key]=meta
    groups={}
    for k,item in sorted(report.items()):
        group=k.rsplit("/",1)[0] if not k.endswith("rohstoffe") else k
        d=groups.setdefault(group,Counter())
        if "fehler" in item:
            d["fehler"]+=1
            print("FEHLER",k,item["fehler"],item.get("felder",[]),item.get("schritt"),item.get("hauptliste"))
            continue
        if "rohstoffverweis" in item:
            d["ref_"+item["rohstoffverweis"]]+=1
        if item.get("unvollstaendig"):
            d["teilweise"]+=1
        d["aktiv" if item["auktionen"] else "leer"]+=1
        d["auktionen"]+=item["auktionen"]
        d["bytes"]+=item["bytes"]
        if not item["quelle"]:
            d["ohne_quellzeit"]+=1
    for g,d in groups.items():
        print("MARKT",g,compact(d).decode())
    summary=dict(format=1,zeit=utc(),aufrufe=api.calls,empfang=api.size,maerkte=report)
    (out/"index.json").write_bytes(compact(summary))
    print("BILANZ",api.calls,api.size,len(report),sum(x.get("bytes",0) for x in report.values()))
    return 1 if any("fehler" in item for item in report.values()) or not jobs else 0

if __name__=="__main__":
    try:
        result=collect(Api(),Path(sys.argv[1]),sys.argv[2:]==["--fehlende"])
    except Exception as e:
        print("Abbruch",type(e).__name__,getattr(e,"code",""))
        result=2
    sys.exit(result)
