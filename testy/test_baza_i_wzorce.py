"""Zapis ofert, deduplikacja i wzorce z odrzuconych — na tymczasowej bazie."""
import contextlib, io, json, pathlib, tempfile, unittest

from radar import baza, wzorce
from radar.punktacja import ocen


def oferta(nr, tytul, firma="Firma", **pola):
    o = {"zrodlo": "test", "zrodlo_id": str(nr), "tor": "it", "tytul": tytul, "firma": firma,
         "opis": "", "technologie": [], "zdalnie": True, "placa_od": 8000, "placa_do": 11000}
    o.update(pola)
    o["punkty"], o["powody"], o["blokery"] = ocen(o)
    return o


class ZBaza(unittest.TestCase):
    def setUp(self):
        self.katalog = tempfile.TemporaryDirectory()
        self.stara = baza.SCIEZKA
        baza.SCIEZKA = pathlib.Path(self.katalog.name) / "test.db"
        self.db = baza.polacz()

    def tearDown(self):
        self.db.close()
        baza.SCIEZKA = self.stara
        self.katalog.cleanup()

    def status(self, zrodlo_id):
        return self.db.execute("select status from oferty where zrodlo_id=?", (zrodlo_id,)).fetchone()[0]

    def nr(self, zrodlo_id):
        return self.db.execute("select rowid from oferty where zrodlo_id=?", (zrodlo_id,)).fetchone()[0]


class TestZapis(ZBaza):
    def test_ta_sama_oferta_w_dwoch_miastach_liczy_sie_raz(self):
        nowe = baza.zapisz(self.db, [oferta(1, "Junior Python Developer", "ACME", miasto="Kraków"),
                                     oferta(2, "Junior  Python Developer", "acme", miasto="Tarnów")])
        self.assertEqual(nowe, 1)

    def test_reczny_status_przetrwa_odswiezenie(self):
        baza.zapisz(self.db, [oferta(1, "Junior Python Developer")])
        self.db.execute("update oferty set status='aplikowano'")
        baza.zapisz(self.db, [oferta(1, "Junior Python Developer")])
        self.assertEqual(self.status("1"), "aplikowano")


class TestWzorce(ZBaza):
    def odrzuc(self, zrodlo_id):
        self.db.execute("update oferty set status='pominieta' where zrodlo_id=?", (zrodlo_id,))

    def test_trzy_odrzucenia_tworza_wzorzec(self):
        baza.zapisz(self.db, [oferta(i, f"DevOps Engineer {i}", f"Firma {i}") for i in range(1, 5)])
        for i in ("1", "2"):
            self.odrzuc(i)
        self.assertNotIn("s:devops", wzorce.naucz(self.db))
        self.odrzuc("3")
        self.assertIn("s:devops", wzorce.naucz(self.db))
        wzorce.zastosuj(self.db)
        self.assertEqual(self.status("4"), "odrzucona_filtrem")

    def test_chronione_slowa_nie_zostaja_wzorcem(self):
        baza.zapisz(self.db, [oferta(i, "Junior Java Developer", f"Firma {i}") for i in range(1, 4)])
        for i in ("1", "2", "3"):
            self.odrzuc(i)
        nauczone = wzorce.naucz(self.db)
        self.assertNotIn("s:developer", nauczone)
        self.assertIn("s:java", nauczone)

    def test_firma_z_roznych_portali_to_jedna_firma(self):
        baza.zapisz(self.db, [oferta(1, "Cloud Engineer", "Mindbox Sp. z o.o."),
                              oferta(2, "FinOps Engineer", "MINDBOX"),
                              oferta(3, "Data Platform Engineer", "Mindbox sp. z o.o."),
                              oferta(4, "Backend Engineer", "Mindbox")])
        for i in ("1", "2", "3"):
            self.odrzuc(i)
        self.assertIn("f:mindbox", wzorce.naucz(self.db))

    def test_przywrocenie_zdejmuje_wzorzec_z_oferty(self):
        import aplikuj
        baza.zapisz(self.db, [oferta(i, f"QA Tester {i}", f"Firma {i}") for i in range(1, 5)])
        for i in ("1", "2", "3"):
            self.odrzuc(i)
        wzorce.zastosuj(self.db)
        with contextlib.redirect_stdout(io.StringIO()):
            aplikuj.przywroc(self.db, self.nr("4"))
        self.assertEqual(self.status("4"), "nowa")
        blokery = json.loads(self.db.execute("select blokery from oferty where zrodlo_id='4'").fetchone()[0])
        self.assertEqual(blokery, [])

    def test_zapomniany_wzorzec_nie_dziala(self):
        baza.zapisz(self.db, [oferta(i, f"DevOps Engineer {i}", f"Firma {i}") for i in range(1, 5)])
        for i in ("1", "2", "3"):
            self.odrzuc(i)
        wzorce.zastosuj(self.db)
        with contextlib.redirect_stdout(io.StringIO()):
            wzorce.zapomnij(self.db, "s:devops")
        self.assertEqual(self.status("4"), "nowa")


if __name__ == "__main__":
    unittest.main()
