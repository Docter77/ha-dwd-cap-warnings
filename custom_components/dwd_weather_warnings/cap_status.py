# Modified for the independent CAP transport beta, 2026-12-27.
"""Validate complete DWD CAP STATUS snapshots for explicitly selected cells."""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
from io import BytesIO
import re
import zipfile
import xml.etree.ElementTree as ET

URL = "https://opendata.dwd.de/weather/alerts/cap/COMMUNEUNION_DWD_STAT/Z_CAP_C_EDZW_LATEST_PVW_STATUS_PREMIUMDWD_COMMUNEUNION_DE.zip"
LEVEL = {"Minor":1, "Moderate":2, "Severe":3, "Extreme":4}
LAG = timedelta(minutes=20)
SKEW = timedelta(minutes=2)
NS = "{urn:oasis:names:tc:emergency:cap:1.2}"
UTC = timezone.utc

def require(test, detail):
    if not test:
        raise ValueError(detail)

def instant(s):
    t = datetime.fromisoformat(s.replace("Z","+00:00"))
    require(t.tzinfo, "zone")
    return t.astimezone(UTC)

def field(node, key, required=True):
    items = node.findall(NS+key)
    require(len(items)<=1, "duplicate "+key)
    value = (items[0].text or "").strip() if items else ""
    require(value or not required, "missing "+key)
    return value

def parse(blob, published, cells_of_interest):
    require(0 < len(blob) <= 16_000_000, "size")
    rows, seen = [], {}
    with zipfile.ZipFile(BytesIO(blob)) as z:
        parts = z.infolist()
        require(len(parts)<=4096 and sum(p.file_size for p in parts)<=96_000_000,"limits")
        require(len({p.filename for p in parts})==len(parts),"duplicate member")
        for p in parts:
            require(p.filename.endswith(".xml") and p.file_size<=16_000_000,"member")
            xml = z.read(p).decode("utf-8-sig")
            require("<!"+"DOCTYPE" not in xml and "<!"+"ENTITY" not in xml,"DTD")
            root = ET.fromstring(xml)
            require(root.tag==NS+"alert" and field(root,"status")=="Actual" and
                    field(root,"scope")=="Public" and field(root,"sender")=="opendata@dwd.de" and
                    field(root,"msgType") in ("Alert","Update"), "CAP profile")
            uid = field(root,"identifier")
            digest = sha256(xml.encode()).digest()
            if uid in seen:
                require(seen[uid]==digest,"conflicting ID")
                continue
            seen[uid]=digest
            sent = instant(field(root,"sent"))
            require(sent<=published+SKEW,"future sent")
            info = root.findall(NS+"info")
            require(len(info)==1 and field(info[0],"language")=="de-DE","info")
            i=info[0]
            event, headline=field(i,"event"),field(i,"headline")
            level = LEVEL[field(i,"severity")]
            onset = instant(field(i,"onset"))
            expiry = field(i,"expires",False)
            require(expiry or not i.findall(NS+"expires"), "empty expires")
            end = instant(expiry) if expiry else None
            require(not end or (end>onset and end>sent),"interval")
            areas = i.findall(NS+"area")
            require(areas, "area")
            codes=set()
            for area in areas:
                cells={field(g,"value") for g in area.findall(NS+"geocode") if field(g,"valueName")=="WARNCELLID"}
                if not cells:
                    # Supplementary geometry is separate from the municipality list.
                    polygons=area.findall(NS+"polygon")
                    require(polygons and field(area,"areaDesc")=="polygonal event area","cell")
                    for poly in polygons:
                        points=[tuple(map(float,p.split(","))) for p in (poly.text or "").split()]
                        require(len(points)>=4 and points[0]==points[-1] and
                                all(-90<=lat<=90 and -180<=lon<=180 for lat,lon in points),"polygon")
                    continue
                require(all(re.fullmatch(r"[0-9]{9}",c) for c in cells),"cell")
                codes.update(cells)
            require(codes,"missing municipality list")
            # Open-ended lake and marine warnings outside the selected cells are valid.
            require(end or not codes.intersection(cells_of_interest), "expires")
            events = {field(e,"valueName"):field(e,"value",False) for e in i.findall(NS+"eventCode")}
            parameters = {field(e,"valueName"):field(e,"value",False) for e in i.findall(NS+"parameter")}
            code = events.get("II","")
            rgb = events.get("AREA_COLOR","").split()
            color = None
            if len(rgb)==3 and all(x.isdecimal() and 0<=int(x)<=255 for x in rgb):
                color = "#"+"".join(f"{int(x):02x}" for x in rgb)
            for c in codes.intersection(cells_of_interest):
                rows.append(dict(cell=c,id=uid,level=level,name=event,headline=headline,
                    type=int(code) if code.isdecimal() else None,parameters=parameters,color=color,
                    start=onset.isoformat(),end=end.isoformat(),sent=sent.isoformat(),
                    description=field(i,"description",False),instruction=field(i,"instruction",False)))
    return rows,len(seen)

def fetch():
    import requests
    with requests.get(URL,timeout=(5,12),stream=True,allow_redirects=False) as r:
        require(r.status_code==200,"HTTP "+str(r.status_code))
        pub=parsedate_to_datetime(r.headers["Last-Modified"])
        require(pub.tzinfo and 0<int(r.headers["Content-Length"])<=16_000_000,"headers")
        data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            require(len(data)<=16_000_000,"body")
        require(len(data)==int(r.headers["Content-Length"]),"truncated")
        return pub,bytes(data)

class Shadow:
    def __init__(self, cells):
        require(bool(cells), "missing warncell")
        self.cells = dict(cells)
        self.good=None
        self.failures=0

    def poll(self, reader=fetch, now=None):
        error=None
        try:
            pub,blob=reader()
            stamp=now or datetime.now(UTC)
            require(-SKEW<=stamp-pub<=LAG,"publication age")
            digest=sha256(blob).hexdigest()
            if self.good:
                require(pub>=self.good[0],"rollback")
                require(pub!=self.good[0] or digest==self.good[1],"changed publication")
            if not self.good or digest!=self.good[1]:
                rows,count=parse(blob,pub,self.cells)
            else:
                rows,count=self.good[2:4]
            self.good=(pub,digest,rows,count,stamp)
            self.failures=0
        except Exception as exc:
            self.failures+=1
            error=type(exc).__name__+(": "+str(exc)[:65] if type(exc)==ValueError else "")
        stamp=now or datetime.now(UTC)
        status=("stale" if self.good else "unknown") if error else "ok"
        pub,_,rows,count,last=self.good or (None,None,[],None,None)
        result={"status":status,"error":error,"checked":stamp.isoformat(),
                "last_good_fetch":last.isoformat() if last else None,
                "published":pub.isoformat() if pub else None,"documents":count,
                "retry_seconds":min(1800,60*2**min(5,self.failures-1)) if error else 300,"entities":{}}
        for c,stem in self.cells.items():
            for future,label in enumerate(("aktuelle_warnstufe","vorwarnstufe")):
                selected=[r for r in rows if r["cell"]==c and instant(r["end"])>stamp
                          and (instant(r["start"])>stamp)==bool(future)]
                attrs={"region_id":c,"last_update":result["published"],"warning_count":len(selected),
                       "feed_error":error,"quality":status}
                for j,row in enumerate(sorted(selected,key=lambda x:x["id"]),1):
                    for key,v in row.items():
                        attrs[f"warning_{j}_{key}"]=v
                val="unavailable" if error else str(max((r["level"] for r in selected),default=0))
                result["entities"][f"sensor.{stem}_{label}"]={"attributes":attrs,"state":val}
        return result
