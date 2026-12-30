"""Use the built-in active-state check for explicitly named systemd units."""
import re

NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:@[A-Za-z0-9_.-]+)?\.(service|timer)")


def validate(node, ctx):
    items = node.get("unit_watch")
    if not isinstance(items, dict) or not 1 <= len(items) <= 16:
        return ["unit_watch requires 1 to 16 named units"]
    for name, unit in items.items():
        if not NAME.fullmatch(name):
            return ["unit_watch requires a lowercase check ID"]
        if not isinstance(unit, str) or len(unit) > 255 or not UNIT.fullmatch(unit):
            return ["unit_watch requires a single literal .service or .timer name"]
    if len(items) != len(set(items.values())):
        return ["unit_watch unit names must be unique"]
    return []


def eye_checks(node, checks):
    return checks + [
        {"group": "unit-watch", "name": name, "kind": "systemd", "unit": unit}
        for name, unit in node["unit_watch"].items()
    ]
