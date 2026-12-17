#!/usr/bin/env python3
"""Śledzenie aplikacji. Bez tego narzędzie jest tylko wyszukiwarką.

  python3 aplikuj.py oferty [ile]       # co dziś przejrzeć (numery jak w raporcie)
  python3 aplikuj.py dodaj <nr> [kanał] # wysłana na ofertę z radaru
  python3 aplikuj.py pomin <nr> ["powód"]   # odrzuć — radar uczy się z tego wzorców
  python3 aplikuj.py przywroc <nr>      # cofnięcie dodaj/pomin, albo oferta spod wzorca
  python3 aplikuj.py dodaj "Firma" "Stanowisko" [kanał] [wariant_cv]   # spoza radaru
  python3 aplikuj.py lista [status]
  python3 aplikuj.py status <id> <nowy_status>
  python3 aplikuj.py dzis              # co ponowić dzisiaj + licznik tygodnia
  python3 aplikuj.py notatka <id> "treść"
  python3 aplikuj.py cofnij <id>       # pomyłkowo dodana dziś — kasuje wpis, oferta wraca
  python3 aplikuj.py wzorce            # czego radar nauczył się z odrzuconych
  python3 aplikuj.py zapomnij <klucz>  # np. s:support albo f:mindbox
"""
import sys, json, datetime
from radar import baza, wzorce
from radar.baza import AKTYWNE
from raport import wyslane_w_tygodniu, CEL_TYGODNIOWY

STATUSY = ["wyslana", "brak_odpowiedzi", "odpowiedz", "rozmowa", "zadanie", "oferta", "odrzucona", "wycofana"]
PONOWIC_PO = {"wyslana": 7, "odpowiedz": 3, "rozmowa": 3, "zadanie": 1, "brak_odpowiedzi": 14}
CV_AKTUALNE = "2026-12-python"   # wariant CV zapisywany przy każdej aplikacji

def _dni(n):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()

def _oferta(db, nr):
    o = db.execute("select rowid as nr, * from oferty where rowid=?", (nr,)).fetchone()
    if not o:
        print(f"nie ma oferty #{nr} — numer jest w raporcie albo w `aplikuj.py oferty`")
    return o

def _tydzien(db):
    return f"wysłane w tym tygodniu: {wyslane_w_tygodniu(db)}/{CEL_TYGODNIOWY}"

def dodaj(db, firma, stanowisko, kanal="portal", cv=CV_AKTUALNE, zrodlo=None, zrodlo_id=None):
    byla = db.execute("select wyslano, stanowisko from aplikacje where lower(firma)=lower(?)",
                      (firma,)).fetchall()
    for b in byla:
        print(f"  uwaga: do {firma} szła już aplikacja {b['wyslano']} — {b['stanowisko']}")
    db.execute("""insert into aplikacje (zrodlo,zrodlo_id,firma,stanowisko,status,kanal,cv_wariant,
                  wyslano,ostatni_kontakt,ponowic,utworzono) values (?,?,?,?,?,?,?,?,?,?,?)""",
               (zrodlo, zrodlo_id, firma, stanowisko, "wyslana", kanal, cv,
                datetime.date.today().isoformat(), datetime.date.today().isoformat(),
                _dni(PONOWIC_PO["wyslana"]), baza.teraz()))
    db.commit()
    print(f"dodano: {firma} — {stanowisko} (ponowić {_dni(7)}) · {_tydzien(db)}")

def dodaj_z_oferty(db, nr, kanal="portal"):
    o = _oferta(db, nr)
    if not o:
        return
    if o["status"] == "aplikowano":
        print(f"#{nr} jest już oznaczona jako wysłana"); return
    dodaj(db, o["firma"] or "?", o["tytul"], kanal, CV_AKTUALNE, o["zrodlo"], o["zrodlo_id"])
    db.execute("update oferty set status='aplikowano' where rowid=?", (nr,))
    db.commit()

def pomin(db, nr, powod=""):
    o = _oferta(db, nr)
    if not o:
        return
    przed = wzorce.naucz(db)
    db.execute("update oferty set status='pominieta', notatka=?, zachowana=null where rowid=?",
               (powod or None, nr))
    db.commit()
    print(f"odrzucona: {o['tytul']} — {o['firma']}" + (f" ({powod})" if powod else ""))
    wzorce.po_decyzji(db, przed)

def przywroc(db, nr):
    """Oferta wraca do przeglądania i wzorce przestają ją ukrywać."""
    o = _oferta(db, nr)
    if not o:
        return
    przed = wzorce.naucz(db)
    blokery = [b for b in json.loads(o["blokery"] or "[]") if not b.startswith("wzorzec:")]
    db.execute("update oferty set status=?, notatka=null, zachowana=1 where rowid=?",
               ("odrzucona_filtrem" if blokery else "nowa", nr))
    db.commit()
    print(f"przywrócona: {o['tytul']}"
          + (" — aplikacja w tabeli aplikacje zostaje, zmień jej status ręcznie"
             if o["status"] == "aplikowano" else "")
          + (f" — dalej odrzuca ją filtr: {blokery[0].split(': ', 1)[-1]}" if blokery else ""))
    wzorce.po_decyzji(db, przed)

def notatka(db, ident, tresc):
    db.execute("update aplikacje set notatki=coalesce(notatki||' | ','')||? where id=?", (tresc, ident))
    db.commit(); print("zapisano")

def cofnij(db, ident):
    """Tylko dla wpisów z dzisiaj — starsze to już historia, zmienia się im status."""
    a = db.execute("select * from aplikacje where id=?", (ident,)).fetchone()
    if not a or a["wyslano"] != datetime.date.today().isoformat():
        print(f"#{ident}: cofnąć da się tylko aplikację dodaną dzisiaj"); return
    db.execute("delete from aplikacje where id=?", (ident,))
    if a["zrodlo_id"]:
        o = db.execute("select blokery from oferty where zrodlo=? and zrodlo_id=? and status='aplikowano'",
                       (a["zrodlo"], a["zrodlo_id"])).fetchone()
        if o:
            db.execute("update oferty set status=? where zrodlo=? and zrodlo_id=?",
                       ("odrzucona_filtrem" if json.loads(o["blokery"] or "[]") else "nowa",
                        a["zrodlo"], a["zrodlo_id"]))
    db.commit()
    print(f"cofnięto: {a['firma']} — {a['stanowisko']}")

def oferty(db, ile=30):
    """Lista do przejrzenia w terminalu — czytelna też w Termiusie na telefonie."""
    wczoraj = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    rows = db.execute(f"select * from {AKTYWNE} where tor='it' and status='nowa' "
                      "order by coalesce(szansa, 0) desc, punkty desc, pierwszy_raz desc limit ?", (ile,)).fetchall()
    print(f"{len(rows)} ofert IT do przejrzenia · {_tydzien(db)}\n")
    for o in rows:
        gdzie = "zdalnie" if o["zdalnie"] else (o["miasto"] or "?")
        place = (f"{o['placa_od']:.0f}–{o['placa_do']:.0f}" if o["placa_od"] and o["placa_do"]
                 else (o["placa_opis"] or "brak widełek"))
        nowa = "  [nowa]" if (o["pierwszy_raz"] or "") >= wczoraj else ""
        szansa = f"  szansa {o['szansa']}/5" if o["szansa"] else ""
        print(f"#{o['nr']:<5} {o['punkty']:>3}  {o['tytul']}{nowa}{szansa}")
        print(f"{'':10}{(o['firma'] or '?')[:30]} · {gdzie[:24]} · {place}")
        if o["szansa_opis"]:
            print(f"{'':10}{json.loads(o['szansa_opis'])['dlaczego']}")
        print(f"{'':10}{o['url']}\n")

def lista(db, filtr=None):
    q = "select * from aplikacje"
    par = ()
    if filtr:
        q += " where status=?"; par = (filtr,)
    q += " order by case status when 'oferta' then 0 when 'zadanie' then 1 when 'rozmowa' then 2 " \
         "when 'odpowiedz' then 3 when 'wyslana' then 4 else 9 end, ponowic"
    rows = db.execute(q, par).fetchall()
    print(_tydzien(db))
    if not rows:
        print("brak aplikacji"); return
    print(f"{'id':>3}  {'status':16} {'ponowić':11} {'firma':26} stanowisko")
    for r in rows:
        print(f"{r['id']:>3}  {r['status']:16} {r['ponowic'] or '—':11} {(r['firma'] or '')[:24]:26} {(r['stanowisko'] or '')[:36]}")

def status(db, ident, nowy):
    if nowy not in STATUSY:
        print(f"status musi być jednym z: {', '.join(STATUSY)}"); return
    pon = _dni(PONOWIC_PO[nowy]) if nowy in PONOWIC_PO else None
    db.execute("update aplikacje set status=?, ostatni_kontakt=?, ponowic=? where id=?",
               (nowy, datetime.date.today().isoformat(), pon, ident))
    db.commit()
    print(f"#{ident} → {nowy}" + (f", ponowić {pon}" if pon else ""))

def dzis(db):
    d = datetime.date.today().isoformat()
    do_przejrzenia = db.execute(f"select count(*) from {AKTYWNE} where tor='it' and status='nowa'").fetchone()[0]
    print(f"{_tydzien(db)} · do przejrzenia: {do_przejrzenia} ofert IT (aplikuj.py oferty)\n")
    rows = db.execute("select * from aplikacje where ponowic<=? and status not in "
                      "('odrzucona','wycofana','oferta') order by ponowic", (d,)).fetchall()
    if not rows:
        print("nic do ponowienia dzisiaj"); return
    print("DO PONOWIENIA:")
    for r in rows:
        print(f"  #{r['id']} {r['firma']} — {r['stanowisko'] or ''} (status: {r['status']}, "
              f"wysłano {r['wyslano']})")

if __name__ == "__main__":
    db = baza.polacz()
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
    elif a[0] == "oferty": oferty(db, int(a[1]) if len(a) > 1 else 30)
    elif a[0] == "dodaj" and len(a) > 1 and a[1].lstrip("#").isdigit():
        dodaj_z_oferty(db, int(a[1].lstrip("#")), *a[2:3])
    elif a[0] == "dodaj":  dodaj(db, *a[1:])
    elif a[0] == "pomin":  pomin(db, int(a[1].lstrip("#")), " ".join(a[2:]))
    elif a[0] == "przywroc": przywroc(db, int(a[1].lstrip("#")))
    elif a[0] == "lista":  lista(db, a[1] if len(a) > 1 else None)
    elif a[0] == "status": status(db, int(a[1]), a[2])
    elif a[0] == "dzis":   dzis(db)
    elif a[0] == "notatka": notatka(db, int(a[1]), a[2])
    elif a[0] == "cofnij":  cofnij(db, int(a[1]))
    elif a[0] == "wzorce":
        if not wzorce.lista(db):
            print(f"brak wzorców — powstają po {wzorce.PROG} odrzuceniach podobnych ofert")
        for k, opis, n, d, ile in wzorce.lista(db):
            print(f"{opis:30} odrzuconych {n}, dobrych {d}, ukrywa {ile}   ({k})")
    elif a[0] == "zapomnij": wzorce.zapomnij(db, a[1])
    else: print(__doc__)
