from __future__ import annotations
import argparse
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from project_tools_lib.buttons import (
    cmd_check_home_buttons,
    cmd_inject_home_buttons,
    cmd_strip_home_buttons,
    format_home_button_status,
    inspect_home_buttons,
)
from project_tools_lib.cdn_versions import (
    cmd_check_cdn_versions,
    cmd_fix_cdn_references,
    cmd_set_cdn_policy,
    cmd_show_cdn_policy,
    cmd_update_cdn_versions,
    format_cdn_status_brief,
    run_cdn_menu,
)
from project_tools_lib.checks import cmd_check_links, cmd_validate, print_metrics_summary
from project_tools_lib.common import HANDBOOKS_PATH, ask_yes_no, pause_before_menu
from project_tools_lib.homepage import build_runtime_data, cmd_generate
from project_tools_lib.registry import (
    add_handbook_interactive,
    edit_handbook_interactive,
    find_unregistered_folders,
    load_registry,
    print_registry,
    remove_handbook_interactive,
)


def cmd_verify(*, skip_buttons: bool = False, verbose_buttons: bool = False) -> int:
    total_steps = 3 if skip_buttons else 4
    title = "Project verification pipeline (source-state)" if skip_buttons else "Project verification pipeline"
    print(title)
    print("=" * len(title))
    print(f"\n[1/{total_steps}] Validate handbook registry")
    result = cmd_validate()
    if result != 0:
        print("\n验证中止：手册注册表校验失败。")
        return result
    print(f"\n[2/{total_steps}] Generate homepage")
    result = cmd_generate()
    if result != 0:
        print("\n验证中止：首页生成失败。")
        return result
    print_metrics_summary()
    print(f"\n[3/{total_steps}] Check project links")
    result = cmd_check_links()
    if result != 0:
        print("\n验证中止：基础链接检查失败。")
        return result
    if skip_buttons:
        print("\n（已跳过返回首页按钮检查；如需模拟 CI 完整校验，请先执行 inject-home-buttons 再运行 verify）")
        print("\n结果：源码态常规校验全部通过")
        return 0
    print(f"\n[4/{total_steps}] Check home button state")
    result = cmd_check_home_buttons(verbose=verbose_buttons)
    if result != 0:
        print("\n验证中止：返回首页按钮状态检查失败。")
        return result
    print("\n结果：项目级校验全部通过")
    return 0


def _read_registry_snapshot() -> bytes | None:
    try:
        return HANDBOOKS_PATH.read_bytes()
    except OSError:
        return None


def print_menu_status() -> None:
    try:
        _, _, _, _, metrics = build_runtime_data()
        print(
            f"手册：{metrics['totalHandbooks']} 部"
            f"（{metrics['totalPages']} 页，内容 {metrics['totalContentLikePages']} / 辅助 {metrics['totalSupportPages']}）"
            f" · 领域：{metrics['totalDomains']} 个"
            f" · 待归类/兜底：{metrics['uncategorizedHandbooks']}/{metrics['fallbackMediumHandbooks']}"
        )
    except Exception as exc:
        print(f"手册状态读取失败：{exc}")

    try:
        btn_text = format_home_button_status()
    except Exception as exc:
        btn_text = f"读取失败（{exc}）"

    try:
        cdn_text = format_cdn_status_brief()
    except Exception as exc:
        cdn_text = f"读取失败（{exc}）"

    print(f"按钮：{btn_text} · CDN：{cdn_text}")

    try:
        unregistered = find_unregistered_folders()
        if unregistered:
            joined = ", ".join(unregistered)
            print(f"提醒：doc/ 下有未登记目录：{joined}")
    except Exception:
        pass


def workflow_source_verify() -> int:
    print("\n执行快捷操作：源码态常规校验（validate → generate → check-links，不改写手册 HTML）")
    return cmd_verify(skip_buttons=True)


def workflow_sync_and_verify() -> int:
    print("\n执行快捷操作：同步返回按钮 → 完整总校验（inject → verify）")
    result = cmd_inject_home_buttons()
    if result != 0:
        return result
    return cmd_verify()


def show_help_panel() -> int:
    print("\n帮助 / 示例速查")
    print("=" * 18)
    print("可选领域：formal=形式科学, natural=自然科学, social=社会科学, humanities=人文学科和艺术, applied=应用科学与职业, other=其他")
    print("可选媒介：novel=小说, manga=漫画, anime=动画, game=游戏")
    print("")
    print("最小手册登记示例：")
    print('{')
    print('  "folder": "new-work-folder",')
    print('  "title": "新作品名"')
    print('}')
    print("")
    print("推荐增强示例：")
    print('{')
    print('  "folder": "new-work-folder",')
    print('  "title": "新作品名",')
    print('  "subtitle": "知识手册",')
    print('  "domains": ["natural", "applied"],')
    print('  "medium": ["novel", "manga", "anime"],')
    print('  "tags": ["示例标签 A", "示例标签 B"]')
    print('}')
    print("")
    print("常用工作流：")
    print("  A. 本地日常源码态校验（不改写 doc/ 下手册 HTML）：")
    print("     python scripts/project_tools.py verify --skip-buttons")
    print("  B. 部署前完整模拟（注入返回按钮 + 完整总校验）：")
    print("     python scripts/project_tools.py inject-home-buttons")
    print("     python scripts/project_tools.py verify")
    print("  C. 查看返回按钮逐页明细 / 恢复源码未注入状态：")
    print("     python scripts/project_tools.py check-home-buttons --verbose")
    print("     python scripts/project_tools.py strip-home-buttons")
    print("")
    print("CDN 库管理（策略文件：_data/cdn-policy.json）：")
    print("  打开 CDN 管理交互子菜单：")
    print("    python scripts/project_tools.py manage-cdn")
    print("  检查当前版本与策略目标对比（可加 --lib / --probe / --strict）：")
    print("    python scripts/project_tools.py manage-cdn check")
    print("  按策略同步引用（先预览再执行；支持 --lib / --constraint / --no-probe）：")
    print("    python scripts/project_tools.py manage-cdn sync --dry-run")
    print("    python scripts/project_tools.py manage-cdn sync")
    print("  查看或修改单库大版本策略（支持 latest / 11 / <12 / <=11）：")
    print("    python scripts/project_tools.py manage-cdn policy")
    print('    python scripts/project_tools.py manage-cdn policy set mermaid "<12" --reason "保持 11.x 视觉"')
    print("  仅修复跨源版本不一致与 404 死链（不升降级）：")
    print("    python scripts/project_tools.py manage-cdn fix --dry-run")
    print("  （兼容旧命令：check-cdn-versions / update-cdn-versions 同样支持上述筛选参数）")
    return 0


def _prompt_after_registry_change(action: str) -> None:
    """仅在 _data/handbooks.json 确实发生写入变更后，按当前按钮注入态给出贴合的后续建议。"""
    try:
        btn_state = inspect_home_buttons()["state"]
    except Exception:
        btn_state = "uninjected"

    if btn_state == "uninjected":
        if ask_yes_no("登记已更新，是否立即执行源码态常规校验（validate → generate → check-links）？", default=True):
            cmd_verify(skip_buttons=True)
        return

    if action == "remove":
        if ask_yes_no("登记已删除，是否立即执行完整总校验（verify）？", default=True):
            cmd_verify()
    else:
        if ask_yes_no("登记已更新，是否立即同步返回按钮并执行完整总校验（inject → verify）？", default=True):
            workflow_sync_and_verify()


def run_registry_menu() -> int:
    """手册登记管理子菜单。"""
    while True:
        print("\n手册登记管理")
        print("=" * 16)
        try:
            entries = load_registry()
            _, _, _, _, metrics = build_runtime_data()
            print(
                f"当前已登记：{len(entries)} 部"
                f" · 待归类：{metrics['uncategorizedHandbooks']}"
                f" · 兜底媒介：{metrics['fallbackMediumHandbooks']}"
            )
            unregistered = find_unregistered_folders(entries)
            if unregistered:
                joined = ", ".join(unregistered)
                print(f"提醒：doc/ 下尚未登记的目录：{joined}")
        except Exception as exc:
            print(f"登记摘要读取失败：{exc}")

        print("\n1. 列出已登记手册")
        print("2. 新增手册登记")
        print("3. 编辑手册登记")
        print("4. 删除手册登记")
        print("5. 校验手册注册表（validate）")
        print("0. 返回主菜单")

        try:
            choice = input("请选择操作编号: ").strip()
        except EOFError:
            return 0
        if choice == "":
            continue
        if choice == "0":
            return 0
        if choice == "1":
            print_registry()
            pause_before_menu()
        elif choice in {"2", "3", "4"}:
            action_map = {
                "2": ("add", add_handbook_interactive),
                "3": ("edit", edit_handbook_interactive),
                "4": ("remove", remove_handbook_interactive),
            }
            action_kind, func = action_map[choice]
            before = _read_registry_snapshot()
            result = func()
            after = _read_registry_snapshot()
            if result not in (None, 0):
                print(f"操作结束，返回码：{result}")
            elif before != after:
                _prompt_after_registry_change(action_kind)
            pause_before_menu()
        elif choice == "5":
            result = cmd_validate()
            if result not in (None, 0):
                print(f"操作结束，返回码：{result}")
            pause_before_menu()
        else:
            print("无效编号，请重试。")
            pause_before_menu()


def run_verify_menu() -> int:
    """校验与构建子菜单。"""
    while True:
        print("\n校验与构建")
        print("=" * 16)
        btn_report = None
        try:
            btn_report = inspect_home_buttons()
            print(f"当前返回按钮：{format_home_button_status(btn_report)}")
        except Exception as exc:
            print(f"按钮状态读取失败：{exc}")

        print("\n1. 源码态常规校验（validate → generate → check-links）")
        print("2. 完整总校验（verify，含返回按钮检查）")
        print("3. 仅生成首页与统计摘要（generate）")
        print("4. 仅校验手册注册表（validate）")
        print("5. 仅检查项目本地链接（check-links）")
        print("0. 返回主菜单")

        try:
            choice = input("请选择操作编号: ").strip()
        except EOFError:
            return 0
        if choice == "":
            continue
        if choice == "0":
            return 0
        if choice == "1":
            result = cmd_verify(skip_buttons=True)
        elif choice == "2":
            if btn_report and btn_report["state"] == "uninjected":
                total = btn_report["summary"]["files"]
                print(f"\n提示：当前 doc/ 处于未注入返回按钮状态（0/{total}），步骤 [4/4] 预计会报告未注入。")
            result = cmd_verify()
        elif choice == "3":
            result = cmd_generate()
        elif choice == "4":
            result = cmd_validate()
        elif choice == "5":
            result = cmd_check_links()
        else:
            print("无效编号，请重试。")
            pause_before_menu()
            continue

        if result not in (None, 0):
            print(f"操作结束，返回码：{result}")
        pause_before_menu()


def run_buttons_menu() -> int:
    """返回首页按钮管理子菜单。"""
    while True:
        print("\n返回首页按钮")
        print("=" * 16)
        btn_report = None
        try:
            btn_report = inspect_home_buttons()
            print(f"当前状态：{format_home_button_status(btn_report)}")
            print("说明：仓库源码默认保持未注入，CI 部署前会自动执行 inject-home-buttons。")
        except Exception as exc:
            print(f"状态读取失败：{exc}")

        print("\n1. 查看按钮状态（按手册汇总 / 少量异常直接展开）")
        print("2. 查看逐页明细（check-home-buttons --verbose）")
        print("3. 注入 / 规范化返回按钮（inject-home-buttons）")
        print("4. 移除返回按钮（strip-home-buttons，会改写 doc/ 下 HTML）")
        print("0. 返回主菜单")

        try:
            choice = input("请选择操作编号: ").strip()
        except EOFError:
            return 0
        if choice == "":
            continue
        if choice == "0":
            return 0
        if choice == "1":
            cmd_check_home_buttons(verbose=False)
            pause_before_menu()
        elif choice == "2":
            cmd_check_home_buttons(verbose=True)
            pause_before_menu()
        elif choice == "3":
            if btn_report and btn_report["state"] == "ok":
                total = btn_report["summary"]["files"]
                print(f"\n当前全部 {total}/{total} 页已符合返回按钮标准。")
                if not ask_yes_no("是否仍执行一次规范化重写？", default=False):
                    pause_before_menu()
                    continue
            result = cmd_inject_home_buttons()
            if result == 0:
                if ask_yes_no("按钮已同步，是否立即执行完整总校验（verify）？", default=False):
                    cmd_verify()
            else:
                print(f"操作结束，返回码：{result}")
            pause_before_menu()
        elif choice == "4":
            if btn_report and btn_report["state"] == "uninjected":
                total = btn_report["summary"]["files"]
                print(f"\n当前全部 {total}/{total} 页均未注入返回按钮，无需移除。")
                pause_before_menu()
                continue
            if btn_report:
                has_any = btn_report["summary"]["has_any_tag"]
                total = btn_report["summary"]["files"]
                confirm_msg = f"将改写 doc/ 下含返回按钮的 HTML 页面（当前 {has_any}/{total} 页），确认移除吗？"
            else:
                confirm_msg = "将扫描并改写 doc/ 下含返回按钮的 HTML 页面，确认移除吗？"
            if ask_yes_no(confirm_msg, default=False):
                result = cmd_strip_home_buttons()
                if result not in (None, 0):
                    print(f"操作结束，返回码：{result}")
            else:
                print("已取消。")
            pause_before_menu()
        else:
            print("无效编号，请重试。")
            pause_before_menu()


def print_full_menu(actions, quick_keys, group_keys, misc_keys) -> None:
    print("\n项目工具菜单")
    print("=" * 16)
    print_menu_status()
    print("\n常用快捷操作")
    print("-" * 12)
    for key in quick_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n分类管理")
    print("-" * 12)
    for key in group_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n其它")
    print("-" * 12)
    for key in misc_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n提示：本地日常推荐 1（不改写手册 HTML）；部署前完整模拟选 2；回车可刷新菜单。")


def run_menu() -> int:
    submenu_keys = {"3", "4", "5", "6"}
    actions = {
        "1": ("源码态常规校验（validate → generate → check-links，不改写手册 HTML）", workflow_source_verify),
        "2": ("同步返回按钮并总校验（inject → verify，模拟 CI 部署前完整流程）", workflow_sync_and_verify),
        "3": ("手册登记管理（列出 / 新增 / 编辑 / 删除）", run_registry_menu),
        "4": ("CDN 库管理（检查 / 同步 / 大版本策略 / 死链修复）", run_cdn_menu),
        "5": ("校验与构建（分步执行 validate / generate / check-links / verify）", run_verify_menu),
        "6": ("返回首页按钮（状态 / 注入 / 移除）", run_buttons_menu),
        "7": ("帮助 / 示例速查", show_help_panel),
        "0": ("退出", None),
    }
    quick_keys = ["1", "2"]
    group_keys = ["3", "4", "5", "6"]
    misc_keys = ["7", "0"]

    while True:
        print_full_menu(actions, quick_keys, group_keys, misc_keys)
        try:
            choice = input("请选择操作编号: ").strip()
        except EOFError:
            print("\n已退出。")
            return 0
        if choice == "":
            continue
        if choice == "0":
            print("已退出。")
            return 0
        action = actions.get(choice)
        if not action:
            print("无效编号，请重试。")
            pause_before_menu()
            continue
        action_label, func = action
        if func is None:
            return 0
        result = func()
        if choice in submenu_keys:
            continue
        if result not in (None, 0):
            print(f"操作结束，返回码：{result}")
            pause_before_menu(f"\u201c{action_label}\u201d已结束；按回车返回菜单...")
            continue
        pause_before_menu(f"\u201c{action_label}\u201d已完成；按回车返回菜单...")


def _add_cdn_check_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--lib",
        action="append",
        dest="libs",
        help="only check specified library (repeatable or comma-separated, e.g. mermaid,echarts)",
    )
    parser.add_argument("--probe", action="store_true", help="probe each CDN URL with Range GET")
    parser.add_argument("--strict", action="store_true", help="exit with code 2 on inconsistency/unpinned/dead URLs")
    parser.add_argument("--constraint", default=None, help="temporary major constraint override (requires single --lib)")
    parser.add_argument("--ignore-policy", action="store_true", help="compare against npm latest instead of _data/cdn-policy.json")
    parser.add_argument("--exclude-scaffold", action="store_true", help="exclude agent-kit scaffold files from scanning")


def _add_cdn_sync_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--lib",
        action="append",
        dest="libs",
        help="only sync specified library (repeatable or comma-separated, e.g. mermaid)",
    )
    parser.add_argument("--constraint", default=None, help="temporary major constraint override, e.g. '<12' or '11' (requires single --lib)")
    parser.add_argument("--ignore-policy", action="store_true", help="sync to npm latest instead of _data/cdn-policy.json")
    parser.add_argument("--dry-run", action="store_true", help="preview changes without writing files")
    parser.add_argument("--no-probe", action="store_true", help="skip Range GET reachability probe before replacing")
    parser.add_argument(
        "--on-missing",
        choices=("swap", "skip", "abort"),
        default="swap",
        help="action when target version is missing on original CDN source (default: swap)",
    )
    parser.add_argument("--no-fix-dead", action="store_true", help="do not auto-swap existing 404 dead URLs")
    parser.add_argument("--exclude-scaffold", action="store_true", help="exclude agent-kit scaffold files")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Project-level tools for the handbook repository")
    subparsers = parser.add_subparsers(dest="command")
    verify_parser = subparsers.add_parser(
        "verify",
        help="run validate + generate + check-links + check-home-buttons (use --skip-buttons for source-state check)",
    )
    verify_parser.add_argument(
        "--skip-buttons",
        action="store_true",
        help="skip check-home-buttons (for uninjected local source tree)",
    )
    verify_parser.add_argument(
        "--verbose",
        action="store_true",
        help="show per-file home button issues instead of per-handbook summary",
    )
    subparsers.add_parser("generate", help="generate homepage and metrics")
    subparsers.add_parser("validate", help="validate handbook registry")
    subparsers.add_parser("check-links", help="check project local links")
    subparsers.add_parser("inject-home-buttons", help="inject shared home buttons into doc HTML pages")
    subparsers.add_parser("strip-home-buttons", help="remove shared home button tags from doc HTML pages")
    check_buttons_parser = subparsers.add_parser(
        "check-home-buttons",
        help="check whether handbook pages contain the expected home button tags",
    )
    check_buttons_parser.add_argument(
        "--verbose",
        action="store_true",
        help="show per-file issues instead of grouping by handbook",
    )

    manage_cdn = subparsers.add_parser(
        "manage-cdn",
        help="manage CDN libraries (interactive menu, check, sync, fix, major-version policy)",
    )
    cdn_sub = manage_cdn.add_subparsers(dest="cdn_action")
    cdn_check = cdn_sub.add_parser("check", aliases=["status"], help="check CDN versions against policy and npm")
    _add_cdn_check_args(cdn_check)
    cdn_sync = cdn_sub.add_parser("sync", help="sync CDN references to policy target or override constraint")
    _add_cdn_sync_args(cdn_sync)
    cdn_fix = cdn_sub.add_parser("fix", help="fix inconsistent versions and 404 dead links without bumping versions")
    cdn_fix.add_argument("--lib", action="append", dest="libs", help="only fix specified library")
    cdn_fix.add_argument("--dry-run", action="store_true", help="preview fixes without writing files")
    cdn_fix.add_argument("--no-probe", action="store_true", help="skip Range GET reachability probe")
    cdn_fix.add_argument("--on-missing", choices=("swap", "skip", "abort"), default="swap")
    cdn_fix.add_argument("--exclude-scaffold", action="store_true", help="exclude agent-kit scaffold files")
    cdn_policy = cdn_sub.add_parser("policy", help="view or update _data/cdn-policy.json major-version constraints")
    policy_sub = cdn_policy.add_subparsers(dest="policy_action")
    policy_list = policy_sub.add_parser("list", help="show current major-version policy (default)")
    policy_list.add_argument("--exclude-scaffold", action="store_true", help="exclude agent-kit scaffold files")
    policy_set = policy_sub.add_parser("set", help="set major-version constraint for one library")
    policy_set.add_argument("lib", help="library name (e.g. mermaid, echarts, svg.js)")
    policy_set.add_argument("constraint", help="major constraint: latest, 11, 11.x, <12, <=11")
    policy_set.add_argument("--reason", default=None, help="optional reason note stored in _data/cdn-policy.json")

    check_cdn = subparsers.add_parser(
        "check-cdn-versions",
        help="compatible alias of 'manage-cdn check'",
    )
    _add_cdn_check_args(check_cdn)
    update_cdn = subparsers.add_parser(
        "update-cdn-versions",
        help="compatible alias of 'manage-cdn sync'",
    )
    _add_cdn_sync_args(update_cdn)

    subparsers.add_parser("list-handbooks", help="list registered handbooks")
    subparsers.add_parser("add-handbook", help="interactive add handbook entry")
    subparsers.add_parser("edit-handbook", help="interactive edit handbook entry")
    subparsers.add_parser("remove-handbook", help="interactive remove handbook entry")
    subparsers.add_parser("menu", help="open interactive menu")
    return parser


def _dispatch_cdn_check(args: argparse.Namespace) -> int:
    return cmd_check_cdn_versions(
        probe=getattr(args, "probe", False),
        strict=getattr(args, "strict", False),
        libs=getattr(args, "libs", None),
        ignore_policy=getattr(args, "ignore_policy", False),
        constraint_override=getattr(args, "constraint", None),
        include_scaffold=not getattr(args, "exclude_scaffold", False),
    )


def _dispatch_cdn_sync(args: argparse.Namespace) -> int:
    return cmd_update_cdn_versions(
        dry_run=getattr(args, "dry_run", False),
        probe=not getattr(args, "no_probe", False),
        on_missing=getattr(args, "on_missing", "swap"),
        fix_dead=not getattr(args, "no_fix_dead", False),
        libs=getattr(args, "libs", None),
        constraint_override=getattr(args, "constraint", None),
        ignore_policy=getattr(args, "ignore_policy", False),
        include_scaffold=not getattr(args, "exclude_scaffold", False),
    )


def _dispatch_manage_cdn(args: argparse.Namespace) -> int:
    action = getattr(args, "cdn_action", None)
    if action is None:
        if sys.stdin.isatty() and sys.stdout.isatty():
            return run_cdn_menu()
        print("未检测到交互式终端，已执行默认版本检查（可用 `manage-cdn --help` 查看子命令）。\n")
        return cmd_check_cdn_versions()
    if action in ("check", "status"):
        return _dispatch_cdn_check(args)
    if action == "sync":
        return _dispatch_cdn_sync(args)
    if action == "fix":
        return cmd_fix_cdn_references(
            dry_run=getattr(args, "dry_run", False),
            probe=not getattr(args, "no_probe", False),
            on_missing=getattr(args, "on_missing", "swap"),
            libs=getattr(args, "libs", None),
            include_scaffold=not getattr(args, "exclude_scaffold", False),
        )
    if action == "policy":
        p_action = getattr(args, "policy_action", None)
        if p_action in (None, "list"):
            return cmd_show_cdn_policy(
                include_scaffold=not getattr(args, "exclude_scaffold", False)
            )
        if p_action == "set":
            return cmd_set_cdn_policy(
                lib=args.lib,
                constraint=args.constraint,
                reason=args.reason,
            )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command
    if command is None:
        if sys.stdin.isatty() and sys.stdout.isatty():
            return run_menu()
        print("未检测到交互式终端，已切换到默认校验模式。")
        print("如果你希望使用交互式菜单，请在终端中显式运行：python scripts/project_tools.py menu")
        result = cmd_verify()
        try:
            input("\n按回车退出...")
        except EOFError:
            pass
        return result
    if command == "verify":
        return cmd_verify(
            skip_buttons=getattr(args, "skip_buttons", False),
            verbose_buttons=getattr(args, "verbose", False),
        )
    if command == "generate":
        return cmd_generate()
    if command == "validate":
        return cmd_validate()
    if command == "check-links":
        return cmd_check_links()
    if command == "inject-home-buttons":
        return cmd_inject_home_buttons()
    if command == "strip-home-buttons":
        return cmd_strip_home_buttons()
    if command == "check-home-buttons":
        return cmd_check_home_buttons(verbose=getattr(args, "verbose", False))
    if command == "manage-cdn":
        return _dispatch_manage_cdn(args)
    if command == "check-cdn-versions":
        return _dispatch_cdn_check(args)
    if command == "update-cdn-versions":
        return _dispatch_cdn_sync(args)
    if command == "list-handbooks":
        return print_registry()
    if command == "add-handbook":
        return add_handbook_interactive()
    if command == "edit-handbook":
        return edit_handbook_interactive()
    if command == "remove-handbook":
        return remove_handbook_interactive()
    if command == "menu":
        return run_menu()
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
