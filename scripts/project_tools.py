#!/usr/bin/env python3
"""ACG 知识手册库 —— 项目级统一 CLI 工具（纯净源码 + `_site/` 构建流水线版）。

架构边界：
  - `doc/<handbook>/` 源码保持 100% 独立自包含（可单独拷贝离线打开，保留各手册主题回顶按钮，不混入站点壳标签）
  - `_data/handbooks.json`（受 `handbooks.schema.json` 约束）为站点注册表唯一真源
  - `sync` 幂等刷新源码 `?v=` 缓存指纹并生成根 `index.html` 与 `_data/project-metrics.json`
  - `build` 将可发布文件干净组装到 `_site/`（过滤隐藏基线与开发文档，写入 `.nojekyll`，并仅向 `_site/doc/` 注入 `#home-button`）
  - `verify` 一次性执行全站一致性校验（无需任何 `--skip-buttons` 或源码改写开关）
  - `cdn` 管理外部公共 CDN（ECharts / Mermaid / SVG.js）精确三位版本锁与大版本策略
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from project_tools_lib.buttons import (
    SITE_OUT_DEFAULT,
    check_source_clean_and_contract,
    cmd_build_site,
    sync_cache_fingerprints,
)
from project_tools_lib.cdn_versions import cmd_check_cdn, cmd_policy_cdn, cmd_sync_cdn
from project_tools_lib.checks import cmd_check_links, cmd_validate
from project_tools_lib.homepage import cmd_generate


def cmd_sync() -> int:
    print("[1/2] Sync handbook asset cache fingerprints (?v=<md5>)")
    refreshed = sync_cache_fingerprints()
    print(f"Cache fingerprints checked ({refreshed} pages updated).")
    print("[2/2] Generate homepage & project metrics")
    return cmd_generate()


def cmd_verify() -> int:
    steps = [
        ("Validate registry & JSON Schema", lambda: cmd_validate(check_copy=True)),
        ("Sync homepage & project metrics", cmd_generate),
        ("Check local Markdown & HTML links", cmd_check_links),
        ("Check home-button contract & clean source", check_source_clean_and_contract),
        ("Check local CDN version pins", lambda: cmd_check_cdn(offline=True)),
    ]
    for idx, (label, fn) in enumerate(steps, 1):
        print(f"[{idx}/{len(steps)}] {label}")
        if (rc := fn()) != 0:
            print(f"\n✗ 验证未通过（停在步骤 {idx}: {label}）")
            return rc
    print("\n✓ 项目级校验全部通过")
    return 0


def cmd_build(out_dir: str | None = None) -> int:
    if (rc := cmd_sync()) != 0:
        return rc
    target = Path(out_dir) if out_dir else SITE_OUT_DEFAULT
    return cmd_build_site(target)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="ACG 知识手册库项目级 CLI")
    sub = p.add_subparsers(dest="command")

    sub.add_parser("sync", help="刷新源码 ?v= 缓存指纹并重新生成根 index.html 与统计数据")
    sub.add_parser("verify", help="执行项目级完整校验（默认命令）")

    bp = sub.add_parser("build", help="构建干净的发布产物目录 _site/（含 .nojekyll 与返回首页按钮注入）")
    bp.add_argument("--out", default=None, help="自定义输出目录（默认 _site）")

    sub.add_parser("validate", help="仅校验手册注册表 Schema 与卡片文案")
    sub.add_parser("generate", help="仅重新生成 index.html 与 project-metrics.json")
    sub.add_parser("check-links", help="仅检查仓库内 Markdown 与 HTML 本地链接")

    cp = sub.add_parser("cdn", help="外部 JS 库（ECharts / Mermaid / SVG.js）版本管理")
    csub = cp.add_subparsers(dest="cdn_cmd")

    c_chk = csub.add_parser("check", help="对照策略与 npm 最新稳定版检查版本")
    c_chk.add_argument("--lib", help="仅检查指定库（echarts / mermaid / svg.js）")
    c_chk.add_argument("--offline", action="store_true", help="仅检查本地锁版与一致性，不请求 npm")
    c_chk.add_argument("--exclude-scaffold", action="store_true", help="排除 agent-kit 起步骨架")

    c_sync = csub.add_parser("sync", help="按策略同步三位具体稳定版本号")
    c_sync.add_argument("--lib", help="仅同步指定库")
    c_sync.add_argument("--constraint", help="单次临时覆盖版本约束（如 <12 或 11.x）")
    c_sync.add_argument("--dry-run", action="store_true", help="仅预览变更，不写盘")
    c_sync.add_argument("--exclude-scaffold", action="store_true", help="排除 agent-kit 起步骨架")

    c_pol = csub.add_parser("policy", help="查看或修改 _data/cdn-policy.json 大版本策略")
    c_pol.add_argument("lib", nargs="?", help="库名（留空则打印全部策略）")
    c_pol.add_argument("constraint", nargs="?", help="新约束（latest / 11.x / <12 / <=11）")
    c_pol.add_argument("--reason", default="", help="策略原因备注")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or "verify"

    if cmd == "sync":
        return cmd_sync()
    if cmd == "verify":
        return cmd_verify()
    if cmd == "build":
        return cmd_build(args.out)
    if cmd == "validate":
        return cmd_validate(check_copy=True)
    if cmd == "generate":
        return cmd_generate()
    if cmd == "check-links":
        return cmd_check_links()
    if cmd == "cdn":
        sub_cmd = args.cdn_cmd or "check"
        if sub_cmd == "check":
            return cmd_check_cdn(
                lib_filter=args.lib,
                offline=args.offline,
                include_scaffold=not args.exclude_scaffold,
            )
        if sub_cmd == "sync":
            return cmd_sync_cdn(
                lib_filter=args.lib,
                constraint_override=args.constraint,
                dry_run=args.dry_run,
                include_scaffold=not args.exclude_scaffold,
            )
        if sub_cmd == "policy":
            return cmd_policy_cdn(args.lib, args.constraint, args.reason)

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
