"""Keep labeling on the ordinary PR event with a narrowly scoped token."""

from pathlib import Path

import yaml


def test_labeler_only_writes_for_same_repository_non_dependabot_prs():
    path = Path(__file__).resolve().parents[1] / ".github/workflows/labeler.yml"
    # Preserve GitHub's "on" key instead of parsing it as a YAML 1.1 boolean.
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"pull_request"}
    assert workflow["permissions"] == {}
    job = workflow["jobs"]["label"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert job["if"].split(" && ") == [
        "github.event.pull_request.head.repo.full_name == github.repository",
        "github.event.pull_request.user.login != 'dependabot[bot]'",
        "github.actor != 'dependabot[bot]'",
    ]
    (step,) = job["steps"]
    assert step["uses"].startswith("actions/labeler@")
    assert step["with"]["sync-labels"] == "false"
