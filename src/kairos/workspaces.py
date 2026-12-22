"""Workspace names live alongside each tenant's local state."""

from pathlib import Path
from tempfile import NamedTemporaryFile

ACCOUNT_PREFIX = "account-"
DEMO_TENANT = "sample-demo"
WORKSPACE_NAME_FILE = "workspace-name"


def workspace_name(directory: Path) -> str | None:
    try:
        return (directory / WORKSPACE_NAME_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def create_workspace(directory: Path, name: str) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / WORKSPACE_NAME_FILE
    # Publish a complete file only if no other request has already created it.
    with NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8", delete=False) as pending:
        pending.write(name)
    temporary = Path(pending.name)
    try:
        target.hardlink_to(temporary)
    except FileExistsError:
        pass
    finally:
        temporary.unlink()
    return target.read_text(encoding="utf-8")
