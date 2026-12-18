"""Configuração efetiva: flag > env > projeto > usuário > default.

Arquivos TOML "flat". O do usuário fica em
``%APPDATA%\\srt-translate\\config.toml`` (Windows) ou
``$XDG_CONFIG_HOME/srt-translate/config.toml``; o do projeto, em
``.srt-translate.toml``, achado subindo a partir do diretório atual.
"""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = "srt-translate"
PROJECT_FILE = ".srt-translate.toml"

# Chaves conhecidas (o resto é ignorado, para forward-compat).
KEYS = ("engine", "model", "target_language", "ui_language", "engine_cmd",
        "jobs", "cache_dir", "glossary", "context")
PATH_KEYS = {"cache_dir", "glossary", "context"}
INT_KEYS = {"jobs"}
UI_LANGUAGES = ("en", "pt-BR", "es", "fr", "de", "hi", "ar", "zh-CN")
DEFAULT_UI_LANGUAGE = "pt-BR"

ENV_PREFIX = "SRT_TRANSLATE_"


class ConfigError(Exception):
    pass


def env_name(key: str) -> str:
    return ENV_PREFIX + key.upper()


def user_config_path() -> Path:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    else:
        base = os.environ.get("XDG_CONFIG_HOME")
        root = Path(base) if base else Path.home() / ".config"
    return root / APP_DIR / "config.toml"


def project_config_path(start: Path) -> Path | None:
    """Primeiro .srt-translate.toml subindo de `start` até a raiz."""
    start = start.resolve()
    for directory in (start, *start.parents):
        candidate = directory / PROJECT_FILE
        if candidate.is_file():
            return candidate
    return None


def _read_raw(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except OSError as e:
        raise ConfigError(f"não foi possível ler {path}: {e}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} não é TOML válido: {e}") from None
    return data


def read_config(path: Path) -> dict:
    return {k: v for k, v in _read_raw(path).items() if k in KEYS}


def coerce(key: str, value):
    """Normaliza um valor vindo de env/CLI (sempre string) para o tipo da chave."""
    if key in INT_KEYS:
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ConfigError(f"{key} deve ser um número inteiro, veio {value!r}") from None
    return value


def validate(key: str, value):
    if key not in KEYS:
        raise ConfigError(f"chave desconhecida: {key!r} (conhecidas: {', '.join(KEYS)})")
    value = coerce(key, value)
    if key == "ui_language" and value not in UI_LANGUAGES:
        raise ConfigError(f"ui_language deve ser uma de {', '.join(UI_LANGUAGES)}; veio {value!r}")
    if key in INT_KEYS and value is not None and value < 1:
        raise ConfigError(f"{key} deve ser >= 1")
    return value


def _layer(path: Path) -> dict:
    """Lê uma camada resolvendo caminhos relativos à pasta do próprio arquivo."""
    data = read_config(path)
    for key in PATH_KEYS & data.keys():
        value = data[key]
        if isinstance(value, str) and value:
            p = Path(value).expanduser()
            if not p.is_absolute():
                p = path.parent / p
            data[key] = str(p.resolve())
    return data


@dataclass
class Resolved:
    values: dict = field(default_factory=dict)
    origins: dict = field(default_factory=dict)   # chave -> flag | env | project | user
    files: dict = field(default_factory=dict)     # origin -> caminho do arquivo

    def get(self, key, default=None):
        return self.values.get(key, default)

    def origin(self, key) -> str:
        return self.origins.get(key, "default")

    def describe_origin(self, key) -> str:
        origin = self.origin(key)
        path = self.files.get(origin)
        return f"{origin}: {path}" if path else origin


def resolve(flags: dict | None = None, cwd: Path | None = None,
            explicit: Path | None = None, no_config: bool = False) -> Resolved:
    """Mescla as camadas. `flags` só entra com valores não-None."""
    values: dict = {}
    origins: dict = {}
    files: dict = {}

    if not no_config:
        user = explicit or user_config_path()
        if user.is_file():
            for key, value in _layer(user).items():
                values[key], origins[key] = value, "user"
            files["user"] = user
        project = project_config_path(cwd or Path.cwd())
        if project is not None:
            for key, value in _layer(project).items():
                values[key], origins[key] = value, "project"
            files["project"] = project

    for key in KEYS:
        raw = os.environ.get(env_name(key))
        if raw not in (None, ""):
            values[key], origins[key] = coerce(key, raw), "env"

    for key, value in (flags or {}).items():
        if value is not None:
            values[key], origins[key] = coerce(key, value), "flag"

    return Resolved(values, origins, files)


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    # A string JSON é válida como string básica do TOML para os casos que usamos.
    return json.dumps(str(value), ensure_ascii=False)


def update_file(path: Path, updates: dict) -> None:
    """Aplica updates (None remove) preservando as demais chaves escalares.

    Reescreve o arquivo sem comentários; use `config edit` para editar à mão.
    """
    path = Path(path)
    data = {}
    if path.is_file():
        data = {k: v for k, v in _read_raw(path).items() if not isinstance(v, dict)}
    for key, value in updates.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = validate(key, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{key} = {_toml_value(value)}" for key, value in data.items()]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
