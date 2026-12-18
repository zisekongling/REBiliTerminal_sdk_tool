"""`.rebtheme` 打包（build）、解包（unpack）、深度审查（inspect）与差异对比（diff）。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
import zipfile

from rebili_sdk.builtins_catalog import build_builtin_themes
from rebili_sdk.contracts import PARTIAL_CAPABILITY
from rebili_sdk.compiler import compile_theme_directory
from rebili_sdk.resolver import ResolvedAppearance, ThemeResolver
from rebili_sdk.tokens import AppearanceScope, SCREEN_PRESETS, ScreenProfile
from rebili_sdk.validator import ValidationReport, validate_manifest_and_theme, validate_rebtheme_zip


def load_theme_source(target: str | Path) -> tuple[ValidationReport, dict[str, bytes]]:
    """统一加载主题源码目录或 `.rebtheme` 包，返回 `(ValidationReport, asset_files)`。"""
    p = Path(target)
    if p.is_dir():
        comp = compile_theme_directory(p)
        if not comp.ok or comp.manifest is None or comp.theme is None:
            return (
                ValidationReport(ok=False, errors=comp.errors, warnings=comp.warnings),
                comp.asset_files,
            )
        report = validate_manifest_and_theme(comp.manifest, comp.theme, asset_files=comp.asset_files)
        report.warnings = comp.warnings + report.warnings
        return report, comp.asset_files

    if p.is_file():
        report = validate_rebtheme_zip(p)
        assets: dict[str, bytes] = {}
        if report.ok:
            with zipfile.ZipFile(p, "r") as zf:
                for name in report.assets:
                    assets[name] = zf.read(name)
        return report, assets

    return ValidationReport(ok=False, errors=[f"目标路径不存在: {p}"]), {}


def build_rebtheme(source_dir: str | Path, output_file: str | Path) -> dict[str, Any]:
    """编译多文件/单文件源码目录并打包为严格自校验的 `.rebtheme` 文件。"""
    src = Path(source_dir)
    out = Path(output_file)

    comp = compile_theme_directory(src)
    if not comp.ok or comp.manifest is None or comp.theme is None:
        return {
            "ok": False,
            "errors": comp.errors,
            "warnings": comp.warnings,
            "output": None,
        }

    report = validate_manifest_and_theme(comp.manifest, comp.theme, asset_files=comp.asset_files)
    all_warnings = comp.warnings + report.warnings
    if not report.ok:
        return {
            "ok": False,
            "errors": report.errors,
            "warnings": all_warnings,
            "contrastChecks": report.contrast_checks,
            "output": None,
        }

    out.parent.mkdir(parents=True, exist_ok=True)
    manifest_bytes = json.dumps(comp.manifest, ensure_ascii=False, indent=2).encode("utf-8")
    theme_bytes = json.dumps(comp.theme, ensure_ascii=False, indent=2).encode("utf-8")

    # 使用固定时间戳保证确定性可复现打包（连续两次构建 SHA-256 一致）
    fixed_dt = (2026, 12, 16, 0, 0, 0)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, payload in [
            ("manifest.json", manifest_bytes),
            ("theme.json", theme_bytes),
            *sorted(comp.asset_files.items()),
        ]:
            zi = zipfile.ZipInfo(filename=arcname, date_time=fixed_dt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, payload)

    # 打包完成后立刻以宿主同款 ZIP 安全校验器二次复验
    verify = validate_rebtheme_zip(out)
    if not verify.ok:
        out.unlink(missing_ok=True)
        return {
            "ok": False,
            "errors": verify.errors,
            "warnings": all_warnings + verify.warnings,
            "output": None,
        }

    raw_out = out.read_bytes()
    return {
        "ok": True,
        "themeId": comp.manifest["id"],
        "version": comp.manifest["version"],
        "output": str(out),
        "sizeBytes": len(raw_out),
        "sha256": hashlib.sha256(raw_out).hexdigest(),
        "fileCount": 2 + len(comp.asset_files),
        "assets": sorted(comp.asset_files.keys()),
        "warnings": all_warnings,
        "contrastChecks": report.contrast_checks,
    }


def unpack_rebtheme(package_file: str | Path, out_dir: str | Path) -> dict[str, Any]:
    """安全校验后解包 `.rebtheme` 到目标目录。"""
    pkg = Path(package_file)
    dest = Path(out_dir)
    verify = validate_rebtheme_zip(pkg)
    if not verify.ok:
        return {"ok": False, "errors": verify.errors, "warnings": verify.warnings}

    dest.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    with zipfile.ZipFile(pkg, "r") as zf:
        for info in zf.infolist():
            if info.is_dir() or info.filename.endswith("/"):
                continue
            target = (dest / info.filename).resolve()
            if not str(target).startswith(str(dest.resolve())):
                return {"ok": False, "errors": [f"拒绝越界解包路径: {info.filename}"]}
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
            extracted.append(info.filename)

    return {
        "ok": True,
        "themeId": verify.manifest["id"] if verify.manifest else None,
        "outputDir": str(dest),
        "extractedFiles": sorted(extracted),
        "warnings": verify.warnings,
    }


def inspect_theme(
    target: str | Path,
    page_id: str | None = None,
    screen_preset: str = "round_466",
    is_light_mode: bool = False,
    setting_values: dict[str, Any] | None = None,
    parents: list[str | Path] | None = None,
) -> dict[str, Any]:
    """深度解析主题在指定页面、屏幕与明暗模式下的 7 层最终快照与完整溯源。"""
    report, assets = load_theme_source(target)
    if not report.ok or report.manifest is None or report.theme is None:
        return {"ok": False, "errors": report.errors, "warnings": report.warnings}

    tid = report.manifest["id"]
    entries = {tid: {"manifest": report.manifest, "theme": report.theme}}
    for path in parents or []:
        parent, _ = load_theme_source(path)
        if not parent.ok or parent.manifest is None or parent.theme is None:
            return {"ok": False, "errors": parent.errors, "warnings": parent.warnings}
        key = parent.manifest["id"]
        if key in entries or key in build_builtin_themes():
            return {"ok": False, "errors": [f"父包 ID 冲突：{key}"]}
        entries[key] = {"manifest": parent.manifest, "theme": parent.theme}
    resolver = ThemeResolver(extra_themes=entries)
    if parents or PARTIAL_CAPABILITY in report.manifest.get("requires", []):
        if reason := resolver.dependency_error(tid):
            return {"ok": False, "errors": [reason], "warnings": report.warnings}
        # 编译单包时允许依赖另装；inspect 给了父包后用完整图重新生成诊断。
        report = validate_manifest_and_theme(report.manifest, report.theme, asset_files=assets, extra_themes=entries)
        if not report.ok:
            return {"ok": False, "errors": report.errors, "warnings": report.warnings}
    scope = AppearanceScope.page(page_id) if page_id else AppearanceScope.global_scope()
    screen = SCREEN_PRESETS.get(screen_preset, ScreenProfile())
    resolved = resolver.resolve(
        active_theme_id=tid,
        is_light_mode=is_light_mode,
        scope=scope,
        setting_values=setting_values,
        screen=screen,
    )
    return {
        "ok": True,
        "manifest": report.manifest,
        "warnings": report.warnings,
        "contrastChecks": report.contrast_checks,
        "resolved": resolved.to_dict(),
    }


def diff_themes(
    target_a: str | Path,
    target_b: str | Path,
    page_id: str | None = None,
    screen_preset: str = "round_466",
    is_light_mode: bool = False,
) -> dict[str, Any]:
    """对比两个主题（支持内置主题 ID 如 `builtin.scheme.bilibili_pink` 或本地目录/`.rebtheme`）的最终解析差异。"""
    builtins = build_builtin_themes()

    def _load(ref: str | Path) -> tuple[dict[str, Any] | None, list[str]]:
        builtin = builtins.get(str(ref))
        if builtin is not None:
            return builtin, []
        report, _ = load_theme_source(ref)
        if not report.ok or report.manifest is None or report.theme is None:
            return None, report.errors
        return {"manifest": report.manifest, "theme": report.theme}, []

    entry_a, err_a = _load(target_a)
    entry_b, err_b = _load(target_b)
    if entry_a is None or entry_b is None:
        return {"ok": False, "errors": err_a + err_b}

    scope = AppearanceScope.page(page_id) if page_id else AppearanceScope.global_scope()
    screen = SCREEN_PRESETS.get(screen_preset, ScreenProfile())

    def _resolve(entry: dict[str, Any], other: dict[str, Any]) -> ResolvedAppearance:
        tid = entry["manifest"]["id"]
        # 每边独立注册自己的版本，不能让另一份同 ID 的包或内置主题替代它。
        extra = {tid: entry}
        # 若两个不同 ID 的输入本就是父子，仍允许子主题显式继承传入的第三方父主题。
        parent = entry["manifest"].get("extends")
        if parent == other["manifest"]["id"] and parent != tid and parent not in builtins:
            extra[parent] = other
        resolver = ThemeResolver(extra_themes=extra)
        if PARTIAL_CAPABILITY in entry["manifest"].get("requires", []):
            if reason := resolver.dependency_error(tid):
                raise ValueError(f"{reason}；用 inspect --parent 检查独立父链；不能将回退主题误报为无差异")
        return resolver.resolve(active_theme_id=tid, is_light_mode=is_light_mode, scope=scope, screen=screen)

    try:
        res_a = _resolve(entry_a, entry_b)
        res_b = _resolve(entry_b, entry_a)
    except ValueError as error:
        return {"ok": False, "errors": [str(error)]}

    flat_a = res_a.flat_values()
    flat_b = res_b.flat_values()
    changes: list[dict[str, Any]] = []
    for k in sorted(set(flat_a.keys()) | set(flat_b.keys())):
        if flat_a.get(k) != flat_b.get(k):
            changes.append({"token": k, "before": flat_a.get(k), "after": flat_b.get(k)})

    return {
        "ok": True,
        "baseThemeId": entry_a["manifest"]["id"],
        "targetThemeId": entry_b["manifest"]["id"],
        "scope": scope.stable_key,
        "isLightMode": is_light_mode,
        "screenPreset": screen_preset,
        "diffCount": len(changes),
        "changes": changes,
        "layoutBefore": res_a.page_layout.to_dict(),
        "layoutAfter": res_b.page_layout.to_dict(),
    }
