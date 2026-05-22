"""Load and merge YAML configuration."""

import os
import yaml

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml")

with open(CONFIG_PATH) as f:
    config = yaml.safe_load(f)

# Resolve ~ paths
for section in ("obsidian", "database"):
    for key in ("vault_path", "daily_dir", "data_dir", "report_dir", "template_dir", "path"):
        if key in config.get(section, {}):
            val = config[section][key]
            if val and "~" in val:
                config[section][key] = os.path.expanduser(val)

def get_db_path():
    return config["database"]["path"]
