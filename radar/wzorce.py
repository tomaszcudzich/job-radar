#!/usr/bin/env python3
"""Wzorce z odrzuconych ofert: czego użytkownik nie chce oglądać.

Każde „Odrzuć” w aplikacji to przykład. Słowo z tytułu albo firma, które wraca
w co najmniej PROG odrzuconych ofertach i prawie nigdy w dobrych, staje się
wzorcem — kolejne takie oferty lądują w Odrzuconych z powodem „wzorzec: …”.

Celowo bez czarnej skrzynki: każdy wzorzec ma nazwę i licznik, widać go w aplikacji
i można go zapomnieć. Dobre przykłady to oferty wysłane i przywrócone — tych drugich
wzorce już nie ukrywają.

  python3 -m radar.wzorce        # lista wzorców i ile ofert ukrywają
"""
import collections, datetime, json, re, unicodedata

from .baza import AKTYWNE, klucz_dedup

PROG = 3        # tyle różnych odrzuconych ofert, żeby słowo albo firma stały się wzorcem
PRZEWAGA = 4    # i co najmniej tyle razy więcej odrzuceń niż dobrych przykładów

# Słowa bez treści: poziom, płeć, forma prawna, miejsce, spójniki.
POMIJANE = set("""junior jr mlodszy mlodsza mlodszej mlodszego k m n km kmn mkn x kobieta mezczyzna
all genders gender z o oo sp spolka ds i w we na do od the and of for with to a an in on at it
trainee intern staz stazysta praktyki praktykant entry level remote zdalnie zdalna hybrid hybrydowo
praca pracy stanowisko krakow warszawa polska poland pl en""".split())

# Rdzeń tego, czego szuka. Nie zostaną wzorcem, nawet jeśli padną w odrzuconych —
# odrzucony „Junior Java Developer” nie może ukryć wszystkich ofert z „developer”.
CHRONIONE = set("""python django fastapi flask developer developerka programista programistka
programmer deweloper engineer inzynier software oprogramowania backend back end fullstack full
stack web aplikacji aplikacje systemow api data ai ml automation automatyzacji automatyzacja
llm genai agentic""".split())


def _bez_ogonkow(t):
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("ł", "l"))
    return "".join(c for c in t if not unicodedata.combining(c))


# Ta sama firma na różnych portalach: „Rublon” i „RUBLON sp. z o.o.”, „Comscore via CC”.
FORMA_PRAWNA = re.compile(r"[\s,]+(?:sp\.?\s*z\s*o|spolka\b|sp\.?\s*k\b|sp\.?\s*j\b|s\.?\s*a\.?$|sa\b"
                          r"|gmbh|ltd|inc\b|llc|via\b|group\b).*$")


def _cechy(o):
    """{klucz: etykieta} — słowa z tytułu i firma."""
    cechy = {}
    for w in re.findall(r"[a-z0-9][a-z0-9#+]*", _bez_ogonkow(o["tytul"])):
        if len(w) > 1 and not w.isdigit() and w not in POMIJANE and w not in CHRONIONE:
            cechy[f"s:{w}"] = w
    firma = re.sub(r"[^a-z0-9]+", "", FORMA_PRAWNA.sub("", _bez_ogonkow(o["firma"]).strip()))
    if firma:
        cechy[f"f:{firma}"] = o["firma"]
    return cechy


def _opis(klucz, etykieta):
    return f"firma {etykieta}" if klucz.startswith("f:") else f"„{etykieta}”"


def naucz(db):
    """Aktywne wzorce: {klucz: (etykieta, odrzuconych, dobrych)}."""
    zapomniane = {r[0] for r in db.execute("select wzorzec from wzorce_zapomniane")}
    zle, dobre, etykiety = collections.defaultdict(set), collections.defaultdict(set), {}
    for r in db.execute("select tytul, firma, status from oferty "
                        "where status in ('pominieta', 'aplikowano') or zachowana = 1"):
        # ta sama oferta z dwóch portali to jeden przykład, nie dwa
        kd = klucz_dedup({"tytul": r["tytul"], "firma": r["firma"]})
        for k, et in _cechy(r).items():
            (zle if r["status"] == "pominieta" else dobre)[k].add(kd)
            etykiety.setdefault(k, et)
    return {k: (etykiety[k], len(n), len(dobre[k])) for k, n in zle.items()
            if len(n) >= PROG and len(n) >= PRZEWAGA * len(dobre[k]) and k not in zapomniane}


def dopasuj(o, wzorce):
    """Blokery „wzorzec: …” dla oferty."""
    cechy = _cechy(o)
    return [f"wzorzec: podobna do odrzuconych — {_opis(k, et)} ({n}×)"
            for k, (et, n, _) in sorted(wzorce.items()) if k in cechy]


def zastosuj(db, wzorce=None):
    """Nakłada wzorce na aktywne oferty IT. Zwraca (ile ukrytych, ile odkrytych).

    Woła się po każdym przebiegu i po każdej decyzji: baza.zapisz i przelicz.py
    wyliczają blokery od nowa z punktacji, więc wzorce trzeba dołożyć z powrotem.
    """
    wzorce = naucz(db) if wzorce is None else wzorce
    ukryte = odkryte = 0
    for o in db.execute(f"select nr, tytul, firma, blokery, status, zachowana from {AKTYWNE} "
                        "where tor='it' and status in ('nowa', 'odrzucona_filtrem')").fetchall():
        stare = json.loads(o["blokery"] or "[]")
        nowe = [b for b in stare if not b.startswith("wzorzec:")]
        if not o["zachowana"]:
            nowe += dopasuj(o, wzorce)
        if nowe == stare:
            continue
        status = "odrzucona_filtrem" if nowe else "nowa"
        ukryte += status != o["status"] and status == "odrzucona_filtrem"
        odkryte += status != o["status"] and status == "nowa"
        db.execute("update oferty set blokery=?, status=? where rowid=?",
                   (json.dumps(nowe, ensure_ascii=False), status, o["nr"]))
    db.commit()
    return ukryte, odkryte


def po_decyzji(db, przed):
    """Po odrzuceniu albo przywróceniu: nakłada wzorce i mówi, co się zmieniło."""
    po = naucz(db)
    ukryte, odkryte = zastosuj(db, po)
    for k in po.keys() - przed.keys():
        print(f"radar nauczył się: {_opis(k, po[k][0])}")
    for k in przed.keys() - po.keys():
        print(f"wzorzec {_opis(k, przed[k][0])} już nie działa")
    if ukryte:
        print(f"ukryte podobne: {ukryte}")
    if odkryte:
        print(f"wróciły na listę: {odkryte}")


def zapomnij(db, klucz):
    przed = naucz(db)
    db.execute("insert or replace into wzorce_zapomniane (wzorzec, kiedy) values (?, ?)",
               (klucz, datetime.datetime.now().isoformat(timespec="seconds")))
    db.commit()
    if klucz in przed:
        print(f"zapomniany wzorzec {_opis(klucz, przed[klucz][0])}")
    po_decyzji(db, przed)


def lista(db):
    """[(klucz, opis, odrzuconych, dobrych, ile ofert ukrywa teraz)], najmocniejsze najpierw.

    „Ukrywa” liczy tylko oferty, które bez wzorców byłyby na liście — reszta i tak
    odpada przez filtr.
    """
    wzorce = naucz(db)
    ukrywa = collections.Counter()
    for o in db.execute(f"select blokery from {AKTYWNE} where tor='it' and status='odrzucona_filtrem'"):
        blokery = json.loads(o["blokery"] or "[]")
        if all(b.startswith("wzorzec:") for b in blokery):
            ukrywa.update(blokery)
    wynik = []
    for k, (et, n, d) in wzorce.items():
        bloker = f"wzorzec: podobna do odrzuconych — {_opis(k, et)} ({n}×)"
        wynik.append((k, _opis(k, et), n, d, ukrywa[bloker]))
    return sorted(wynik, key=lambda x: (-x[2], x[1]))


if __name__ == "__main__":
    from . import baza
    db = baza.polacz()
    w = lista(db)
    if not w:
        print(f"brak wzorców — słowo albo firma staje się wzorcem po {PROG} odrzuceniach")
    for k, opis, n, d, ile in w:
        print(f"{opis:30} odrzuconych {n}, dobrych {d}, ukrywa teraz {ile}   ({k})")
