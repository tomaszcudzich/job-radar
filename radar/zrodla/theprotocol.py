#!/usr/bin/env python3
"""theprotocol.it -> oferty. Zweryfikowane 2026-09-19."""
import json, time, urllib.request, urllib.parse, urllib.error, http.cookiejar

GW = "https://apus-api.theprotocol.it"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

class Protocol:
    def __init__(self):
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.h = {"User-Agent": UA, "Accept": "application/json",
                  "Origin": "https://theprotocol.it", "Referer": "https://theprotocol.it/"}
        self.tok = self._csrf()
    def _csrf(self):
        self.op.open(urllib.request.Request(GW + "/csrf-token", headers=self.h), timeout=30).read()
        for c in self.cj:
            if c.name == "XSRF-TOKEN":
                return c.value
        raise RuntimeError("brak XSRF-TOKEN")
    def search(self, filters=None, page=1, size=50, order="DATE", _retry=True):
        qs = urllib.parse.urlencode({"pageNumber": page, "pageSize": size, "orderby.field": order})
        h = dict(self.h, **{"Content-Type": "application/json", "X-XSRF-TOKEN": self.tok})
        req = urllib.request.Request(GW + "/offers/_search?" + qs,
              data=json.dumps(filters or {}).encode(), headers=h, method="POST")
        try:
            return json.loads(self.op.open(req, timeout=30).read())
        except urllib.error.HTTPError as e:
            if e.code == 401 and _retry:
                self.tok = self._csrf(); return self.search(filters, page, size, order, False)
            raise
    def all(self, filters=None, order="DATE", max_pages=200, delay=0.3):
        out, p = [], 1
        while p <= max_pages:
            r = self.search(filters, page=p, size=50, order=order)
            out += r["offers"]
            if p >= r["page"]["count"]: break
            p += 1; time.sleep(delay)
        return out
    def szczegoly(self, oid, _retry=True):
        """Pełna treść ogłoszenia. Wyszukiwarka zwraca tylko `aboutProject`,
        a wymagania — poziom angielskiego, lata doświadczenia — siedzą wyłącznie
        tutaj, w `textSections`. Bez tego bloker językowy nie ma czego czytać.

        Przy serii ponad stu żądań API zaczyna odmawiać — pojedyncze zapytanie
        przechodzi, dwieście pod rząd już nie. Dlatego wycofujemy się z rosnącą
        przerwą, a 401 dodatkowo odnawia token, jak w search(). Bez tego 126 ofert
        z 254 cicho przechodziło na skróconym opisie i wychodziło z filtru jako czyste."""
        h = dict(self.h, **{"X-XSRF-TOKEN": self.tok})
        ostatni = None
        for proba, pauza in enumerate((0, 5, 15, 30)):
            if pauza:
                time.sleep(pauza)
            try:
                h["X-XSRF-TOKEN"] = self.tok
                return json.loads(self.op.open(
                    urllib.request.Request(GW + "/offers/" + str(oid), headers=h), timeout=30).read())
            except urllib.error.HTTPError as e:
                ostatni = e
                if e.code in (401, 403):
                    try:
                        self.tok = self._csrf()
                    except Exception:
                        pass
                elif e.code not in (429, 500, 502, 503, 504):
                    raise            # 404 i spółka nie naprawią się czekaniem
        raise ostatni

    def suggest(self, q, source="cities"):
        h = dict(self.h, **{"X-XSRF-TOKEN": self.tok})
        u = GW + "/offers/_search/suggestions/" + source + "?" + urllib.parse.urlencode({"query": q})
        return json.loads(self.op.open(urllib.request.Request(u, headers=h), timeout=30).read())["suggestions"]
