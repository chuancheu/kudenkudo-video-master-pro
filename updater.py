from dataclasses import dataclass

CURRENT_VERSION = "6.2.1.7"

@dataclass
class UpdateInfo:
    version: str = ""
    url: str = ""
    changelog: str = ""

def check_update_async(*args, **kwargs):
    return None

def download_update(*args, **kwargs):
    return None

def apply_update(*args, **kwargs):
    return None

def restart_app(*args, **kwargs):
    return None