#!/usr/bin/env python3
"""Przeliczenie punktacji dla ofert już leżących w bazie.

Po co osobny skrypt: codzienny przebieg ocenia tylko to, co wróciło z wyszukiwarki.
Oferta, która wypadła z wyników, zostaje w bazie ze świadectwem wystawionym w dniu
pobrania — po zmianie reguł punktacji nikt jej nie rewiduje. Tak MasterBorn
z twardym angielskim B2 wisiał jako „nowa" jeszcze pięć dni po poprawce filtru.

  python3 przelicz.py              — przelicza wszystko z danych w bazie
  python3 przelicz.py --jezyki     — dodatkowo dociąga braki językowe z API nofluffjobs
  python3 przelicz.py --opisy      — dodatkowo dociąga wymagania z theprotocol
  python3 przelicz.py --wszystko   — jedno i drugie, potem przelicza
"""
import json, sys, time
from radar import baza, wzorce
from radar.punktacja import ocen
from radar.zbieraj import _czysty
from radar.zrodla import nofluff as nfj
from radar.zrodla import theprotocol as tp


def wiersz_na_oferte(r):
    """Odtwarza kształt, jakiego oczekuje ocen(), z kolumn bazy."""
    def zjson(pole, domyslnie):
        try:
            return json.loads(r[pole]) if r[pole] else domyslnie
        except (ValueError, TypeError):
            return domyslnie
    return {
        "zrodlo": r["zrodlo"], "zrodlo_id": r["zrodlo_id"], "tor": r["tor"],
        "tytul": r["tytul"], "firma": r["firma"], "miasto": r["miasto"],
        "km": r["km"], "zdalnie": r["zdalnie"], "opis": r["opis"],
        "placa_od": r["placa_od"], "placa_do": r["placa_do"],
        "technologie": zjson("technologie", []), "jezyki": zjson("jezyki", []),
    }


def dociagnij_jezyki(db, limit=None):
    """Uzupełnia języki tam, gdzie ich nie ma — tylko nofluffjobs, bo tylko ono je podaje."""
    braki = db.execute(
        "select zrodlo_id from oferty where zrodlo='nofluffjobs' "
        "and (jezyki is null or jezyki in ('', '[]'))").fetchall()
    if limit:
        braki = braki[:limit]
    print(f"  uzupełniam języki dla {len(braki)} ofert nofluffjobs …", flush=True)
    uzupelnione = 0
    for i, r in enumerate(braki):
        try:
            wym = (nfj.szczegoly(r["zrodlo_id"]) or {}).get("requirements") or {}
            jez = [{"code": l.get("code"), "level": l.get("level"), "type": l.get("type")}
                   for l in (wym.get("languages") or [])]
            db.execute("update oferty set jezyki=? where zrodlo='nofluffjobs' and zrodlo_id=?",
                       (json.dumps(jez, ensure_ascii=False), r["zrodlo_id"]))
            uzupelnione += 1
            time.sleep(0.25)
        except Exception as e:
            print(f"    {r['zrodlo_id'][:50]}: {type(e).__name__}")
        if (i + 1) % 25 == 0:
            db.commit()
            print(f"    …{i + 1}/{len(braki)}", flush=True)
    db.commit()
    print(f"  uzupełnione: {uzupelnione}")


def _wymagania_theprotocol(p, zrodlo_id):
    d = p.szczegoly(zrodlo_id)
    sekcje = [_czysty(x.get("plainText") or " ".join(x.get("elements") or []))
              for x in (d.get("textSections") or [])]
    return " | ".join(x for x in sekcje if x)


def _wymagania_nofluff(zrodlo_id):
    s = nfj.szczegoly(zrodlo_id)
    wym = s.get("requirements") or {}
    czesci = [
        "wymagane: " + ", ".join(m.get("value", "") for m in (wym.get("musts") or [])),
        "mile widziane: " + ", ".join(m.get("value", "") for m in (wym.get("nices") or [])),
        "poziom: " + ", ".join((s.get("basics") or {}).get("seniority") or []),
        "wymagania: " + _czysty(wym.get("description") or ""),
    ]
    return " | ".join(czesci)


def dociagnij_opisy(db, prog=1200):
    """Uzupełnia wymagania dla ofert, które mają w bazie sam skrócony opis.

    Codzienny przebieg dociąga wymagania tylko dla ofert wracających z wyszukiwarki.
    Oferta z zeszłego tygodnia zostaje z opisem z listy — kilkaset znaków bez sekcji
    wymagań, czyli bez poziomu angielskiego i bez lat doświadczenia. Tak „CSR AI
    Solution Engineer" stał na szczycie rankingu z 735 znakami opisu, w których
    nie było ani słowa o wymaganym doświadczeniu.
    """
    braki = db.execute(
        "select zrodlo, zrodlo_id, opis from oferty where zrodlo in ('theprotocol','nofluffjobs') "
        "and length(coalesce(opis,'')) < ?", (prog,)).fetchall()
    print(f"  dociągam wymagania dla {len(braki)} ofert …", flush=True)
    p, uzupelnione = None, 0
    for i, r in enumerate(braki):
        try:
            if r["zrodlo"] == "theprotocol":
                if p is None:
                    p = tp.Protocol()
                tresc = _wymagania_theprotocol(p, r["zrodlo_id"])
                pauza = 0.45
            else:
                tresc = _wymagania_nofluff(r["zrodlo_id"])
                pauza = 0.25
            if tresc.strip(" |"):
                nowy = f"{r['opis']} | {tresc}"
                db.execute("update oferty set opis=? where zrodlo=? and zrodlo_id=?",
                           (nowy[:20000], r["zrodlo"], r["zrodlo_id"]))
                uzupelnione += 1
            time.sleep(pauza)
        except Exception as e:
            print(f"    {r['zrodlo_id'][:40]}: {type(e).__name__}")
        if (i + 1) % 25 == 0:
            db.commit()
            print(f"    …{i + 1}/{len(braki)}", flush=True)
    db.commit()
    print(f"  uzupełnione: {uzupelnione}")


def przelicz(db):
    zmiany = {"na_odrzucona": [], "na_nowa": [], "punkty": 0}
    for r in db.execute("select * from oferty").fetchall():
        o = wiersz_na_oferte(r)
        punkty, powody, blokery = ocen(o)
        nowy_status = "odrzucona_filtrem" if blokery else "nowa"
        # Ręcznie nadane statusy (wysłana, odrzucona przez firmę) zostają nietknięte.
        rusz_status = r["status"] in ("nowa", "odrzucona_filtrem")
        if rusz_status and nowy_status != r["status"]:
            (zmiany["na_odrzucona"] if nowy_status == "odrzucona_filtrem"
             else zmiany["na_nowa"]).append((r["punkty"], punkty, r["tytul"], r["firma"], blokery))
        if punkty != r["punkty"]:
            zmiany["punkty"] += 1
        db.execute(
            "update oferty set punkty=?, powody=?, blokery=?" +
            (", status=?" if rusz_status else "") +
            " where zrodlo=? and zrodlo_id=?",
            ((punkty, json.dumps(powody, ensure_ascii=False),
              json.dumps(blokery, ensure_ascii=False)) +
             ((nowy_status,) if rusz_status else ()) +
             (r["zrodlo"], r["zrodlo_id"])))
    db.commit()
    return zmiany


if __name__ == "__main__":
    db = baza.polacz()
    wszystko = "--wszystko" in sys.argv
    if wszystko or "--jezyki" in sys.argv:
        dociagnij_jezyki(db)
    if wszystko or "--opisy" in sys.argv:
        dociagnij_opisy(db)
    z = przelicz(db)
    ukryte, _ = wzorce.zastosuj(db)
    print(f"\nprzeliczone punkty: {z['punkty']} ofert")
    print(f"ukryte wzorcami z odrzuconych: {ukryte}")
    print(f"nowa → odrzucona_filtrem: {len(z['na_odrzucona'])}")
    for stare, nowe, tytul, firma, blok in z["na_odrzucona"][:15]:
        print(f"  {stare}→{nowe}  {(tytul or '')[:44]:44} | {(firma or '')[:20]:20} | {'; '.join(blok)[:60]}")
    print(f"odrzucona_filtrem → nowa: {len(z['na_nowa'])}")
    for stare, nowe, tytul, firma, _ in z["na_nowa"][:15]:
        print(f"  {stare}→{nowe}  {(tytul or '')[:44]:44} | {(firma or '')[:20]}")
