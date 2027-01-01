from pathlib import Path

import pytest

from voxlab.security import RelativePathPolicy, SafetyError, sanitize, validated_command


@pytest.mark.parametrize(
    "path",
    [
        "../secret.txt",
        "/etc/passwd",
        r"C:\outside",
        r"\outside",
        ".git/config",
        ".env",
        "cle.pem",
        "credentials.json",
    ],
)
def test_protected_paths_are_refused(tmp_path: Path, path: str) -> None:
    policy = RelativePathPolicy(tmp_path)
    with pytest.raises(SafetyError):
        policy.resolve(path)


def test_relative_path_stays_inside_root(tmp_path: Path) -> None:
    policy = RelativePathPolicy(tmp_path)
    assert policy.resolve("src/main.py") == tmp_path / "src" / "main.py"


def test_symlink_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "lien").symlink_to(outside, target_is_directory=True)
    policy = RelativePathPolicy(root)
    with pytest.raises(SafetyError):
        policy.resolve("lien/secret.txt")


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git diff --stat",
        "python -m pytest -q",
        "pytest tests/test_example.py",
        "python -m unittest",
        "python -m compileall .",
    ],
)
def test_allowlisted_commands(command: str) -> None:
    assert validated_command(command)


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git config user.name VoxLab",
        "git diff --output=resultat.txt",
        "powershell -Command whoami",
        "python -m pytest ../../outside",
        "python -m pytest .git/config",
        "python -m pytest /tmp/outside",
        r"python -m pytest C:\outside",
        r"python -m pytest \outside",
        "cat .env",
    ],
)
def test_dangerous_commands_are_refused(command: str) -> None:
    with pytest.raises(SafetyError):
        validated_command(command)


def test_secrets_are_redacted_and_objects_are_serializable() -> None:
    cleaned = sanitize(
        {
            "api_key": "ne-pas-afficher",
            "nested": {"token": "ne-pas-afficher", "command": "git status"},
            "path": Path("README.md"),
        }
    )
    assert cleaned["api_key"] == "***"
    assert cleaned["nested"]["token"] == "***"
    assert cleaned["nested"]["command"] == "git status"
    assert cleaned["path"] == "README.md"
