from pathlib import Path

import yaml
from platformdirs import user_config_dir

APP_NAME = "ATVFront"
CONFIG_DIR = Path(user_config_dir(APP_NAME))
CONFIG_PATH = CONFIG_DIR / "config.yaml"

DEFAULT_CONFIG = {
    "adb_host": "",
    "mcast_host": "",
    "discovery_timeout": 5,
    "font": {
        "family": "Noto Sans Mono",
        "size": 13,
        "weight": "Bold",
    },
}


def init_config():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(yaml.dump(DEFAULT_CONFIG, default_flow_style=False))
    return load_config()


def load_config():
    return yaml.safe_load(CONFIG_PATH.read_text()) if CONFIG_PATH.exists() else dict(DEFAULT_CONFIG)


def save_config(cfg):
    CONFIG_PATH.write_text(yaml.dump(cfg, default_flow_style=False))
