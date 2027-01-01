"""Negative controls and boundary cases for the policy-free catalog."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

import build_catalog as b


class CatalogTests(unittest.TestCase):
    def test_domain_boundaries(self):
        for name in ("single", ".mit", ".cn", ".edu.hk", ".ac.uk", ".workers.dev",
                     "127.0.0.1", "100.64.0.5", "::1", "localhost", "foo.localhost",
                     "a.lan", ".local", "printer.local", "a.home.arpa", ".ts.net",
                     "*.example.org", "+.example.org", "a..com", "a_.com",
                     "-bad.com", "x-.com", "a" * 64 + ".com", "DOMAIN,a.com"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                b.domain(name)
        self.assertEqual(b.domain(".Example.COM."), ".example.com")
        self.assertEqual(b.domain("例子.中国"), "xn--fsqu00a.xn--fiqs8s")
        self.assertIsNone(b.match("notclaude.ai", {".claude.ai"}))
        self.assertIsNone(b.match("sub.example.com", {"example.com"}))
        self.assertEqual(b.match("sub.example.com", {".example.com"}), ".example.com")

    def test_direct_geosite(self):
        data = {"direct": "\n".join(["+.qq.com", "weixin.qq.com", "login.example.com",
                                   "+.12306.cn", "+.google.cn", "+.amazon.cn", "+.qq.com",
                                   "+.cn", "+.com", "+.lan", "10.0.0.1", "a..com", "a.local",
                                   "+.ai.example.net", "+.example.net", "+.old.example.com"])}
        counts = Counter()
        candidates = b.candidates("direct", [], data, {"+.old.example.com"}, counts)
        prior = {".google.cn", ".amazon.cn", ".ai.example.net"}
        lines = b.compact(candidates, prior, True, counts)
        self.assertEqual(lines, [".cn", ".qq.com", "login.example.com"])
        self.assertEqual(counts["invalid"], 6)
        self.assertEqual(counts["review"], 1)
        self.assertEqual(counts["duplicate"], 1)
        self.assertEqual(b.match("www.12306.cn", lines), ".cn")
        self.assertIsNone(b.match("notcn.com", lines))

    def test_direct_scope(self):
        direct = (b.OUT / "China-Direct.list").read_bytes()
        entries = set(direct.decode("ascii").splitlines())
        self.assertLessEqual(len(direct), 250000)
        self.assertTrue(3000 <= len(entries) <= 15000)
        self.assertEqual({v for v in entries if v.endswith(".cn")}, {".cn"})
        for host in ("www.google.cn", "amazon.cn", "www.amazon.cn"):
            self.assertEqual(b.match(host, entries), ".cn")  # Host is independent of route order.
        for host in ("claude.ai", "api.anthropic.com", "chatgpt.com", "gemini.google.com",
                     "api.openai.com", "google.com", "amazon.com", "douyin.com", "bilibili.com"):
            self.assertIsNone(b.match(host, entries))

    def test_prefix_boundaries(self):
        for value in ("0.0.0.0/0", "10.0.0.0/8", "100.0.0.0/8", "100.64.0.0/10",
                      "127.0.0.1/32", "169.254.0.0/16", "172.16.0.0/12",
                      "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/4",
                      "8.8.8.1/24", "::/0", "::1/128", "fc00::/7", "fe80::/10",
                      "2001:db8::/32", "::ffff:6440:1/128"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                b.public_net(value)

    def test_malformed_rule(self):
        for group, line in (("Telegram-IP", "DOMAIN,example.org"),
                            ("Claude-Network", "DOMAIN-KEYWORD,claude"),
                            ("Claude-Network", "DOMAIN,foo.home.arpa"),
                            ("Telegram-IP", "IP-CIDR,8.8.8.8/32,REJECT"),
                            ("AI-Voice", "IP-CIDR,100.64.0.0/10,no-resolve"),
                            ("AI-Network", "DOMAIN-WILDCARD,*.com"),
                            ("AI-Voice", "IP-CIDR,8.8.8.8/32"),
                            ("AI-Voice", "IP-CIDR6,8.8.8.8/32,no-resolve"),
                            ("AI-Voice", "IP-CIDR,8.8.8.8/32,DIRECT,no-resolve"),
                            ("Claude-Network", "DOMAIN,.example.com"),
                            ("Claude-Network", "DOMAIN,example.com,DIRECT")):
            with self.subTest(line=line), self.assertRaises(ValueError):
                b.parse_rule(group, line, set())

    def test_dynamic_prefix_lists(self):
        lines, count = b.network_list("telegram", "91.108.4.0/23\n91.108.6.0/23\n2a0a:f280::/32\n")
        self.assertEqual(count, 3)
        self.assertEqual(lines, ["IP-CIDR,91.108.4.0/22,no-resolve", "IP-CIDR6,2a0a:f280::/32,no-resolve"])
        with self.assertRaisesRegex(ValueError, "address family"):
            b.network_list("telegram", "91.108.4.0/22\n")
        with self.assertRaisesRegex(ValueError, "overlapping"):
            b.network_list("telegram", "91.108.4.0/22\n91.108.4.0/23\n2a0a:f280::/32\n")

    def test_compaction(self):
        prior = {".ai.example.org", "login.example.com"}
        source = [".example.org", "www.example.org", "api.ai.example.org",
                  "login.example.com", "cdn.example.com", "cdn.example.com"]
        self.assertEqual(b.compact(source, prior, False, Counter()), [".example.org", "cdn.example.com"])
        self.assertEqual(b.compact(source, prior, True, Counter()), ["cdn.example.com"])

    def test_integrity(self):
        doc = json.loads(b.MANIFEST.read_bytes())
        original = {r["file"].removesuffix(".list"): (b.OUT / r["file"]).read_bytes()
                    for r in doc["files"]}
        _, curated, _ = b.input_specs()
        for blob in (b"", b".a.com\r\n", b".a.com\n.a.com\n", b".a.com", b"\xff\n",
                     b"FINAL,DIRECT\n", b"REJECT\n", b".apple.com\n", b".google.com\n",
                     b".claude.ai\n", b".foo.lan\n", b".foo.local\n", b".foo.home.arpa\n"):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                b.validate({**original, "AI-Domain": blob}, curated)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.specs, _, _ = b.input_specs()
        self.blobs = {k: b.locked_bytes(k, v) for k, v in self.specs.items()}
        self.revision = "a" * 40
        self.urls = {b.geosite_url(k, self.revision): k for k, v in self.specs.items()
                     if v["format"] == "geosite"}

    def fake_fetch(self, url, sha=None):
        if url == b.META_REF:
            return b.json_bytes({"object": {"type": "commit", "sha": self.revision}})
        if url == b.VOICE:
            return self.blobs["voice"] + b"\n"
        if url == b.TELEGRAM:
            raise RuntimeError("Telegram offline")
        self.assertIn(url, self.urls)
        return self.blobs[self.urls[url]]

    def test_single_revision_and_verified_fallback(self):
        with patch.object(b, "fetch", side_effect=self.fake_fetch) as get, \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            specs, data = b.refresh_upstream(self.specs)
        self.assertEqual(get.call_count, len(self.specs) + 1)
        self.assertEqual(len(self.urls), 21)
        for url, key in self.urls.items():
            self.assertEqual(specs[key]["url"], url)
        self.assertNotEqual(specs["voice"]["sha256"], self.specs["voice"]["sha256"])
        self.assertEqual(specs["telegram"], self.specs["telegram"])
        self.assertEqual(data["telegram"], self.blobs["telegram"])
        for key, blob in data.items():
            self.assertEqual(b.digest(blob), specs[key]["sha256"])

    def test_rate_limited_public_api_uses_git(self):
        with patch.object(b, "fetch", side_effect=RuntimeError("HTTP 403")), redirect_stderr(io.StringIO()), \
                patch.object(b.subprocess, "check_output") as git:
            git.return_value = f"{self.revision}\trefs/heads/meta\n".encode()
            self.assertEqual(b.meta_revision(), self.revision)
            self.assertIn("ls-remote", git.call_args.args[0])
            for bad in ("wrong-sha\trefs/heads/meta", f"{self.revision}\trefs/heads/other"):
                git.return_value = bad.encode()
                with self.assertRaises(ValueError):
                    b.meta_revision()

    def test_one_failed_geosite_keeps_whole_revision(self):
        def fail_one(url, sha=None):
            if url == b.geosite_url("direct", self.revision):
                raise RuntimeError("geosite offline")
            return self.fake_fetch(url, sha)
        with patch.object(b, "fetch", side_effect=fail_one), \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            specs, data = b.refresh_upstream(self.specs)
        for key in self.urls.values():
            self.assertEqual(specs[key], self.specs[key])
            self.assertEqual(data[key], self.blobs[key])
        self.assertNotEqual(data["voice"], self.blobs["voice"])

    def test_corrupt_fallback_is_fatal(self):
        self.specs["telegram"]["sha256"] = "0" * 64
        with patch.object(b, "fetch", side_effect=self.fake_fetch), redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(ValueError, "bad locked snapshot: telegram"):
            b.refresh_upstream(self.specs)

    def test_outage_cannot_publish_even_with_override(self):
        with patch.object(b, "fetch", side_effect=OSError("offline")), redirect_stderr(io.StringIO()), \
                patch.object(b.subprocess, "check_output", side_effect=OSError("offline")), \
                patch.object(b.sys, "argv", ["build", "--refresh-upstream", "--allow-shrink"]), \
                patch.object(b, "atomic_write") as write, self.assertRaisesRegex(ValueError, "all upstream"):
            b.main()
        write.assert_not_called()

    def test_shrink_boundary_and_empty_override(self):
        baseline = {"files": [{"file": "Example.list", "count": 100}]}
        b.check_sizes({"Example": b"x\n" * 70}, baseline)
        with self.assertRaisesRegex(ValueError, "exceeds 30%"):
            b.check_sizes({"Example": b"x\n" * 69}, baseline)
        b.check_sizes({"Example": b"x\n" * 69}, baseline, allow_shrink=True)
        with self.assertRaises(ValueError):
            b.check_sizes({"Example": b""}, baseline, allow_shrink=True)

    def test_rejected_refresh_writes_nothing(self):
        voice = json.loads(self.blobs["voice"])
        voice["prefixes"] = voice["prefixes"][:1]
        self.blobs["voice"] = b.json_bytes(voice)
        self.specs["voice"]["sha256"] = b.digest(self.blobs["voice"])
        with patch.object(b, "refresh_upstream", return_value=(self.specs, self.blobs)), \
                patch.object(b.sys, "argv", ["build", "--refresh-upstream"]), \
                patch.object(b, "atomic_write") as write, self.assertRaisesRegex(ValueError, "AI-Voice"):
            b.main()
        write.assert_not_called()

    def test_direct_limits_and_review_survive_reordering(self):
        b.check_direct(b"x\n" * 15000)
        b.check_direct(b"x" * 249999 + b"\n")
        for data in (b"x\n" * 15001, b"x" * 250000 + b"\n"):
            with self.assertRaisesRegex(ValueError, "China-Direct"):
                b.check_direct(data)
        omit = {"+.ignored.example.com"}
        for lines in (["+.ignored.example.com", "+.kept.example.com"],
                      ["+.kept.example.com", "+.ignored.example.com"]):
            data = {"direct": "\n".join(lines)}
            self.assertEqual(list(b.candidates("direct", [], data, omit, Counter())),
                             [".cn", ".kept.example.com"])


if __name__ == "__main__":
    unittest.main()
