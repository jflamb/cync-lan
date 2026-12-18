"""Report new upstream changes for review. Never fetch or run upstream code."""

import json
import os
import re
import subprocess
from pathlib import Path
from urllib.request import urlopen

REPOSITORY = "Proxy-alt/cync-lan"
BASE = "983fec4eeeca42fab15cf0cf8b07c8355bb744f2"
RELEVANT = ("custom_components/", "tests/", "docs/", ".github/", "hacs.json",
            "requirements", "CHANGELOG", "SECURITY", "README")


def github(path):
    result = subprocess.run(["gh", "api", f"repos/{REPOSITORY}/{path}"],
                            capture_output=True, check=True, timeout=30)
    return json.loads(result.stdout)


def integration():
    head = github("commits?per_page=1")[0]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("Unexpected upstream revision")
    if head == BASE:
        return False, f"Integration matches the reviewed baseline `{BASE[:12]}`."
    path = f"compare/{BASE}...{head}"
    link = f"[Review integration changes](https://github.com/{REPOSITORY}/{path})"
    comparison = github(path)
    if comparison["status"] != "ahead":
        return True, f"{link}. The reviewed baseline and upstream history have diverged."
    files = comparison["files"]
    # GitHub truncates the comparison at 300 files. Treat a full page as incomplete.
    if len(files) >= 300:
        return True, f"{link}. Check the full diff for compatibility changes."
    count = sum(f["filename"].startswith(RELEVANT)
                or f.get("previous_filename", "").startswith(RELEVANT) for f in files)
    return count > 0, f"{link}. {count} of {len(files)} files match the review paths."


def library():
    pin = re.search(r"^cync-lan==([0-9]+\.[0-9]+\.[0-9]+)$",
                    Path("requirements_test.txt").read_text(), re.MULTILINE)
    if not pin:
        raise ValueError("Missing tested cync-lan version")
    tested = pin[1]
    with urlopen("https://pypi.org/pypi/cync-lan/json", timeout=30) as response:
        releases = json.load(response)["releases"]
    if tested not in releases:
        raise ValueError("Missing baseline in PyPI response")
    if not any(not f["yanked"] for f in releases[tested]):
        return True, f"Review the tested library {tested}. All its files are yanked or removed."
    stable = (v for v, files in releases.items() if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v)
              and any(not f["yanked"] for f in files))
    latest = max(stable, key=lambda v: tuple(map(int, v.split("."))))
    project = "https://pypi.org/project/cync-lan"
    return tested != latest, (
        f"Protocol library tested at [{tested}]({project}/{tested}/). "
        f"Latest stable [{latest}]({project}/{latest}/#history)."
    )


def main():
    lines = ["## Cync LAN upstream review", ""]
    review = False
    for source, check in [("Integration", integration), ("Library", library)]:
        try:
            changed, message = check()
        except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError, TypeError):
            print(f"::warning::{source} comparison unavailable. Check this source separately.")
            lines.append(f"- {source} comparison unavailable. Rerun the watch.")
            continue
        lines.append(f"- {'**Review** ' if changed else ''}{message}")
        review |= changed
    if review:
        lines.extend(["", "Review upstream fixes, compare compatibility with the local group "
                      "action and follow RELEASING.md before advancing either baseline."])
    summary = "\n".join(lines) + "\n"
    print(summary)
    if output := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(output).write_text(summary)
    return int(review)


if __name__ == "__main__":
    raise SystemExit(main())
