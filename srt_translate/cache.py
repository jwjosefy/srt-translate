"""Cache em disco por hash do lote (permite retomar uma execução interrompida).

Cada entrada guarda as traduções já aceitas do lote ({pos: texto}); numa nova
execução, só as cues que faltam são pedidas de novo.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from pathlib import Path


def make_key(**parts) -> str:
    blob = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class Cache:
    def __init__(self, root: str | Path | None):
        self.root = Path(root) if root else None
        self._lock = threading.Lock()
        if self.root:
            self.root.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return self.root is not None

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict[int, str]:
        if not self.root:
            return {}
        try:
            data = json.loads(self._path(key).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {int(k): v for k, v in data.get("translations", {}).items()}

    def put(self, key: str, translations: dict[int, str]) -> None:
        if not self.root:
            return
        path = self._path(key)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps({"translations": {str(k): v for k, v in sorted(translations.items())}},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, path)

    def clear(self) -> None:
        if self.root and self.root.exists():
            shutil.rmtree(self.root)
            self.root.mkdir(parents=True, exist_ok=True)

    # ---------- entradas genéricas (ex.: glossário automático) ----------

    def get_json(self, key: str):
        if not self.root:
            return None
        try:
            return json.loads(self._path(key).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def put_json(self, key: str, obj) -> None:
        if not self.root:
            return
        path = self._path(key)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, path)
