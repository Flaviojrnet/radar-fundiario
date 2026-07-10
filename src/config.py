"""Carrega config.yaml e variáveis de ambiente em um único ponto."""
import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

_ROOT = Path(__file__).parent.parent
load_dotenv(_ROOT / ".env")


def load() -> dict:
    with open(_ROOT / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    # Injetar API key do DataJud a partir do ambiente
    key_env = cfg["datajud"].get("api_key_env", "DATAJUD_API_KEY")
    cfg["datajud"]["api_key"] = os.environ.get(key_env, "")
    return cfg


CFG = load()
