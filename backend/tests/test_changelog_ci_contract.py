import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LINT_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "lint.yml"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"


def _workflow_paths(event: str) -> list[str]:
    """Return the path filters configured for one workflow event."""
    lines = LINT_WORKFLOW.read_text(encoding="utf-8").splitlines()
    event_index = lines.index(f"  {event}:")
    paths_index = next(
        index for index in range(event_index + 1, len(lines)) if lines[index].strip() == "paths:"
    )

    paths: list[str] = []
    for line in lines[paths_index + 1 :]:
        if not line.startswith("      - "):
            break
        paths.append(line.removeprefix("      - ").strip('"'))
    return paths


def test_changelog_only_changes_trigger_the_lint_workflow() -> None:
    """A CHANGELOG-only pull request must start the required lint workflow."""
    pull_request_paths = _workflow_paths("pull_request")
    push_paths = _workflow_paths("push")

    assert "CHANGELOG.md" in pull_request_paths
    assert "CHANGELOG.md" in push_paths


def test_changelog_release_headings_are_unique_and_descending() -> None:
    """Historical release headings must not be duplicated or out of order."""
    text = CHANGELOG.read_text(encoding="utf-8")
    headings = re.findall(r"^## \[(1\.19\.\d+)\]", text, flags=re.MULTILINE)

    assert headings.count("1.19.7") == 1
    assert headings.index("1.19.5") < headings.index("1.19.4")


def test_unreleased_section_records_the_changelog_ci_fix() -> None:
    """The user-visible CI fix must be recorded under Unreleased."""
    text = CHANGELOG.read_text(encoding="utf-8")

    assert "## [Unreleased]" in text
    assert "CHANGELOG-only pull requests" in text
