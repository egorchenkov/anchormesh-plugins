"""Compare the exact set of addresses in the configured address families."""
import ipaddress
import re

NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")

# Only this constant is code. Configuration values travel in separate arguments.
PROBE = """\
import ipaddress, socket, sys
expected = {ipaddress.ip_address(s) for s in sys.argv[2:]}
actual = set()
try:
    for version in {a.version for a in expected}:
        family = socket.AF_INET if version == 4 else socket.AF_INET6
        rows = socket.getaddrinfo(sys.argv[1], None, family, socket.SOCK_STREAM)
        actual.update(ipaddress.ip_address(row[4][0]) for row in rows)
except (OSError, ValueError):
    sys.exit('resolution failed')
if actual != expected:
    sys.exit('address set differs')
print('address set matches')
"""


def valid_host(value):
    if not isinstance(value, str) or len(value) > 253:
        return False
    labels = value.split(".")
    return (len(labels) >= 2 and not labels[-1].isdigit()
            and all(LABEL.fullmatch(part) for part in labels))


def valid_set(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 16:
        return False
    if any(not isinstance(v, str) or "%" in v for v in values):
        return False
    try:
        return len(set(map(ipaddress.ip_address, values))) == len(values)
    except ValueError:
        return False


def validate(node, ctx):
    items = node.get("dns_check")
    if not isinstance(items, dict) or not 1 <= len(items) <= 4:
        return ["dns_check requires 1 to 4 named entries"]
    for name, config in items.items():
        if not NAME.fullmatch(name) or not isinstance(config, dict):
            return ["dns_check requires a lowercase check ID and a settings object"]
        if set(config) != {"host", "expected"} or not valid_host(config["host"]):
            return ["dns_check requires host (full hostname without a final dot) and expected"]
        if not valid_set(config["expected"]):
            return ["dns_check.expected requires 1 to 16 distinct IPv4 or IPv6 addresses"]
    return []


def eye_checks(node, checks):
    return checks + [
        {"group": "dns-check", "name": name, "kind": "cmd", "timeout": 6,
         "argv": ["python3", "-I", "-S", "-c", PROBE, item["host"] + ".", *item["expected"]]}
        for name, item in node["dns_check"].items()
    ]
