from pathlib import Path

import yaml

from voicetool.config import MODES_DIR, ensure_config_dir


def load_mode(name: str) -> dict:
    """Load a mode YAML file by name. Returns dict with name, description, system_prompt, and optional model/temperature."""
    ensure_config_dir()

    path = MODES_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Mode '{name}' not found at {path}")

    with open(path) as f:
        mode = yaml.safe_load(f) or {}

    return mode


def list_modes() -> list[str]:
    """List available mode names from the config modes directory."""
    ensure_config_dir()

    return sorted(p.stem for p in MODES_DIR.glob("*.yaml"))
