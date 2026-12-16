#!/usr/bin/env python3
"""job-radar — codzienny zaciąg ofert, punktacja i raport.

Uruchomienie:  python3 runner.py [--otworz]
"""
import sys, json, webbrowser, pathlib
from radar import baza, zbieraj, szanse, wzorce
from radar.punktacja import ocen
from raport import zbuduj_raport

def uruchom(tory):
    db = baza.polacz()
    podsumowanie = []

    zadania = []
    if "it" in tory:
        zadania += [("theprotocol", zbieraj.z_theprotocol), ("nofluffjobs", zbieraj.z_nofluff),
                    ("pracuj_it", zbieraj.z_pracuj_it)]

    for nazwa, fn in zadania:
        start = baza.teraz()
        print(f"  {nazwa:14} …", end=" ", flush=True)
        try:
            oferty = fn()
            for o in oferty:
                if o["zrodlo"] == "pracuj":
                    zbieraj.widelki_z_opisu(o)
                o["punkty"], o["powody"], o["blokery"] = ocen(o)
            nowych = baza.zapisz(db, oferty)
            baza.przebieg(db, nazwa, start, len(oferty), nowych)
            print(f"pobrano {len(oferty):4}, nowych {nowych:4}")
            odlozone = getattr(fn, "odlozone", 0)
            if odlozone:
                print(f"  · {nazwa}: {odlozone} nowych ofert czeka na kolejny przebieg (limit szczegółów)")
            # Oferta bez dociągniętych wymagań jest oceniana na skróconym opisie
            # i wychodzi z filtru jako czysta. Taki brak musi być widoczny.
            braki = getattr(fn, "bez_szczegolow", [])
            if braki:
                print(f"  ⚠ {nazwa}: {len(braki)} ofert bez wymagań "
                      f"— oceniane na skróconym opisie: {', '.join(braki[:3])}"
                      + (" …" if len(braki) > 3 else ""))
            podsumowanie.append((nazwa, len(oferty), nowych, None))
        except Exception as e:
            baza.przebieg(db, nazwa, start, 0, 0, str(e)[:300])
            print(f"BŁĄD: {e}")
            podsumowanie.append((nazwa, 0, 0, str(e)[:120]))

    # cichy parser jest gorszy od głośnego błędu
    for nazwa, pobrano, _, blad in podsumowanie:
        if not blad and pobrano == 0:
            print(f"  ⚠ {nazwa} zwróciło zero ofert — sprawdź, czy źródło nie zmieniło formatu")

    # zapisz liczy blokery od nowa z punktacji — wzorce z odrzuconych trzeba dołożyć
    ukryte, _ = wzorce.zastosuj(db)
    if ukryte:
        print(f"  {'wzorce':14} … ukryte {ukryte} ofert podobnych do odrzuconych")

    # Ocena szans: Claude czyta nowe oferty razem z CV. Błąd nie blokuje raportu —
    # oferty bez oceny zostają w kolejności punktowej.
    if "it" in tory and not szanse.WLACZONE:
        print(f"  {'szanse':14} … wyłączone (radar/szanse.py, WLACZONE)")
    elif "it" in tory:
        start = baza.teraz()
        print(f"  {'szanse':14} …", end=" ", flush=True)
        try:
            n, bledy = szanse.ocen_nowe(db)
            print(f"ocenione {n}")
            for b in bledy:
                print(f"  ⚠ szanse: {b}")
            baza.przebieg(db, "szanse", start, n, n, "; ".join(bledy)[:300] or None)
        except Exception as e:
            print(f"BŁĄD: {e}")
            baza.przebieg(db, "szanse", start, 0, 0, str(e)[:300])

    sciezka = zbuduj_raport(db)
    print(f"\nRaport: {sciezka}")
    return sciezka

if __name__ == "__main__":
    tory = [a for a in sys.argv[1:] if not a.startswith("--")] or ["it"]
    print(f"job-radar — tory: {', '.join(tory)}\n")
    s = uruchom(tory)
    if "--otworz" in sys.argv:
        webbrowser.open(f"file://{s}")
