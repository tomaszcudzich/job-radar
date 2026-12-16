#!/usr/bin/env python3
"""Pobieranie ofert ze źródeł i sprowadzanie ich do wspólnego kształtu.

Pomijane są portale, których regulamin zakazuje automatycznego pobierania danych.
"""
import time, re
from .zrodla import theprotocol as tp
from .zrodla import nofluff as nfj
from .zrodla import pracuj as pj

def _czysty(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()

# ── theprotocol.it (IT) ──────────────────────────────────────────────────────
def z_theprotocol():
    p = tp.Protocol()
    oferty, widziane = [], set()
    # Kierunek z CV to backend i Python, więc pytamy także o nie. Wcześniej lista
    # zawierała wyłącznie technologie frontendowe i backendowe oferty tu nie trafiały.
    for tech in ["python", "sql", "postgresql", "bash",
                 "react.js", "next.js", "typescript", "javascript"]:
        try:
            r = p.search({"positionLevels": ["trainee", "assistant", "junior"],
                          "technologies": [tech]}, size=50)
        except Exception:
            continue
        for o in r.get("offers", []):
            oid = o.get("id")
            if not oid or oid in widziane:
                continue
            widziane.add(oid)
            # API zwraca listy słowników w jednych polach i listy napisów w innych
            def txt(pole):
                v = o.get(pole) or []
                return [x.get("value", "") if isinstance(x, dict) else str(x) for x in v]
            miejsca = o.get("workplace") or [{}]
            tryby = txt("workModes")
            poziomy = txt("positionLevels")
            umowy = [str((u or {}).get("id", "")) for u in (o.get("typesOfContracts") or [])]
            zar = o.get("salary") or {}
            oferty.append({
                "zrodlo": "theprotocol", "zrodlo_id": str(oid), "tor": "it",
                "tytul": o.get("title"), "firma": o.get("employer"),
                "miasto": miejsca[0].get("location") or miejsca[0].get("city"),
                # Hybryda to dojazd do biura. Liczona jako zdalna przepuszczała
                # hybrydowy Wrocław jako ofertę w zasięgu — teraz decyduje miasto.
                "zdalnie": "remote" in tryby,
                "url": f"https://theprotocol.it/szczegoly/praca/{o.get('offerUrlName')}"
                       if o.get("offerUrlName") else None,
                "placa_od": zar.get("from"), "placa_do": zar.get("to"),
                "placa_opis": zar.get("displayText"),
                "technologie": txt("technologies"),
                "opis": " ".join(filter(None, [
                    o.get("title") or "",
                    " ".join(txt("aboutProject")) if isinstance(o.get("aboutProject"), list)
                        else str(o.get("aboutProject") or ""),
                    " ".join(txt("technologies")), " ".join(tryby),
                    " ".join(poziomy), " ".join(umowy)])),
                "opublikowano": o.get("publicationDateUtc"),
            })
        time.sleep(0.4)

    # Wymagania trzeba dociągnąć osobno — patrz Protocol.szczegoly(). Przy ~250
    # ofertach to około minuty, a bez tego „3+ years of commercial experience"
    # i angielski B2 są dla filtru niewidoczne.
    nieudane = []
    for o in oferty:
        try:
            d = p.szczegoly(o["zrodlo_id"])
            sekcje = []
            for s in (d.get("textSections") or []):
                t = s.get("plainText") or " ".join(s.get("elements") or [])
                if t:
                    sekcje.append(_czysty(t))
            if sekcje:
                o["opis"] = f"{o['opis']} | {' | '.join(sekcje)}"
            else:
                nieudane.append(o["zrodlo_id"])
            time.sleep(0.45)
        except Exception as e:
            nieudane.append(f"{o['zrodlo_id']} ({type(e).__name__})")
    z_theprotocol.bez_szczegolow = nieudane
    return oferty

# ── nofluffjobs.com (IT) ─────────────────────────────────────────────────────
def z_nofluff(pobierz_szczegoly=None):
    d = nfj.szukaj({"seniority": ["trainee", "junior"]})
    unikalne = {}
    for p in d.get("postings", []):
        unikalne.setdefault(p["reference"], p)
    oferty = []
    for p in unikalne.values():
        miejsca = (p.get("location") or {}).get("places") or []
        miasta = [m.get("city", "") for m in miejsca]
        zdalnie = bool(p.get("fullyRemote")) or any("remote" in (c or "").lower() for c in miasta)
        zar = p.get("salary") or {}
        oferty.append({
            "zrodlo": "nofluffjobs", "zrodlo_id": p["url"], "tor": "it",
            "tytul": p.get("title"), "firma": p.get("name"),
            "miasto": ", ".join(filter(None, miasta))[:60], "zdalnie": zdalnie,
            "url": f"https://nofluffjobs.com/pl/job/{p['url']}",
            "placa_od": zar.get("from"), "placa_do": zar.get("to"),
            "placa_opis": f"{zar.get('from','?')}–{zar.get('to','?')} {zar.get('currency','')} {zar.get('type','')}",
            "technologie": [t["value"] for t in (p.get("tiles") or {}).get("values", [])],
            "opis": " ".join([p.get("title") or ""] +
                             [t["value"] for t in (p.get("tiles") or {}).get("values", [])]),
            "opublikowano": p.get("posted"),
        })
    # Szczegóły dla WSZYSTKICH ofert, nie dla pierwszych 25. Lista z wyszukiwarki
    # daje opis skrócony do ~110 znaków, a wymagania — w tym poziom angielskiego —
    # siedzą wyłącznie w szczegółach. Przy ~110 ofertach to około pół minuty.
    nieudane = []
    for o in (oferty if pobierz_szczegoly is None else oferty[:pobierz_szczegoly]):
        try:
            s = nfj.szczegoly(o["zrodlo_id"])
            wym = s.get("requirements") or {}
            # Języki zostają strukturą — punktacja czyta je z pola, nie z tekstu.
            o["jezyki"] = [{"code": l.get("code"), "level": l.get("level"),
                            "type": l.get("type")} for l in (wym.get("languages") or [])]
            jez = ", ".join(f"{l.get('code')} {l.get('level') or '?'} ({l.get('type')})"
                            for l in o["jezyki"])
            musts = ", ".join(m.get("value", "") for m in (wym.get("musts") or []))
            nices = ", ".join(m.get("value", "") for m in (wym.get("nices") or []))
            poziom = ", ".join((s.get("basics") or {}).get("seniority") or [])
            # Pole `languages` bywa niepełne — Addepto podawało „en MUST" bez poziomu,
            # a w opisie stało „English (at least B2)". Dlatego bierzemy też opis wymagań.
            tresc = _czysty(wym.get("description") or "")
            o["opis"] = (f"{o['opis']} | wymagane: {musts} | mile widziane: {nices}"
                         f" | języki: {jez} | poziom: {poziom} | wymagania: {tresc}")
            time.sleep(0.25)
        except Exception as e:
            nieudane.append(f"{o['zrodlo_id']} ({type(e).__name__})")
    z_nofluff.bez_szczegolow = nieudane
    return oferty

# ── pracuj.pl ────────────────────────────────────────────────────────────────
# pracuj.pl ustawia isRemoteWorkAllowed także wtedy, gdy zdalna jest tylko JEDNĄ
# z możliwości obok stacjonarnej — to w praktyce hybryda przywiązana do miasta.
# Za realnie zdalną uznajemy ofertę, która NIE dopuszcza pracy stacjonarnej.
def _naprawde_zdalna(tryby):
    t = [x.lower() for x in (tryby or [])]
    return any("zdaln" in x for x in t) and not any("stacjonarn" in x for x in t)

# Lista miast w zasięgu dojazdu mieszka w punktacji.
from .punktacja import W_ZASIEGU


# Do 16.12 także 5015 (IT - Administracja) pod stanowiska pośrednie. Od zmiany
# kierunku na budowanie systemów zostaje samo programowanie.
KATEGORIE_IT = "5016"             # IT - Rozwój oprogramowania
POZIOMY_JUNIOR = "1,3,17"         # praktykant, asystent, młodszy specjalista


def _sekcje_pracuj(d):
    """Wymagania z karty oferty. Lista z wyszukiwarki ich nie zawiera."""
    def tekst(*klucze):
        return " ".join(_czysty(" ".join(d.get(k) or [])) for k in klucze if d.get(k))
    # „mile widziane" na końcu: MIEKKIE patrzy 120 znaków wokół trafienia, więc
    # postawione tuż za wymaganiami zmiękczałoby wymóg angielskiego B2.
    return " | ".join(x for x in [
        "wymagane: " + tekst("requirements-expected", "technologies-expected"),
        "obowiązki: " + tekst("responsibilities"),
        "mile widziane: " + tekst("requirements-optional", "technologies-optional"),
    ] if x.split(": ", 1)[1])


def z_pracuj_it(stron=15):
    """Oferty IT dla poziomów do juniora, z całej Polski, odsiane do zasięgu.

    Cała lista to ~450 ofert, w zasięgu (zdalnie lub okolice Krakowa) zostaje
    około 60 — dla nich dociągamy kartę z wymaganiami, ~1,5 s na ofertę.
    """
    oferty, widziane = [], set()
    _, rows = pj.search(category=KATEGORIE_IT, levels=POZIOMY_JUNIOR, pages=stron, delay=1.2)
    for o in rows:
        klucz = str(o.get("id") or o.get("url"))
        if not o.get("url") or klucz in widziane:
            continue
        widziane.add(klucz)
        zdalna = _naprawde_zdalna(o.get("modes"))
        if not zdalna and not W_ZASIEGU.search(o.get("city") or ""):
            continue
        oferty.append({
            "zrodlo": "pracuj", "zrodlo_id": klucz, "tor": "it",
            "tytul": o.get("title"), "firma": o.get("company"), "miasto": o.get("city"),
            "lat": o.get("lat"), "lon": o.get("lon"), "zdalnie": zdalna,
            "url": o.get("url"), "placa_opis": o.get("salary"),
            "opis": " ".join(filter(None, [o.get("title"), o.get("company"),
                                           _czysty(o.get("desc")),
                                           " ".join(o.get("contract") or []),
                                           " ".join(o.get("level") or [])])),
            "opublikowano": o.get("published"), "wygasa": o.get("expires"),
        })
    nieudane = []
    for o in oferty:
        try:
            d = pj.detail(o["url"])
            if d:
                o["opis"] = f"{o['opis']} | {_sekcje_pracuj(d)}"
            else:
                nieudane.append(o["zrodlo_id"])
            time.sleep(1.2)
        except Exception as e:
            nieudane.append(f"{o['zrodlo_id']} ({type(e).__name__})")
    z_pracuj_it.bez_szczegolow = nieudane
    return oferty


def widelki_z_opisu(o):
    """pracuj.pl podaje widełki tekstem. Bez tego próg wynagrodzenia nie działa."""
    t = (o.get("placa_opis") or "").replace("\u00a0", " ").replace(" ", " ")
    if not t:
        return o
    liczby = [int(x.replace(" ", "").replace(" ", ""))
              for x in re.findall(r"\d[\d  ]{1,8}", t)]
    godzinowa = re.search(r"/\s*(h|godz)|za godzin", t, re.I)
    zakres = (15, 500) if godzinowa else (500, 200000)
    liczby = [n for n in liczby if zakres[0] <= n <= zakres[1]]
    if not liczby:
        return o
    mn, mx = min(liczby), max(liczby)
    if godzinowa:                      # 70–90 zł/h to ok. 11–14 tys. miesięcznie
        mn, mx = mn * 160, mx * 160
    o["placa_od"], o["placa_do"] = mn, mx
    return o
