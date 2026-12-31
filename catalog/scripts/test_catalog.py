"""Negative controls and boundary cases for the policy-free catalog."""
from collections import Counter
import json
import unittest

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
        candidates = b.candidates("direct", [], data, {16}, counts)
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
        self.assertLess(len(direct), 100000)
        self.assertTrue(3000 <= len(entries) <= 6000)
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
                            ("AI-Network", "DOMAIN-WILDCARD,*.com"),
                            ("AI-Voice", "IP-CIDR,8.8.8.8/32"),
                            ("AI-Voice", "IP-CIDR6,8.8.8.8/32,no-resolve"),
                            ("AI-Voice", "IP-CIDR,8.8.8.8/32,DIRECT,no-resolve"),
                            ("Claude-Network", "DOMAIN,.example.com"),
                            ("Claude-Network", "DOMAIN,example.com,DIRECT")):
            with self.subTest(line=line), self.assertRaises(ValueError):
                b.parse_rule(group, line, set())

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
                     b"FINAL,DIRECT\n", b".apple.com\n", b".google.com\n"):
            with self.subTest(blob=blob), self.assertRaises(ValueError):
                b.validate({**original, "AI-Domain": blob}, curated)


if __name__ == "__main__":
    unittest.main()
