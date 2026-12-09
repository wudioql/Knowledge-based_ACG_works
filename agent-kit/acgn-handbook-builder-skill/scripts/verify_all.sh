#!/usr/bin/env bash
# ACGN 手册一键验证（Skill 自足版，零外层目录倒挂依赖）。
#
# 用法：
#   bash verify_all.sh <handbook-dir> [audits-dir] [corpus-dir]
#
# 三态口径（见 references/validation-playbook.md §1）：
#   PASS = 实际运行且通过
#   FAIL = 实际运行且未通过
#   SKIP = 未运行（依赖缺失 / 语料缺失）—— 绝不能写成 PASS
#
# 退出码：0 = 无 FAIL（可能有 SKIP）/ 1 = 有 FAIL / 2 = 参数错误

set -uo pipefail

if [ $# -lt 1 ]; then
  echo "用法：bash verify_all.sh <handbook-dir> [audits-dir] [corpus-dir]" >&2
  exit 2
fi

DIR="$(cd "$1" 2>/dev/null && pwd)" || { echo "[错误] 目录不存在：$1" >&2; exit 2; }
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

default_audits_dir() {
  local target up d
  target="$(dirname "$1")"
  d="$target"
  for _ in 1 2 3 4 5 6 7 8; do
    if [ -f "$d/_data/handbooks.json" ]; then echo "$d/.agent-audits"; return; fi
    up="$(dirname "$d")"
    [ "$up" = "$d" ] && break
    d="$up"
  done
  echo "$target/audits"
}

find_corpus_dir() {
  local d up
  d="$(dirname "$1")"
  for _ in 1 2 3 4 5 6; do
    if [ "$(basename "$d")" = "doc" ] && [ -d "$d" ]; then echo "$d"; return; fi
    if [ -d "$d/doc" ]; then echo "$d/doc"; return; fi
    up="$(dirname "$d")"
    [ "$up" = "$d" ] && break
    d="$up"
  done
  echo ""
}

AUDITS="${2:-$(default_audits_dir "$DIR")}"
CORPUS="${3:-${HANDBOOK_CORPUS:-$(find_corpus_dir "$DIR")}}"
mkdir -p "$AUDITS"

PASS=0; FAIL=0; SKIP=0; ADVISORY=0
declare -a LINES

run_static() {
  local name="$1"; shift
  echo ""
  echo "▶ $name"
  if "$@"; then
    PASS=$((PASS+1)); LINES+=("PASS | $name")
  else
    local rc=$?
    if [ "$rc" -eq 2 ]; then
      SKIP=$((SKIP+1)); LINES+=("SKIP | $name | 未运行（参数或真源不可用，见上方输出）")
    else
      FAIL=$((FAIL+1)); LINES+=("FAIL | $name")
    fi
  fi
}

echo "======================================================================"
echo " ACGN 手册验证  $DIR"
echo " 报告目录：$AUDITS"
echo "======================================================================"

# ---------- 静态层：5 个计分脚本，仅依赖 Python 3 标准库 ----------
run_static "结构检查（页面/标题/id/可信度/CDN/指纹/正文纯净）" \
  python3 "$SCRIPT_DIR/check_structure.py" "$DIR" --json "$AUDITS/structure.json"

run_static "链接与锚点检查" \
  python3 "$SCRIPT_DIR/check_links.py" "$DIR" --json "$AUDITS/links.json"

run_static "索引覆盖率与承诺兑现" \
  python3 "$SCRIPT_DIR/check_index_coverage.py" "$DIR" --json "$AUDITS/index-coverage.json"

run_static "右下角保留区（悬浮元素 vs 站点返回主页按钮）" \
  python3 "$SCRIPT_DIR/check_float_zone.py" "$DIR" --json "$AUDITS/float-zone.json"

run_static "视觉身份来源（THEME-SOURCE 设计意图溯源）" \
  python3 "$SCRIPT_DIR/check_identity_source.py" "$DIR" --json "$AUDITS/identity-source.json"

# ---------- 运行时层：需要真实浏览器（Node + Playwright） ----------
if [ -n "$CORPUS" ] && command -v node >/dev/null 2>&1; then
  echo ""
  echo "▶ 版面整体重合度（提示项：首屏与页面结构轴 vs 兄弟手册）"
  ADVISORY=$((ADVISORY+1))
  OVERLAP_OUT=$(node "$SCRIPT_DIR/check_layout_overlap.mjs" "$CORPUS" --json "$AUDITS/layout-overlap.json" 2>&1)
  OVERLAP_RC=$?
  echo "$OVERLAP_OUT" | sed 's/^/  /'
  case $OVERLAP_RC in
    0) LINES+=("提示项 | 版面整体重合度 | 无过度重合") ;;
    1) LINES+=("提示项 | 版面整体重合度 | 存在高重合对（须在交付说明交代处理）") ;;
    *) SKIP=$((SKIP+1)); ADVISORY=$((ADVISORY-1)); LINES+=("SKIP | 版面整体重合度 | 退出码 $OVERLAP_RC") ;;
  esac
else
  SKIP=$((SKIP+1)); LINES+=("SKIP | 版面整体重合度 | 缺 node 或兄弟语料目录（非 PASS）")
fi

SIM_ARGS=()
[ -n "$CORPUS" ] && SIM_ARGS=(--corpus "$CORPUS")
echo ""
echo "▶ 跨本版式决策比对（12c：目录方位 / 显隐逻辑 / 大纲形态 vs 兄弟手册）"
if ! command -v node >/dev/null 2>&1; then
  SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对（12c） | 环境无 node")
else
  node "$SCRIPT_DIR/check_layout_similarity.mjs" "$DIR" \
    "${SIM_ARGS[@]+"${SIM_ARGS[@]}"}" --out "$AUDITS/layout-similarity.json"
  rc=$?
  case $rc in
    0) PASS=$((PASS+1)); LINES+=("PASS | 跨本版式决策比对（12c）") ;;
    1) FAIL=$((FAIL+1)); LINES+=("FAIL | 跨本版式决策比对（12c）") ;;
    2) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对（12c） | 无语料目录") ;;
    3) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对（12c） | playwright 未安装") ;;
    *) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对（12c） | 退出码 $rc") ;;
  esac
fi

echo ""
echo "▶ 真实浏览器审查（Tab/焦点/目录高亮/图表/溢出/降级/对比度/ARIA/测度/节奏/顶栏遮挡）"
if ! command -v node >/dev/null 2>&1; then
  SKIP=$((SKIP+1)); LINES+=("SKIP | 真实浏览器审查 | 环境无 node")
else
  node "$SCRIPT_DIR/browser_audit.mjs" "$DIR" --out "$AUDITS/browser-audit.json"
  rc=$?
  case $rc in
    0) PASS=$((PASS+1)); LINES+=("PASS | 真实浏览器审查") ;;
    1) FAIL=$((FAIL+1)); LINES+=("FAIL | 真实浏览器审查") ;;
    3) SKIP=$((SKIP+1)); LINES+=("SKIP | 真实浏览器审查 | playwright 未安装") ;;
    *) SKIP=$((SKIP+1)); LINES+=("SKIP | 真实浏览器审查 | 退出码 $rc") ;;
  esac
fi

# ---------- 汇总 ----------
echo ""
echo "======================================================================"
echo " 验证汇总"
echo "======================================================================"
for l in "${LINES[@]}"; do echo "  $l"; done
echo "----------------------------------------------------------------------"
TOTAL_RUN=$((PASS+FAIL))
if [ "$TOTAL_RUN" -gt 0 ]; then
  echo "  PASS $PASS · FAIL $FAIL · SKIP $SKIP · 提示项 $ADVISORY   （通过率 PASS/(PASS+FAIL) = $PASS/$TOTAL_RUN）"
else
  echo "  PASS $PASS · FAIL $FAIL · SKIP $SKIP · 提示项 $ADVISORY"
fi
if [ "$SKIP" -gt 0 ]; then
  echo "  ⚠ 有 $SKIP 项未运行，交付说明的「已知限制」必须逐项写明原因，不得记为 PASS。"
fi
echo "======================================================================"

[ "$FAIL" -gt 0 ] && exit 1
exit 0
