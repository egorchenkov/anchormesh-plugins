# AnchorMesh Plugins

Three optional health checks for Linux anchors. Find a stale backup marker, a change in the addresses your host resolves, or an inactive service in the same monitor as the anchor. Pick any check independently.

[Руководство на русском](README.ru.md) · [Example settings](examples/checks.json) · [Apache-2.0](LICENSE)

| Plugin | What passes | Limitation |
| --- | --- | --- |
| [dns-check](plugins/dns-check) | The host resolver returns exactly the expected addresses for each configured IP family. | Includes local resolver policy and caches. It cannot prove what other clients see. |
| [backup-age](plugins/backup-age) | A regular success marker exists and its timestamp is within the configured limit. | A recent marker alone cannot establish that a restore will work. |
| [unit-watch](plugins/unit-watch) | Each selected systemd service or timer reports active. | An active timer can still launch a failing job. |

## Try it offline

Use a trusted checkout of AnchorMesh **0.13.0** next to this repository, with the directory name `anchormesh`. Run from the root of this package on Linux with Python 3.10+ (standard library). No root, network, containers or credentials needed for the test.

```sh
python3 -IB tests/check.py ../anchormesh
```

Expect seven tests and `OK`. The test uses the core's sample row and local stand-ins. It exercises the CLI, renders a disposable bundle and checks the monitor entries, including negative cases. It simulates DNS and systemd responses and checks real temporary marker files. It never applies the bundle.

## Use on an anchor

1. Review the Python files first. The provisioner imports plugin code during validation. Use only a trusted, pinned release.
2. With an existing site settings directory, copy only the selected plugin folders into its `plugins/` directory. Keep your own `site.json`. Check for name conflicts first. For a new site, use this checkout as the site directory. It includes an empty `site.json`.
3. Add the selected names to the existing `plugins` list of a **copy** of your node row. Merge the corresponding settings from [the example](examples/checks.json) and replace all sample values. Keep existing plugins. The example is a fragment.
4. From the package root, validate the merged row locally. Set `SITE` to your existing site directory if applicable.

```sh
SITE="$PWD"
python3 ../anchormesh/bin/provision-anchor check --site "$SITE" --node ../node.json
```

Confirm every selected name appears in the CLI summary. Review a local render using the core's normal provisioning workflow before deployment. A full apply can change networking or restart services. These plugins add monitor checks only. They install no services, change no routes and open no listening ports. To withdraw a check, remove its plugin name and settings from the row, revalidate and use your usual controlled deployment.

## Settings

Each key inside a settings object is the visible check ID. Use 1–31 lowercase ASCII letters, digits or hyphens, starting with a letter. Never put secrets in a row, a check ID or a marker. Check arguments can be visible on the host.

- **dns_check** takes 1–4 IDs. Each needs an ASCII hostname with at least two labels and no trailing dot, plus 1–16 unique IPv4 or IPv6 addresses in `expected`. A family omitted from this list is ignored. The probe queries the absolute name using the host resolver and times out after six seconds. DNS queries can leave the host.
- **backup_age** takes 1–16 job IDs. Set `max_hours` to an integer from 1 to 8760. Have the backup job update `/var/lib/backup-status/<id>.ok` only after success. Use a trusted local directory writable only by the job or its administrator. The monitor checks file metadata only. A missing file, symlink, future timestamp or overdue mark fails. Clock accuracy matters.
- **unit_watch** takes 1–16 distinct literal `.service` or `.timer` names. Instantiated units such as `worker@daily.service` are supported. Globs and options are rejected. Prefer a timer or success marker for one-shot jobs that normally become inactive.

Start with one check. Budget its running time within the existing monitor cycle. After deployment, verify status in the anchor monitor and Gatus. For a failure drill use a disposable host, such as a test job with an intentionally old marker.

The package has its own version. Compatibility was tested with AnchorMesh 0.13.0. It contains original integrations and the Apache 2.0 license text. AnchorMesh, Python and systemd are separate dependencies.
