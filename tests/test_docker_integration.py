import os
import subprocess
from pathlib import Path

import pytest

from voxlab.controllers import DockerRepoController


@pytest.mark.skipif(
    os.getenv("VOXLAB_TEST_DOCKER") != "1",
    reason="Définir VOXLAB_TEST_DOCKER=1 avec Docker actif pour ce test réel",
)
def test_docker_repo_controller_real_cycle() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        subprocess.run(["git", "init"], cwd=root, capture_output=True, check=True)
        controller = DockerRepoController(root)
        try:
            assert "git version" in controller.run_command("git --version")
            assert controller.write_file("bonjour.txt", "bonjour") == "bonjour.txt"
            assert controller.read_file("bonjour.txt") == "bonjour"
            assert controller.list_files(".") == ["bonjour.txt"]
        finally:
            controller.close()
