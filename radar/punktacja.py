#!/usr/bin/env python3
"""Punktacja ofert pod konkretny profil — reguły są pisane pod moje CV.

Zasada: blokery NIE kasują oferty, tylko oznaczają ją jako odrzuconą z podaniem
powodu i dopasowanego fragmentu. Zły wzorzec potrafi po cichu wyciąć cały rynek,
więc odrzucone muszą być do przejrzenia.
"""
import re

PROG_MIN = 5000          # zł/mies. — niższe widełki trafiają do odrzuconych
DOM = (49.7086, 20.4253) # Limanowa

# Jeśli w pobliżu trafienia stoi któreś z tych słów, wymóg jest miękki
MIEKKIE = re.compile(
    r"mile widzian|nice to have|atutem|będzie plusem|byłoby plusem|dodatkowym atutem"
    r"|dodatkowo|opcjonalnie|nie jest wymagan|niekoniecznie"
    r"|is a plus|would be a plus|is an advantage|is an asset", re.I)
# Nagłówek sekcji wymagań między „mile widziane" a trafieniem znaczy, że to już twardy wymóg.
TWARDE = re.compile(r"wymagani|wymagan[ey]|oczekujemy|requirements|must.have|we expect|you have", re.I)
# Te zwroty dotyczą tego, co stoi PRZED nimi: „French is a plus" po angielskim nie zmiękcza angielskiego.
WSTECZ = re.compile(r"atutem|będzie plusem|byłoby plusem|is a plus|would be a plus|is an advantage|is an asset", re.I)

def _miekki(tekst, start, koniec, okno=120):
    """Miękki, gdy przed trafieniem stoi „mile widziane" (bez późniejszego nagłówka
    wymagań) albo w tym samym punkcie po nim „jest plusem". „Nice to have:" z dwukropkiem
    PO wymogu otwiera już następną sekcję — tak „Good English … Nice to have: …"
    (17.12) przechodził jako miękki."""
    przed = tekst[max(0, start - okno): start]
    trafienia = [m for m in MIEKKIE.finditer(przed) if not WSTECZ.fullmatch(m.group(0))]
    if trafienia and not TWARDE.search(przed[trafienia[-1].end():]):
        return True
    po = re.split(r"[.;,•|\n]", tekst[koniec: koniec + 40], maxsplit=1)[0]
    return any(not po[m.end():].lstrip().startswith(":") for m in MIEKKIE.finditer(po))

# ── BLOKERY ──────────────────────────────────────────────────────────────────
BLOKERY_IT = [
    # Poziom rzadko stoi tuż przy nazwie języka — „English (at least B2)",
    # „bardzo dobra znajomość angielskiego — B2". Dlatego okno do 40 znaków.
    ("angielski_b2", re.compile(
        r"angielsk\w*[^.;)]{0,40}\b(?:b2|c1|c2)\b"
        r"|\b(?:b2|c1|c2)\b[^.;(]{0,25}angielsk"
        r"|(?:biegł|płynn|swobodn)\w*\s+(?:znajomoś\w+\s+)?(?:języka\s+)?angielsk"
        # „angielskim (poziom min. B2)" — kropka w „min." przerywała okno wyżej
        r"|angielsk\w*\s*\(?\s*(?:na\s+)?(?:poziom\w*\s*)?(?:min\.?|minimum|co najmniej)?\s*(?:b2|c1|c2)\b"
        r"|(?:biegł|płynn|swobodn)\w*\s+(?:komunikacj|porozumiewa)\w*\s+(?:się\s+)?(?:w\s+)?(?:języku\s+)?angielsk"
        r"|\benglish\b[^.;)]{0,40}\b(?:b2|c1|c2|fluent|proficient|advanced)\b"
        r"|\b(?:fluent|proficient|advanced)\b[^.;(]{0,25}\benglish\b"
        # Bez poziomu w literach, a przy A2 to ten sam próg: „Good written and spoken
        # English skills" (17.12), „dobra znajomość języka angielskiego".
        r"|\b(?:very\s+)?(?:good|strong|excellent)\s+(?:(?:written|spoken|verbal)\s+(?:and|&)\s+"
        r"(?:written|spoken|verbal)\s+)?(?:(?:command|knowledge|level)\s+of\s+(?:the\s+)?)?english\b"
        r"|(?:bardzo\s+)?dobr\w*\s+(?:znajomoś\w+\s+)?(?:języka\s+)?angielsk"
        r"|angielsk\w*\s+(?:na\s+)?(?:poziomie\s+)?(?:bardzo\s+)?dobry\w*", re.I),
     "angielski B2+ albo „dobry” jako wymóg"),
    ("inny_jezyk", re.compile(
        r"(niemieck|francusk|niderlandzk|hiszpańsk|włosk)\w*\s+(?:na poziomie\s*)?(?:b1|b2|c1)"
        r"|\bwith\s+(german|french|dutch|spanish|italian)\b"
        # pracuj.pl pisze to po polsku w tytule: „(z j. niemieckim)"
        r"|\bz\s+(?:j\.|języki?em)\s*(niemieck|francusk|niderlandzk|hiszpańsk|włosk)"
        r"|\b(german|french|dutch|spanish|italian)\s+(speaker|language|b1|b2|c1)"
        r"|,\s*(german|french|dutch|spanish|italian)\s*\)", re.I),
     "wymagany drugi język obcy"),
    ("lata_komercyjne", re.compile(
        r"(?:min\.?|minimum|co najmniej|przynajmniej)\s*([2-9]|1\d)\s*lat\w*"
        r"[^.]{0,60}(?:doświadcz|komercyj|produkcyj)"
        r"|(?:doświadcz|komercyj)[^.]{0,60}(?:min\.?|minimum|co najmniej)\s*([2-9]|1\d)\s*lat"
        # wersje angielskie: „3+ years of commercial experience", „at least 5 years"
        r"|(?:at least|minimum|min\.?|over)\s*([2-9]|1\d)\+?\s*(?:years?|yrs?)"
        r"|([2-9]|1\d)\+?\s*(?:years?|yrs?)\s+of\s+(?:commercial\s+|professional\s+|hands-on\s+)?experience", re.I),
     "wymagane 2+ lata doświadczenia komercyjnego"),

    ("student", re.compile(r"aktywny status studenta|status studenta|wymagane studia|w trakcie studiów", re.I),
     "wymagany status studenta"),
    ("wyzsze", re.compile(r"wykształcenie wyższe.{0,40}(niezbędn|wymagan|konieczn)"
                          r"|(niezbędn|wymagan|konieczn).{0,40}wykształcenie wyższe", re.I),
     "wykształcenie wyższe jako wymóg"),
]

# Ogłoszenia mid/senior, które nie mówią „senior" i nie podają lat, tylko piszą
# „deep expertise" albo „advanced experience". Regex nie policzy z tego stażu, więc
# NIE blokujemy — oferta zostaje widoczna, tylko spada w rankingu. Inaczej czołówkę
# zajmują role, przy których kandydat z pięciomiesięcznym stażem nie ma czego szukać.
MINUSY_IT = [
    (-25, re.compile(r"(?:deep|advanced|extensive|proven|significant)\s+(?:hands-on\s+)?"
                     r"(?:experience|expertise|knowledge)"
                     r"|(?:głęboka|zaawansowana|bogata|wieloletni\w*)\s+(?:wiedz|doświadcz|znajomoś)", re.I),
     "ogłoszenie pisane pod zaawansowane doświadczenie"),
    (-15, re.compile(r"\bexpert\b|ekspercka znajomoś|samodzieln\w+ prowadzeni\w+ projekt"
                     r"|mentoring|prowadzenie zespo[łl]", re.I),
     "zakres ekspercki lub prowadzenie innych"),
    # „Komunikatywny" to zwykle B1 — przy A2 na granicy, więc niżej w rankingu, nie bloker.
    (-15, re.compile(r"komunikatywn\w*\s+(?:znajomoś\w+\s+)?(?:języka\s+)?angielsk"
                     r"|angielsk\w*\s+(?:na\s+)?(?:poziomie\s+)?komunikatywn|communicative\s+english", re.I),
     "angielski komunikatywny — przy A2 na granicy"),
]

# ── SYGNAŁY POZYTYWNE ────────────────────────────────────────────────────────
PLUSY_IT = [
    (30, re.compile(r"również niekomercyjn|także niekomercyjn|niekomercyjne doświadcz"
                    r"|non-commercial|projekt\w*\s+własn|projektach własnych", re.I),
     "dopuszcza doświadczenie niekomercyjne"),
    (25, re.compile(r"\bportfolio\b|\bgithub\b|repozytori", re.I), "prosi o portfolio lub GitHub"),
    (25, re.compile(r"claude code|\bcursor\b|copilot|ai.?native|narzędzi\w*\s+ai|asystent\w*\s+ai", re.I),
     "firma pracuje z narzędziami AI"),
    (20, re.compile(r"\bjunior\b|trainee|młodszy|stażyst|praktykant", re.I), "poziom juniorski"),
    # Kierunek z CV: backend, Python, automatyzacja, bezpieczeństwo. Wcześniej
    # punktowany był wyłącznie frontend, więc ranking pokazywał nie ten rynek.
    (20, re.compile(r"\bpython\b|fastapi|django|flask", re.I), "Python w stacku"),
    (15, re.compile(r"backend|back-end|\bapi\b|rest|mikroserwis|microservice", re.I), "rola backendowa"),
    (15, re.compile(r"automatyzacj|automation|\betl\b|scraping|integracj|\bn8n\b|cron", re.I),
     "automatyzacja i integracje"),
    # SOC i pentesty wypadły 16.12 — to praca operacyjna, nie budowanie systemów.
    (5, re.compile(r"bezpieczeństw|security|owasp|podatnoś", re.I), "bezpieczeństwo"),
    (10, re.compile(r"hurtowni|data engineer|inżynier danych|\bbi\b|analiz\w* danych", re.I),
     "dane i hurtownie"),
    (15, re.compile(r"\bnext\.?js\b", re.I), "Next.js w stacku"),
    (10, re.compile(r"\btypescript\b", re.I), "TypeScript"),
    (10, re.compile(r"\breact\b", re.I), "React"),
    (10, re.compile(r"tailwind|shadcn", re.I), "Tailwind / shadcn"),
    (10, re.compile(r"postgres|supabase|\bsql\b", re.I), "PostgreSQL / SQL"),
    (10, re.compile(r"\bb2b\b", re.I), "możliwe B2B"),
    (20, re.compile(r"comarch|optima|enova|subiekt|symfonia", re.I), "zna system ERP z ogłoszenia"),
    (10, re.compile(r"bez doświadczen|nie wymagamy doświadczen|bez wymogu doświadcz", re.I),
     "nie wymaga doświadczenia"),
]

# Miasta w zasięgu dojazdu z Limanowej. Wcześniej ta lista żyła tylko w zbieraj.py
# i działała wyłącznie dla pracuj.pl; theprotocol i nofluffjobs nie podają
# współrzędnych, więc bloker geograficzny nigdy im nie odpalał i stacjonarny
# Wrocław stał w rankingu jak oferta w zasięgu.
W_ZASIEGU = re.compile(
    r"limanowa|nowy s[ąa]cz|mszana|bochnia|brzesko|nowy targ|krak[óo]w|niepo[łl]omice"
    r"|wieliczka|my[śs]lenice|dobczyce|tarn[óo]w|gorlice|rabka|zakopane|wadowice"
    r"|skawina|chrzan[óo]w|o[śs]wi[ęe]cim|andrych[óo]w|sucha beskidzka|maków"
    r"|remote|zdaln", re.I)

# Biuro poza zasięgiem, o którym mówi dopiero treść ogłoszenia: portal podał
# Kraków, a ogłoszenie zapraszało „2 dni w miesiącu do naszego łódzkiego biura" (17.12).
# Miasto liczy się tylko obok słowa „biuro" — nie „siedziba" ani „registered office",
# bo to adres spółki z klauzuli RODO, nie miejsce pracy. Jeśli obok któregoś biura stoi miasto
# w zasięgu albo praca zdalna, oferta zostaje.
BIURO = re.compile(r"biur\w*|oddzia[łl]\w*|(?<!ms )(?<!microsoft )(?<!registered )\boffice\b(?!\s*365)", re.I)
MIASTA_DALEKO = [(nazwa, re.compile(wzor, re.I)) for nazwa, wzor in [
    ("Warszawa", r"\bwarszaw|\bwarsaw"), ("Łódź", r"\błód[źz]|\błodz|\blodz"),
    ("Wrocław", r"\bwrocław|\bwroclaw"), ("Poznań", r"\bpozna[ńn]"),
    ("Trójmiasto", r"\bgda[ńn]sk|\bgdyni|\bsopot|\btrójmiast"),
    ("Katowice", r"\bkatowic|\bgliwic|\bsosnow"), ("Lublin", r"\blublin|\blubelsk"),
    ("Rzeszów", r"\brzesz[óo]w"), ("Białystok", r"\bbiałyst|\bbiałost|\bbialyst"),
    ("Szczecin", r"\bszczeci"), ("Bydgoszcz", r"\bbydgos"), ("Toruń", r"\btoru[ńn]"),
    ("Olsztyn", r"\bolsztyn"), ("Kielce", r"\bkielc|\bkielec"), ("Opole", r"\bopol[eua]\b|\bopolsk"),
    ("Częstochowa", r"\bczęstochow"), ("Radom", r"\bradom"), ("Bielsko-Biała", r"\bbielsk"),
]]


def _biuro_daleko(tekst):
    """Miasto biura spoza zasięgu z treści ogłoszenia albo None."""
    daleko, blisko = [], False
    for m in BIURO.finditer(tekst or ""):
        okno = tekst[max(0, m.start() - 45): m.end() + 45]
        blisko = blisko or bool(W_ZASIEGU.search(okno))
        daleko += [nazwa for nazwa, wzor in MIASTA_DALEKO if wzor.search(okno)]
    return None if blisko or not daleko else daleko[0]


def _km(lat, lon):
    if lat is None or lon is None:
        return None
    from math import radians, sin, cos, asin, sqrt
    la1, lo1, la2, lo2 = map(radians, [DOM[0], DOM[1], float(lat), float(lon)])
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return round(2 * 6371 * asin(sqrt(h)), 1)


# Blokery sprawdzane WYŁĄCZNIE w tytule i poziomie stanowiska. W pełnym opisie
# dawały fałszywe trafienia — „pracujesz pod okiem seniora" wycinało ofertę juniorską.
BLOKERY_TYTUL = [
    ("senior", re.compile(r"\b(senior|sr\.|starszy|lead|principal|architekt|ekspert|expert|staff|mid)\b", re.I),
     "stanowisko seniorskie lub mid"),
    # nofluffjobs oznacza wolontariat skrótem „Wol." na początku tytułu
    ("wolontariat", re.compile(r"^wol\.|wolontar|volunteer", re.I), "wolontariat, bez wynagrodzenia"),
]

# nofluffjobs przy zapytaniu o juniorów zwraca wszystkie branże, a pierwsza kafelka
# to kategoria. Bez tego w torze IT stały oferty z HR, finansów i sprzedaży.
NIE_IT_NOFLUFF = {"customer-service", "finance", "logistics", "office-administration",
                  "hr", "sales", "marketing", "mechanics"}

# Kierunek od 16.12 (zastąpił stanowiska pośrednie z 4.11): praca przy budowaniu
# systemów i aplikacji, docelowo Python. Sprawdzane w tytule — w opisie „support"
# i „analiza" występują w co drugim ogłoszeniu.
ROLA_DEV = re.compile(r"develop|programist|programmer|deweloper|inżynier\w* oprogramowania|software"
                      r"|(?:backend|back-end|full.?stack|frontend|front-end|data|python|ai|ml|web"
                      r"|automation|platform)\s+engineer", re.I)
# Role bez budowania. Odpadają, chyba że tytuł mówi wprost o programowaniu —
# „Application Support Developer" zostaje, „Support Analyst" nie.
NIE_BUDOWANIE = re.compile(r"support|help\s?desk|service\s?desk|hotline|\bsoc\b|\bnoc\b|pentest|haker|hacker"
                           r"|analyst|analityk|administrator|\badmin\b|konsultant|consultant|product owner"
                           r"|project manager|kierownik|manager|scrum master|trener|nauczyc|korepetytor"
                           r"|teacher|tutor|specjalist\w* ds|informatyk śledcz|installation|asystent|assistant"
                           r"|wsparci|rekrut|recruit|sprzeda|\bsales\b|infrastruktur|endpoint|technik", re.I)
PYTHON_TYTUL = re.compile(r"\bpython\b|django|fastapi|flask", re.I)
# Drugi kierunek (17.12): budowanie z AI i automatyzacja procesów w firmie. Tu rekrutacja
# częściej stoi na projektach niż na quizie ze składni, a doświadczenie z biznesu się liczy.
# Bez automatyzacji testów i marketingu — to QA i konfiguracja narzędzi, nie budowanie.
AI_TYTUL = re.compile(r"\bai\b|\bgenai\b|\bllm|sztucznej inteligencji|\bagentic|automat(?:ion|i[sz]ation)"
                      r"|automatyzac|\bn8n\b|low.?code|no.?code|power (?:platform|apps|automate)|\brpa\b"
                      r"|forward deployed", re.I)
NIE_AI = re.compile(r"\btest|\bqa\b|marketing", re.I)


def rola_ai(tytul):
    tytul = tytul or ""
    return bool(AI_TYTUL.search(tytul)) and not NIE_AI.search(tytul)


def _nie_buduje(tytul):
    """„Specjalista ds. AI” to w ogłoszeniach zwykle wdrażanie narzędzi AI w firmie, więc
    zostaje. „AI Consultant” i „AI Project Manager” odpadają jak każdy konsultant i PM."""
    trafienia = [m.group(0).lower() for m in NIE_BUDOWANIE.finditer(tytul)]
    if not trafienia or ROLA_DEV.search(tytul):
        return False
    return not (rola_ai(tytul) and all(t.startswith("specjalist") for t in trafienia))

# Obcy stack: jeśli w technologiach nie ma nic z jego warsztatu, a są technologie
# z zupełnie innego świata, to nie jest oferta dla niego.
# Python, SQL i backend to jego kierunek, nie obcy świat — wcześniej `python`
# siedział w OBCY_STACK i wycinał czyste oferty pythonowe (m.in. Junior Python
# Developer), czyli dokładnie to, czego szuka.
JEGO_STACK = re.compile(r"javascript|typescript|react|next\.?js|node|tailwind|html|css|sql|postgres"
                        r"|python|fastapi|django|flask|sqlite|pandas|\betl\b|bash|linux|docker", re.I)
OBCY_STACK = re.compile(r"\bjava\b|c#|\.net|c\+\+|\bphp\b|ruby|\bgo\b|scala|abap|salesforce"
                        r"|\bsap\b|delphi|kotlin|swift|abap", re.I)


def ocen(oferta):
    """Zwraca (punkty, uzasadnienie[], blokery[])."""
    tor = oferta.get("tor", "it")
    tekst = " ".join(str(oferta.get(k) or "") for k in
                     ("tytul", "opis", "wymagania", "technologie", "firma"))
    punkty, powody, blokery = 0, [], []

    tytul = f"{oferta.get('tytul') or ''} {oferta.get('poziom') or ''}"
    for kod, wzor, opis in BLOKERY_TYTUL:
        if wzor.search(tytul):
            blokery.append(f"{kod}: {opis}")

    if tor == "it":
        tech = " ".join(oferta.get("technologie") or []) + " " + (oferta.get("tytul") or "")
        if OBCY_STACK.search(tech) and not JEGO_STACK.search(tech):
            blokery.append("obcy_stack: technologie spoza jego warsztatu")
        if _nie_buduje(oferta.get("tytul") or ""):
            blokery.append("nie_ta_rola: rola bez budowania systemów i aplikacji")
        kat = (oferta.get("technologie") or [""])[0] if oferta.get("zrodlo") == "nofluffjobs" else ""
        if kat in NIE_IT_NOFLUFF:
            blokery.append(f"nie_it: kategoria {kat} spoza IT")

    for kod, wzor, opis in BLOKERY_IT:
        m = wzor.search(tekst)
        if not m:
            continue
        if _miekki(tekst, m.start(), m.end()):
            punkty -= 10
            powody.append((-10, f"{opis} (miękki wymóg)"))
        else:
            blokery.append(f"{kod}: {opis}")

    # Wymagania językowe bierzemy z osobnego pola API, nie z opisu. nofluffjobs
    # skraca opis do ~110 znaków, więc po samym tekście angielski B2 był
    # niewidoczny — 17 z 23 najwyżej punktowanych ofert przechodziło jako czyste.
    NAZWY = {"en": "angielski", "de": "niemiecki", "fr": "francuski",
             "nl": "niderlandzki", "es": "hiszpański", "it": "włoski"}
    for j in (oferta.get("jezyki") or []):
        kod = (j.get("code") or "").lower()
        poziom = (j.get("level") or "").upper()
        if (j.get("type") or "").upper() != "MUST" or kod not in NAZWY:
            continue
        etykieta = "angielski_b2" if kod == "en" else "inny_jezyk"
        if poziom in ("B2", "C1", "C2"):
            if not any(b.startswith(etykieta) for b in blokery):
                blokery.append(f"{etykieta}: {NAZWY[kod]} {poziom} jako wymóg (pole API)")
        elif not poziom:
            powody.append((0, f"{NAZWY[kod]} wymagany, poziom nieokreślony — do sprawdzenia"))

    for waga, wzor, opis in PLUSY_IT:
        if wzor.search(tekst):
            punkty += waga
            powody.append((waga, opis))

    if tor == "it" and ROLA_DEV.search(oferta.get("tytul") or ""):
        punkty += 15
        powody.append((15, "rola przy budowaniu oprogramowania"))
    if tor == "it" and PYTHON_TYTUL.search(oferta.get("tytul") or ""):
        punkty += 30
        powody.append((30, "Python w tytule — docelowy kierunek"))
    if tor == "it" and rola_ai(oferta.get("tytul")):
        punkty += 20
        powody.append((20, "AI lub automatyzacja w tytule — budowanie z AI"))

    if tor == "it":
        for waga, wzor, opis in MINUSY_IT:
            if wzor.search(tekst):
                punkty += waga
                powody.append((waga, opis))

    # tryb pracy i odległość
    km = oferta.get("km")
    if km is None and oferta.get("lat"):
        km = _km(oferta.get("lat"), oferta.get("lon"))
        oferta["km"] = km
    biuro = None if oferta.get("zdalnie") else _biuro_daleko(
        f"{oferta.get('opis') or ''} {oferta.get('wymagania') or ''}")
    if oferta.get("zdalnie"):
        punkty += 20
        powody.append((20, "praca zdalna"))
    elif biuro:
        blokery.append(f"geografia: biuro — {biuro} (z treści ogłoszenia)")
    elif km is not None:
        if km <= 40:
            punkty += 20; powody.append((20, f"dojazd {km} km"))
        elif km <= 80:
            punkty += 5;  powody.append((5, f"dojazd {km} km"))
        else:
            blokery.append(f"geografia: {km} km bez trybu zdalnego")
    elif oferta.get("miasto"):
        if W_ZASIEGU.search(oferta["miasto"]):
            punkty += 15
            powody.append((15, f"w zasięgu dojazdu — {oferta['miasto']}"))
        else:
            blokery.append(f"geografia: {oferta['miasto']} bez trybu zdalnego")

    # wynagrodzenie wobec progu
    do = oferta.get("placa_do") or oferta.get("placa_od")
    if do:
        if do >= 7000:   punkty += 20; powody.append((20, f"widełki do {do:.0f}"))
        elif do >= PROG_MIN: punkty += 10; powody.append((10, f"widełki do {do:.0f}"))
        else: blokery.append(f"widelki: poniżej progu {PROG_MIN} zł")
    # Przy zapytaniu o juniorów widełki od 18 tys. (albo do 28 tys. bez dolnej
    # granicy) znaczą, że firma i tak szuka mida — tak DevOps do 36 tys. stał
    # w czołówce bez żadnego blokera.
    od = oferta.get("placa_od")
    if tor == "it" and ((od and od >= 18000) or (not od and do and do >= 28000)):
        punkty -= 25
        powody.append((-25, "widełki na poziomie mid/senior"))

    powody.sort(key=lambda x: -x[0])
    return punkty, [p for _, p in powody], blokery
