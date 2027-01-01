#!/usr/bin/env python3
"""Build a pinned, policy-free Surge catalog. Python 3.9+, standard library only."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fnmatch import fnmatchcase
import hashlib
from http.client import HTTPException
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

from policy import GROUPS, RULES, SAMPLES, selected

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
OUT = ROOT / "ruleset"
SNAPSHOTS = SOURCES / "snapshots"
LOCK = SOURCES / "upstream.json"
MANIFEST = ROOT / "manifest.json"
REPORT = ROOT / "REPORT.md"
RAW = "https://raw.githubusercontent.com/hqy-cmd/useformyself/main/catalog/ruleset/"
META = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/"
META_REF = "https://api.github.com/repos/MetaCubeX/meta-rules-dat/git/ref/heads/meta"
CN_SUFFIX = ".cn"
DIRECT_LINES = 15_000
DIRECT_BYTES = 250_000
VOICE = "https://openai.com/chatgpt-voice.json"
TELEGRAM = "https://core.telegram.org/resources/cidr.txt"
LIMIT = 8 * 1024 * 1024
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
LOCAL = frozenset("""
    local localhost localdomain lan internal home corp arpa test example invalid
    onion intranet private ts.net localnet host.docker.internal
""".split())
# Registries, shared hosting roots and multi-tenant CDNs found during review.
# Exact resource hosts below them are distinct, reviewable inputs.
UNSCOPED = frozenset("""
    com.cn net.cn gov.cn edu.cn org.cn ac.cn ac.ir ac.uk edu.hk edu.ir xn--wcvs22d.xn--j6w193g
    heiyu.space nyat.app tnas.online vicp.fun zicp.fun zone.id
    amazonaws.com amazonaws.cn amazonaws.com.cn api.aws cloudfront.net cloudfront.cn azure.com
    azurewebsites.net azurefd.net azureedge.net windows.net blob.core.windows.net
    cloudapp.net trafficmanager.net azurestaticapps.net azure-api.net azure-mobile.net
    appspot.com run.app web.app cloudfunctions.net firebaseapp.com blogspot.com
    akamaized.net akamai.net edgesuite.net edgekey.net fastly.net fastly-edge.com
    b-cdn.net cloudflare.net workers.dev pages.dev r2.dev cloudflarestorage.com
    auth0.com ghost.io livekit.cloud
""".split())
RESERVED = tuple(map(ipaddress.ip_network, """
    0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16
    172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24
    192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24
    224.0.0.0/4 240.0.0.0/4 ::/96 ::ffff:0:0/96 64:ff9b::/96 64:ff9b:1::/48
    100::/64 2001::/23 2001:db8::/32 2002::/16 3fff::/20 fc00::/7 fe80::/10
    fec0::/10 ff00::/8
""".split()))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def lines_bytes(lines):
    return ("\n".join(lines) + "\n").encode()


def atomic_write(path, data):
    require(not path.is_symlink(), f"symbolic link: {path.name}")
    if path.exists() and path.read_bytes() == data:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    tmp = Path(f.name)
    try:
        tmp.chmod(0o644)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, sha=None):
    """No Git credentials, cookies or .netrc. Compare the received bytes, not parsed text."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"Accept-Encoding": "identity"})
            with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as response:
                require(response.status == 200 and response.url == url, f"unexpected response: {url}")
                require(response.headers.get_content_type() in
                        {"text/plain", "application/json", "application/octet-stream"},
                        f"unexpected content type: {url}")
                data = response.read(LIMIT + 1)
            require(0 < len(data) <= LIMIT and (sha is None or digest(data) == sha),
                    f"SHA-256/size mismatch: {url}")
            data.decode("utf-8")
            return data
        except (OSError, HTTPException, ValueError) as e:
            if attempt == 3 or (url == META_REF and getattr(e, "code", None) in (403, 429)):
                raise RuntimeError(f"GET {url} failed: {e}") from e
            time.sleep(2 ** attempt)


def geosite_url(key, revision):
    filename = "geolocation-cn" if key == "direct" else key
    return f"{META}{revision}/geo/geosite/{filename}.list"


def input_specs():
    specs = json.loads(LOCK.read_bytes())
    curated = json.loads((SOURCES / "curated.json").read_text(encoding="utf-8"))
    review = json.loads((SOURCES / "direct-review.json").read_text(encoding="utf-8"))
    require(set(specs) == {k for _, keys in GROUPS.values() for k in keys.split()}, "upstream keys")
    require(set(curated) == {k for keys, _ in GROUPS.values() for k in keys.split()}, "curation keys")
    revision = specs["direct"]["url"].removeprefix(META).split("/")[0]
    require(re.fullmatch("[0-9a-f]{40}", revision), "invalid meta revision")
    expected = {"voice": ("voice", VOICE), "telegram": ("cidr", TELEGRAM)}
    for k, spec in specs.items():
        require((spec["format"], spec["url"]) == expected.get(k, ("geosite", geosite_url(k, revision)))
                and re.fullmatch("[0-9a-f]{64}", spec["sha256"]), f"invalid source lock: {k}")
    require(review["omit"] and review["omit"] == sorted(set(review["omit"])), "invalid direct review")
    return specs, curated, set(review["omit"])


def snapshot(key):
    path = SNAPSHOTS / (key + ".txt")
    require(not path.is_symlink(), f"invalid snapshot path: {key}")
    return path


def locked_bytes(key, spec):
    data = snapshot(key).read_bytes()
    require(0 < len(data) <= LIMIT and digest(data) == spec["sha256"], f"bad locked snapshot: {key}")
    return data


def download(specs):
    def read_one(key):
        spec = specs[key]
        return key, fetch(spec["url"], spec.get("sha256"))
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(pool.map(read_one, specs))


def meta_revision():
    try:
        ref = json.loads(fetch(META_REF))["object"]
        require(ref["type"] == "commit", "unexpected meta ref type")
        revision = ref["sha"]
    except (RuntimeError, OSError):
        # Hosted runners can exhaust the shared public API quota. Query Git
        # anonymously before falling back to yesterday's complete snapshot.
        print("Meta API unavailable, trying git ls-remote", file=sys.stderr)
        try:
            result = subprocess.check_output(
                ["git", "-c", "credential.helper=", "-c", "http.https://github.com/.extraheader=",
                 "-c", "http.followRedirects=false", "ls-remote", "--exit-code", "--refs",
                 "https://github.com/MetaCubeX/meta-rules-dat.git", "refs/heads/meta"],
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, stderr=subprocess.DEVNULL, timeout=20)
        except subprocess.SubprocessError:
            raise RuntimeError("git ls-remote failed") from None
        revision, branch = result.decode("ascii").split()
        require(branch == "refs/heads/meta", "unexpected meta branch")
    require(re.fullmatch("[0-9a-f]{40}", revision), "invalid meta revision")
    return revision


def latest_geosites(specs):
    revision = meta_revision()
    # Fetch the entire family at one immutable revision or retain the entire old family.
    targets = {}
    for key, spec in specs.items():
        if spec["format"] == "geosite":
            url = geosite_url(key, revision)
            # Already pinned bytes must not change under an unchanged commit.
            targets[key] = spec if spec["url"] == url else {"url": url}
    return {key: (targets[key]["url"], blob) for key, blob in download(targets).items()}


def refresh_upstream(specs):
    """Stage all changes in memory. A partial or unavailable family never advances its lock."""
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {"meta": pool.submit(latest_geosites, specs),
                "voice": pool.submit(fetch, VOICE), "telegram": pool.submit(fetch, TELEGRAM)}
        fresh = {}
        for name, job in jobs.items():
            try:
                result = job.result()
            except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
                print(f"WARNING: {name} unavailable ({exc}), using locked snapshot", file=sys.stderr)
                continue
            if name == "meta":
                fresh.update(result)
            else:
                fresh[name] = (specs[name]["url"], result)
    require(fresh, "all upstream sources unavailable")
    updated, data = {}, {}
    for key, spec in specs.items():
        if key in fresh:
            url, blob = fresh[key]
            updated[key] = {**spec, "url": url, "sha256": digest(blob)}
            data[key] = blob
        else:
            updated[key] = spec
            data[key] = locked_bytes(key, spec)
    print(f"Fetched {len(fresh)}/{len(specs)} inputs, meta {updated['direct']['url'].split('/')[-4]}")
    return updated, data


def parents(host):
    labels = host.split(".")
    for i in range(len(labels) - 1 + (labels[-1] == "cn")):
        yield ".".join(labels[i:])


def domain(value):
    """Parse only the canonical domain-set language. Preserve exact/suffix semantics."""
    dot = value.startswith(".")
    host = value[1:] if dot else value
    host = host.lower().removesuffix(".")
    if not host.isascii():
        host = host.encode("idna").decode("ascii")
    labels = host.split(".")
    require(len(host) <= 253 and len(labels) >= 2 and all(map(LABEL.fullmatch, labels)), "invalid name")
    require(re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1]), "address or invalid TLD")
    for label in labels:
        if label.startswith("xn--"):
            require(label.encode("ascii").decode("idna").encode("idna").decode() == label, "invalid IDNA")
    require(labels[-1] not in LOCAL and not any(p in LOCAL for p in parents(host)), "local name")
    require(host not in UNSCOPED and not (dot and host == "cloudflare.com"), "unscoped suffix")
    return ("." if dot else "") + host


def public_net(value):
    net = ipaddress.ip_network(value, strict=True)
    require(str(net) == value and net.prefixlen >= (8 if net.version == 4 else 16)
            and net.is_global and not net.is_multicast
            and not any(net.overlaps(n) for n in RESERVED if net.version == n.version),
            f"unsafe or noncanonical prefix: {value}")
    return net


def network_line(net):
    kind = "IP-CIDR" if net.version == 4 else "IP-CIDR6"
    return f"{kind},{net},no-resolve"


def network_list(key, data):
    if key == "voice":
        doc = json.loads(data)
        require(set(doc) == {"creationTime", "prefixes"}, "voice schema")
        require(all(set(row) == {"ipv4Prefix"} for row in doc["prefixes"]), "unreviewed voice family")
        values = [row["ipv4Prefix"] for row in doc["prefixes"]]
    else:
        values = data.splitlines()
    original = [public_net(v) for v in values]
    require({n.version for n in original} == ({4} if key == "voice" else {4, 6}),
            f"missing or unexpected address family: {key}")
    collapsed = []
    for version in (4, 6):
        nets = [n for n in original if n.version == version]
        collapsed.extend(ipaddress.collapse_addresses(nets))
    # Prove equality even if the input includes overlapping or nested ranges.
    require(all(any(n.version == c.version and n.subnet_of(c) for c in collapsed) for n in original),
            f"prefix lost: {key}")
    require(sum(c.num_addresses for c in collapsed) == sum(n.num_addresses for n in original),
            f"duplicate, overlapping or widened ranges: {key}")
    return [network_line(n) for n in collapsed], len(original)


def match(host, names):
    """Return the matching entry, preferring an exact host."""
    if host in names:
        return host
    return next(("." + p for p in parents(host) if "." + p in names), None)


def manual_entries(keys, curated):
    for key in keys.split():
        values = curated[key]
        if key == "AI-Domain":
            require("AISharedStrict" not in values, "shared AI profile is disabled")
            for group in values.values():
                yield from group
        else:
            yield from values


def candidates(keys, manual, inputs, omit, counts):
    for row in manual:
        counts["input"] += 1
        require(domain(row) == row, f"malformed curated domain: {row}")
        yield row
    for k in keys.split():
        raw = inputs[k].splitlines()
        if k == "direct":
            # The only reviewed TLD. Never accept arbitrary bare suffixes from upstream.
            counts["input"] += 1
            yield CN_SUFFIX
        for i, line in enumerate(raw, 1):
            counts["input"] += 1
            require(line and line == line.strip() and not any(c in line for c in ",#/:* \t"),
                    f"unexpected upstream grammar: {k}:{i}")
            if k == "direct" and line in omit:
                counts["review"] += 1
                continue
            if line.startswith("+."):
                line = line[1:]
            else:
                require(not line.startswith(("+", ".")),
                        f"unexpected domain syntax: {k}:{i}")
            try:
                value = domain(line)
            except ValueError:
                counts["invalid"] += 1
                continue
            if not selected(k, value):
                counts["selection"] += 1
                continue
            yield value


def compact(values, prior, fallback, counts):
    unique = set()
    for v in values:
        if v in unique:
            counts["duplicate"] += 1
        else:
            unique.add(v)
    # Keep prior services out of the DNS map except for the explicit .cn
    # fallback. Earlier routing rules still win, independent of local DNS.
    protected = {p for v in prior for p in parents(v.lstrip("."))} if fallback else set()
    result = []
    for v in sorted(unique):
        host = v.lstrip(".")
        if match(host, prior) or (v.startswith(".") and host in protected and v != CN_SUFFIX):
            counts["priority"] += 1
        elif any("." + p in unique and "." + p != v for p in parents(host)):
            counts["redundant"] += 1
        else:
            result.append(v)
    return result


def build(inputs, curated, omit):
    output, stats, prior = {}, {}, set()
    for group, (keys, upstream) in GROUPS.items():
        counts = Counter()
        manual = list(manual_entries(keys, curated))
        if group in RULES:
            if upstream:
                lines, counts["input"] = network_list(upstream, inputs[upstream])
                counts["redundant"] = counts["input"] - len(lines)
            else:
                lines, counts["input"] = manual, len(manual)
            prior.update(s.split(",")[1] for s in lines if s.startswith("DOMAIN,"))
        else:
            values = candidates(upstream, manual, inputs, omit, counts)
            lines = compact(values, prior, group == "China-Direct", counts)
            prior.update(lines)
        require(len(lines) == counts["input"] - sum(n for k, n in counts.items() if k != "input"),
                f"bad accounting: {group}")
        output[group] = lines_bytes(lines)
        stats[group] = dict(counts)
    return output, stats


def parse_rule(group, line, wildcards):
    parts = line.split(",")
    kind = parts[0]
    if group == "AI-Network":
        require(len(parts) == 2 and kind == "DOMAIN-WILDCARD" and parts[1] in wildcards,
                f"unapproved pattern: {line}")
        return parts[1]
    if group == "Claude-Network" and kind == "DOMAIN":
        require(len(parts) == 2 and not parts[1].startswith(".") and domain(parts[1]) == parts[1],
                f"bad verification host: {line}")
        return parts[1]
    require(len(parts) == 3 and kind in ("IP-CIDR", "IP-CIDR6"), f"invalid rule: {line}")
    net = public_net(parts[1])
    require(network_line(net) == line, f"wrong family or option: {line}")
    require(group != "AI-Voice" or net.version == 4, "unreviewed voice IP family")
    return net


def check_sizes(output, previous, allow_shrink=False):
    counts = {r["file"]: r["count"] for r in previous["files"]}
    require(len(previous["files"]) == len(counts) == len(output)
            and set(counts) == {g + ".list" for g in output}, "incomplete shrink baseline")
    for group, data in output.items():
        before, after = counts[group + ".list"], len(data.splitlines())
        require(type(before) is int and before > 0 and after > 0, f"{group}: empty rules or baseline")
        require(allow_shrink or 10 * after >= 7 * before,
                f"{group}: {before} -> {after}, drop exceeds 30% (review before --allow-shrink)")


def check_direct(data):
    require(len(data) <= DIRECT_BYTES and len(data.splitlines()) <= DIRECT_LINES,
            f"China-Direct exceeds {DIRECT_LINES} lines or {DIRECT_BYTES} bytes")


def validate(output, curated):
    require(len(GROUPS) == 27 and set(output) == set(GROUPS), "incomplete catalog")
    check_direct(output["China-Direct"])
    names, networks, overlaps, owners = {}, [], Counter(), {}
    wildcards = {
        "*-aiplatform.googleapis.com", "*-aiplatform.mtls.googleapis.com",
        "chatgpt-async-webps-prod-*-*.webpubsub.azure.com",
        "bedrock-runtime.*.amazonaws.com", "bedrock-mantle.*.amazonaws.com",
    }
    for group in GROUPS:
        data = output[group]
        lines = data.decode("utf-8").splitlines()
        require(lines and all(lines) and lines_bytes(lines) == data and len(lines) == len(set(lines)),
                f"{group}: empty, duplicate, non-LF or missing final newline")
        if group in RULES:
            names[group] = set()
            for line in lines:
                parsed = parse_rule(group, line, wildcards)
                if not isinstance(parsed, str):
                    networks.append((parsed, group))
                elif group == "Claude-Network":
                    names[group].add(parsed)
        else:
            require(lines == sorted(lines), f"{group}: noncanonical order")
            for line in lines:
                if group == "China-Direct" and line == CN_SUFFIX:
                    continue
                require(domain(line) == line, f"{group}: invalid domain: {line}")
            names[group] = set(lines)
            if group in {"Cloudflare", "Apple-CN"}:
                require(all(not x.startswith(".") for x in lines), f"{group}: exact hosts required")
        current = names[group]
        for value in current:
            host = value.lstrip(".")
            require(not any("." + p != value and "." + p in current for p in parents(host)),
                    f"{group}: redundant domain {value}")
            earlier = match(host, owners)
            require(earlier is None, f"{group}: {value} shadowed by {owners.get(earlier)}")
            if "AI-Network" in names and group != "AI-Network":
                require(not any(fnmatchcase(host, p) for p in wildcards), f"AI pattern overlap: {value}")
        for value, owner in owners.items():
            covering = match(value.lstrip("."), current)
            if covering:
                if group == "China-Direct":
                    require(covering == CN_SUFFIX and not owner.startswith(("Claude", "AI")),
                            f"DNS fallback overlaps {owner}: {value}")
                overlaps[owner, group] += 1
        owners.update(dict.fromkeys(current, group))
    require(not any(early.startswith("Claude") and late.startswith("AI") for early, late in overlaps),
            "Claude and AI overlap")
    require(not names["Claude-DNS"] & names["AI-Domain"], "shared core records")
    for group in ("Claude-DNS", "AI-Domain", "Claude-Network", "AI-Network"):
        require(sorted(manual_entries(GROUPS[group][0], curated)) == sorted(output[group].decode().splitlines()),
                f"published {group} differs from reviewed input")
    for group, size in (("Claude-DNS", 29), ("Claude-Network", 9), ("AI-Domain", 181),
                        ("AI-Network", 5)):
        require(len(output[group].splitlines()) == size, f"unexpected size: {group}")
    apple_baseline = {
        ".gsa.apple.com", "appleid.apple.com", "xp.apple.com", "guzzoni.apple.com",
        "netcts.cdn-apple.com", ".icloud.com", "sequoia.cdn-apple.com", "sandbox.itunes.apple.com",
    }
    require(apple_baseline <= names["iCloud"], "Apple account/cloud exceptions changed")
    direct = names["China-Direct"]
    require(CN_SUFFIX in direct and len(direct) >= 3000, "unexpected direct coverage")
    # A shortest containing range starts before its children. Testing consecutive
    # pairs in this sorted order is sufficient to detect any overlap.
    networks.sort(key=lambda item: (item[0].version, item[0]))
    for (a, _), (b, _) in zip(networks, networks[1:]):
        require(a.version != b.version or not a.overlaps(b), f"overlap: {a}, {b}")
    for group, ips in {
        "Claude-Network": "160.79.104.1 153.61.227.254 2607:6bc0::1",
        None: "160.79.106.1 153.61.228.1 2607:6bc0:11::1 100.64.0.1 127.0.0.1 fd00::1",
    }.items():
        for ip in ips.split():
            found = next((g for net, g in networks if ipaddress.ip_address(ip) in net), None)
            require(found == group, f"{ip}: expected {group}, got {found}")

    def resolve(host):
        for group, values in names.items():
            if group == "AI-Network" and any(fnmatchcase(host, pat) for pat in wildcards):
                return group
            if match(host, values):
                return group
        return None

    for expected, samples in SAMPLES.items():
        for host in samples.split():
            actual = resolve(host)
            require(expected == actual, f"{host}: expected {expected}, got {actual}")
    # Check every SG domain and verification host, including negative controls
    # for the 17 intentionally omitted shared endpoints.
    for group in ("Claude-DNS", "Claude-Network", "AI-Domain"):
        for value in names[group]:
            host = value.lstrip(".")
            require(resolve(host) == group and not any(fnmatchcase(host, p) for p in wildcards),
                    f"ambiguous SG host: {host}")
            if value.startswith("."):
                require(resolve("probe." + host) == group, f"uncovered SG child: {host}")
    for host in """
        github.com api.github.com accounts.google.com oauth2.googleapis.com auth.cloud.google
        sts.googleapis.com login.microsoftonline.com www.google.com m365.cloud.microsoft
        www.bing.com edgeservices.bing.com x.com notion.com notion.so notion-static.com
        notionusercontent.com default.exp-tas.com
    """.split():
        require(not match(host, names["AI-Domain"]), f"shared host in AI: {host}")
    return overlaps


# Evidence for manually reviewed inputs. These links are not downloaded by the builder.
REFERENCES = {
    "Claude-DNS": [
        "https://code.claude.com/docs/en/network-config",
        "https://platform.claude.com/docs/en/build-with-claude/claude-platform-on-aws",
        "https://github.com/v2fly/domain-list-community/blob/a54b319844636541ebe75d7b0d35cf390cd631a6/data/anthropic",
    ],
    "Claude-Network": [
        "https://platform.claude.com/docs/en/api/ip-addresses",
        "https://code.claude.com/docs/en/network-config",
        "https://docs.hcaptcha.com/",
    ],
    "AI-Domain": [
        "https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps",
        "https://antigravity.google/docs/business/networking/",
        "https://docs.github.com/en/copilot/reference/copilot-allowlist-reference",
        "https://support.apple.com/en-us/101555",
        "https://github.com/v2fly/domain-list-community/tree/a54b319844636541ebe75d7b0d35cf390cd631a6/data",
    ],
    "AI-Network": [
        "https://docs.cloud.google.com/gemini/platform/resources/locations",
        "https://docs.aws.amazon.com/bedrock/latest/userguide/endpoints.html",
        "https://github.com/v2fly/domain-list-community/blob/a54b319844636541ebe75d7b0d35cf390cd631a6/data/openai",
    ],
    "Academic": ["https://ds.carsi.edu.cn/resourcelist.html"],
    "iCloud": ["https://support.apple.com/en-us/101555"],
}
REVIEWED_PRODUCTS = {
    "ByteDance-CN": "bytedance",
    "Amazon": "amazon",
    "Cloudflare": "cloudflare",
    "Discord": "discord",
    "Meta": "meta",
    "Telegram": "telegram",
}


def provenance(group, specs):
    manual, remote = GROUPS[group]
    return (["sources/curated.json#/" + k for k in manual.split()]
            + [specs[k]["url"] for k in remote.split()])


def references(group):
    if group in REVIEWED_PRODUCTS:
        key = REVIEWED_PRODUCTS[group]
        return [META + "59a27ca9d64050847ac56c25456c8594c549e882/geo/geosite/" + key + ".list"]
    return REFERENCES.get(group, [])


def manifest(output, specs, stats, built_at):
    datetime.strptime(built_at, "%Y-%m-%dT%H:%M:%SZ")
    records = []
    for group in GROUPS:
        data = output[group]
        counts = stats[group]
        size = len(data.splitlines())
        require(all(type(x) is int and x >= 0 for x in counts.values())
                and counts["input"] - sum(n for k, n in counts.items() if k != "input") == size,
                f"{group}: bad source totals")
        records.append({
            "file": group + ".list", "format": "rule-set" if group in RULES else "domain-set",
            "count": size, "bytes": len(data), "sha256": digest(data),
            "sources": provenance(group, specs), "cleaning": counts,
            **({"references": references(group)} if references(group) else {}),
        })
    inputs = [SOURCES / n for n in ("curated.json", "upstream.json", "direct-review.json")]
    inputs += [ROOT / "scripts" / f for f in ("build_catalog.py", "policy.py")]
    return {
        "built_at": built_at, "raw_base": RAW,
        "input_sha256": {str(p.relative_to(ROOT)): digest(json_bytes(specs) if p == LOCK else p.read_bytes())
                         for p in inputs},
        "files": records,
    }


def report(doc, overlaps):
    records = doc["files"]
    total = sum(f["count"] for f in records)
    lines = [
        "# 构建与静态验收", "",
        f'构建于 {doc["built_at"]}。共 {len(records)} 份，{total:,} 条。'
        f'其中 {len(records)-len(RULES)} 份 DOMAIN-SET，{len(RULES)} 份 RULE-SET。', "",
        "表格按推荐调用顺序排列。文件名链接到正文，SHA-256、字节数和来源见 [manifest.json](manifest.json)。",
        "输入包含手选项。各列依次扣除快照审查、语法或范围限制、产品筛选、重复、优先级冲突和组内合并。", "",
        "| 文件 | 格式 | 输入 | 审查 | 无效或过宽 | 筛选 | 重复 | 优先级 | 合并 | 发布 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rec in records:
        key = rec["file"]
        cells = [f"[{key}](ruleset/{key})", rec["format"]]
        cells.extend(str(rec["cleaning"].get(k, 0))
                     for k in "input review invalid selection duplicate priority redundant".split())
        lines.append("| " + " | ".join(cells + [str(rec["count"])]) + " |")
    lines += [
        "", "## 首次匹配", "",
        "下表列出先行组中仍可被后方父后缀覆盖的域名条数。保持左列在前。通配与地址补充需和各自域名组一起加载。",
        "", "| 先行组 | 后方父组 | 条数 |", "|---|---|---:|",
    ]
    lines.extend(f"| {a} | {b} | {n} |" for (a, b), n in sorted(overlaps.items()))
    lines += [
        "", "## 已通过的检查", "",
        "- 所有正文非空，UTF-8、LF、末尾换行、无重复。仅允许规范域名、精确验证主机、五个限定通配和公开 CIDR。不含 DOMAIN-KEYWORD、REJECT 或本地域名。",
        f"- China-Direct 上限为 {DIRECT_LINES:,} 行、{DIRECT_BYTES:,} 字节。各来源快照的 SHA-256 见 [源锁](sources/upstream.json)。",
        "- Claude 的 26 个域名同时用于路由和 DNS。与 AI 的 181 条无相同条目、父子覆盖或验证主机冲突。",
        "- iCloud 保留账户、云、Sequoia、Sandbox 全部 8 条基线，逐项检查 2 个后缀与 6 个精确主机。",
        "- IP 按地址族校验整段交集，排除私网、共享地址、回环、链路本地和保留范围。两份官方地址表合并前后地址集合相同。",
        f'- 共 {sum(len(v.split()) for v in SAMPLES.values())} 个域名正反样本，另检验 SG 全集、共享入口、双栈地址及边界。',
        "- 国内直连表取自锁定的 geolocation-cn.list，另加唯一顶级后缀 `.cn`。前序业务保留路由优先权。若同时用于 Host，`.cn` 也会覆盖这些域名的本地 DNS 查询。",
        "", "构建检查不验证终端解析、加载、实际出口或故障切换。发布后可执行 README 中的 Raw 核验命令。", "",
    ]
    return "\n".join(lines).encode()


def verify_raw(doc):
    def verify(record):
        url = RAW + record["file"]
        data = fetch(url, record["sha256"])
        require(data == (OUT / record["file"]).read_bytes(), f"local mismatch: {url}")
        return f'200 {digest(data)} {url}'
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(verify, doc["files"]):
            print(result, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify files and metadata offline, without writing")
    mode.add_argument("--offline", action="store_true", help="rebuild from verified repository snapshots")
    mode.add_argument("--refresh-upstream", action="store_true", help="refresh locks and rebuild the catalog")
    parser.add_argument("--allow-shrink", action="store_true", help="permit reviewed drops over 30%% on refresh")
    parser.add_argument("--verify-raw", action="store_true", help="also GET every published file on main")
    args = parser.parse_args()
    if args.verify_raw and not args.check:
        parser.error("--verify-raw requires --check")
    if args.allow_shrink and not args.refresh_upstream:
        parser.error("--allow-shrink requires --refresh-upstream")
    for p in (ROOT, SOURCES, OUT, SNAPSHOTS, LOCK, MANIFEST, REPORT):
        require(not p.is_symlink(), f"unexpected symbolic link: {p.name}")
    specs, curated, omit = input_specs()
    for key in specs:
        snapshot(key)
    expected = {g + ".list" for g in GROUPS}
    if OUT.exists():
        require(all(p.name in expected and p.is_file() and not p.is_symlink() for p in OUT.iterdir()),
                "unexpected path in ruleset/")
    saved = json.loads(MANIFEST.read_bytes()) if MANIFEST.exists() else None
    if args.refresh_upstream:
        require(saved, "refresh requires the previous manifest")
        baseline = {r["file"]: r for r in saved["files"]}
        for filename in expected:
            data = (OUT / filename).read_bytes()
            require(baseline[filename]["sha256"] == digest(data)
                    and baseline[filename]["count"] == len(data.splitlines()),
                    f"invalid shrink baseline: {filename}")
        specs, blobs = refresh_upstream(specs)
    elif args.check or args.offline:
        blobs = {k: locked_bytes(k, spec) for k, spec in specs.items()}
    else:
        blobs = download(specs)
    inputs = {k: blob.decode("utf-8-sig") for k, blob in blobs.items()}
    output, stats = build(inputs, curated, omit)
    overlaps = validate(output, curated)
    if saved:
        check_sizes(output, saved, args.allow_shrink)
    # A daily no-op must not produce a commit merely to advance built_at.
    now = int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))
    stamp = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = manifest(output, specs, stats, saved["built_at"] if saved else stamp)
    if not args.check and (doc != saved or "SOURCE_DATE_EPOCH" in os.environ):
        doc["built_at"] = stamp
    summary = report(doc, overlaps)
    if args.check:
        require(LOCK.read_bytes() == json_bytes(specs), "noncanonical upstream lock")
        for group, data in output.items():
            require((OUT / (group + ".list")).read_bytes() == data, f"{group}: rebuild mismatch")
        require(MANIFEST.read_bytes() == json_bytes(doc), "manifest mismatch")
        require(REPORT.read_bytes() == summary, "report mismatch")
    else:
        OUT.mkdir(exist_ok=True)
        SNAPSHOTS.mkdir(exist_ok=True)
        for key, data in blobs.items():
            atomic_write(snapshot(key), data)
        atomic_write(LOCK, json_bytes(specs))
        for group, data in output.items():
            atomic_write(OUT / (group + ".list"), data)
        atomic_write(REPORT, summary)
        atomic_write(MANIFEST, json_bytes(doc))
    print(f"PASS {len(output)} files, {sum(r['count'] for r in doc['files']):,} entries")
    if args.verify_raw:
        verify_raw(doc)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"FAIL: {exc}")
