"""Stdlib unittest for SPORLOS_IP_TRUNCATE: the visitor's address is cut to its /24
(IPv4) or /48 (IPv6) before the visitor hash, and only there. Off by default, where
the hash is exactly what it was before the setting existed.

Run with:
    .venv/bin/python3 -m unittest tests.test_ip_truncate -v < /dev/null
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from tests.test_ingest_limits import UA, IngestTestCase

from app import main, privacy, store
from tests.isolation import isolate_module  # noqa: E402


def setUpModule():
    isolate_module(own_db=True)


class TruncateIpTest(unittest.TestCase):
    def test_ipv4_keeps_its_24(self):
        self.assertEqual(privacy.truncate_ip("84.208.10.20"), "84.208.10.0")
        self.assertEqual(privacy.truncate_ip(" 84.208.10.255 "), "84.208.10.0")

    def test_ipv6_keeps_its_48(self):
        self.assertEqual(privacy.truncate_ip("2a01:79d:1234:5678:9abc::1"), "2a01:79d:1234::")
        self.assertEqual(privacy.truncate_ip("2a01:79d:1234:ffff::"), "2a01:79d:1234::")
        self.assertEqual(privacy.truncate_ip("fe80::1%eth0"), "fe80::")

    def test_ipv4_mapped_ipv6_is_treated_as_ipv4(self):
        self.assertEqual(privacy.truncate_ip("::ffff:84.208.10.20"), "84.208.10.0")

    def test_garbage_is_returned_unchanged_without_raising(self):
        for junk in ("", "   ", "not-an-ip", "999.1.1.1", "84.208.10", "1.2.3.4, 5.6.7.8", None, 42):
            with self.subTest(junk=junk):
                self.assertEqual(privacy.truncate_ip(junk), junk)


class IngestTruncateTest(IngestTestCase):
    def setUp(self):
        super().setUp()
        self._env = mock.patch.dict(os.environ)
        self._env.start()
        os.environ.pop("SPORLOS_IP_TRUNCATE", None)
        os.environ.pop("SPORLOS_COUNT_PRIVATE_IPS", None)
        # No GeoLite/ASN databases are needed: record what the lookups are asked.
        self.seen = {"geo": [], "asn": [], "private": []}
        real_private = main._is_private_ip
        for name, fn in (
            ("geo_lookup", lambda ip: self.seen["geo"].append(ip) or ("Norway", None)),
            ("datacenter_asn", lambda ip: self.seen["asn"].append(ip) or None),
            ("_is_private_ip", lambda ip: self.seen["private"].append(ip) or real_private(ip)),
        ):
            p = mock.patch.object(main, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self._env.stop()

    def _newest_event(self):
        with store._cursor() as cur:
            cur.execute(
                "SELECT id, visitor_hash FROM events WHERE site_id = ? ORDER BY id DESC LIMIT 1",
                (self.site["id"],),
            )
            return cur.fetchone()

    def hit(self, ip):
        before = self._newest_event()
        r = self.post({"s": self.site["public_id"], "n": "pageview", "p": "/"}, ip=ip)
        self.assertEqual(r.status_code, 204)
        row = self._newest_event()
        # A dropped event also answers 204: without this the previous hit's hash
        # would be returned and two addresses would look like one visitor.
        self.assertIsNotNone(row, f"no event stored for {ip}")
        if before is not None:
            self.assertGreater(row["id"], before["id"], f"no event stored for {ip}")
        return row["visitor_hash"]

    def expected(self, ip):
        return privacy.visitor_hash(ip, UA, str(self.site["id"]), secret=main.SECRET,
                                    day_salt=store.daily_salt())

    def test_off_hashes_the_full_address_exactly_as_before(self):
        for value in (None, "", "0", "no", "off", "false"):
            with self.subTest(value=value):
                if value is None:
                    os.environ.pop("SPORLOS_IP_TRUNCATE", None)
                else:
                    os.environ["SPORLOS_IP_TRUNCATE"] = value
                self.assertEqual(self.hit("84.208.10.20"), self.expected("84.208.10.20"))
                self.assertNotEqual(self.hit("84.208.10.21"), self.hit("84.208.10.20"))

    def test_on_same_24_same_hash_other_24_differs(self):
        for value in ("1", "true", "yes", "TRUE"):
            with self.subTest(value=value):
                os.environ["SPORLOS_IP_TRUNCATE"] = value
                a = self.hit("84.208.10.20")
                self.assertEqual(a, self.hit("84.208.10.200"))
                self.assertEqual(a, self.expected("84.208.10.0"))
                self.assertNotEqual(a, self.hit("84.208.11.20"))

    def test_on_ipv6_same_48_same_hash(self):
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        a = self.hit("2a01:79d:1234:5678::1")
        self.assertEqual(a, self.hit("2a01:79d:1234:9999::abcd"))
        self.assertNotEqual(a, self.hit("2a01:79d:1235::1"))

    def test_on_mapped_ipv4_hashes_like_plain_ipv4(self):
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        self.assertEqual(self.hit("::ffff:84.208.10.20"), self.hit("84.208.10.99"))

    def test_on_garbage_address_is_hashed_unchanged(self):
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        self.assertEqual(self.hit("not-an-ip"), self.expected("not-an-ip"))

    def test_on_checks_and_geo_still_see_the_full_address(self):
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        self.hit("84.208.10.20")
        self.assertEqual(self.seen, {"geo": ["84.208.10.20"], "asn": ["84.208.10.20"],
                                     "private": ["84.208.10.20"]})

    def test_on_private_address_is_still_dropped(self):
        """192.168.1.50 truncates to 192.168.1.0, but the drop is decided on the full
        address before any truncation, and nothing is stored."""
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        r = self.post({"s": self.site["public_id"], "n": "pageview", "p": "/"}, ip="192.168.1.50")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.seen["private"], ["192.168.1.50"])

    def test_on_datacenter_decision_uses_the_full_address(self):
        os.environ["SPORLOS_IP_TRUNCATE"] = "1"
        with mock.patch.object(main, "datacenter_asn",
                               lambda ip: 16509 if ip == "84.208.10.20" else None):
            self.post({"s": self.site["public_id"], "n": "pageview", "p": "/"}, ip="84.208.10.20")
            self.assertEqual(self.rows(), [])
            # Same /24, different host: not listed, so it is counted.
            self.post({"s": self.site["public_id"], "n": "pageview", "p": "/"}, ip="84.208.10.21")
            self.assertEqual(len(self.rows()), 1)


if __name__ == "__main__":
    unittest.main()
