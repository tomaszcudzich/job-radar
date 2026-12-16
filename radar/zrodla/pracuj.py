#!/usr/bin/env python3
"""pracuj.pl: dane ofert z __NEXT_DATA__ stron wyszukiwarki i kart ofert.
Pobierane przez curl z HTTP/1.1 i nagłówkami przeglądarki."""
import re, json, subprocess, time, urllib.parse as up

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

def fetch(url):
    r = subprocess.run(["curl","-s","--http1.1","-L","--compressed","-m","40",
        "-A",UA,"-H","Accept-Language: pl-PL,pl;q=0.9",
        "-H","Accept: text/html,application/xhtml+xml", url],
        capture_output=True, text=True)
    return r.stdout

def parse_list(html):
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json"[^>]*>(.*?)</script>', html, re.S)
    if not m: return None, []
    for q in json.loads(m.group(1))['props']['pageProps']['dehydratedState']['queries']:
        d = (q.get('state') or {}).get('data') or {}
        if isinstance(d, dict) and 'groupedOffers' in d:
            return d.get('offersTotalCount'), d['groupedOffers']
    return None, []

def flatten(groups):
    out = []
    for g in groups:
        for o in (g.get('offers') or [{}]):
            out.append({
              "id": o.get('partitionId'), "title": g.get('jobTitle'),
              "company": g.get('companyName'), "salary": g.get('salaryDisplayText'),
              "city": o.get('displayWorkplace'),
              "lat": (o.get('coordinates') or {}).get('latitude'),
              "lon": (o.get('coordinates') or {}).get('longitude'),
              "remote": g.get('isRemoteWorkAllowed'),
              "modes": g.get('workModes'), "contract": g.get('typesOfContract'),
              "schedule": g.get('workSchedules'), "level": g.get('positionLevels'),
              "published": g.get('lastPublicated'), "expires": g.get('expirationDate'),
              "oneclick": g.get('isOneClickApply'),
              "desc": g.get('jobDescription'), "url": o.get('offerAbsoluteUri'),
            })
    return out

def search(city=None, radius=30, category=None, keyword=None, remote=False,
           pages=1, delay=1.5, levels=None):
    """category: int code e.g. 5016 IT-dev, 5028 sprzedaz, 5001 administracja,
    or a comma-joined string of several codes. levels: et codes, e.g. "1,3,17"
    (praktykant, asystent, junior)."""
    seg = []
    if keyword: seg.append(up.quote(keyword) + ";kw")
    if remote:  seg.append(up.quote("praca zdalna") + ";wm,home-office")
    if city:    seg.append(up.quote(city.lower()) + ";wp")
    base = "https://www.pracuj.pl/praca/" + "/".join(seg) if seg else "https://www.pracuj.pl/praca"
    allrows, total = [], None
    for pn in range(1, pages+1):
        q = {}
        if city: q["rd"] = radius
        if category: q["cc"] = category
        if levels: q["et"] = levels
        if pn > 1: q["pn"] = pn
        url = base + ("?" + up.urlencode(q) if q else "")
        t, g = parse_list(fetch(url))
        if t is not None: total = t
        rows = flatten(g)
        if not rows: break
        allrows += rows
        if pn < pages: time.sleep(delay)
    return total, allrows

def detail(offer_url):
    """Full text: responsibilities, requirements, benefits."""
    h = fetch(offer_url)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m: return None
    for q in json.loads(m.group(1))['props']['pageProps']['dehydratedState']['queries']:
        d = (q.get('state') or {}).get('data') or {}
        if isinstance(d, dict) and 'textSections' in d:
            return {s.get('sectionType'): s.get('textElements') for s in d['textSections']}
    return None
