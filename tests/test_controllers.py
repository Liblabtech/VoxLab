import os
import subprocess
from pathlib import Path

import pytest

from voxlab.controllers import (
    DockerRepoController,
    SimulatedPCController,
    SimulatedRepoController,
    WindowsPCController,
)
from voxlab.security import SafetyError


def test_simulated_repo_file_cycle(tmp_path: Path) -> None:
    controller = SimulatedRepoController(tmp_path)
    assert controller.write_file("src/hello.txt", "bonjour") == "src/hello.txt"
    assert controller.read_file("src/hello.txt") == "bonjour"
    assert controller.list_files("src") == ["src/hello.txt"]
    with pytest.raises(SafetyError):
        controller.read_file("../outside.txt")


def test_listing_hides_protected_entries(tmp_path: Path) -> None:
    controller = SimulatedRepoController(tmp_path)
    controller.write_file("visible.txt", "visible")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".env").write_text("simulation", encoding="utf-8")
    (tmp_path / "cle.pem").write_text("simulation", encoding="utf-8")
    assert controller.list_files(".") == ["visible.txt"]


def test_simulated_repo_command(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    controller = SimulatedRepoController(tmp_path)
    assert "git version" in controller.run_command("git --version")
    assert controller.run_command("git status")
    with pytest.raises(SafetyError):
        controller.run_command("git push")


def test_simulated_pc_actions(tmp_path: Path) -> None:
    controller = SimulatedPCController(tmp_path)
    assert controller.system_info()["mode"] == "simulation"
    assert "simulée" in controller.launch_app("calculatrice")
    with pytest.raises(SafetyError):
        controller.launch_app("cmd")


def test_docker_controller_rejects_unsupported_path(tmp_path: Path) -> None:
    with pytest.raises(SafetyError):
        DockerRepoController(tmp_path / "dépôt,interdit")


@pytest.mark.skipif(os.name == "nt", reason="Test réservé à un hôte non Windows")
def test_windows_controller_refuses_non_windows_host(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        WindowsPCController(tmp_path)
