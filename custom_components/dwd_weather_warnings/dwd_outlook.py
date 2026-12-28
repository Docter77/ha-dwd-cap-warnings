"""Regional DWD outlook. Independent of warning levels, identifiers and alerts."""
from datetime import datetime, timedelta, timezone
from html import unescape
import re
from urllib.request import build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
BASE = "https://opendata.dwd.de/weather/text_forecasts/html/"
DAYS = "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split()
AGE = 8 * 3600
HAZARD = re.compile(
    r"\b(?:[A-ZÄÖÜ-]*(?:BÖEN|STURM|GLÄTTE|GLATTEIS|FROST|NEBEL|GEWITTER|"
    r"STARKREGEN|DAUERREGEN|SCHNEE|TAUWETTER|HITZE|UNWETTER|VERWEHUNGEN|"
    r"EISREGEN|SCHAUER|ORKAN|SCHNEEFALL|WIND|HAGEL)[A-ZÄÖÜ-]*)\b"
)
HEADING = re.compile(r"^([A-ZÄÖÜ][A-ZÄÖÜ /,()-]{2,64}):\s*", re.M)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(name):
    """Fixed origin, bounded downloads. Never follow links from the listing."""
    if name and not re.fullmatch(r"VHDL5[0124]_DWMO_\d{6}_html", name):
        raise ValueError("unexpected filename")
    limit = 2_000_000 if not name else 48000
    with build_opener(NoRedirect).open(BASE + name, timeout=7) as response:
        raw = response.read(limit + 1)
        if response.status != 200 or len(raw) > limit:
            raise ValueError("invalid response")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("iso-8859-1")


def latest(index, now):
    names = set(re.findall(r'href=["\x27]VHDL54_DWMO_(\d{6})_html["\x27]', index))
    stamp = now.astimezone(timezone.utc)
    issues = []
    for token in names:
        for date in (stamp, stamp - timedelta(days=1)):
            if date.day != int(token[:2]):
                continue
            issued = date.replace(hour=int(token[2:4]), minute=int(token[4:]), second=0, microsecond=0)
            if -300 <= (stamp - issued).total_seconds() < AGE:
                issues.append((issued, token))
    if not issues:
        raise ValueError("no recent regional bulletin")
    return max(issues)


def plain(source):
    text = unescape(re.sub(r"<[^>]*>", "", source)).replace("\r", "")
    text = re.sub(r"[^\S\n]+", " ", text).strip()
    if not (45 <= len(text) <= 12000) or "\x00" in text or "\ufffd" in text:
        raise ValueError("invalid bulletin")
    return text


def hints(report):
    """Use only the regional bulletin headings. Never infer a local warning."""
    titles = list(HEADING.finditer(report))
    out = []
    for i, match in enumerate(titles):
        title = match[1].strip()
        section = report[match.end():titles[i+1].start() if i+1 < len(titles) else None].strip()
        if not HAZARD.search(title) or not section:
            continue
        if re.fullmatch(r"(?:Heute |Derzeit |Aktuell )?(?:keine?|nicht)\b[^.!?]*[.!]?", section, re.I):
            continue
        if title not in out:
            out.append(title)
    return out


OUTSIDE = re.compile(
    r"\b(?:Unterfr[äa]nk\w*|Mainfr[äa]nk\w*|Untermain\w*|Oberpf[äa]lz\w*|"
    r"Bayer(?:isch\w*[\s-]+Wald\w*|wald\w*)|Groß\w* Arber\w*|Arber\w*|"
    r"Kammlag\w*|Kamm|Kämmen|Gipfel\w*|Berggipfel\w*|Hochlag\w*|"
    r"(?:östlich|höher|höchst)\w*\s+(?:Mittelgebirg\w*|Bergland\w*|Lagen)|"
    r"Mittelgebirg\w*|Bergland\w*|oberhalb (?:etwa |rund )?\d+(?:\s*(?:-|bis)\s*\d+)?\s*m|"
    r"Rhön\w*|Spessart\w*|Würzburg\w*|Aschaffenburg\w*|Regensburg\w*|"
    r"Niederbayer\w*|Oberbayer\w*|Alpen\w*|Alpenrand\w*|Allgäu\w*)\b", re.I
)
LOCAL = re.compile(
    r"\b(?:Oberfr[äa]nk\w*|Mittelfr[äa]nk\w*|Bamberg\w*|Forchheim\w*|"
    r"Regnitztal\w*|Fränkisch\w+ Schweiz|Hirschaid\w*|Flachland\w*|Tiefland\w*)\b", re.I
)


def excerpts(text):
    """Keep general forecasts and in-scope clauses. Do not relabel distant weather."""
    keep = []
    for sentence in re.split(r"(?<!bzw\.)(?<!ca\.)(?<=[.!?])\s+(?=[A-ZÄÖÜ])", " ".join(text.split())):
        if not sentence:
            continue
        if not OUTSIDE.search(sentence):
            keep.append(sentence)
            continue
        # Preserve qualifiers within a clause. Never detach e.g. a speed from its area.
        parts = re.split(r"[,;]\s+|\s+(?:und|aber|dagegen)\s+(?=(?:im|in|am|auf)\s)", sentence)
        excluded = False
        for i, part in enumerate(parts):
            if OUTSIDE.search(part):
                excluded = True
                continue
            if excluded and not LOCAL.search(part):
                continue
            if len(part.split()) < 3 or re.search(r"\b(?:vor allem|besonders|nur|außer)$", part, re.I):
                continue
            if i == 0 and not LOCAL.search(part) and re.match(
                r"(?:vor allem|besonders|insbesondere|hauptsächlich|nur|ausgenommen)\b",
                parts[1] if len(parts) > 1 else "", re.I
            ):
                continue
            if re.search(r"\d$", part) and re.search(r"\d Grad\b", sentence):
                part += " Grad"
            keep.append(part[:1].upper() + part[1:].rstrip(".") + ".")
    return " ".join(keep)


def regional(report, forecasts):
    """Select excerpts once per issue. No effect on CAP data or alert levels."""
    matches = list(HEADING.finditer(report))
    intro = excerpts(report[:matches[0].start()] if matches else report)
    sections = [intro] if intro else []
    headlines = []
    days = [dict(date=d["date"], text=excerpts(d["text"]) or
                 "Keine passende regionale Passage in dieser Ausgabe.") for d in forecasts]
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(report)
        title = match[1].strip()
        body = excerpts(report[match.end():end])
        if not body or OUTSIDE.search(title):
            continue
        section = title + ":\n" + body
        sections.append(section)
        if hints(section):
            headlines.append(re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", body)[0])
    selected = "\n\n".join(sections) or "Keine passende regionale Passage in dieser Ausgabe."
    headline = " · ".join(headlines)
    # Keep qualifiers intact for localized, uncertain, negative or nighttime forecasts.
    for day in days:
        weekday = DAYS[datetime.fromisoformat(day["date"]).weekday()]
        wind = re.fullmatch(
            rf"(?:Am )?{weekday} (?:tagsüber )?(?:auch )?im Flachland (?:häufig|verbreitet) "
            r"(?:starke (?:bis stürmische )?)?(?:Wind)?Böen um (\d+) km/h\.?",
            headline, re.I
        )
        if wind and len(headlines) == 1:
            rain = re.match(rf"(?:Am )?{weekday} (?:immer wieder|wiederholt) Regen[.,]", day["text"], re.I)
            headline = f"{weekday} verbreitet Windböen um {wind[1]} km/h"
            headline += ", wiederholt Regen." if rain else "."
    return dict(report=selected, topics=hints(selected), days=days, headline=headline)


def collect(previous=None, get=download, now=None):
    now = (now or datetime.now(BERLIN)).astimezone(BERLIN)
    issued, token = latest(get(""), now)
    pub = issued.astimezone(BERLIN)
    if previous and previous["published"] > issued.timestamp():
        raise ValueError("publication regressed")
    if previous and previous["published"] == issued.timestamp():
        data = previous.copy()
    else:
        def file(number):
            return f"VHDL{number}_DWMO_{token}_html"

        report = plain(get(file(54)))
        label = pub.strftime("%d.%m.%Y, %H.%M Uhr")
        if not report.startswith("Letzte Aktualisierung: " + label):
            raise ValueError("publication mismatch")
        if "\n" not in report:
            raise ValueError("missing report")
        body = report.split("\n", 1)[1].strip()
        if len(body) < 40:
            raise ValueError("incomplete report")
        forecasts = []
        for offset in range(3):
            day = pub.date() + timedelta(days=offset)
            text = plain(get(file(50 + offset)))
            if offset and not re.search(r"\b" + DAYS[day.weekday()], text[:85], re.I):
                raise ValueError("forecast date mismatch")
            forecasts.append(dict(date=day.isoformat(), text=text))
        data = dict(region="Nordbayern", published=int(issued.timestamp()),
                    source=BASE+file(54), **regional(body, forecasts))
    data["checked"] = int(now.timestamp())
    data["valid_until"] = min(data["published"] + AGE, data["checked"] + 3900)
    return data


def state_of(data):
    return "Hinweis" if data["topics"] else "Ausblick"
