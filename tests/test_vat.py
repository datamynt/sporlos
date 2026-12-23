"""app/vat.py: which VAT a Trackless sale gets, and what VIES must say before a number counts.

No network: every VIES answer is written here.
Run ONE FILE PER PROCESS:
    .venv/bin/python3 -m unittest tests.test_vat
"""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest import mock

import httpx

from app import legal_en, vat

BEFORE, FROM = date(2026, 12, 31), date(2027, 1, 1)
YES = vat.ViesAnswer(vat.CONFIRMED, "Beispiel GmbH")
UNKNOWN = vat.ViesAnswer(vat.UNKNOWN_NUMBER)
SILENT = vat.ViesAnswer(vat.NO_ANSWER)
DE = "DE811569869"      # numbers used here only for their format
GB = "GB980780684"


class DecisionTableTest(unittest.TestCase):
    def check(self, country, postcode, number, on, vies, kind, rate="0", reason=""):
        d = vat.decide(country, postcode, number, on, vies)
        self.assertEqual((d.kind, d.rate, d.reason), (kind, Decimal(rate), reason),
                         (country, postcode, number, on, vies))
        return d

    def test_norway(self):
        self.check("NO", "0461", "", BEFORE, None, vat.NORWAY, "25")
        d = self.check("NO", "0461", "NO 936 017 207 MVA", FROM, None, vat.NORWAY, "25")
        self.assertEqual(d.vat_id, "936017207MVA")
        self.check("NO", "0461", "936017208", FROM, None, vat.REFUSED, reason="norwegian_number")

    def test_eu_with_a_number(self):
        for on in (BEFORE, FROM):
            d = self.check("DE", "10115", DE, on, YES, vat.REVERSE)
            self.assertEqual((d.vat_id, d.registered_name), (DE, "Beispiel GmbH"))
            self.check("DE", "10115", DE, on, UNKNOWN, vat.REFUSED, reason="vies_invalid")
            for silence in (SILENT, None):  # not asked is the same as not answered
                self.check("DE", "10115", DE, on, silence, vat.REFUSED, reason="vies_down")
            self.check("DE", "10115", "DE12", on, YES, vat.REFUSED, reason="format")

    def test_the_offer_to_go_on_without_the_number_follows_the_date(self):
        self.assertIsNone(vat.decide("DE", "10115", DE, BEFORE, SILENT).rate_without_number)
        self.assertEqual(vat.decide("DE", "10115", DE, FROM, SILENT).rate_without_number, Decimal(19))

    def test_eu_without_a_number_from_2027_only(self):
        self.check("DE", "10115", "", BEFORE, None, vat.REFUSED, reason="oss_not_yet")
        self.check("DE", "10115", "", FROM, None, vat.OSS, "19")
        self.check("FI", "FI-00100", "", FROM, None, vat.OSS, "25.5")
        self.check("GR", "105 57", "", FROM, None, vat.OSS, "24")
        self.assertEqual(vat.OSS_FROM, FROM)

    def test_the_day_is_utc(self):
        # Half past midnight in Oslo on New Year's Day is still 2026 in UTC.
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc).astimezone(tz)
        with mock.patch.object(vat, "datetime", Clock):
            self.assertEqual(vat.today(), BEFORE)

    def test_every_eu_country_has_its_rate(self):
        self.assertEqual(len(vat.EU_RATES), 27)
        codes = {"NL": "1012 AB", "RO": "010011", "PT": "1000-001", "MT": "VLT 1117", "IE": "D02 X285"}
        four = {"AT", "BE", "BG", "CY", "DK", "HU", "LU", "LV", "SI"}
        for c, rate in vat.EU_RATES.items():
            code = codes.get(c) or ("1000" if c in four else "10115")
            self.check(c, code, "", FROM, None, vat.OSS, str(rate))
            self.assertGreaterEqual(rate, 15)  # the floor in the VAT Directive

    def test_united_kingdom(self):
        self.check("GB", "SW1A 1AA", "", FROM, None, vat.REFUSED, reason="uk_needs_number")
        self.assertEqual(self.check("GB", "SW1A 1AA", "980 7806 84", FROM, None, vat.UK).vat_id, GB)
        self.assertEqual(self.check("GB", "SW1A1AA", GB, BEFORE, None, vat.UK).vat_id, GB)
        for wrong in ("GB980780685", "GB123456789", "GB000000000", "GB98078068"):
            self.check("GB", "SW1A 1AA", wrong, FROM, None, vat.REFUSED, reason="uk_number")

    def test_northern_ireland_follows_the_uk_for_services(self):
        self.check("GB", "BT1 5GS", GB, FROM, None, vat.UK)
        self.check("GB", "BT1 5GS", "XI980780684", FROM, YES, vat.REFUSED, reason="northern_ireland")
        self.check("IE", "", "XI980780684", FROM, YES, vat.REFUSED, reason="other_country")

    def test_everyone_else_gets_no_vat(self):
        for c in ("US", "CH", "IS", "LI", "AU", "CA", "JP", "JE", "GI", "UA"):
            self.check(c, "", "", BEFORE, None, vat.OUTSIDE)
        self.assertEqual(vat.decide("US", "10001", "12-3456789", FROM).vat_id, "")

    def test_a_number_from_another_country_never_decides(self):
        self.check("FR", "75001", DE, FROM, YES, vat.REFUSED, reason="other_country")
        self.check("US", "10001", DE, FROM, YES, vat.REFUSED, reason="other_country")
        self.check("DE", "10115", GB, FROM, YES, vat.REFUSED, reason="other_country")

    def test_greece_writes_el(self):
        for typed in ("EL123456789", "GR123456789", "123456789"):
            self.assertEqual(self.check("GR", "10557", typed, FROM, YES, vat.REVERSE).vat_id, "EL123456789")

    def test_places_with_their_own_rules_are_refused_with_or_without_a_number(self):
        for c, code in (("ES", "35001"), ("ES", "E-38001"), ("ES", "51001"), ("ES", "52001"), ("DE", "27498"),
                        ("DE", "D-78266"), ("IT", "23041"), ("IT", "22061"), ("IT", "47890"), ("NO", "9170"), ("NO", "9178"), ("NO", "8099"), ("GR", "63086"),
                        ("FI", "22100"), ("FR", "97400"), ("FR", "98000"), ("DK", "3900"), ("MC", "98000"),
                        ("AX", "22100"), ("RE", "97400"), ("IM", "IM1 1AA"), ("SJ", "9170")):
            for number in ("", "ESB12345678" if c == "ES" else ""):
                self.check(c, code, number, FROM, YES, vat.REFUSED, reason="territory")

    def test_postcodes_shared_with_other_towns_are_decided_by_the_city(self):
        for city, kind in (("Cabiate", vat.OSS), ("Figino Serenza", vat.OSS), ("", vat.OSS),
                           ("Campione d'Italia", vat.REFUSED), ("CAMPIONE D’ITALIA", vat.REFUSED)):
            self.assertEqual(vat.decide("IT", "22060", "", FROM, city=city).kind, kind, city)
        with mock.patch.object(vat, "today", lambda: FROM):  # the form passes the city on
            self.assertEqual(vat.Buyer("A", "Via 1", "22060", "Campione", "", "IT", "").assess().reason, "territory")
        for city, kind in (("Chiuro", vat.OSS), ("Valdisotto", vat.OSS), ("LIVIGNO", vat.REFUSED), ("Trepalle", vat.REFUSED)):
            self.assertEqual(vat.decide("IT", "23030", "", FROM, city=city).kind, kind, city)
        self.check("NO", "9180", "", FROM, None, vat.NORWAY, "25")  # Skjervøy, on the mainland

    def test_regions_with_their_own_rate_need_a_number(self):
        for c, code, number in (("PT", "9000-001", "PT123456789"), ("PT", "9500", "PT123456789"),
                                ("AT", "6991", "ATU12345678"), ("GR", "85300", "EL123456789")):
            self.check(c, code, "", FROM, None, vat.REFUSED, reason="territory")
            self.check(c, code, number, FROM, YES, vat.REVERSE)
            self.assertIsNone(vat.decide(c, code, number, FROM, SILENT).rate_without_number)

    def test_a_postcode_that_cannot_be_right_is_not_a_way_around(self):
        for c, code in (("ES", ""), ("ES", "3500"), ("DE", "ABC"), ("PT", "90"), ("GB", "")):
            self.check(c, code, "", FROM, None, vat.REFUSED, reason="postcode")

    def test_unknown_and_restricted_countries(self):
        for c in ("", "XX", "EU", "UK"):
            self.check(c, "", "", FROM, None, vat.REFUSED, reason="country")
        for c in ("RU", "BY", "KP", "IR", "SY", "CU"):
            self.check(c, "", "", FROM, None, vat.REFUSED, reason="restricted")

    def test_half_a_cent_is_rounded_up(self):
        fi = vat.decide("FI", "00100", "", FROM)
        self.assertEqual([fi.vat(n) for n in (900, 1900, 4900)], [230, 485, 1250])
        self.assertEqual(vat.decide("DE", "10115", "", FROM).total(900), 1071)

    def test_the_terms_say_the_same(self):
        terms = " ".join(legal_en.terms("x@example.no").split())
        for line in ("we add 25% Norwegian VAT", "We add no VAT. You report it yourself".replace("We add", "we add"),
                     "we add the VAT of your country", "need a VAT number to buy a plan"):
            self.assertIn(line, terms)


class ViesTest(unittest.TestCase):
    N = vat.VatId("DE", "811569869")

    def setUp(self):
        vat._vies_cache.clear()
        p = mock.patch.object(vat.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def body(self, valid, why, name="---", number="811569869"):
        return {"isValid": valid, "userError": why, "name": name, "vatNumber": number}

    def test_only_a_clear_yes_confirms(self):
        read = lambda b, code=200: vat.read_vies(code, b, self.N).status  # noqa: E731
        self.assertEqual(read(self.body(True, "VALID")), vat.CONFIRMED)
        self.assertEqual(read(self.body(False, "INVALID")), vat.UNKNOWN_NUMBER)
        for b in (self.body(False, "MS_MAX_CONCURRENT_REQ"), self.body(False, "MS_UNAVAILABLE"),
                  self.body(True, "TIMEOUT"), self.body("true", "VALID"), self.body(True, "VALID", number="1"),
                  {}, [], None, "yes"):
            self.assertEqual(read(b), vat.NO_ANSWER, b)
        self.assertEqual(read(self.body(True, "VALID"), 500), vat.NO_ANSWER)

    def _get(self, *answers):
        it = iter(answers)

        def get(url, **kw):
            self.assertLessEqual(kw["timeout"], 10)
            a = next(it)
            if isinstance(a, Exception):
                raise a
            return httpx.Response(200, json=a) if not isinstance(a, bytes) else httpx.Response(200, content=a)
        return mock.patch.object(vat.httpx, "get", side_effect=get)

    def test_slow_down_and_odd_answers_do_not_confirm(self):
        for bad in (httpx.ReadTimeout("slow"), httpx.ConnectError("down"), b"<html>"):
            with self._get(bad):
                self.assertEqual(vat.check_vies(self.N).status, vat.NO_ANSWER)
            self.assertEqual(vat._vies_cache, {})  # asked again next time

    def test_a_busy_country_is_asked_once_more(self):
        with self._get(self.body(False, "MS_MAX_CONCURRENT_REQ"), self.body(True, "VALID", "ACME  GMBH")) as get:
            self.assertEqual(vat.check_vies(self.N), vat.ViesAnswer(vat.CONFIRMED, "ACME GMBH"))
            vat.check_vies(self.N)  # kept
        self.assertEqual(get.call_count, 2)

    def test_vies_is_asked_only_when_it_matters(self):
        ask = mock.Mock(return_value=YES)
        for args in (("DE", "10115", ""), ("US", "", ""), ("GB", "SW1A 1AA", GB), ("NO", "0461", "936017207"),
                     ("FR", "75001", DE), ("ES", "35001", "ESB12345678")):
            vat.assess(*args, on=FROM, check=ask)
        ask.assert_not_called()
        self.assertEqual(vat.assess("DE", "10115", DE, on=FROM, check=ask).kind, vat.REVERSE)
        ask.assert_called_once_with(self.N)


if __name__ == "__main__":
    unittest.main()
