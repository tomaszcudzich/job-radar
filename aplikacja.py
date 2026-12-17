#!/usr/bin/env python3
"""job-radar jako aplikacja na telefon.

Strona chodzi na Macu i czyta tę samą bazę co radar. Z iPhone'a otwiera się
przez Tailscale, a po „Dodaj do ekranu początkowego" wygląda jak aplikacja:

  http://<nazwa-maca>.<tailnet>.ts.net:8765

Wpuszcza wyłącznie localhost i adresy Tailscale (100.64.0.0/10) — z sieci
domowej ani z internetu nie da się jej otworzyć. Akcje to te same funkcje
co w aplikuj.py, więc terminal i strona zawsze widzą to samo.

  python3 aplikacja.py           # ręcznie; na stałe startuje ją launchd
"""
import contextlib, datetime, html, io, ipaddress, json, re, struct, threading, zlib
import urllib.parse as up
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import aplikuj
from radar import baza, szanse, wzorce
from radar.baza import AKTYWNE
from radar.punktacja import MINUSY_IT, PYTHON_TYTUL, rola_ai
from raport import wyslane_w_tygodniu, CEL_TYGODNIOWY

PORT = 8765
DOZWOLONE = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "100.64.0.0/10")]
ZRODLA_IT = ("theprotocol", "nofluffjobs", "pracuj_it")
ETYKIETY = {"wyslana": "wysłana", "brak_odpowiedzi": "brak odpowiedzi", "odpowiedz": "odpowiedź",
            "rozmowa": "rozmowa", "zadanie": "zadanie", "oferta": "oferta!",
            "odrzucona": "odmowa", "wycofana": "wycofana"}
# Powody, które obniżają punktację — na karcie idą jako ostrzeżenie, nie jako plus.
OSTRZEZENIA = {o for _, _, o in MINUSY_IT} | {"widełki na poziomie mid/senior"}
_zapis = threading.Lock()   # akcje łapią wydruk funkcji z aplikuj.py jako komunikat


def e(t):
    return html.escape(str(t if t is not None else ""), quote=True)


def _dzis():
    return datetime.date.today().isoformat()


def _data(iso):
    """2026-12-22 → 22.12"""
    return f"{iso[8:10]}.{iso[5:7]}" if iso and len(iso) >= 10 else "—"


def _url(u):
    return u if u and u.startswith(("http://", "https://")) else None


# ── widoki ───────────────────────────────────────────────────────────────────
def _naglowek(db, widok, msg, cofnij):
    tydzien = wyslane_w_tygodniu(db)
    do_ponowienia = db.execute(
        "select count(*) from aplikacje where ponowic<=? and status not in "
        "('odrzucona','wycofana','oferta')", (_dzis(),)).fetchone()[0]
    liczby = {
        "oferty": db.execute(f"select count(*) from {AKTYWNE} where tor='it' and status='nowa'").fetchone()[0],
        "aplikacje": db.execute("select count(*) from aplikacje").fetchone()[0],
        "odrzucone": db.execute(f"select count(*) from {AKTYWNE} where tor='it' and status in "
                                "('odrzucona_filtrem','pominieta')").fetchone()[0],
    }
    # Stan ostatniego przebiegu: cichy parser jest gorszy od głośnego błędu.
    przebiegi = db.execute(
        f"select zrodlo, max(start) start, blad, pobrano from przebiegi where zrodlo in "
        f"({','.join('?' * len(ZRODLA_IT))}) group by zrodlo", ZRODLA_IT).fetchall()
    ostatni = max((p["start"] for p in przebiegi), default="")
    bledy = [p["zrodlo"] for p in przebiegi if p["blad"] or not p["pobrano"]]
    stary = ostatni[:10] < _dzis() and datetime.datetime.now().hour >= 7
    ocena = db.execute("select blad from przebiegi where zrodlo='szanse' order by id desc limit 1").fetchone()
    if ocena and ocena["blad"]:
        bledy.append("ocena szans")
    stan = (f'<span class="zle">⚠ {", ".join(bledy)} — błąd przebiegu</span>' if bledy else
            '<span class="zle">⚠ dzisiejszy przebieg nie przeszedł</span>' if stary else
            f"przebieg {_data(ostatni)} {ostatni[11:16]}")

    zakladki = "".join(
        f'<a href="/{"" if k == "oferty" else k}" class="{"on" if k == widok else ""}">'
        f'{n} <b>{liczby[k]}</b></a>'
        for k, n in (("oferty", "Oferty"), ("aplikacje", "Aplikacje"), ("odrzucone", "Odrzucone")))

    komunikat = ""
    if msg:
        przycisk = ""
        if re.fullmatch(r"/(aplikacja/\d+/cofnij|oferta/\d+/przywroc)", cofnij or ""):
            przycisk = (f'<form method="post" action="{cofnij}">'
                        f'<input type="hidden" name="wroc" value="/{e(widok if widok != "oferty" else "")}">'
                        f'<button class="btn maly">Cofnij</button></form>')
        komunikat = f'<div class="msg"><span>{e(msg)}</span>{przycisk}</div>'

    return f"""<header>
  <div class="pas">
    <div class="cel {'ok' if tydzien >= CEL_TYGODNIOWY else ''}">
      <b>{tydzien}/{CEL_TYGODNIOWY}</b><span>w tym tygodniu</span></div>
    <div class="cel {'pilne' if do_ponowienia else ''}">
      <b>{do_ponowienia}</b><span>do ponowienia</span></div>
    <div class="stan">{stan}</div>
  </div>
  <nav>{zakladki}</nav>
</header>{komunikat}"""


def _wroc(widok):
    return f'<input type="hidden" name="wroc" value="/{"" if widok == "oferty" else widok}">'


def _ocena(o):
    """Werdykt Claude: dlaczego, czego brakuje, co podkreślić."""
    if not o["szansa_opis"]:
        return ""
    oc = json.loads(o["szansa_opis"])
    braki = " · ".join(e(b) for b in oc.get("braki") or [])
    return (f'<div class="ocena"><p>{e(oc.get("dlaczego"))}</p>'
            + (f'<p><b>Brakuje:</b> {braki}</p>' if braki else "")
            + (f'<p><b>Podkreśl:</b> {e(oc["podkresl"])}</p>' if oc.get("podkresl") else "")
            + "</div>")


def _karta_oferty(o, widok, firmy):
    nowa = '<span class="nowa">nowa</span>' if (o["pierwszy_raz"] or "") >= \
        (datetime.date.today() - datetime.timedelta(days=1)).isoformat() else ""
    gdzie = "zdalnie" if o["zdalnie"] else (o["miasto"] or "?")
    if o["placa_od"] and o["placa_do"]:
        place = f"{o['placa_od']:,.0f}–{o['placa_do']:,.0f} zł".replace(",", "\u00a0").replace(" zł", "\u00a0zł")
    else:
        place = "brak widełek" if not o["placa_opis"] or "?" in o["placa_opis"] else o["placa_opis"]
    powody = json.loads(o["powody"] or "[]")
    plusy = [p for p in powody if p not in OSTRZEZENIA and "miękki" not in p and "sprawdzenia" not in p][:3]
    minusy = [p for p in powody if p in OSTRZEZENIA or "miękki" in p or "sprawdzenia" in p]
    blokery = json.loads(o["blokery"] or "[]")

    # Z oceną Claude plusy ze słów kluczowych tylko by ją powtarzały — zostają ostrzeżenia
    lista = "" if o["szansa"] else "".join(f'<li class="plus">{e(p)}</li>' for p in plusy)
    lista += "".join(f'<li class="minus">{e(p)}</li>' for p in minusy)
    lista += "".join(f'<li class="blok">{e(b.split(": ", 1)[-1])}</li>' for b in blokery)
    if o["status"] == "pominieta":
        lista += f'<li class="blok">odrzucona przez Ciebie{": " + e(o["notatka"]) if o["notatka"] else ""}</li>'

    byla = firmy.get((o["firma"] or "").lower())
    uwaga = f'<div class="uwaga">Do tej firmy szła już aplikacja {_data(byla)}</div>' if byla else ""

    url = _url(o["url"])
    akcje = f'<a class="btn" href="{e(url)}" target="_blank" rel="noopener">Otwórz</a>' if url else ""
    akcje += (f'<form method="post" action="/oferta/{o["nr"]}/wyslana">{_wroc(widok)}'
              f'<button class="btn glowny">Wysłałem</button></form>')
    if o["status"] == "pominieta" or any(b.startswith("wzorzec:") for b in blokery):
        akcje += (f'<form method="post" action="/oferta/{o["nr"]}/przywroc">{_wroc(widok)}'
                  f'<button class="btn">Przywróć</button></form>')
    elif o["status"] == "nowa":
        akcje += (f'<form method="post" action="/oferta/{o["nr"]}/pomin">{_wroc(widok)}'
                  f'<button class="btn">Odrzuć</button></form>')

    if o["szansa"]:
        n = o["szansa"]
        glowa = (f'<span class="szansa s{n}"><i>{"●" * n}{"○" * (5 - n)}</i> '
                 f'{szanse.ETYKIETY[n]} szansa</span>')
    else:
        glowa = f'<span class="pkt">{o["punkty"]}</span>'
    return f"""<article class="karta{' wyl' if o['status'] != 'nowa' else ''}">
  <div class="gora">{glowa}{nowa}<span class="zr">{e(o['zrodlo'])} · #{o['nr']}</span></div>
  <h3>{e(o['tytul'])}</h3>
  <div class="meta">{e(o['firma'] or '—')} · {e(gdzie)} · {e(place)}</div>
  {_ocena(o)}<ul class="powody">{lista}</ul>{uwaga}
  <div class="akcje">{akcje}</div>
</article>"""


def _firmy(db):
    return {r["f"]: r["w"] for r in db.execute(
        "select lower(firma) f, max(wyslano) w from aplikacje group by lower(firma)")}


def widok_oferty(db):
    rows = db.execute(f"select * from {AKTYWNE} where tor='it' and status='nowa' "
                      "order by coalesce(szansa, 0) desc, punkty desc, pierwszy_raz desc").fetchall()
    if not rows:
        return '<p class="pusto">Wszystko przejrzane. Nowe oferty przyjdą jutro o 6:00.</p>'
    firmy = _firmy(db)
    # Pierwsza ocena (16.12) nie dała ani jednej czwórki — 5 ofert na 3, 18 na 1.
    # Dlatego „najpierw" zaczyna się od średniej szansy, a znikome są zwinięte:
    # zostają do wglądu, ale nie zasłaniają tego, co warto wysłać.
    znikome = [o for o in rows if o["szansa"] == 1]
    # Python to docelowy kierunek (16.12) — idzie przed wszystkim innym, choćby inna
    # oferta zebrała więcej punktów z pozostałych reguł.
    pythonowe = [o for o in rows if o not in znikome and (
        PYTHON_TYTUL.search(o["tytul"] or "") or "python" in (o["technologie"] or "").lower())]
    # Zaraz za nim AI i automatyzacja (17.12) — tam liczą się działające projekty.
    z_ai = [o for o in rows if o not in znikome and o not in pythonowe and rola_ai(o["tytul"])]
    najpierw = [o for o in rows if (o["szansa"] or 0) >= 3 and o not in pythonowe and o not in z_ai]
    reszta = [o for o in rows if o not in pythonowe and o not in z_ai and o not in najpierw and o not in znikome]
    karty = lambda lista: "".join(_karta_oferty(o, "oferty", firmy) for o in lista)
    wynik = ""
    if pythonowe:
        wynik += '<h2 class="sekcja">Python — docelowy kierunek</h2>' + karty(pythonowe)
    if z_ai:
        wynik += '<h2 class="sekcja">AI i automatyzacja</h2>' + karty(z_ai)
    if najpierw:
        wynik += '<h2 class="sekcja">Aplikuj najpierw</h2>' + karty(najpierw)
    if reszta:
        wynik += (f'<h2 class="sekcja">{"Pozostałe" if najpierw or pythonowe or z_ai else "Do przejrzenia"}</h2>'
                  + karty(reszta))
    if znikome:
        wynik += (f'<details class="znikome"><summary class="sekcja">Znikoma szansa — {len(znikome)} '
                  f'<span>pokaż</span></summary>{karty(znikome)}</details>')
    return wynik


def _panel_wzorcow(db):
    lista = wzorce.lista(db)
    if not lista:
        return (f'<p class="info">Radar uczy się z przycisku „Odrzuć”: słowo z tytułu albo firma, '
                f'które powtórzy się w {wzorce.PROG} odrzuconych ofertach, zaczyna ukrywać kolejne takie.</p>')
    wiersze = "".join(
        f'<li><span><b>{e(opis)}</b> odrzucone {n}× · ukrywa {ile}</span>'
        f'<form method="post" action="/wzorzec/zapomnij">{_wroc("odrzucone")}'
        f'<input type="hidden" name="klucz" value="{e(k)}">'
        f'<button class="btn maly">Zapomnij</button></form></li>'
        for k, opis, n, d, ile in lista)
    return f'<details class="wzorce" open><summary class="sekcja">Czego radar się nauczył</summary><ul>{wiersze}</ul></details>'


def widok_odrzucone(db):
    # Najpierw odrzucone przez użytkownika i ukryte wzorcem, potem odcięte przez filtr jednym
    # powodem — tam pomyłka jest możliwa. Senior z trzema blokerami na pewno nie jest
    # pomyłką, więc ląduje na końcu.
    rows = db.execute(f"select * from {AKTYWNE} where tor='it' and status in "
                      "('odrzucona_filtrem','pominieta') "
                      "order by status='pominieta' desc, blokery like '%wzorzec:%' desc, "
                      "json_array_length(blokery), punkty desc limit 80").fetchall()
    wstep = ('<p class="info">Najpierw odrzucone przez Ciebie i ukryte wzorcem, potem odcięte przez '
             'filtr jednym powodem — tam filtr mógł się pomylić. „Przywróć” zdejmuje wzorzec z oferty, '
             '„Wysłałem” działa tu tak samo.</p>')
    firmy = _firmy(db)
    return _panel_wzorcow(db) + wstep + ("".join(_karta_oferty(o, "odrzucone", firmy) for o in rows)
                                         or '<p class="pusto">Pusto.</p>')


def widok_aplikacje(db):
    rows = db.execute("""
        select a.*, o.url from aplikacje a
        left join oferty o on o.zrodlo = a.zrodlo and o.zrodlo_id = a.zrodlo_id
        order by case a.status when 'oferta' then 0 when 'zadanie' then 1 when 'rozmowa' then 2
                 when 'odpowiedz' then 3 when 'wyslana' then 4 when 'brak_odpowiedzi' then 5 else 9 end,
                 a.ponowic""").fetchall()
    karty = []
    for a in rows:
        pilne = a["ponowic"] and a["ponowic"] <= _dzis() and a["status"] not in ("odrzucona", "wycofana", "oferta")
        url = _url(a["url"]) or next((_url(s.strip()) for s in (a["notatki"] or "").split(" | ")
                                      if s.strip().startswith("http")), None)
        tytul = e(a["stanowisko"] or "—")
        if url:
            tytul = f'<a href="{e(url)}" target="_blank" rel="noopener">{tytul}</a>'
        opcje = "".join(f'<option value="{k}"{" selected" if k == a["status"] else ""}>{v}</option>'
                        for k, v in ETYKIETY.items())
        kiedy = f'wysłano {_data(a["wyslano"])}'
        if a["ponowic"] and a["status"] not in ("odrzucona", "wycofana", "oferta"):
            kiedy += f' · ponowić {_data(a["ponowic"])}'
        notatki = "".join(f"<li>{e(n)}</li>" for n in (a["notatki"] or "").split(" | ") if n.strip())
        karty.append(f"""<article class="karta{' pilne' if pilne else ''}">
  <div class="gora"><span class="status s-{e(a['status'])}">{e(ETYKIETY.get(a['status'], a['status']))}</span>
    <span class="zr">{kiedy}</span></div>
  <h3>{tytul}</h3>
  <div class="meta">{e(a['firma'])} · {e(a['kanal'] or 'portal')}</div>
  {f'<ul class="notatki">{notatki}</ul>' if notatki else ''}
  <div class="akcje">
    <form method="post" action="/aplikacja/{a['id']}/status">{_wroc('aplikacje')}
      <select name="status" onchange="this.form.submit()">{opcje}</select></form>
    <details class="pomin"><summary class="btn">Notatka</summary>
      <form method="post" action="/aplikacja/{a['id']}/notatka">{_wroc('aplikacje')}
        <input name="tresc" placeholder="np. telefon 18.12, pytali o SQL" autocomplete="off">
        <button class="btn">Zapisz</button></form></details>
  </div>
</article>""")
    nowa = f"""<details class="nowa-apl"><summary class="btn">+ Aplikacja spoza radaru</summary>
  <form method="post" action="/aplikacja/nowa">{_wroc('aplikacje')}
    <input name="firma" placeholder="Firma" required autocomplete="off">
    <input name="stanowisko" placeholder="Stanowisko" autocomplete="off">
    <input name="link" placeholder="Link do ogłoszenia (opcjonalnie)" autocomplete="off">
    <select name="kanal"><option>portal</option><option>email</option><option>polecenie</option>
      <option>telefon</option><option>linkedin</option></select>
    <button class="btn glowny">Dodaj</button></form></details>"""
    return nowa + ("".join(karty) or '<p class="pusto">Jeszcze nic nie wysłane.</p>')


STYL = """
:root{--tlo:#f4f5f7;--karta:#fff;--tekst:#16181d;--slaby:#6b7280;--linia:#e4e7ec;
  --akcent:#1e3a5f;--akcent-tekst:#fff;--plus:#1d6b3a;--minus:#a15c07;--blok:#b42318;
  --nowa:#15803d;--zolte:#fef3c7;--btn:#eef1f5}
@media (prefers-color-scheme:dark){:root{--tlo:#0f1115;--karta:#1a1d23;--tekst:#e8eaed;--slaby:#9aa1ac;
  --linia:#2a2f37;--akcent:#c9a84c;--akcent-tekst:#16181d;--plus:#6cc58b;--minus:#e0a84a;--blok:#f07a6f;
  --nowa:#22a356;--zolte:#3a2f12;--btn:#262a31}}
*{box-sizing:border-box}
body{margin:0;background:var(--tlo);color:var(--tekst);
  font:15px/1.45 -apple-system,system-ui,sans-serif;-webkit-text-size-adjust:100%;
  padding:env(safe-area-inset-top) 0 env(safe-area-inset-bottom)}
main{max-width:720px;margin:0 auto;padding:0 16px 40px}
header{position:sticky;top:0;z-index:5;background:var(--tlo);padding:10px 16px 0;max-width:720px;margin:0 auto}
.pas{display:flex;gap:8px;align-items:stretch}
.cel{background:var(--karta);border:1px solid var(--linia);border-radius:10px;padding:6px 10px;min-width:84px}
.cel b{display:block;font-size:20px;line-height:1.1}.cel span{font-size:11.5px;color:var(--slaby)}
.cel.ok b{color:var(--plus)}.cel.pilne{background:var(--zolte)}
.stan{flex:1;font-size:12px;color:var(--slaby);text-align:right;align-self:center}
.stan .zle{color:var(--blok);font-weight:600}
nav{display:flex;gap:4px;margin-top:10px;border-bottom:1px solid var(--linia)}
nav a{flex:1;text-align:center;padding:9px 4px;color:var(--slaby);text-decoration:none;font-size:14px;
  border-bottom:2px solid transparent}
nav a.on{color:var(--tekst);border-bottom-color:var(--akcent);font-weight:600}
nav b{font-weight:600;color:var(--slaby);font-size:12px}
.msg{max-width:688px;margin:10px max(16px,calc((100% - 688px)/2)) 0;background:var(--zolte);border-radius:10px;padding:9px 12px;
  display:flex;gap:10px;align-items:center;justify-content:space-between;font-size:13.5px}
.msg form{margin:0}
.karta{background:var(--karta);border:1px solid var(--linia);border-radius:12px;padding:12px 14px;margin-top:10px}
.karta.wyl{opacity:.8}.karta.pilne{border-color:var(--minus);box-shadow:inset 3px 0 0 var(--minus)}
.gora{display:flex;align-items:center;gap:8px;font-size:12px}
.status{font-weight:600}.s-rozmowa,.s-zadanie,.s-oferta,.s-odpowiedz{color:var(--plus)}
.s-odrzucona,.s-wycofana,.s-brak_odpowiedzi{color:var(--slaby)}
.sekcja{font-size:12.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--slaby);margin:18px 2px 0}
.szansa{font-weight:600;font-size:13px}.szansa i{font-style:normal;letter-spacing:1px;margin-right:2px}
.szansa.s5,.szansa.s4{color:var(--plus)}.szansa.s3{color:var(--minus)}.szansa.s2,.szansa.s1{color:var(--slaby)}
.znikome summary{cursor:pointer;list-style:none}.znikome summary::-webkit-details-marker{display:none}
.znikome summary span{text-transform:none;letter-spacing:0;color:var(--akcent);margin-left:6px}
.znikome[open] summary span{display:none}
.wzorce summary{list-style:none}.wzorce summary::-webkit-details-marker{display:none}
.wzorce ul{list-style:none;margin:8px 0 0;padding:0;background:var(--karta);border:1px solid var(--linia);border-radius:12px}
.wzorce li{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 12px;font-size:13.5px}
.wzorce li+li{border-top:1px solid var(--linia)}.wzorce form{margin:0}
.ocena{margin-top:8px;font-size:13.5px;border-left:3px solid var(--linia);padding-left:10px}
.ocena p{margin:3px 0}.ocena b{font-weight:600}
.pkt{font-weight:700;color:var(--akcent);font-size:14px}
.nowa{background:var(--nowa);color:#fff;border-radius:4px;padding:0 6px;font-size:11px;font-weight:600}
.zr{margin-left:auto;color:var(--slaby)}
h3{font-size:16px;margin:4px 0 2px;line-height:1.3}h3 a{color:inherit}
.meta{color:var(--slaby);font-size:13.5px}
.powody,.notatki{list-style:none;margin:8px 0 0;padding:0;font-size:12.5px;display:flex;flex-wrap:wrap;gap:4px 10px}
.powody li::before{margin-right:4px}.plus{color:var(--plus)}.plus::before{content:"+"}
.minus{color:var(--minus)}.minus::before{content:"!"}.blok{color:var(--blok)}.blok::before{content:"✕"}
.notatki{display:block;color:var(--slaby)}.notatki li{margin-top:2px}
.uwaga{margin-top:8px;font-size:12.5px;color:var(--minus);font-weight:600}
.akcje{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:flex-start}
.akcje form{margin:0}
.btn{display:inline-block;border:0;background:var(--btn);color:var(--tekst);border-radius:9px;
  padding:9px 14px;font:inherit;font-size:14px;font-weight:500;text-decoration:none;cursor:pointer;
  list-style:none;-webkit-appearance:none;min-height:40px}
.btn::-webkit-details-marker{display:none}
.btn.glowny{background:var(--akcent);color:var(--akcent-tekst)}
.btn.maly{padding:5px 10px;min-height:0;font-size:13px}
details.pomin[open]{flex-basis:100%}
details.pomin form,.nowa-apl form{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
input,select{font:inherit;font-size:16px;padding:8px 10px;border-radius:9px;border:1px solid var(--linia);
  background:var(--karta);color:var(--tekst);min-height:40px}
details.pomin input{flex:1;min-width:0}
.nowa-apl{margin-top:12px}.nowa-apl input{flex:1 1 100%}
.akcje select{min-width:150px}
.pusto,.info{color:var(--slaby);text-align:center;margin:30px 8px}.info{text-align:left;margin:12px 0 0;font-size:13px}
"""


def strona(db, widok, msg="", cofnij=""):
    tresc = {"oferty": widok_oferty, "aplikacje": widok_aplikacje, "odrzucone": widok_odrzucone}[widok](db)
    return f"""<!doctype html><html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Radar">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="apple-touch-icon" href="/ikona.png"><link rel="icon" href="/ikona.png">
<title>Radar</title><style>{STYL}</style></head><body>
{_naglowek(db, widok, msg, cofnij)}<main>{tresc}</main></body></html>"""


def _ikona(n=180):
    """Ikona na ekran iPhone'a: pierścienie radaru w kolorach CV. Czysty PNG, bez Pillow."""
    tlo, zloto = (22, 30, 50), (201, 168, 76)
    c = (n - 1) / 2
    wiersze = []
    for y in range(n):
        w = bytearray(b"\x00")
        for x in range(n):
            r = ((x - c) ** 2 + (y - c) ** 2) ** .5 / c
            w += bytes(zloto if abs(r - .74) < .04 or abs(r - .46) < .04 or r < .15 else tlo)
        wiersze.append(bytes(w))

    def blok(typ, dane):
        return (struct.pack(">I", len(dane)) + typ + dane
                + struct.pack(">I", zlib.crc32(typ + dane) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n" + blok(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + blok(b"IDAT", zlib.compress(b"".join(wiersze), 9)) + blok(b"IEND", b""))


IKONA = _ikona()


# ── akcje ────────────────────────────────────────────────────────────────────
def wykonaj(db, czesci, pola):
    """Zwraca (komunikat, ścieżka akcji „Cofnij” albo None)."""
    obiekt, ident, akcja = czesci
    ident = int(ident)
    wydruk = io.StringIO()
    cofnij = None
    with _zapis, contextlib.redirect_stdout(wydruk):
        if obiekt == "oferta" and akcja == "wyslana":
            przed = db.execute("select coalesce(max(id), 0) from aplikacje").fetchone()[0]
            aplikuj.dodaj_z_oferty(db, ident)
            po = db.execute("select coalesce(max(id), 0) from aplikacje").fetchone()[0]
            cofnij = f"/aplikacja/{po}/cofnij" if po > przed else None
        elif obiekt == "oferta" and akcja == "pomin":
            aplikuj.pomin(db, ident, pola.get("powod", "").strip())
            cofnij = f"/oferta/{ident}/przywroc"
        elif obiekt == "oferta" and akcja == "przywroc":
            aplikuj.przywroc(db, ident)
        elif obiekt == "aplikacja" and akcja == "status":
            aplikuj.status(db, ident, pola.get("status", ""))
        elif obiekt == "aplikacja" and akcja == "notatka" and pola.get("tresc", "").strip():
            aplikuj.notatka(db, ident, pola["tresc"].strip())
        elif obiekt == "aplikacja" and akcja == "cofnij":
            aplikuj.cofnij(db, ident)
        else:
            print("nieznana akcja")
    # aplikuj.py pisze do terminala; na stronie wystarczy jedna linia, ostrzeżenie na początku
    linie = [l.strip() for l in wydruk.getvalue().splitlines() if l.strip()]
    return " · ".join(linie)[:300], cofnij


def dodaj_spoza(db, pola):
    firma = pola.get("firma", "").strip()
    if not firma:
        return "Podaj firmę", None
    wydruk = io.StringIO()
    with _zapis, contextlib.redirect_stdout(wydruk):
        aplikuj.dodaj(db, firma, pola.get("stanowisko", "").strip() or None, pola.get("kanal") or "portal")
        nowe = db.execute("select max(id) from aplikacje").fetchone()[0]
        if _url(pola.get("link", "").strip()):
            aplikuj.notatka(db, nowe, pola["link"].strip())
    linie = [l.strip() for l in wydruk.getvalue().splitlines() if l.strip() and l.strip() != "zapisano"]
    return " · ".join(linie)[:300], f"/aplikacja/{nowe}/cofnij"


def zapomnij_wzorzec(db, pola):
    wydruk = io.StringIO()
    with _zapis, contextlib.redirect_stdout(wydruk):
        wzorce.zapomnij(db, pola.get("klucz", ""))
    return " · ".join(l.strip() for l in wydruk.getvalue().splitlines() if l.strip())[:300], None


# ── serwer ───────────────────────────────────────────────────────────────────
class Obsluga(BaseHTTPRequestHandler):
    server_version = "job-radar"

    def _wolno(self):
        try:
            ip = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        if any(ip in n for n in DOZWOLONE):
            return True
        self.send_error(403)
        return False

    def _wyslij(self, kod, tresc, typ="text/html; charset=utf-8"):
        dane = tresc.encode("utf-8") if isinstance(tresc, str) else tresc
        self.send_response(kod)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(dane)))
        self.send_header("Cache-Control", "no-store" if typ.startswith("text/html") else "max-age=86400")
        self.end_headers()
        self.wfile.write(dane)

    def do_GET(self):
        if not self._wolno():
            return
        sciezka = up.urlsplit(self.path)
        q = dict(up.parse_qsl(sciezka.query))
        if sciezka.path in ("/ikona.png", "/apple-touch-icon.png", "/favicon.ico"):
            return self._wyslij(200, IKONA, "image/png")
        widok = {"/": "oferty", "/aplikacje": "aplikacje", "/odrzucone": "odrzucone"}.get(sciezka.path)
        if not widok:
            return self.send_error(404)
        db = baza.polacz()
        try:
            self._wyslij(200, strona(db, widok, q.get("msg", ""), q.get("cofnij", "")))
        finally:
            db.close()

    def do_POST(self):
        if not self._wolno():
            return
        # Formularz musi przyjść z tej samej strony — obca strona otwarta na telefonie
        # nie może kliknąć „Wysłałem" w imieniu użytkownika.
        zrodlo = self.headers.get("Origin") or self.headers.get("Referer")
        if zrodlo and up.urlsplit(zrodlo).netloc != self.headers.get("Host"):
            return self.send_error(403)
        dlugosc = int(self.headers.get("Content-Length") or 0)
        pola = dict(up.parse_qsl(self.rfile.read(min(dlugosc, 20000)).decode("utf-8")))
        czesci = self.path.strip("/").split("/")
        db = baza.polacz()
        try:
            if czesci == ["aplikacja", "nowa"]:
                msg, cofnij = dodaj_spoza(db, pola)
            elif czesci == ["wzorzec", "zapomnij"]:
                msg, cofnij = zapomnij_wzorzec(db, pola)
            elif len(czesci) == 3 and czesci[0] in ("oferta", "aplikacja") and czesci[1].isdigit():
                msg, cofnij = wykonaj(db, czesci, pola)
            else:
                return self.send_error(404)
        finally:
            db.close()
        wroc = pola.get("wroc", "/")
        if wroc not in ("/", "/aplikacje", "/odrzucone"):
            wroc = "/"
        cel = wroc + "?" + up.urlencode({k: v for k, v in (("msg", msg), ("cofnij", cofnij or "")) if v})
        self.send_response(303)
        self.send_header("Location", cel)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, fmt, *args):
        if not self.path.startswith(("/ikona", "/apple-touch", "/favicon")):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    print(f"job-radar — aplikacja na porcie {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Obsluga).serve_forever()
