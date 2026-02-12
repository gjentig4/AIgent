import os
import shutil
from pathlib import Path

import yaml

CONFIG_DIR = Path.home() / ".config" / "voicetool"
CONFIG_FILE = CONFIG_DIR / "config.yaml"
MODES_DIR = CONFIG_DIR / "modes"
DEFAULT_MODES_DIR = Path(__file__).resolve().parent.parent.parent / "default_modes"

DEFAULT_CONFIG = {
    "api_key": os.environ.get("OPENROUTER_API_KEY", ""),
    "default_model": "anthropic/claude-sonnet-4.5",
    "stt_model": "mlx-community/whisper-large-v3-turbo",
    "hotkey": "<cmd>+<shift>+space",
    "default_mode": "raw",
    "auto_paste": True,
    "mouse_back_mode": "clean",
    "mouse_forward_mode": "raw",
    "hold_mode": True,
}


def ensure_config_dir():
    """Create config dirs and copy default modes if modes dir is empty."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    MODES_DIR.mkdir(parents=True, exist_ok=True)

    if not any(MODES_DIR.glob("*.yaml")):
        for yaml_file in DEFAULT_MODES_DIR.glob("*.yaml"):
            shutil.copy2(yaml_file, MODES_DIR / yaml_file.name)


def load_config() -> dict:
    """Load config from YAML, merge with defaults."""
    ensure_config_dir()

    config = dict(DEFAULT_CONFIG)

    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            user_config = yaml.safe_load(f) or {}
        config.update(user_config)

    # Env var always wins for API key
    env_key = os.environ.get("OPENROUTER_API_KEY")
    if env_key:
        config["api_key"] = env_key

    return config


def save_config(config: dict):
    """Write user-facing settings back to config.yaml (preserves existing keys)."""
    existing = {}
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            existing = yaml.safe_load(f) or {}

    # Only persist user-facing settings
    persist_keys = [
        "default_model", "default_mode", "auto_paste",
        "mouse_back_mode", "mouse_forward_mode", "hold_mode",
    ]
    for key in persist_keys:
        if key in config:
            existing[key] = config[key]

    with open(CONFIG_FILE, "w") as f:
        yaml.safe_dump(existing, f, default_flow_style=False)
