"""Reguły punktacji: blokery mają łapać twarde wymagania, a nie wycinać dobrych ofert."""
import unittest

from radar.punktacja import ocen, rola_ai


def oferta(**pola):
    o = {"tor": "it", "zrodlo": "test", "tytul": "Junior Python Developer", "firma": "Firma",
         "opis": "", "technologie": ["python"], "zdalnie": True, "placa_od": 8000, "placa_do": 11000}
    o.update(pola)
    return o


def kody(o):
    return [b.split(":")[0] for b in ocen(o)[2]]


class TestBlokery(unittest.TestCase):
    def test_angielski_b2_jako_wymog(self):
        self.assertIn("angielski_b2", kody(oferta(opis="Wymagania: angielski na poziomie B2.")))
        self.assertIn("angielski_b2", kody(oferta(opis="Swobodna komunikacja w języku angielskim (poziom min. B2)")))

    def test_angielski_mile_widziany_nie_blokuje(self):
        punkty_twardy = ocen(oferta())[0]
        o = oferta(opis="Mile widziany angielski na poziomie B2.")
        self.assertNotIn("angielski_b2", kody(o))
        self.assertLess(ocen(o)[0], punkty_twardy)

    def test_dobry_angielski_bez_poziomu(self):
        self.assertIn("angielski_b2", kody(oferta(opis="Good written and spoken English skills")))
        self.assertIn("angielski_b2", kody(oferta(opis="Wymagania: dobra znajomość języka angielskiego")))

    def test_naglowek_nice_to_have_po_wymogu_nie_zmiekcza(self):
        o = oferta(opis="Good written and spoken English skills Nice to have: Docker, Kubernetes")
        self.assertIn("angielski_b2", kody(o))
        self.assertNotIn("angielski_b2", kody(oferta(opis="English B2 is a plus")))
        # „is a plus" dotyczy francuskiego, nie angielskiego przed nim
        self.assertIn("angielski_b2", kody(oferta(opis="Fluent in Polish and English; French is a plus")))

    def test_jezyk_z_pola_api(self):
        o = oferta(jezyki=[{"code": "en", "level": "C1", "type": "MUST"}])
        self.assertIn("angielski_b2", kody(o))

    def test_lata_doswiadczenia(self):
        self.assertIn("lata_komercyjne", kody(oferta(opis="3+ years of commercial experience")))

    def test_rola_bez_programowania(self):
        self.assertIn("nie_ta_rola", kody(oferta(tytul="Support Analyst")))
        self.assertIn("nie_ta_rola", kody(oferta(tytul="Młodszy Specjalista ds. Helpdesk")))

    def test_programowanie_w_tytule_wygrywa(self):
        self.assertNotIn("nie_ta_rola", kody(oferta(tytul="Application Support Developer")))

    def test_specjalista_ds_ai_zostaje(self):
        self.assertNotIn("nie_ta_rola", kody(oferta(tytul="Specjalista ds. AI")))
        self.assertNotIn("nie_ta_rola", kody(oferta(tytul="Specjalistka ds. automatyzacji procesów")))

    def test_konsultant_i_pm_od_ai_odpadaja(self):
        self.assertIn("nie_ta_rola", kody(oferta(tytul="Junior AI Consultant")))
        self.assertIn("nie_ta_rola", kody(oferta(tytul="AI Project Manager")))
        self.assertIn("nie_ta_rola", kody(oferta(tytul="Specjalista ds. AI i wsparcia IT")))

    def test_senior_w_tytule(self):
        self.assertIn("senior", kody(oferta(tytul="Senior Python Developer")))

    def test_widelki_ponizej_progu(self):
        self.assertIn("widelki", kody(oferta(placa_od=3000, placa_do=4000)))

    def test_stacjonarnie_poza_zasiegiem(self):
        self.assertIn("geografia", kody(oferta(zdalnie=False, miasto="Gdańsk")))
        self.assertNotIn("geografia", kody(oferta(zdalnie=False, miasto="Kraków")))

    def test_biuro_daleko_z_tresci(self):
        opis = "Zapraszamy 2 dni w miesiącu do naszego łódzkiego biura."
        self.assertIn("geografia", kody(oferta(zdalnie=False, miasto="Kraków", opis=opis)))
        self.assertNotIn("geografia", kody(oferta(zdalnie=True, miasto="Kraków", opis=opis)))

    def test_siedziba_i_biuro_w_zasiegu_nie_blokuja(self):
        for opis in ("Pracodawca: Firma sp. z o.o. z siedzibą w Warszawie.",
                     "registered office in Warsaw, ul. Grzybowska 87",
                     "Biura w Krakowie i Warszawie, praca hybrydowa."):
            self.assertNotIn("geografia", kody(oferta(zdalnie=False, miasto="Kraków", opis=opis)), opis)


class TestPunkty(unittest.TestCase):
    def test_python_w_tytule_wyzej(self):
        python = ocen(oferta(tytul="Junior Python Developer"))[0]
        inny = ocen(oferta(tytul="Junior PHP Developer", technologie=["php"]))[0]
        self.assertGreater(python, inny)

    def test_ai_i_automatyzacja_wyzej(self):
        zwykla = ocen(oferta(tytul="Junior Developer", technologie=["javascript"]))[0]
        for tytul in ("Junior AI Implementation Specialist", "Junior Automation Developer",
                      "Junior Power Platform Developer"):
            self.assertGreater(ocen(oferta(tytul=tytul, technologie=["javascript"]))[0], zwykla, tytul)

    def test_automatyzacja_testow_to_nie_ai(self):
        self.assertFalse(rola_ai("Junior Test Automation Engineer"))
        self.assertFalse(rola_ai("QA Engineer (Automation Focus)"))
        self.assertFalse(rola_ai("Junior Marketing Automation Specialist"))

    def test_widelki_mid_obnizaja(self):
        junior = ocen(oferta())[0]
        mid = ocen(oferta(placa_od=20000, placa_do=26000))[0]
        self.assertLess(mid, junior)


if __name__ == "__main__":
    unittest.main()
