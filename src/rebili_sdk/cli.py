"""`rebili-sdk` 统一命令行入口（全命令支持 `--json` 供 AI Agent 机读与自动化闭环）。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

from rebili_sdk import __version__
from rebili_sdk.author_preview import STATES, VIEWPORTS
from rebili_sdk.host_inventory import load_inventory
from rebili_sdk.adb_bridge import DEFAULT_REMOTE_DIR, list_devices, push_rebtheme
from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.packager import build_rebtheme, diff_themes, inspect_theme, load_theme_source, unpack_rebtheme
from rebili_sdk.plugin_registry import list_plugin_kinds
from rebili_sdk.preview import generate_preview_html, run_studio_server
from rebili_sdk.scaffold import TEMPLATES, init_theme_project
from rebili_sdk.tokens import SCREEN_PRESETS


def _emit(data: dict[str, Any], as_json: bool) -> int:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        ok = data.get("ok", True)
        status = "OK" if ok else "FAILED"
        print(f"[{status}]")
        for err in data.get("errors") or []:
            print(f"  ERROR: {err}")
        for warn in data.get("warnings") or []:
            print(f"  WARN:  {warn}")
        for key in ("themeId", "version", "output", "dir", "outputDir", "sha256", "sizeBytes", "remotePath", "note"):
            if key in data and data[key] is not None:
                print(f"  {key}: {data[key]}")
        if "diffCount" in data:
            print(f"  差异令牌数: {data['diffCount']}")
            for ch in data.get("changes") or []:
                print(f"    - {ch['token']}: {ch['before']} -> {ch['after']}")
    return 0 if data.get("ok", True) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rebili-sdk",
        description="RE:哔哩终端插件开发 SDK（.rebtheme Schema v1 + 通用插件契约 + AI Agent 友好 CLI）",
    )
    parser.add_argument("--version", action="version", version=f"rebili-sdk {__version__}")
    sub = parser.add_subparsers(dest="group", required=True)

    # contracts
    p_contracts = sub.add_parser("contracts", help="导出宿主插件契约（页面/组件/动作/能力/bindTarget）")
    p_contracts.add_argument("--author-inventory", action="store_true", help="输出随 SDK 发布的公开宿主清单 JSON（可复用于预览）")
    p_contracts.add_argument("--json", action="store_true", dest="as_json", help="输出结构化 JSON（推荐 AI Agent 使用）")

    # plugin
    p_plugin = sub.add_parser("plugin", help="通用插件类型管理与扩展位查询")
    p_plugin_sub = p_plugin.add_subparsers(dest="plugin_cmd", required=True)
    p_plist = p_plugin_sub.add_parser("list", help="列出全部已落地与规划中的插件类型")
    p_plist.add_argument("--json", action="store_true", dest="as_json")

    # adb
    p_adb = sub.add_parser("adb", help="ADB 设备检测与调试桥")
    p_adb_sub = p_adb.add_subparsers(dest="adb_cmd", required=True)
    p_adev = p_adb_sub.add_parser("devices", help="列出在线 Android 手表/模拟器")
    p_adev.add_argument("--adb", default=None, help="显式指定 adb 路径")
    p_adev.add_argument("--json", action="store_true", dest="as_json")

    # theme
    p_theme = sub.add_parser("theme", help=".rebtheme 主题插件开发全链路工具")
    tsub = p_theme.add_subparsers(dest="theme_cmd", required=True)

    p_init = tsub.add_parser("init", help="初始化主题插件工程（默认含 AGENTS.md 与 JSON Schema 配置）")
    p_init.add_argument("dir", help="目标工程目录")
    p_init.add_argument("--id", required=True, dest="theme_id", help="主题稳定 ID，如 org.example.ocean")
    p_init.add_argument("--name", required=True, help="主题显示名称")
    p_init.add_argument("--author", default="Theme Author", help="作者名")
    p_init.add_argument("--template", choices=TEMPLATES, default="minimal", help="模板类型")
    p_init.add_argument("--page-id", default="video.detail", help="single-page 模板的目标 pageId")
    p_init.add_argument("--no-agent-ready", action="store_true", help="不生成 AGENTS.md 与 .vscode/settings.json")
    p_init.add_argument("--force", action="store_true", help="允许覆盖非空目录")
    p_init.add_argument("--json", action="store_true", dest="as_json")

    p_val = tsub.add_parser("validate", help="校验主题源码目录或 .rebtheme 文件（安全 + 协议 + 对比度）")
    p_val.add_argument("target", help="源码目录或 .rebtheme 文件路径")
    p_val.add_argument("--json", action="store_true", dest="as_json")

    p_build = tsub.add_parser("build", help="编译（自动合并分拆目录）并打包为确定性 .rebtheme")
    p_build.add_argument("src_dir", help="主题源码目录")
    p_build.add_argument("out_file", help="输出 .rebtheme 路径")
    p_build.add_argument("--json", action="store_true", dest="as_json")

    p_unpack = tsub.add_parser("unpack", help="安全校验并解包 .rebtheme 文件")
    p_unpack.add_argument("package", help=".rebtheme 文件路径")
    p_unpack.add_argument("out_dir", help="解包目标目录")
    p_unpack.add_argument("--json", action="store_true", dest="as_json")

    p_inspect = tsub.add_parser("inspect", help="执行 7 层解析并输出每个令牌的完整来源溯源")
    p_inspect.add_argument("target", help="源码目录或 .rebtheme 文件路径")
    p_inspect.add_argument("--page", default=None, help="页面作用域 ID，如 video.detail / player.main")
    p_inspect.add_argument("--screen", choices=sorted(SCREEN_PRESETS.keys()), default="round_466", help="手表屏幕预设")
    p_inspect.add_argument("--light", action="store_true", help="按亮色模式解析")
    p_inspect.add_argument("--json", action="store_true", dest="as_json")

    p_diff = tsub.add_parser("diff", help="对比两个主题（支持内置 ID 如 builtin.scheme.classic_terminal）的解析差异")
    p_diff.add_argument("base", help="基线主题 ID 或路径")
    p_diff.add_argument("target", help="目标主题 ID 或路径")
    p_diff.add_argument("--page", default=None, help="页面作用域 ID")
    p_diff.add_argument("--screen", choices=sorted(SCREEN_PRESETS.keys()), default="round_466")
    p_diff.add_argument("--light", action="store_true")
    p_diff.add_argument("--json", action="store_true", dest="as_json")

    p_prev = tsub.add_parser("preview", help="生成离线单文件 HTML 手表多屏预览与审计报告")
    p_prev.add_argument("target", help="源码目录或 .rebtheme 文件路径")
    p_prev.add_argument("out_html", help="输出 HTML 文件路径")
    p_prev.add_argument("--page", default=None)
    p_prev.add_argument("--state", choices=tuple(STATES), default="normal", help="本地合成状态")
    p_prev.add_argument("--screen", choices=tuple(VIEWPORTS), help="只预览此视口；默认沿用多屏对照")
    p_prev.add_argument("--host-inventory", type=Path, help="本地目标宿主导出的 host-inventory.json")
    p_prev.add_argument("--json", action="store_true", dest="as_json")

    p_studio = tsub.add_parser("studio", help="启动本地交互式手表可视化预览与调试工作台")
    p_studio.add_argument("target", help="源码目录或 .rebtheme 文件路径")
    p_studio.add_argument("--host", default="127.0.0.1", help="只允许本机回环地址")
    p_studio.add_argument("--host-inventory", type=Path, help="本地目标宿主的公开清单")
    p_studio.add_argument("--port", type=int, default=4173)
    p_studio.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")

    p_push = tsub.add_parser("push", help="通过 ADB 推送 .rebtheme 到手表/模拟器（传入目录会自动先编译）")
    p_push.add_argument("target", help="主题源码目录或 .rebtheme 文件")
    p_push.add_argument("--serial", default=None, help="ADB 设备序列号")
    p_push.add_argument("--flavor", choices=("standard", "coexist"), default="standard")
    p_push.add_argument("--remote-dir", default=DEFAULT_REMOTE_DIR)
    p_push.add_argument("--no-open-manager", action="store_true")
    p_push.add_argument("--adb", default=None)
    p_push.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.group == "contracts":
        if args.author_inventory:
            print(json.dumps(load_inventory(), ensure_ascii=False, indent=2))
            return 0
        snap = {"ok": True, **export_contracts_snapshot()}
        if args.as_json:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
        else:
            print(f"Schema v{snap['schemaVersion']} ({snap['hostProtocolBranch']})")
            print(f"已登记页面 ({len(snap['pages'])}): {', '.join(snap['pages'].keys())}")
            print(f"已登记组件 ({len(snap['components'])}): {', '.join(snap['components'].keys())}")
            print(f"宿主能力 ({len(snap['capabilities'])}): {', '.join(snap['capabilities'])}")
            print(f"实时 bindTarget ({len(snap['settingBindTargets'])}): {', '.join(snap['settingBindTargets'])}")
        return 0

    if args.group == "plugin":
        if args.plugin_cmd == "list":
            kinds = list_plugin_kinds()
            if args.as_json:
                print(json.dumps({"ok": True, "plugins": kinds}, ensure_ascii=False, indent=2))
            else:
                for p in kinds:
                    print(f"- [{p['status']}] {p['kind']} ({p['display_name']}): {p['summary']}")
            return 0

    if args.group == "adb":
        if args.adb_cmd == "devices":
            return _emit(list_devices(args.adb), args.as_json)

    if args.group == "theme":
        cmd = args.theme_cmd
        if cmd == "init":
            res = init_theme_project(
                target_dir=args.dir,
                theme_id=args.theme_id,
                name=args.name,
                author=args.author,
                template=args.template,
                page_id=args.page_id,
                agent_ready=not args.no_agent_ready,
                force=args.force,
            )
            return _emit(res, args.as_json)

        if cmd == "validate":
            rep, _ = load_theme_source(args.target)
            return _emit(rep.to_dict(), args.as_json)

        if cmd == "build":
            return _emit(build_rebtheme(args.src_dir, args.out_file), args.as_json)

        if cmd == "unpack":
            return _emit(unpack_rebtheme(args.package, args.out_dir), args.as_json)

        if cmd == "inspect":
            res = inspect_theme(
                args.target,
                page_id=args.page,
                screen_preset=args.screen,
                is_light_mode=args.light,
            )
            if args.as_json:
                return _emit(res, True)
            if not res.get("ok"):
                return _emit(res, False)
            r = res["resolved"]
            print(f"主题: {r['themeId']} | 作用域: {r['scope']} | 模式: {'亮色' if r['isLightMode'] else '暗色'}")
            for grp in ("colors", "shapes", "typography", "effects", "components"):
                print(f"  [{grp}]")
                for k, tv in r[grp].items():
                    print(f"    {k} = {tv['value']}  <- {tv['winner']['layer']} ({tv['winner']['sourceId']})")
            return 0

        if cmd == "diff":
            res = diff_themes(
                args.base,
                args.target,
                page_id=args.page,
                screen_preset=args.screen,
                is_light_mode=args.light,
            )
            return _emit(res, args.as_json)

        if cmd == "preview":
            res = generate_preview_html(args.target, args.out_html, page_id=args.page, state=args.state,
                                        screen=args.screen, host_inventory=args.host_inventory)
            return _emit(res, args.as_json)

        if cmd == "studio":
            try:
                run_studio_server(args.target, host=args.host, port=args.port, open_browser=not args.no_open,
                                  host_inventory=args.host_inventory)
            except (OSError, ValueError) as exc:
                return _emit({"ok": False, "errors": [str(exc)]}, False)
            return 0

        if cmd == "push":
            p = Path(args.target)
            if p.is_dir():
                with tempfile.TemporaryDirectory() as tmp:
                    out_pkg = Path(tmp) / f"{p.name}.rebtheme"
                    built = build_rebtheme(p, out_pkg)
                    if not built["ok"]:
                        return _emit(built, args.as_json)
                    res = push_rebtheme(
                        out_pkg,
                        serial=args.serial,
                        remote_dir=args.remote_dir,
                        flavor=args.flavor,
                        open_manager=not args.no_open_manager,
                        adb_bin=args.adb,
                    )
                    return _emit(res, args.as_json)
            res = push_rebtheme(
                p,
                serial=args.serial,
                remote_dir=args.remote_dir,
                flavor=args.flavor,
                open_manager=not args.no_open_manager,
                adb_bin=args.adb,
            )
            return _emit(res, args.as_json)

    return 2


if __name__ == "__main__":
    sys.exit(main())
