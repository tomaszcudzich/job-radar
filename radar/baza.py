#!/usr/bin/env python3
"""Magazyn ofert i aplikacji. SQLite — zero konfiguracji, działa od razu."""
import sqlite3, json, pathlib, datetime, re, unicodedata

SCIEZKA = pathlib.Path(__file__).resolve().parent.parent / "dane" / "radar.db"

SCHEMAT = """
create table if not exists oferty (
  zrodlo text not null, zrodlo_id text not null,
  tor text not null, tytul text not null, firma text, miasto text,
  km real, zdalnie int, url text, placa_od real, placa_do real, placa_opis text,
  opis text, technologie text, jezyki text, opublikowano text, wygasa text,
  punkty int, powody text, blokery text, klucz_dedup text,
  status text not null default 'nowa',
  pierwszy_raz text not null, ostatni_raz text not null,
  primary key (zrodlo, zrodlo_id)
);
create index if not exists idx_oferty on oferty (tor, status, punkty desc);
create index if not exists idx_dedup on oferty (klucz_dedup);

create table if not exists aplikacje (
  id integer primary key autoincrement,
  zrodlo text, zrodlo_id text,
  firma text not null, stanowisko text,
  status text not null default 'wyslana',
  kanal text, cv_wariant text,
  wyslano text, ostatni_kontakt text, ponowic text,
  osoba text, kontakt text, notatki text,
  utworzono text not null
);
create index if not exists idx_ponowic on aplikacje (ponowic);

create table if not exists przebiegi (
  id integer primary key autoincrement,
  zrodlo text, start text, koniec text, pobrano int, nowych int, blad text
);

-- wzorce wyuczone z odrzuconych ofert, które użytkownik kazał zapomnieć (radar/wzorce.py)
create table if not exists wzorce_zapomniane (wzorzec text primary key, kiedy text not null);
"""

# Kolumny dorzucane po tym, jak baza już istniała — `create table if not exists`
# ich nie doda, a kasowanie bazy skasowałoby historię przebiegów i aplikacji.
DOSZLE_KOLUMNY = [("oferty", "jezyki", "text"), ("oferty", "notatka", "text"),
                  # ocena szans od Claude — radar/szanse.py
                  ("oferty", "szansa", "integer"), ("oferty", "szansa_opis", "text"),
                  ("oferty", "szansa_data", "text"),
                  # 1 = przywrócona spod wzorca: wzorce jej nie ukrywają — radar/wzorce.py
                  ("oferty", "zachowana", "integer")]

# Statusy nadawane ręcznie w aplikuj.py. Przebieg i przelicz.py ich nie ruszają.
#   aplikowano — wysłana aplikacja (wiersz w tabeli aplikacje)
#   pominieta  — odrzucona przez użytkownika (przycisk „Odrzuć”), powód opcjonalnie w notatce;
#                z tych ofert radar uczy się wzorców — radar/wzorce.py

# Oferty, które wróciły w ostatnim przebiegu swojego źródła. Bez tego raport
# pokazywał wszystko ze statusem „nowa" od września — 37 z 40 pozycji już nie
# istniało. Data liczona osobno dla źródła: jak jedno padnie, jego oferty
# zostają widoczne z wczorajszą datą, zamiast zniknąć.
AKTYWNE = """(select o.rowid as nr, o.* from oferty o
  join (select zrodlo, substr(max(ostatni_raz), 1, 10) d from oferty group by zrodlo) m
    on m.zrodlo = o.zrodlo
  where o.ostatni_raz >= m.d)"""


def polacz():
    SCIEZKA.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(SCIEZKA)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMAT)
    for tabela, kolumna, typ in DOSZLE_KOLUMNY:
        maja = {r["name"] for r in db.execute(f"pragma table_info({tabela})")}
        if kolumna not in maja:
            db.execute(f"alter table {tabela} add column {kolumna} {typ}")
    db.commit()
    return db

def _dni_temu(n):
    return (datetime.date.today() - datetime.timedelta(days=n)).isoformat()

def teraz():
    return datetime.datetime.now().isoformat(timespec="seconds")

def _norm(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", t)


def klucz_dedup(o):
    """Ten sam etat wystawiony na 17 miast to jedna oferta, nie siedemnaście."""
    return f"{_norm(o.get('tytul'))}|{_norm(o.get('firma'))}"


def zapisz(db, oferty):
    """Wstawia nowe, odświeża znane. Zwraca liczbę nowych."""
    nowe = 0
    for o in oferty:
        kd = klucz_dedup(o)
        ist = db.execute("select status from oferty where zrodlo=? and zrodlo_id=?",
                         (o["zrodlo"], o["zrodlo_id"])).fetchone()
        # Duplikat tylko wobec ofert widzianych w ostatnich dniach. Porównanie z całą
        # historią gubiło ogłoszenia wystawione ponownie — GGS z października wróciło
        # w grudniu na pracuj.pl i zostało uznane za kopię martwej pozycji.
        if not ist and db.execute(
                "select 1 from oferty where klucz_dedup=? and ostatni_raz>=? limit 1",
                (kd, _dni_temu(3))).fetchone():
            continue                      # ta sama oferta pod innym miastem
        if ist:
            # Status przelicza się razem z punktacją, inaczej poprawka filtru nie
            # rusza ofert już leżących w bazie. Ręcznie nadane statusy (np. wysłana)
            # zostają nietknięte — przestawiamy tylko nowa ⇄ odrzucona_filtrem.
            nowy_status = "odrzucona_filtrem" if o["blokery"] else "nowa"
            if ist["status"] in ("nowa", "odrzucona_filtrem"):
                db.execute("update oferty set ostatni_raz=?, punkty=?, powody=?, blokery=?, "
                           "jezyki=?, opis=?, tor=?, zdalnie=?, miasto=?, status=? where zrodlo=? and zrodlo_id=?",
                           (teraz(), o["punkty"], json.dumps(o["powody"], ensure_ascii=False),
                            json.dumps(o["blokery"], ensure_ascii=False),
                            json.dumps(o.get("jezyki") or [], ensure_ascii=False),
                            (o.get("opis") or "")[:20000],
                            o["tor"], int(bool(o.get("zdalnie"))), o.get("miasto"),
                            nowy_status, o["zrodlo"], o["zrodlo_id"]))
            else:
                db.execute("update oferty set ostatni_raz=?, punkty=?, powody=?, blokery=?, "
                           "jezyki=?, opis=?, tor=?, zdalnie=?, miasto=? where zrodlo=? and zrodlo_id=?",
                           (teraz(), o["punkty"], json.dumps(o["powody"], ensure_ascii=False),
                            json.dumps(o["blokery"], ensure_ascii=False),
                            json.dumps(o.get("jezyki") or [], ensure_ascii=False),
                            (o.get("opis") or "")[:20000],
                            o["tor"], int(bool(o.get("zdalnie"))), o.get("miasto"),
                            o["zrodlo"], o["zrodlo_id"]))
            continue
        db.execute("""insert into oferty (zrodlo,zrodlo_id,tor,tytul,firma,miasto,km,zdalnie,url,
                      placa_od,placa_do,placa_opis,opis,technologie,jezyki,opublikowano,wygasa,
                      punkty,powody,blokery,klucz_dedup,status,pierwszy_raz,ostatni_raz)
                      values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (o["zrodlo"], o["zrodlo_id"], o["tor"], o["tytul"], o.get("firma"),
                    o.get("miasto"), o.get("km"), int(bool(o.get("zdalnie"))), o.get("url"),
                    o.get("placa_od"), o.get("placa_do"), o.get("placa_opis"),
                    (o.get("opis") or "")[:20000], json.dumps(o.get("technologie") or [], ensure_ascii=False),
                    json.dumps(o.get("jezyki") or [], ensure_ascii=False),
                    o.get("opublikowano"), o.get("wygasa"),
                    o["punkty"], json.dumps(o["powody"], ensure_ascii=False),
                    json.dumps(o["blokery"], ensure_ascii=False), kd,
                    "odrzucona_filtrem" if o["blokery"] else "nowa", teraz(), teraz()))
        nowe += 1
    db.commit()
    return nowe

def przebieg(db, zrodlo, start, pobrano, nowych, blad=None):
    db.execute("insert into przebiegi (zrodlo,start,koniec,pobrano,nowych,blad) values (?,?,?,?,?,?)",
               (zrodlo, start, teraz(), pobrano, nowych, blad))
    db.commit()
