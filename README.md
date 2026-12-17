# job-radar

Narzędzie, którego używam na co dzień w szukaniu pracy. Co rano zbiera juniorskie oferty IT
z kilku portali, odrzuca te z wymaganiami, których nie spełniam, układa resztę według dopasowania
do mojego profilu i pokazuje je w aplikacji na telefonie. Z ofert, które odrzucam ręcznie,
uczy się wzorców i kolejne podobne ukrywa sam.

Python 3.9 i SQLite, bez zewnętrznych bibliotek. Uruchamiany przez launchd na Macu.

<p>
  <img src="docs/oferty.png" width="300" alt="Lista ofert w aplikacji na telefonie">
  &nbsp;
  <img src="docs/odrzucone.png" width="300" alt="Odrzucone oferty i wzorce, których radar się nauczył">
</p>

## Jak działa

```
launchd, 6:00 → runner.py
  ├─ radar/zbieraj.py    pobieranie: theprotocol.it i nofluffjobs (API), pracuj.pl (__NEXT_DATA__)
  ├─ radar/punktacja.py  reguły: blokery i punkty, każda decyzja z podanym powodem
  ├─ radar/baza.py       SQLite: deduplikacja, statusy ofert, historia przebiegów
  ├─ radar/wzorce.py     wzorce z ofert odrzuconych ręcznie
  └─ raport.py           raport HTML i CSV

aplikacja.py   panel na telefon (http.server), dostępny tylko przez Tailscale
aplikuj.py     to samo z terminala: śledzenie aplikacji, przypomnienia o ponowieniu
radar/szanse.py  opcjonalna ocena szans przez Claude Code (domyślnie wyłączona)
```

## Decyzje projektowe

**Blokery nie kasują ofert.** Oferta z twardym wymogiem, którego nie spełniam (angielski B2+,
kilka lat komercyjnego doświadczenia, rola bez programowania), trafia do zakładki Odrzucone razem
z powodem. Zły wzorzec potrafi po cichu wyciąć cały rynek, więc każdą decyzję filtra da się przejrzeć.

**Wymóg twardy czy miękki.** Jeśli w pobliżu trafienia stoi „mile widziane", „nice to have"
albo „atutem", wymóg nie blokuje oferty, tylko obniża jej punkty.

**Wymagania ze szczegółów oferty.** Wyszukiwarki portali zwracają skrócony opis, w którym zwykle
nie ma sekcji wymagań. Bez dociągnięcia szczegółów wymóg angielskiego B2 był niewidoczny
i większość najwyżej ocenionych ofert przechodziła jako czysta.

**Deduplikacja.** Ta sama oferta bywa wystawiona osobno na kilkanaście miast. Klucz to
znormalizowany tytuł i firma, porównywany tylko z ofertami z ostatnich trzech dni, żeby
ogłoszenie wystawione ponownie po miesiącu nie zginęło jako kopia starego.

**Tylko żywe oferty.** Lista pokazuje oferty, które wróciły w ostatnim przebiegu swojego źródła.
Jeśli jedno źródło padnie, jego oferty zostają widoczne z poprzednią datą, zamiast zniknąć.

**Cichy błąd jest gorszy od głośnego.** Każdy przebieg zapisuje się w bazie. Źródło, które zwróciło
zero ofert albo błąd, jest oznaczone w panelu, a oferty ocenione bez szczegółów są wypisywane
w logu przebiegu.

**Wzorce bez czarnej skrzynki.** Słowo z tytułu albo firma, które powtórzy się w trzech odrzuconych
ofertach, staje się wzorcem. Wzorce są widoczne w panelu z licznikiem i przyciskiem „Zapomnij".
Oferta przywrócona spod wzorca liczy się jako dobry przykład, więc wzorzec, który za często się myli,
sam przestaje działać. Słowa z rdzenia kierunku (python, developer, backend…) nigdy nie stają się wzorcem.

**Ocena szans przez model językowy.** `radar/szanse.py` woła Claude Code w trybie bez okna
(`claude -p`), bez dostępu do narzędzi, z wymuszonym schematem JSON. Treść ogłoszeń jest
w promptcie danymi, nie poleceniami. Domyślnie wyłączona, bo zużywa limit planu.

## Panel na telefon

`aplikacja.py` to serwer na `http.server` z biblioteki standardowej. Wpuszcza wyłącznie localhost
i adresy Tailscale (`100.64.0.0/10`), a formularze przyjmuje tylko z tej samej strony (sprawdzanie
`Origin`), więc obca strona otwarta na telefonie nie wyśle niczego w moim imieniu. Po dodaniu
do ekranu początkowego iPhone'a działa jak aplikacja, w trybie jasnym i ciemnym.

## Uruchomienie

Wymagania: Python 3.9+ i `curl`.

```bash
python3 runner.py                 # przebieg: pobranie, punktacja, raport w dane/
python3 aplikacja.py              # panel na porcie 8765
python3 aplikuj.py dzis           # co ponowić dzisiaj i licznik tygodnia
python3 -m unittest discover -s testy -t .
```

Codzienne uruchamianie: pliki w `launchd/` (po wpisaniu własnej ścieżki) kopiuje się
do `~/Library/LaunchAgents/` i ładuje przez `launchctl load`.

## Struktura

```
runner.py            codzienny przebieg
aplikacja.py         panel na telefon
aplikuj.py           śledzenie aplikacji z terminala
przelicz.py          przeliczenie bazy po zmianie reguł
raport.py            raport HTML i CSV
radar/
  zrodla/            klienci portali: theprotocol, nofluffjobs, pracuj
  zbieraj.py         sprowadzenie ofert do wspólnego kształtu
  punktacja.py       reguły
  wzorce.py          uczenie się z odrzuconych
  baza.py            SQLite
  szanse.py          ocena szans przez Claude Code
testy/               testy jednostkowe (unittest)
launchd/             harmonogram na macOS
```

## Uwagi

Reguły punktacji są pisane pod mój profil: junior, Python, aplikacje webowe oraz AI
i automatyzacja, Kraków albo praca zdalna. To narzędzie, nie biblioteka do ponownego użycia.

Radar pobiera publicznie dostępne strony i API, z przerwami między zapytaniami.

Kod powstaje z Claude Code, tak jak w moich pozostałych projektach.

Tomasz Cudzich · [vlcode.pl](https://vlcode.pl)
