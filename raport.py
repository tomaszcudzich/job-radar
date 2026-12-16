#!/usr/bin/env python3
"""Raport dzienny: HTML do przeglądania i CSV na wypadek, gdyby HTML zawiódł."""
import json, pathlib, datetime, csv
from radar.baza import AKTYWNE

KAT = pathlib.Path(__file__).resolve().parent / "dane"
CEL_TYGODNIOWY = 5

def _oferty(db, tor, limit=60):
    return db.execute(
        f"select * from {AKTYWNE} where tor=? and status='nowa' "
        "order by coalesce(szansa, 0) desc, punkty desc, pierwszy_raz desc limit ?", (tor, limit)).fetchall()

def _odrzucone(db, limit=25):
    return db.execute(
        f"select * from {AKTYWNE} where tor='it' and status='odrzucona_filtrem' "
        "order by punkty desc limit ?", (limit,)).fetchall()

def wyslane_w_tygodniu(db):
    """Aplikacje od poniedziałku. Cel: CEL_TYGODNIOWY."""
    pon = datetime.date.today() - datetime.timedelta(days=datetime.date.today().weekday())
    return db.execute("select count(*) from aplikacje where wyslano >= ?",
                      (pon.isoformat(),)).fetchone()[0]

def _karta(o, dzis=""):
    powody = json.loads(o["powody"] or "[]")[:3]
    blokery = json.loads(o["blokery"] or "[]")
    place = o["placa_opis"] or (f"{o['placa_od']:.0f}–{o['placa_do']:.0f}" if o["placa_od"] else "brak widełek")
    gdzie = o["miasto"] or ""
    if o["zdalnie"]:
        gdzie = "zdalnie" + (f" · {gdzie}" if gdzie else "")
    elif o["km"]:
        gdzie += f" · {o['km']:.0f} km"
    nowa = '<span class="n">nowa</span>' if dzis and (o["pierwszy_raz"] or "") >= dzis else ""
    return f"""<article class="{'blok' if blokery else ''}">
  <div class="g"><span class="p">{o['punkty']}</span>
    <h3><a href="{o['url']}" target="_blank">{o['tytul'] or '—'}</a> {nowa}</h3>
    <span class="z">#{o['nr']} · {o['zrodlo']}</span></div>
  <div class="m">{o['firma'] or '—'} · {gdzie} · {place}</div>
  <div class="d">{' · '.join(powody)}</div>
  {'<div class="b">' + ' · '.join(blokery) + '</div>' if blokery else ''}
</article>"""

def zbuduj_raport(db):
    dzis = datetime.date.today().isoformat()
    it, odrz = _oferty(db, "it"), _odrzucone(db)
    wczoraj = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    nowych = sum(1 for o in it if (o["pierwszy_raz"] or "") >= wczoraj)
    tydzien = wyslane_w_tygodniu(db)
    ponowic = db.execute("select * from aplikacje where ponowic<=? and status not in "
                         "('odrzucona','wycofana','oferta') order by ponowic", (dzis,)).fetchall()

    html = f"""<meta charset="utf-8"><title>job-radar {dzis}</title>
<style>
body{{font:14px/1.5 -apple-system,system-ui,sans-serif;max-width:1000px;margin:0 auto;padding:24px;color:#16181d}}
h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#666;margin-bottom:20px}}
h2{{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#2f6db0;
   border-bottom:1px solid #dde3ea;padding-bottom:4px;margin:26px 0 10px}}
article{{border-left:3px solid #2f6db0;background:#f7f9fc;padding:8px 12px;margin-bottom:7px;border-radius:3px}}
article.blok{{border-left-color:#c2410c;background:#fff7ed;opacity:.75}}
.g{{display:flex;align-items:baseline;gap:8px}} .g h3{{font-size:14px;margin:0;flex:1}}
.g a{{color:#16281f;text-decoration:none}} .g a:hover{{text-decoration:underline}}
.p{{font-weight:700;color:#2f6db0;min-width:34px}} .z{{font-size:11px;color:#8b929b}}
.m{{color:#555;font-size:12.5px;margin-top:1px}} .d{{color:#2f6db0;font-size:12px;margin-top:2px}}
.b{{color:#c2410c;font-size:12px;margin-top:2px}}
.pon{{background:#fef3c7;border-left-color:#d97706}}
.n{{font-size:10.5px;font-weight:600;color:#fff;background:#15803d;border-radius:3px;padding:0 5px;vertical-align:1px}}
.cel{{font-weight:600;color:{'#15803d' if tydzien >= CEL_TYGODNIOWY else '#b45309'}}}
code{{background:#eef2f7;padding:1px 5px;border-radius:3px;font-size:12.5px}}
</style>
<h1>job-radar · {dzis}</h1>
<div class="sub">Do przejrzenia: {len(it)} ofert IT, w tym {nowych} z ostatniej doby ·
<span class="cel">wysłane w tym tygodniu: {tydzien}/{CEL_TYGODNIOWY}</span><br>
Wysłana: <code>python3 aplikuj.py dodaj &lt;nr&gt;</code> · nie dla mnie:
<code>python3 aplikuj.py pomin &lt;nr&gt; "powód"</code></div>
"""
    if ponowic:
        html += "<h2>Ponowić kontakt dziś</h2>"
        for a in ponowic:
            html += (f'<article class="pon"><div class="g"><h3>{a["firma"]} — {a["stanowisko"] or ""}</h3>'
                     f'<span class="z">{a["status"]}</span></div>'
                     f'<div class="m">wysłano {a["wyslano"] or "?"} · {a["notatki"] or ""}</div></article>')

    # Tor poza IT odłożony 15.12 — dane dalej są w bazie, raport ich nie pokazuje.
    html += f"<h2>IT — {len(it)}</h2>" + ("".join(_karta(o, wczoraj) for o in it) or "<p>brak ofert do przejrzenia</p>")
    html += f"<h2>Odrzucone filtrem — {len(odrz)} (sprawdź, czy słusznie)</h2>" + "".join(_karta(o) for o in odrz)

    KAT.mkdir(exist_ok=True)
    plik = KAT / f"raport-{dzis}.html"
    plik.write_text(html, encoding="utf-8")

    # bezpiecznik: CSV z top ofertami, gdyby HTML zawiódł
    with open(KAT / f"top-{dzis}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nr", "punkty", "tytul", "firma", "gdzie", "place", "url"])
        for o in it:
            w.writerow([o["nr"], o["punkty"], o["tytul"], o["firma"],
                        "zdalnie" if o["zdalnie"] else (o["miasto"] or ""),
                        o["placa_opis"] or "", o["url"]])
    return plik
