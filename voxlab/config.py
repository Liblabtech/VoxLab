import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    mode: str
    repo_path: Path
    playground_path: Path
    database_path: Path
    model: str

    @classmethod
    def from_env(cls, mode: str | None = None) -> "Settings":
        selected = (mode or os.getenv("VOXLAB_MODE", "simulated")).lower()
        if selected not in {"simulated", "real"}:
            raise ValueError("VOXLAB_MODE doit valoir 'simulated' ou 'real'")
        home = Path.home()
        return cls(
            mode=selected,
            repo_path=Path(os.getenv("VOXLAB_REPO_PATH", home / "VoxLab")).expanduser(),
            playground_path=Path(
                os.getenv("VOXLAB_PLAYGROUND_PATH", home / "VoxLab-Playground")
            ).expanduser(),
            database_path=Path(
                os.getenv("VOXLAB_DATABASE_PATH", home / ".voxlab" / "voxlab.db")
            ).expanduser(),
            model=os.getenv("VOXLAB_MODEL", "mistral-large-4"),
        )

    def validate_real_mode(self) -> None:
        if self.mode == "real" and os.name != "nt":
            raise RuntimeError("Le mode réel est réservé à Windows dans ce prototype")
