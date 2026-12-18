"""Protect the fork's revision checks, manual release and upstream watch."""

import base64
import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts import check_release, check_upstream


def workflow(name):
    path = Path(__file__).resolve().parents[1] / ".github/workflows" / f"{name}.yml"
    return yaml.load(path.read_text(), Loader=yaml.BaseLoader)


def test_release_has_no_push_trigger_and_defaults_to_dry_run():
    release = workflow("prerelease_ha_integration")
    assert set(release["on"]) == {"workflow_dispatch"}
    inputs = release["on"]["workflow_dispatch"]["inputs"]
    assert inputs["publish"]["default"] == "false"
    job = release["jobs"]["publish"]
    assert job["environment"] == "hacs-release"
    assert job["permissions"] == {"contents": "write", "actions": "read"}
    publish = job["steps"][0]["run"]
    assert publish.index("/approvals") < publish.index("gh release create")
    assert '.state == "approved"' in publish and '.user.login == $owner' in publish
    assert 'test "$current" = "$GITHUB_SHA"' in publish
    assert "inputs.publish" in job["if"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert set(job["needs"]) == {"prepare", "tests", "hacs", "hassfest"}
    assert release["permissions"] == {"contents": "read"}
    assert all("permissions" not in config for name, config in release["jobs"].items()
               if name != "publish")


@pytest.mark.parametrize("name", ["tests", "hassfest_validate", "hacs_validate", "codeql"])
def test_ci_targets_main_without_duplicate_push_runs(name):
    triggers = workflow(name)["on"]
    assert triggers["pull_request"]["branches"] == ["main"]
    assert "push" not in triggers


def test_release_revision_and_notes():
    sha = "a" * 40
    check_release.check_target("refs/heads/main", sha, sha, "2.16.0", "2.16.0")
    for ref, revision, version in [
        ("refs/heads/other", sha, "2.16.0"),
        ("refs/heads/main", "b" * 40, "2.16.0"),
        ("refs/heads/main", sha[:12], "2.16.0"),
        ("refs/heads/main", sha, "2.16.1"),
    ]:
        with pytest.raises(ValueError):
            check_release.check_target(ref, revision, sha, version, "2.16.0")
    notes = "### 2.16.0\n\nCombined group action.\n"
    old = "### 2.15.1\nOther notes\n"
    assert check_release.release_notes("2.16.0", notes + old) == "Combined group action."
    for text in (notes + notes, old + notes, old, "### 2.16.0\n\n" + old):
        with pytest.raises(ValueError):
            check_release.release_notes("2.16.0", text)


def test_upstream_change_filter(monkeypatch):
    head = {"sha": check_upstream.BASE}
    diff = {"status": "ahead", "files": [{"filename": "other.txt"}]}
    monkeypatch.setattr(check_upstream, "github",
                        lambda path: [head] if path.startswith("commits") else diff)
    assert not check_upstream.integration()[0]
    head["sha"] = "a" * 40
    assert not check_upstream.integration()[0]
    diff["files"][0]["previous_filename"] = "custom_components/cync_lan/light.py"
    assert check_upstream.integration()[0]
    diff["files"] = [{"filename": "other.txt"}] * 300
    assert check_upstream.integration()[0]


def test_library_watch_ignores_prereleases_and_yanked_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("requirements_test.txt").write_text("cync-lan==0.16.2\n")
    releases = {"0.16.2": [{"yanked": False}], "0.17.0b1": [{"yanked": False}],
                "0.17.0": [{"yanked": True}]}
    monkeypatch.setattr(check_upstream, "urlopen", lambda *a, **kw:
                        io.StringIO(json.dumps({"releases": releases})))
    assert not check_upstream.library()[0]
    releases["0.16.10"] = [{"yanked": False}]
    assert check_upstream.library()[0]


def test_source_gap_does_not_hide_a_detected_update(monkeypatch, tmp_path):
    report = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(report))

    def unavailable():
        raise TimeoutError

    monkeypatch.setattr(check_upstream, "integration", unavailable)
    monkeypatch.setattr(check_upstream, "library", lambda: (True, "New version"))
    assert check_upstream.main() == 1
    assert "unavailable" in report.read_text()
    assert "New version" in report.read_text()
    monkeypatch.setattr(check_upstream, "library", lambda: (False, "Current"))
    assert check_upstream.main() == 0


def test_release_hacs_validates_candidate_instead_of_previous_release():
    job = workflow("prerelease_ha_integration")["jobs"]["hacs"]
    assert job["uses"] == "./.github/workflows/hacs_validate.yml"
    steps = workflow("hacs_validate")["jobs"]["hacs"]["steps"]
    action = next(step for step in steps if step.get("uses", "").startswith("hacs/action@"))
    assert action["env"]["REPOSITORY_REF"] == (
        "${{ github.event.pull_request.head.sha || github.sha }}"
    )


def test_protocol_pin_matches_install_and_tests():
    pin = "cync-lan==0.16.2"
    check_release.check_library([pin, "other==8"], f"other==9\n{pin}\n")
    for installed, tested in (
        (["cync-lan>=0.16.2"], pin),
        (["cync-lan==0.16.1"], pin),
        ([pin], "cync-lan>=0.16.2"),
        ([pin], ""),
        ([], pin),
        ([pin], f"{pin}\n{pin}"),
        ([pin, pin], pin),
    ):
        with pytest.raises(ValueError, match="same exact"):
            check_release.check_library(installed, tested)


# Execute the actual workflow script without credentials or a real GitHub CLI.
# Record every publish attempt, including any made before a later check fails.
_FAKE_GH = r"""
gh() {
  case "$1 $2" in
    "api repos/owner/test/actions/runs/42/approvals") echo "$REVIEWS" ;;
    "api repos/owner/test/git/matching-refs/tags/v1.2.3") echo "$TAGS" ;;
    "api repos/owner/test/git/ref/heads/main") echo "$TIP" ;;
    "api repos/owner/test/git/ref/tags/v1.2.3") echo "$TAG_SHA" ;;
    "release create") printf '%s\n' "$*" >> attempts ;;
    "release view") echo https://example.invalid/release ;;
    *) echo "Unexpected gh call: $*" >&2; return 99 ;;
  esac
}
"""


@pytest.mark.parametrize("case, error", [
    ("approved", ""),
    ("missing", "Missing owner approval"),
    ("rejected", "Missing owner approval"),
    ("other reviewer", "Missing owner approval"),
    ("other environment", "Missing owner approval"),
    ("moved", "main moved"),
    ("existing", "Tag v1.2.3 already exists"),
    ("wrong published revision", "readback"),
])
def test_publish_guards(tmp_path, case, error):
    script = workflow("prerelease_ha_integration")["jobs"]["publish"]["steps"][0]["run"]
    for tool in ("jq", "grep", "base64"):
        path = shutil.which(tool)
        assert path, f"{tool} is required to exercise the release workflow"
        (tmp_path / tool).symlink_to(path)
    sha = "a" * 40
    reviews = [] if case == "missing" else [{
        "state": "rejected" if case == "rejected" else "approved",
        "user": {"login": "other" if case == "other reviewer" else "owner"},
        "environments": [{"name": "other" if case == "other environment" else "hacs-release"}],
    }]
    result = subprocess.run(
        ["/bin/bash", "-c", _FAKE_GH + script],
        cwd=tmp_path, capture_output=True, text=True, timeout=10,
        env={
            "PATH": str(tmp_path), "RUNNER_TEMP": str(tmp_path), "GITHUB_STEP_SUMMARY": "summary",
            "GITHUB_SHA": sha, "GH_REPO": "owner/test", "GITHUB_RUN_ID": "42",
            "GITHUB_REPOSITORY_OWNER": "owner", "VERSION": "1.2.3",
            "NOTES": base64.b64encode(b"Test changes.\n").decode(),
            "REVIEWS": json.dumps(reviews),
            "TAGS": "refs/tags/v1.2.3" if case == "existing" else "refs/tags/v1.2.30",
            "TIP": "b" * 40 if case == "moved" else sha,
            "TAG_SHA": "b" * 40 if case == "wrong published revision" else sha,
        },
    )
    assert "Unexpected gh call" not in result.stderr
    assert result.returncode == (1 if error else 0), (result.stdout, result.stderr)
    attempts = tmp_path / "attempts"
    if case in ("approved", "wrong published revision"):
        assert attempts.read_text().splitlines() == [
            f"release create v1.2.3 --target {sha} --title Cync LAN v1.2.3 "
            f"--notes-file {tmp_path}/release.md"
        ]
        assert (tmp_path / "release.md").read_bytes() == b"Test changes.\n"
    else:
        assert error in result.stdout
        assert not attempts.exists()
    summary = tmp_path / "summary"
    if error:
        assert not summary.exists()
    else:
        assert summary.read_text().strip() == "https://example.invalid/release"
