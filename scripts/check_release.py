"""Validate this fork's release inputs before any tag is created."""

import json
import os
import re
import subprocess
from pathlib import Path

# The docs mirror at the reviewed upstream integration commit in check_upstream.py.
# Compare locally. A new upstream push should never break an unrelated pull request.
DOCS_TREE = "a8e8a9615baf7b12826ae022b52cc846727a9b19"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def release_notes(version: str, changelog: str) -> str:
    if not re.fullmatch(VERSION, version):
        raise ValueError("Use a stable X.Y.Z manifest version")
    entries = re.split(r"^### (.+)$", changelog, flags=re.MULTILINE)
    if entries[1:2] != [version] or entries[1::2].count(version) != 1:
        raise ValueError("Put exactly one entry for the manifest version first")
    notes = entries[2].strip()
    if not notes:
        raise ValueError("Write the release notes before publishing")
    return notes


def check_target(ref: str, expected_sha: str, head: str, requested: str, version: str) -> None:
    if ref != "refs/heads/main" or not re.fullmatch(r"[0-9a-f]{40}", expected_sha):
        raise ValueError("Dispatch on main with its full commit SHA")
    if expected_sha != head or requested != version:
        raise ValueError("The requested SHA or version differs from the checkout")


def check_library(requirements: list[str], test_requirements: str) -> None:
    """Require one exact, matching protocol pin in both environments."""
    def pins(lines: list[str]) -> list[str]:
        return [line.strip() for line in lines
                if re.match(r"^cync[-_.]lan(?![-_.a-z0-9])", line.strip(), re.IGNORECASE)]

    tested = pins(test_requirements.splitlines())
    if (len(tested) != 1 or not re.fullmatch(rf"cync-lan=={VERSION}", tested[0])
            or pins(requirements) != tested):
        raise ValueError("Pin the same exact cync-lan version in manifest.json and requirements_test.txt")


def main() -> None:
    component = Path("custom_components/cync_lan")
    manifest = json.loads((component / "manifest.json").read_text())
    hacs = json.loads(Path("hacs.json").read_text())
    if manifest["domain"] != component.name or hacs.get("zip_release") or hacs.get("content_in_root"):
        raise ValueError("Expected a HACS integration under custom_components/cync_lan")
    docs = subprocess.check_output(["git", "rev-parse", "HEAD:docs"], text=True).strip()
    if docs != DOCS_TREE:
        raise ValueError("Review docs/ mirror changes and update DOCS_TREE")
    check_library(manifest["requirements"], Path("requirements_test.txt").read_text())
    version = manifest["version"]
    notes = release_notes(version, (component / "CHANGELOG.md").read_text())
    print(f"Verified cync_lan {version}")
    if "EXPECTED_SHA" in os.environ:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        check_target(os.environ["GITHUB_REF"], os.environ["EXPECTED_SHA"], head,
                     os.environ["REQUESTED_VERSION"], version)
        if head != os.environ["GITHUB_SHA"]:
            raise ValueError("The checkout differs from the dispatch commit")
        Path(os.environ["RUNNER_TEMP"], "release.md").write_text(notes + "\n")


if __name__ == "__main__":
    main()
