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
)
from project_tools_lib.cdn_versions import (
    cmd_check_cdn_versions,
    cmd_fix_cdn_references,
    cmd_set_cdn_policy,
    cmd_show_cdn_policy,
    cmd_update_cdn_versions,
    run_cdn_menu,
)
from project_tools_lib.checks import cmd_check_links, cmd_validate, print_metrics_summary
from project_tools_lib.homepage import build_runtime_data, cmd_generate
from project_tools_lib.registry import (
    add_handbook_interactive,
    edit_handbook_interactive,
    print_registry,
    remove_handbook_interactive,
)


def cmd_verify() -> int:
    print("Project verification pipeline")
    print("=" * 28)
    print("\n[1/4] Validate handbook registry")
    result = cmd_validate()
    if result != 0:
        print("\n验证中止：手册注册表校验失败。")
        return result
    print("\n[2/4] Generate homepage")
    result = cmd_generate()
    if result != 0:
        print("\n验证中止：首页生成失败。")
        return result
    print_metrics_summary()
    print("\n[3/4] Check project links")
    result = cmd_check_links()
    if result != 0:
        print("\n验证中止：基础链接检查失败。")
        return result
    print("\n[4/4] Check home button state")
    result = cmd_check_home_buttons()
    if result != 0:
        print("\n验证中止：返回首页按钮状态检查失败。")
        return result
    print("\n结果：项目级校验全部通过")
    return 0


def ask_yes_no(message: str, default: bool = False) -> bool:
    prompt = "[Y/n]" if default else "[y/N]"
    raw = input(f"{message} {prompt}: ").strip().lower()
    if raw == "":
        return default
    return raw in {"y", "yes"}


def pause_before_menu(message: str = "按回车返回菜单...") -> None:
    try:
        input(f"\n{message}")
    except EOFError:
        pass


def print_menu_status() -> None:
    try:
        _, _, _, _, metrics = build_runtime_data()
    except Exception as exc:
        print(f"当前状态摘要读取失败：{exc}")
        return
    print("当前项目状态")
    print("-" * 12)
    print(f"已登记手册：{metrics['totalHandbooks']}")
    print(f"页面总数：{metrics['totalPages']}")
    print(f"知识领域：{metrics['totalDomains']}")
    print(f"内容页 / 辅助页：{metrics['totalContentLikePages']} / {metrics['totalSupportPages']}")
    print(f"待归类手册：{metrics['uncategorizedHandbooks']}")
    print(f"兜底媒介手册：{metrics['fallbackMediumHandbooks']}")


def workflow_sync_and_verify() -> int:
    print("\n执行推荐工作流：同步返回按钮 → 项目级总校验")
    result = cmd_inject_home_buttons()
    if result != 0:
        return result
    return cmd_verify()


def workflow_strip_and_check() -> int:
    print("\n执行推荐工作流：移除返回按钮 → 检查当前未注入状态")
    result = cmd_strip_home_buttons()
    if result != 0:
        return result
    return cmd_check_home_buttons()


def workflow_refresh_homepage() -> int:
    print("\n执行推荐工作流：生成首页 → 检查链接")
    result = cmd_generate()
    if result != 0:
        return result
    return cmd_check_links()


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
    print("推荐工作流：")
    print("  A. 同步按钮并总校验：")
    print("     python scripts/project_tools.py inject-home-buttons")
    print("     python scripts/project_tools.py verify")
    print("  B. 查看未注入状态：")
    print("     python scripts/project_tools.py strip-home-buttons")
    print("     python scripts/project_tools.py check-home-buttons")
    print("  C. 只刷新首页与统计：")
    print("     python scripts/project_tools.py generate")
    print("     python scripts/project_tools.py check-links")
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


def print_full_menu(actions, workflow_keys, cdn_keys, registry_keys, core_keys, button_keys, misc_keys) -> None:
    print("\n项目工具菜单")
    print("=" * 16)
    print_menu_status()
    print("\n推荐工作流")
    print("-" * 12)
    for key in workflow_keys:
        print(f"{key}. {actions[key][0]}")
    print("\nCDN 库管理")
    print("-" * 12)
    for key in cdn_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n手册登记管理")
    print("-" * 12)
    for key in registry_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n核心操作")
    print("-" * 12)
    for key in core_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n返回首页按钮")
    print("-" * 12)
    for key in button_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n其它")
    print("-" * 12)
    for key in misc_keys:
        print(f"{key}. {actions[key][0]}")
    print("\n提示：最常用的是 1（同步按钮并总校验）；回车可重新显示菜单。")


def run_menu() -> int:
    actions = {
        "1": ("推荐工作流：同步按钮并总校验", workflow_sync_and_verify),
        "2": ("推荐工作流：首页与链接刷新", workflow_refresh_homepage),
        "3": ("推荐工作流：查看未注入状态", workflow_strip_and_check),
        "4": ("CDN 库管理（检查 / 同步 / 大版本策略 / 死链修复）", run_cdn_menu),
        "5": ("列出已登记手册", print_registry),
        "6": ("新增手册登记", add_handbook_interactive),
        "7": ("编辑手册登记", edit_handbook_interactive),
        "8": ("删除手册登记", remove_handbook_interactive),
        "9": ("项目级总校验（verify）", cmd_verify),
        "10": ("生成首页与统计摘要（generate）", cmd_generate),
        "11": ("校验手册注册表（validate）", cmd_validate),
        "12": ("检查项目本地链接（check-links）", cmd_check_links),
        "13": ("注入返回首页按钮（inject-home-buttons）", cmd_inject_home_buttons),
        "14": ("检查返回首页按钮状态（check-home-buttons）", cmd_check_home_buttons),
        "15": ("移除返回首页按钮（strip-home-buttons）", cmd_strip_home_buttons),
        "16": ("帮助 / 示例速查", show_help_panel),
        "0": ("退出", None),
    }
    workflow_keys = ["1", "2", "3"]
    cdn_keys = ["4"]
    registry_keys = ["5", "6", "7", "8"]
    core_keys = ["9", "10", "11", "12"]
    button_keys = ["13", "14", "15"]
    misc_keys = ["16", "0"]

    while True:
        print_full_menu(actions, workflow_keys, cdn_keys, registry_keys, core_keys, button_keys, misc_keys)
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
        if choice == "4":
            continue
        if result not in (None, 0):
            print(f"操作结束，返回码：{result}")
            pause_before_menu(f'\n\u201c{action_label}\u201d已结束；按回车返回菜单...')
            continue
        if choice in {"6", "7"}:
            if ask_yes_no("是否立即执行推荐流程（注入返回按钮 + 项目级总校验）？"):
                inject_result = cmd_inject_home_buttons()
                if inject_result == 0:
                    cmd_verify()
        elif choice == "8":
            if ask_yes_no("是否立即执行项目级总校验以确认删除后的状态？"):
                cmd_verify()
        elif choice == "13":
            if ask_yes_no("按钮已同步，是否立即执行项目级总校验？"):
                cmd_verify()
        elif choice == "15":
            if ask_yes_no("已移除按钮，是否立即执行按钮状态检查（通常会失败，用于确认当前是未注入状态）？"):
                cmd_check_home_buttons()
        pause_before_menu(f'\n\u201c{action_label}\u201d已完成；按回车返回菜单...')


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
    subparsers.add_parser("verify", help="run validate + generate + check-links + check-home-buttons")
    subparsers.add_parser("generate", help="generate homepage and metrics")
    subparsers.add_parser("validate", help="validate handbook registry")
    subparsers.add_parser("check-links", help="check project local links")
    subparsers.add_parser("inject-home-buttons", help="inject shared home buttons into doc HTML pages")
    subparsers.add_parser("strip-home-buttons", help="remove shared home button tags from doc HTML pages")
    subparsers.add_parser("check-home-buttons", help="check whether handbook pages contain the expected home button tags")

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
        return cmd_verify()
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
        return cmd_check_home_buttons()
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
