#!/usr/bin/env python3
"""nofluffjobs.com — publiczne API wyszukiwarki. Zweryfikowane 19.09.2026."""
import json, urllib.request

BAZA = "https://nofluffjobs.com/api/search/posting"

def szukaj(kryteria, limit=1000, strona=1):
    qs = f"?limit={limit}&page={strona}&salaryCurrency=PLN&salaryPeriod=month&region=pl"
    req = urllib.request.Request(
        BAZA + qs,
        data=json.dumps({"rawSearch": "", "criteriaSearch": kryteria}).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    return json.load(urllib.request.urlopen(req, timeout=60))

def szczegoly(slug):
    req = urllib.request.Request(
        f"https://nofluffjobs.com/api/posting/{slug}", headers={"Accept": "application/json"}
    )
    return json.load(urllib.request.urlopen(req, timeout=30))
