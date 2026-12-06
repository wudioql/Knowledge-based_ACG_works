#!/usr/bin/env bash
# ACGN 手册一键验证。
#
# 用法：
#   bash verify_all.sh <handbook-dir> [audits-dir] [corpus-dir]
#
# corpus-dir：兄弟手册所在目录（站点仓库的 doc/）。第 5 步「跨本版式决策比对」要拿
# 它当对照组：不给则脚本自行向上寻找，找不到就记 SKIP——没有语料时不得记 PASS。
# 第 5 步在渲染态判版式（需 node + playwright），因此它不在静态层：静态层四步永远跑得动。
# 也可用环境变量 HANDBOOK_CORPUS 传入。
#
# 三态口径（见 references/validation-playbook.md 第 1 节）：
#   PASS = 实际运行且通过
#   FAIL = 实际运行且未通过
#   SKIP = 未运行（依赖缺失/环境限制）—— 绝不能写成 PASS
#
# 退出码：0 = 无 FAIL（可能有 SKIP）/ 1 = 有 FAIL / 2 = 参数错误

set -uo pipefail

if [ $# -lt 1 ]; then
  echo "用法：bash verify_all.sh <handbook-dir> [audits-dir] [corpus-dir]" >&2
  exit 2
fi

DIR="$(cd "$1" 2>/dev/null && pwd)" || { echo "[错误] 目录不存在：$1" >&2; exit 2; }
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 报告目录：默认落在手册同级的 audits/；若上层是站点仓库（有 _data/handbooks.json），
# 就落到仓库根的 .agent-audits/——站点的项目校验会把 doc/ 下的每个子目录当成一本手册。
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
AUDITS="${2:-$(default_audits_dir "$DIR")}"
CORPUS="${3:-${HANDBOOK_CORPUS:-}}"
mkdir -p "$AUDITS"

PASS=0; FAIL=0; SKIP=0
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
      SKIP=$((SKIP+1)); LINES+=("SKIP | $name | 未运行（参数/语料不可用，原因见上方输出）")
    else
      FAIL=$((FAIL+1)); LINES+=("FAIL | $name")
    fi
  fi
}

echo "======================================================================"
echo " ACGN 手册验证  $DIR"
echo " 报告目录：$AUDITS"
echo "======================================================================"

# ---------- 静态层：5 个脚本，只依赖 Python 3 标准库，没有借口 SKIP ----------
run_static "结构检查（页面/标题/id/可信度/CDN/正文纯净）" \
  python3 "$SCRIPT_DIR/check_structure.py" "$DIR" --json "$AUDITS/structure.json"

run_static "链接与锚点检查" \
  python3 "$SCRIPT_DIR/check_links.py" "$DIR" --json "$AUDITS/links.json"

run_static "索引覆盖率与承诺兑现" \
  python3 "$SCRIPT_DIR/check_index_coverage.py" "$DIR" --json "$AUDITS/index-coverage.json"

run_static "右下角保留区（悬浮元素 vs CI 注入的返回主页按钮）" \
  python3 "$SCRIPT_DIR/check_float_zone.py" "$DIR" --json "$AUDITS/float-zone.json"

# 视觉身份（12d）：只读 CSS，不渲染，因此留在静态层——缺浏览器也必须跑得动。
# 12c 判「版式骨架像不像」，12d 判「视觉身份像不像」；两个都过，两本书并排才既不同构也不同脸。
run_static "视觉身份指纹（字号反差/接地/主色/圆角/字面/动效 vs 兄弟手册）" \
  python3 "$SCRIPT_DIR/check_visual_identity.py" "$DIR" \
  ${CORPUS:+--corpus "$CORPUS"} --json "$AUDITS/visual-identity.json"

# ---------- 静态层结束：以下是需要真实浏览器的两项 ----------
# ---------- 运行时层：必须真实浏览器 ----------
SIM_ARGS=()
[ -n "$CORPUS" ] && SIM_ARGS=(--corpus "$CORPUS")
echo ""
echo "▶ 跨本版式决策比对（渲染后的目录方位 / 显隐逻辑 / 大纲形态 vs 兄弟手册）"
if ! command -v node >/dev/null 2>&1; then
  SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对 | 环境无 node")
  echo "  ⚠ 环境无 node → 12c 记 SKIP（不是 PASS）"
else
  node "$SCRIPT_DIR/check_layout_similarity.mjs" "$DIR" \
    "${SIM_ARGS[@]+"${SIM_ARGS[@]}"}" --out "$AUDITS/layout-similarity.json"
  rc=$?
  case $rc in
    0) PASS=$((PASS+1)); LINES+=("PASS | 跨本版式决策比对（12c）") ;;
    1) FAIL=$((FAIL+1)); LINES+=("FAIL | 跨本版式决策比对（12c）") ;;
    2) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对 | 无语料目录")
       echo "  ⚠ 没有兄弟手册可比 → 记 SKIP（不是 PASS）；语料可用 --corpus 或 HANDBOOK_CORPUS 指定" ;;
    3) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对 | playwright 未安装")
       echo "  ⚠ 无浏览器无法渲染 → 记 SKIP；此项不能靠静态解析替代" ;;
    *) SKIP=$((SKIP+1)); LINES+=("SKIP | 跨本版式决策比对 | 退出码 $rc") ;;
  esac
fi

echo ""
echo "▶ 真实浏览器审查（Tab/焦点/目录高亮/图表/溢出/降级/对比度/ARIA/测度/区块节奏/顶栏遮挡）"
if ! command -v node >/dev/null 2>&1; then
  SKIP=$((SKIP+1))
  LINES+=("SKIP | 真实浏览器审查 | 环境无 node")
  echo "  ⚠ 环境无 node → 记 SKIP（不是 PASS）"
else
  node "$SCRIPT_DIR/browser_audit.mjs" "$DIR" --out "$AUDITS/browser-audit.json"
  rc=$?
  case $rc in
    0) PASS=$((PASS+1)); LINES+=("PASS | 真实浏览器审查") ;;
    1) FAIL=$((FAIL+1)); LINES+=("FAIL | 真实浏览器审查") ;;
    3) SKIP=$((SKIP+1)); LINES+=("SKIP | 真实浏览器审查 | playwright 未安装")
       echo "  ⚠ playwright 未安装 → 第 13-23 项记 SKIP（不是 PASS）"
       echo "    尝试：npm i -D playwright && npx playwright install chromium" ;;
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
  echo "  PASS $PASS · FAIL $FAIL · SKIP $SKIP   （通过率按 PASS/(PASS+FAIL) = $PASS/$TOTAL_RUN 计）"
else
  echo "  PASS $PASS · FAIL $FAIL · SKIP $SKIP"
fi
if [ "$SKIP" -gt 0 ]; then
  echo ""
  echo "  ⚠ 有 $SKIP 项未运行。交付说明的「已知限制」必须逐项写明原因，"
  echo "    不得记为 PASS，也不得用「代码看起来没问题」替代。"
fi
echo "======================================================================"

[ "$FAIL" -gt 0 ] && exit 1
exit 0
