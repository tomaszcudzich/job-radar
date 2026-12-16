"""Widełki z tekstu pracuj.pl — bez nich próg wynagrodzenia nie działa."""
import unittest

from radar.zbieraj import widelki_z_opisu


class TestWidelki(unittest.TestCase):
    def test_miesieczne(self):
        o = widelki_z_opisu({"placa_opis": "8 000–12 000 zł brutto / mies."})
        self.assertEqual((o["placa_od"], o["placa_do"]), (8000, 12000))

    def test_godzinowe_przeliczone_na_miesiac(self):
        o = widelki_z_opisu({"placa_opis": "70–90 zł netto (+ VAT) / godz."})
        self.assertEqual((o["placa_od"], o["placa_do"]), (70 * 160, 90 * 160))

    def test_bez_widelek(self):
        self.assertNotIn("placa_od", widelki_z_opisu({"placa_opis": None}))


if __name__ == "__main__":
    unittest.main()
