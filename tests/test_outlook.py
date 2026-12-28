"""Offline outlook checks. No network or Home Assistant required."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "dwd_weather_warnings"))
import dwd_outlook as mod


class OutlookTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 23, 45, tzinfo=timezone.utc)
        self.calls = []

    def data(self, name):
        self.calls.append(name)
        if not name:
            return '<a href="VHDL54_DWMO_312338_html">latest</a>'
        if name.startswith("VHDL54"):
            return ("<strong>Letzte Aktualisierung: 01.01.2027, 00.38 Uhr</strong>\n"
                    "<pre>Wechselnde Bewölkung, sonnige Abschnitte im Westen.\n"
                    "WIND/STURM:\nAm Samstag im Flachland starke Böen.</pre>")
        label = {"50": "Heute", "51": "Am Samstag", "52": "Am Sonntag"}[name[4:6]]
        return label + " wechselnd bewölkt, am Nachmittag länger sonnig."

    def test_year_boundary_and_cache(self):
        data = mod.collect(get=self.data, now=self.now)
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(data["topics"], ["WIND/STURM"])
        self.assertEqual(data["days"][2]["date"], "2027-01-03")
        again = mod.collect(data, self.data, self.now + timedelta(minutes=30))
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(again["published"], data["published"])
        self.assertGreater(again["checked"], data["checked"])

    def test_old_missing_corrupt_future(self):
        for hours in [10, -1]:
            with self.assertRaises(ValueError):
                mod.collect(get=self.data, now=self.now + timedelta(hours=hours))
        for bad in ["", "VHDL51", "VHDL54"]:
            with self.assertRaises(ValueError):
                mod.collect(get=lambda f: "" if f.startswith(bad) else self.data(f), now=self.now)
        with self.assertRaises(ValueError):
            mod.collect(get=lambda f: self.data(f).replace("Samstag", "Montag"), now=self.now)
        with self.assertRaises(TimeoutError):
            mod.collect(get=lambda _: (_ for _ in ()).throw(TimeoutError()), now=self.now)
        self.assertEqual(mod.state_of(mod.collect(get=self.data, now=self.now)), "Hinweis")

    def test_scope(self):
        for area in ["Oberfranken", "Mittelfranken", "Bamberg", "Forchheim",
                     "Regnitztal", "Fränkischen Schweiz", "Flachland", "Hirschaid"]:
            self.assertIn(area, mod.regional("WIND:\nBöen in " + area + ".", [])["headline"])
        for area in ["Unterfranken", "Mainfranken", "Oberpfalz", "Bayerischen Wald",
                     "Bayerwald", "Gipfeln", "Kammlagen", "Untermain", "Großen Arber"]:
            data = mod.regional("WIND:\nBöen in " + area + " bis 100 km/h.", [])
            self.assertEqual(data["topics"], [])
            self.assertFalse(data["headline"])

    def test_mixed(self):
        self.assertEqual(mod.excerpts("In den Kammlagen Böen bzw. Sturmböen."), "")
        self.assertEqual(mod.excerpts("Maximal 6 bis 10, am Untermain 12 Grad."), "Maximal 6 bis 10 Grad.")
        self.assertEqual(mod.excerpts("Regen in der Nacht, oberhalb 1000-1200 m Schnee."), "Regen in der Nacht.")
        report = ("SCHNEE:\nIm höheren Bayerwald Glätte.\nWIND:\n"
                  "Im Flachland Böen um 60 km/h, auf den Gipfeln bis 100 km/h.")
        data = mod.regional(report, [{"date":"2026-12-27", "text":
                            "In Mainfranken 10 Grad, in Oberfranken 7 Grad."}])
        self.assertEqual(data["topics"], ["WIND"])
        self.assertIn("60 km/h", data["headline"])
        self.assertNotIn("100", data["report"])
        self.assertEqual(data["days"][0]["text"], "In Oberfranken 7 Grad.")

    def test_no_hazard(self):
        self.assertFalse(mod.hints("ALLGEMEIN:\nKeine warnrelevanten Wettererscheinungen."))
        self.assertFalse(mod.hints("WIND:\nKeine warnrelevanten Böen."))
        self.assertEqual(mod.hints("GEWITTER:\nNachmittags örtlich Gewitter."), ["GEWITTER"])
        with self.assertRaises(ValueError):
            mod.download("https://example.invalid/")


if __name__ == "__main__":
    unittest.main()
