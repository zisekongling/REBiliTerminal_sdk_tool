"""公开宿主清单 v1。数据来自宿主 JVM 测试导出，不读取设备、账号或网络。"""
from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path
import re
from typing import Any

_ID = re.compile(r"[A-Za-z0-9._@/-]{1,128}")
_LIMIT = 256 * 1024


def load_inventory(path: str | Path | None = None) -> dict[str, Any]:
    source = Path(path) if path is not None else files("rebili_sdk").joinpath("host-inventory.json")
    if not source.is_file():
        raise ValueError("宿主清单不是本地文件")
    with source.open("rb") as fp:
        data = fp.read(_LIMIT + 1)
    if len(data) > _LIMIT:
        raise ValueError("宿主清单超过 256 KiB")

    def stable(v: Any) -> bool:
        return isinstance(v, str) and bool(_ID.fullmatch(v))

    def ids(v: Any) -> bool:
        return isinstance(v, list) and len(v) <= 1024 and all(map(stable, v)) and len(set(v)) == len(v)

    def table(v: Any) -> bool:
        return isinstance(v, dict) and len(v) <= 1024 and all(map(stable, v)) and all(isinstance(x, dict) for x in v.values())

    try:
        v = json.loads(data)
        if (not isinstance(v, dict) or type(v.get("inventoryVersion")) is not int or v["inventoryVersion"] != 1
                or type(v.get("themeSchema")) is not int or v["themeSchema"] < 1
                or not all(ids(v.get(k)) for k in ("capabilities", "nodes", "actions"))
                or v.get("syntheticPages", []) not in ([], ["ext.example.catalog"])
                or not table(v.get("pages")) or not table(v.get("surfaces"))):
            raise ValueError("无效的宿主清单版本或字段")
        for page in v["pages"].values():
            if (type(page.get("forceDark")) is not bool or not stable(page.get("module")) or
                    not all(ids(page.get(k)) for k in ("templates", "required", "components", "actions", "regions"))):
                raise ValueError("无效的页面契约")
        for surface in v["surfaces"].values():
            if (not stable(surface.get("page")) or (surface["page"] not in v["pages"] and surface["page"] not in v.get("syntheticPages", [])) or
                    not stable(surface.get("requires")) or not ids(surface.get("actions")) or not ids(surface.get("shapes"))):
                raise ValueError("无效的布局挂载点契约")
        return v
    except (UnicodeError, RecursionError, json.JSONDecodeError):
        raise ValueError("无效的宿主清单 JSON") from None
