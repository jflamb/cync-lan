# Release Cync LAN for Home Assistant

This fork publishes GitHub releases for HACS. HACS reads
`custom_components/cync_lan/` from the tagged repository. Leave
`zip_release` false. A merge or tag push never starts a release.

## Prepare the release

1. Update the version in `custom_components/cync_lan/manifest.json`. Put a
   matching heading such as `### 2.16.1` first in the component's
   `CHANGELOG.md`. Describe user-visible changes and any migration steps.
2. Open a PR against `main`. Check the full Home Assistant 2026.7.3 suite,
   the 2026.12.2 registry check, strict mypy, release metadata and CodeQL.
   The registry check uses an isolated environment because the pytest plugin
   pins the older Core version. It verifies that devices retain the right
   bridge and that cleanup leaves devices from other entries alone.
   Component changes also run HACS and Hassfest. Resolve review findings and
   wait for all listed checks before merging.
3. Copy the full reviewed merge SHA from GitHub. Confirm it still matches
   `main`. Start a dry run with the manifest version, without a leading `v`.

```sh
repo=jflamb/cync-lan
sha="replace-with-full-merge-sha"
version=2.16.1
gh workflow run prerelease_ha_integration.yml --repo "$repo" --ref main \
  -f expected_sha="$sha" -f version="$version" -f publish=false
gh run list --repo "$repo" --workflow prerelease_ha_integration.yml --commit "$sha"
```

Open the run in Actions. Verify the notes in the summary and check that the
HACS log shows `Repository: jflamb/cync-lan@<full-merge-sha>`. The validator
fetches files remotely, so the workflow sets `REPOSITORY_REF` to the exact
candidate. Stop if the logged revision differs. Wait for all validation jobs. The publish job stays skipped during a dry run.

## Publish after approval

Run the same command with `-f publish=true` for the approved SHA and version.
The workflow checks out the dispatch commit, validates the metadata and
reruns pytest, strict mypy, HACS and Hassfest. Only the publish job can write
to the repository. It checks that the tag is unused and `main` still matches
the reviewed SHA, then creates the GitHub release at that commit.

Verify the release and tag. Stop if the tag points elsewhere. Never move a
published tag. Prepare a new patch version for corrections.

```sh
gh release view "v$version" --repo "$repo" --json url,tagName,isDraft,isPrerelease
test "$(gh api "repos/$repo/git/ref/tags/v$version" --jq .object.sha)" = "$sha"
```

## Install and roll back

Back up Home Assistant and keep a copy of the working component and any
automations that call it. In HACS, add `https://github.com/jflamb/cync-lan`
as a custom repository of type Integration. Install the reviewed version and
restart Home Assistant. Use one source for the `cync_lan` domain. Check the
loaded version and follow the [group guide](GROUP_COMBO.md) to verify actions.

To roll back, redownload the previous working release in HACS or restore the
saved component if this was your first fork release. Restore the matching
automation calls, restart and verify device control.

## Review upstream changes

The weekly **Watch Cync LAN upstream** workflow also runs manually from Actions. Read the
comparison links in its summary. A failed check signals changes to review.
An unavailable source produces a warning. Rerun the watch for missing data.

Compare fixes with the local group action, port applicable changes in a PR
and test them. Advance `BASE` in `scripts/check_upstream.py` after reviewing
the upstream integration diff. For a library update, adjust the tested pin
in `requirements_test.txt` and review the manifest's minimum version. When
updating the shared docs mirror, compare its contents with the reviewed source
and set `DOCS_TREE` in `scripts/check_release.py` to the result of
`git rev-parse HEAD:docs` after committing the reviewed files.
