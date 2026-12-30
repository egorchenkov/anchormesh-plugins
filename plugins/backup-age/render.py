"""Read only the metadata of a locally maintained backup success marker."""
import re

NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
DIRECTORY = "/var/lib/backup-status"

PROBE = """\
import os, stat, sys, time
try:
    marker = os.stat(sys.argv[1], follow_symlinks=False)
except OSError:
    sys.exit('marker unavailable')
if not stat.S_ISREG(marker.st_mode):
    sys.exit('expected a regular file')
age = time.time() - marker.st_mtime
if age < 0:
    sys.exit('marker in the future')
if age > int(sys.argv[2]) * 3600:
    sys.exit('marker overdue')
print('marker fresh')
"""


def validate(node, ctx):
    jobs = node.get("backup_age")
    if not isinstance(jobs, dict) or not 1 <= len(jobs) <= 16:
        return ["backup_age requires 1 to 16 named jobs"]
    for job, config in jobs.items():
        if not NAME.fullmatch(job) or not isinstance(config, dict) or set(config) != {"max_hours"}:
            return ["backup_age requires a lowercase job ID and max_hours"]
        hours = config["max_hours"]
        if type(hours) is not int or not 1 <= hours <= 8760:
            return ["backup_age.max_hours must be an integer between 1 and 8760"]
    return []


def eye_checks(node, checks):
    return checks + [
        {"group": "backup-age", "name": job, "kind": "cmd", "timeout": 3,
         "argv": ["python3", "-I", "-S", "-c", PROBE,
                  f"{DIRECTORY}/{job}.ok", str(config["max_hours"])]}
        for job, config in node["backup_age"].items()
    ]
