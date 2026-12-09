#!/usr/bin/env python3
"""文档 ↔ skill ↔ 脚本 的共享事实一致性检查（kit 级自检，不参与手册验证）。

为什么需要它：01-04 与 skill 是「同一批事实的两份叙述」——规则文件要能单独喂给 agent，
skill 要能单独安装，所以刻意不做单一真源。重复本身不是问题，**漂了才发现**才是问题。
本脚本把可核对的事实（阈值、枚举、项数、脚本清单、委托 YAML 的键集）从代码与骨架里解析出来当
基准，再要求所有文档在提到它的地方取值一致；不一致就 exit 1 并打印 file:line。

用法：python3 tools/check_doc_consistency.py [--verbose]
零第三方依赖（有 pyyaml 就用它校 schema，没有就退回缩进解析）。
"""
from __future__ import annotations
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SK = ROOT / 'acgn-handbook-builder-skill'
SCRIPTS = SK / 'scripts'
SCAFFOLD = SK / 'assets' / 'scaffold'
SITE_ROOT = ROOT.parent  # 站点仓库根（ROOT 是 agent-kit/）；独立安装 skill 时没有 _shared/home-button.css

DOCS = {
    '01': ROOT / '01-ACGN手册构建委托模板.md',
    '02': ROOT / '02-ACGN手册构建规则文件.md',
    '03': ROOT / '03-ACGN手册构建经验总结.md',
    '04': ROOT / '04-设计取舍与验证记录.md',
    'root-README': ROOT / 'README.md',
    'skill-README': SK / 'README.md',
    'SKILL': SK / 'SKILL.md',
    # 站点侧：这两份以前不在核对范围里，恰恰写着「改了要连带改三处」这类会过期的话
    'site-CONTRIBUTING': SITE_ROOT / 'CONTRIBUTING.md',
    'site-ARCHITECTURE': SITE_ROOT / 'ARCHITECTURE.md',
    'site-home-button-css': SITE_ROOT / '_shared' / 'home-button.css',
}
for p in sorted((SK / 'references').glob('*.md')):
    DOCS['ref:' + p.stem] = p
for p in sorted((SK / 'assets' / 'workbench').glob('*.md')):
    DOCS['wb:' + p.stem] = p

# 不进 verify_all 的独立入口：判「注册表文案」而非「一本手册目录」，独立安装 skill 时没有注册表只能 SKIP
# 独立入口：不在 verify_all.sh 的步里，因此不从静态层脚本数里数。
# check_identity_source.py 判的是 THEME-SOURCE 注释块（C10），是 12d 的前置说明，
# 不参与 PASS/FAIL——把它算进「静态层 5 个脚本」会让那个数字又与代码不符。
STANDALONE = {'check_handbook_entry.py', 'check_identity_source.py'}

TXT = {k: (v.read_text(encoding='utf-8') if v.exists() else '') for k, v in DOCS.items()}
VERBOSE = '--verbose' in sys.argv
fails: list[str] = []
oks: list[str] = []


def chk(name: str, ok: bool, detail: str = ''):
    (oks if ok else fails).append(f'{name}' + (f'：{detail}' if detail else ''))


def lines_of(key: str):
    for i, ln in enumerate(TXT[key].splitlines(), 1):
        yield i, ln


def code_truth():
    t = {}
    va = (SCRIPTS / 'verify_all.sh').read_text(encoding='utf-8')
    t['static_steps'] = len(re.findall(r'^run_static ', va, re.M))
    # 提示项单独计数：跑得出结论但不计分（现为 12d）。
    t['advisory_steps'] = len(re.findall(r'^run_advisory ', va, re.M))
    t['runtime_steps'] = len(re.findall(r'^echo "▶ ', va, re.M))
    # 总步数 = 计分步（静态 + 运行时）；提示项另列，不进 PASS/FAIL
    t['steps'] = t['static_steps'] + t['runtime_steps'] + t['advisory_steps']
    ba = (SCRIPTS / 'browser_audit.mjs').read_text(encoding='utf-8')
    t['viewports'] = [int(x) for x in re.findall(r"width:\s*(\d+)", ba.split('const VIEWPORTS')[1].split('];')[0])]
    t['ch_warn'], t['ch_fail'] = int(re.search(r"measure\.ch > (\d+)", ba).group(1)), int(re.search(r"measure\.ch > (\d+) \? 'FAIL'", ba).group(1))
    # 保留区数值的真源是站点 _shared/home-button.css 的 --reserved-*；
    # check_float_zone.py 只负责解析它，不再自带常量表。
    home_css = SITE_ROOT / '_shared' / 'home-button.css'
    css_text = home_css.read_text(encoding='utf-8') if home_css.exists() else ''
    rv = {m.group(1): m.group(2).strip()
          for m in re.finditer(r'(--reserved-[\w-]+)\s*:\s*([^;}]+)', css_text)}

    def _px(name):
        m = re.fullmatch(r'([0-9.]+)(px|rem|em)', rv.get(name, ''))
        return float(m.group(1)) * (16.0 if m.group(2) in ('rem', 'em') else 1.0) if m else None

    t['zone'] = {
        band: {k: _px(var) for k, var in (
            ('bottom', '--reserved-bottom' + sfx), ('right', '--reserved-right' + sfx),
            ('size', '--reserved-size' + sfx), ('gap_above', '--reserved-gap-above'),
            ('gap_below', '--reserved-gap-below'))}
        for band, sfx in (('desktop', ''), ('mobile', '-mobile'))
    }
    t['zone_source'] = str(home_css)
    ls = (SCRIPTS / 'check_layout_similarity.mjs').read_text(encoding='utf-8')
    t['bands'] = [int(x) for x in re.findall(r"width:\s*(\d+)", ls.split('const BANDS')[1].split('];')[0])]
    t['axes'] = len(re.findall(r"\['[^']+', '\w+'\]", ls.split('const AXES = [')[1].split('];')[0]))
    t['fail_axes'] = int(re.search(r'FAIL_AXES_N = (\d+)', ls).group(1))
    t['warn_axes'] = int(re.search(r'WARN_AXES_N = (\d+)', ls).group(1))
    t['axis_ratio'] = float(re.search(r'sameScored / scored >= ([\d.]+)', ls).group(1))
    t['min_groups'] = int(re.search(r'scored >= (\d+) &&', ls).group(1))
    vi = (SCRIPTS / 'check_visual_identity.py').read_text(encoding='utf-8')
    t['vi_fail'] = int(re.search(r'FAIL_HITS = (\d+)', vi).group(1))
    t['vi_warn'] = int(re.search(r'WARN_HITS = (\d+)', vi).group(1))
    t['vi_axes'] = len(re.findall(r'\("\S+", "\w+",', vi.split('AXES = [')[1].split(']')[0]))
    css = (SCAFFOLD / '_shared' / 'style.css').read_text(encoding='utf-8')
    t['nav_vals'] = sorted(set(re.findall(r'\[data-nav="([a-z]+)"\]', css)))
    t['outline_vals'] = sorted(set(re.findall(r'\[data-outline="([a-z]+)"\]', css)))
    # 检查矩阵：playbook §2 与 workbench 02 的行集
    pb = TXT['ref:validation-playbook']
    body = pb.split('## 2. 检查矩阵')[1].split('\n## ')[0]
    t['matrix'] = sorted(set(re.findall(r'^\|\s*(\d+[a-d]?)\s*\|', body, re.M)))
    return t


def yaml_leaves(text: str, start: str, end: str):
    """把一段 YAML 拍平成键路径集合（容器键也算，口径见下）。

    这里**故意不依赖 PyYAML**。曾经的实现是「有 pyyaml 就用它，没有就退回缩进解析」，
    结果同一份文档在两种环境里推出两个数（本机 48 / ubuntu-latest 57），
    于是一条「文档 ↔ 代码一致性」断言，本身变成了环境依赖。退回的缩进解析还有两个真 bug：
    列表项的键会被提升成顶层键，且 `stack[:lvl]` 里的 -1 会把父节点切掉。
    现在只有一套解析器，两种环境必然同结论；PyYAML 在不在都一样。
    """
    seg = text.split(start)[1].split(end)[0]
    m = re.search(r'```yaml\n(.*?)```', seg, re.S)
    body = m.group(1) if m else seg

    # 拍平规则故意与 PyYAML 的 `flat(safe_load(...))` 对齐：
    #  · 容器键（`visual:`）与标量键（`visual.metaphor`）都登记；
    #  · 列表项 `- file: x` 的键挂在容器下（`structure.pages.file`），
    #    同一项里的 `title:` / `purpose:` 是它的兄弟而不是子节点；
    #  · 同名字段出现在多个列表项里只算一个键——比的是 schema，不是数据条数。
    lines = []
    for raw in body.splitlines():
        ln = raw.split('  #')[0].rstrip()
        if not ln.strip() or ln.lstrip().startswith('#'):
            continue
        lines.append((len(ln) - len(ln.lstrip()), ln.strip()))

    paths: set[str] = set()
    stack: list[tuple[int, str]] = []  # (缩进, 键)

    def path_of(key: str) -> str:
        return '.'.join([k for _, k in stack] + [key])

    for indent, stripped in lines:
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if stripped.startswith('- '):
            item = stripped[2:].strip()
            mm = re.match(r'^([a-z_][a-z0-9_]*)\s*:(.*)$', item)
            if not mm:
                continue
            paths.add(path_of(mm.group(1)))
            if not mm.group(2).strip():
                # `- key:` 后面跟更深缩进的子键，才需要把 key 压栈
                stack.append((indent, mm.group(1)))
            continue
        mm = re.match(r'^([a-z_][a-z0-9_]*)\s*:(.*)$', stripped)
        if not mm:
            continue
        paths.add(path_of(mm.group(1)))
        if not mm.group(2).strip():
            stack.append((indent, mm.group(1)))
    return paths, 'single'


T = code_truth()

# ---------- 1. 步数与脚本清单 ----------
# 静态层有 4 个「计分」脚本；12d 是提示项（run_advisory），identity-source 是独立入口。
n_check = len([q for q in SCRIPTS.glob('check_*.py')
               if q.name not in STANDALONE and not q.name.startswith('check_visual_identity')])
# 静态层脚本数不再硬编码：它以 verify_all 的 run_static 次数为真源，再要求
# scripts/check_*.py 的数量与之一致。这样新增一个静态检查只改一处，不会出现
# 「代码 5 个、断言写 4 个」这种只有 CI 才发得出来的假阳性。
chk('静态层脚本数 = verify_all 的 run_static 次数',
    T['static_steps'] == n_check and n_check >= 4,
    f"计分静态脚本 {n_check} 个 · run_static {T['static_steps']} · "
    f"提示项 {T['advisory_steps']}（12d）· 独立入口 {len(STANDALONE)}")
n_static = T['static_steps']
for key in TXT:
    for i, ln in lines_of(key):
        for m in re.finditer(r'静态层（(\d+) 个脚本|(\d) 个脚本|([三四五六]) ?个(?: Python)?脚本', ln):
            got = next(g for g in m.groups() if g)
            got = {'三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8}.get(got, got)
            if int(got) != n_static:
                fails.append(f'{DOCS[key].name}:{i} 静态层脚本数写成 {got}，代码是 {n_static}')
        if re.search(r'三层静态检查|五层静态', ln):
            fails.append(f'{DOCS[key].name}:{i} 静态层口径过期（现为 {n_static} 个 Python 脚本）')
# 「N 步」的中文数字从代码真源反推，文档里写别的数就红。
_CN = {2: '两', 3: '三', 4: '四', 5: '五', 6: '六', 7: '七', 8: '八', 9: '九', 10: '十'}
_steps_cn = _CN.get(T['steps'], str(T['steps']))
chk(f'verify_all 总步数在文档里一律写「{_steps_cn}步」',
    not [1 for k in TXT for i, ln in lines_of(k)
         if re.search(r'([二两三四五六七八九十]|\d) ?步(验证|检查)', ln) and f'{_steps_cn}步' not in ln],
    f"实际 {T['steps']} 步（{T['static_steps']} 静态 + {T['runtime_steps']} 运行时）")
# 文档里引用的脚本必须存在；scripts/ 里的脚本必须被引用
scripts = {p.name for p in SCRIPTS.iterdir() if p.suffix in ('.py', '.mjs', '.sh')}
refs = '\n'.join(TXT.values())
# 引用名允许写成 `tools/x.py` 或 `scripts/x.py`；只要仓内有同名文件就不算幽灵引用
every = {q.name for q in ROOT.rglob('*') if q.is_file() and q.suffix in ('.py', '.mjs', '.sh') and '.git' not in q.parts}
# 2026-12：新增 `scripts/check_home_button_loop.py`（站点侧）后这里误报「引用了不存在的脚本」——
# 因为它只搜 skill 的 scripts/ 与 ROOT 下的文件，没搜站点根 scripts/。改为搜整个仓库。
ghost = sorted({m for m in re.findall(r'(?<![/\w])([a-z_]+\.(?:py|mjs|sh))', refs)
                if m.startswith(('check_', 'browser_', 'verify_', 'lint_', 'corpus_'))
                and m not in every and m not in scripts
                and not (ROOT.parent / 'scripts' / m).exists()})
chk('文档没有引用不存在的脚本', not ghost, ', '.join(ghost))
# 独立入口脚本（定义在文件头）：判的对象不是「一本手册目录」，输入也不同（要仓库注册表），
# 所以不进 verify_all；作为交换，它必须在 intake §6 与 skill README 里都有落点。
orphan = sorted(s for s in scripts if s.endswith(('.py', '.mjs'))
                and s not in (SCRIPTS / 'verify_all.sh').read_text(encoding='utf-8') and s not in STANDALONE)
chk('scripts/ 里没有 verify_all 未接线的孤儿脚本', not orphan, ', '.join(orphan))
chk('独立入口脚本在文档里有落点',
    all(s in TXT['ref:intake-and-commission'] and s in TXT['skill-README'] for s in STANDALONE),
    ', '.join(sorted(s for s in STANDALONE if s not in TXT['ref:intake-and-commission'] or s not in TXT['skill-README'])))

# ---------- 2. 检查矩阵项数 ----------
nums = [n for n in T['matrix'] if not n.endswith(('b', 'c', 'd'))]
_N_MATRIX = 26          # 编号 1-23，其中 12 拆成 12/12b/12c/12d 四条
chk(f'检查矩阵行数与「{_N_MATRIX} 项」口径一致',
    len(T['matrix']) == _N_MATRIX and max(int(n) for n in nums) == 23,
    f"playbook §2 实有 {len(T['matrix'])} 行，最大编号 {max(int(n) for n in nums)}")
for key in ('01', '02', 'skill-README', 'root-README'):
    for i, ln in lines_of(key):
        for m in re.finditer(r'(\d\d) ?项(检查)?矩阵', ln):
            if m.group(1) != str(_N_MATRIX):
                fails.append(f'{DOCS[key].name}:{i} 矩阵项数写成 {m.group(1)} 项，应为 {_N_MATRIX}')
chk('workbench 结果表与 playbook 矩阵同行数',
    len(re.findall(r'^\|\s*\d+[a-d]?\s*\|', TXT['wb:02-validation-report'], re.M)) == _N_MATRIX,
    '结果表行数')

# ---------- 3. 阈值：正文测度 ----------
allowed = {68, 76, T['ch_fail']}
bad = [(k, i, ln) for k in TXT for i, ln in lines_of(k)
       if re.search(r'(\d{2,3}) ?字/行', ln) and not {int(x) for x in re.findall(r'(\d{2,3}) ?字/行', ln)} <= allowed]
chk('正文测度阈值只用代码里的 68/76/92', not bad, '; '.join(f'{DOCS[k].name}:{i}' for k, i, _ in bad[:3]))

# ---------- 4. 视口与档位 ----------
for key in TXT:
    for i, ln in lines_of(key):
        m = re.search(r'多(?:档|视口|个视口)[^（\n|]{0,12}（([\d/、\s]+)）', ln)
        if m:
            got = [int(x) for x in re.findall(r'\d{3,4}', m.group(1))]
            if got and got != T['viewports']:
                fails.append(f'{DOCS[key].name}:{i} 审查视口写成 {got}，代码是 {T["viewports"]}')
        m = re.search(r'1920\s*/\s*(\d{3,4})\s*/\s*(\d{3,4})', ln)
        if m:
            got = [1920, int(m.group(1)), int(m.group(2))]
            if got != T['bands']:
                fails.append(f'{DOCS[key].name}:{i} 12c 档位写成 {got}，代码是 {T["bands"]}')
        if '可信度' in ln:
            m2 = None
        else:
            m2 = re.search(r'(?<![每这那各\d])([三四五六两]|\d) ?档(?=视口|宽度带|\b)', ln)
        if m2:
            n = {'两': 2, '三': 3, '四': 4, '五': 5, '六': 6}[m2.group(1)] if not m2.group(1).isdigit() else int(m2.group(1))
            if n not in (len(T['bands']), len(T['viewports'])):
                fails.append(f'{DOCS[key].name}:{i} 写了 {n} 档，代码是 {len(T["bands"])}（12c）/ {len(T["viewports"])}（审查）档')

# ---------- 5. 12c 判定口径 ----------
for key in TXT:
    for i, ln in lines_of(key):
        if re.search(r'三轴全同|四轴(全)?同|两轴全同', ln):
            fails.append(f'{DOCS[key].name}:{i} 12c 写成「{re.search(r"[两三四]轴全同", ln).group(0)}」，代码口径是「命中 ≥60% 可比组」')
        if re.search(r'(?:类名|函数名)重合[^\n]{0,10}(?:→|->)\s*FAIL', ln):
            fails.append(f'{DOCS[key].name}:{i} 把命名重合当判据（已废）')
# ---------- 5b. 12d 视觉身份 ----------
# 阈值以脚本常量为真源；文档里写别的数就是漂移。同时要求「六位」这个词在关键文档里出现，
# 否则读者只知道「有个视觉检查」，不知道判的是什么。
_vi_ok = T.get('vi_fail') == 4 and T.get('vi_warn') == 3 and T.get('vi_axes') == 6
chk('12d 阈值取自脚本且为 4/3、六位', _vi_ok,
    f"FAIL {T.get('vi_fail')} / WARN {T.get('vi_warn')} / {T.get('vi_axes')} 位")
_bad_vi = []
for _k in TXT:
    for _i, _ln in lines_of(_k):
        _m = re.search(r'撞\s*(?:≥\s*)?(\d+)\s*位[^\n]{0,8}(FAIL|WARN)', _ln)
        if _m:
            _want = T['vi_fail'] if _m.group(2) == 'FAIL' else T['vi_warn']
            if int(_m.group(1)) != _want:
                _bad_vi.append(f'{DOCS[_k].name}:{_i} 阈值写成 {_m.group(1)} 位 → {_m.group(2)}，脚本是 {_want}')
chk('文档里的 12d 撞位阈值只用脚本常量 4/3', not _bad_vi, ', '.join(_bad_vi[:3]))
_vi_docs = [k for k in ('02', 'ref:validation-playbook', 'skill-README') if '12d' in TXT[k]]
chk('12d 在规则层、playbook 与 skill README 都有落点', len(_vi_docs) == 3, ', '.join(_vi_docs))

# 12d 的三条硬口径：六位名字、阈值句式、静帧闸门。它们分别锁住「判什么」「怎么判」「先判什么」。
# 判的是 playbook §3.3 那张表的「位」列——不是全文里出现过这个词。
# 弱断言（全文 contains）在删掉表格行时仍会绿，因为正文别处还写着同一个词；那是自欺。
_SIX = ['字号反差', '接地明度', '主色色相', '圆角家族', '字面', '动效层级']
_pb = TXT['ref:validation-playbook']
_sec33 = _pb.split('### 3.3 视觉身份')[1].split('\n### ')[0] if '### 3.3 视觉身份' in _pb else ''
_tbl_bits = re.findall(r'^\|\s*([^|]+?)\s*\|', _sec33, re.M)
missing = [x for x in _SIX if x not in _tbl_bits]
chk('playbook §3.3 的表格写全 12d 六个识别位', len(_tbl_bits) >= 7 and not missing,
    f'表内位 {_tbl_bits}；缺 {missing}' if missing else f'表内 {len(_tbl_bits)} 行')
# 02 是规则层，判它的 12d 条目那一句必须把六位点全（这是它唯一该出现的地方）。
_row12d = [ln for ln in TXT['02'].splitlines() if ln.startswith('12d.')]
chk('02 的 12d 条目一句话点全六位',
    bool(_row12d) and all(x in _row12d[0] for x in _SIX),
    f'缺 {[x for x in _SIX if not _row12d or x not in _row12d[0]]}' if _row12d else '没有 12d. 开头的条目')
# 「静帧先过关」是本轮的核心判据：动效再漂亮也救不了没设计的静帧。
# 「静帧先过关」要落在**三层的判据句**里，而不是任意一句提到静帧。
# 02 要在 §5 的视觉要求里，SKILL 要在 Phase 5 视觉段里，theme-factory 要在 §5b 的标题级位置。
_frames = {
    '02': ('## 5. 视觉设计', '## 6.'),
    'SKILL': ('### 视觉', '### 验证'),
    'ref:visual-theme-factory': ('## 5b. AI 味闸门', '## 6.'),
}
_still_bad = []
for _k, (_a, _b) in _frames.items():
    _t = TXT[_k]
    _seg = _t.split(_a, 1)[1].split(_b, 1)[0] if _a in _t and _b in _t else ''
    # 判据句而不是零散提及：段里必须有一处「静帧先过关」或「先判这一张」的判据开头。
    # 只要求出现「静帧」二字的话，reduced-motion 那句也会算数——删掉整条判据仍然绿。
    if not re.search(r'静帧先过关|先判这一张', _seg):
        _still_bad.append(f'{DOCS[_k].name}（{_a} 段内没有「静帧先过关」判据句）')
chk('静帧先过关 落在 02 §5 / SKILL Phase 5 / theme-factory §5b 三处判据段', not _still_bad, '；'.join(_still_bad))
# 八行设定：行数变了要四处一起变，不许只改一处。
# 每一层都必须**自己**写「八行」；只要有一层退回六/七行就红。
# 旧写法允许「四层里任一提到八行即过」——单改 SKILL 一处抓不到。
_n8_bad = [DOCS[k].name for k in ('02', 'SKILL', 'wb:01-plan-checklist', 'ref:visual-theme-factory')
           if '八行' not in TXT[k]]
# 残留只在**规则层与执行层**查。`04` 是验证记录，它必须能写「历史上曾是七行」这类句子——
# 把记录层也纳入禁用词扫描，等于逼着记录撒谎。
_stale = sorted({f'{DOCS[k].name}:{i}' for k in ('02', 'SKILL', 'wb:01-plan-checklist', 'ref:visual-theme-factory')
                 for i, ln in lines_of(k)
                 if re.search(r'(?<![十])[六七] ?行(视觉)?设定|设定.{0,4}[六七] ?行', ln)})
chk('视觉设定「八行」四层各自写对，且无六/七行残留', not _n8_bad and not _stale,
    '缺八行：' + ', '.join(_n8_bad) + ('；残留：' + ', '.join(_stale[:3]) if _stale else ''))

describing = [k for k in TXT if '12c' in TXT[k]]
for key in ('02', 'ref:validation-playbook'):
    t = TXT[key]
    chk(f'{key} 写了 60% 命中率与弃权/下限规则', ('60%' in t or '≥60' in t) and ('不计入' in t or '弃权' in t), '')

# ---------- 6. 骨架开关取值 ----------
for key in TXT:
    for i, ln in lines_of(key):
        # 方位/工作方式的枚举串：出现即必须与骨架 CSS 的取值集合一致
        for axis, truth in (('nav', T['nav_vals']), ('outline', T['outline_vals'])):
            m = re.search(r'data-' + axis + r'="([a-z|]+)"', ln)
            if m:
                got = sorted({x for x in m.group(1).split('|') if x})
                if not set(got) <= set(truth):
                    fails.append(f'{DOCS[key].name}:{i} data-{axis} 取值 {got} 不在骨架实现里 {truth}')
        pass
chk('骨架 CSS 的方位 4 值 / 工作方式 5 值', len(T['nav_vals']) == 4 and len(T['outline_vals']) == 5,
    f"nav={T['nav_vals']} outline={T['outline_vals']}")
for key in ('01', '02'):
    t = TXT[key]
    for v in T['outline_vals']:
        if v not in t:
            fails.append(f'{DOCS[key].name} 缺工作方式取值 {v}')

# ---------- 7. 委托 YAML：01 ⇄ intake 同一份 schema ----------
d01 = TXT['01']
isk = TXT['ref:intake-and-commission']
try:
    a, how = yaml_leaves(d01, '## 3. 完整字段版委托', '## 4.')
    b, _ = yaml_leaves(isk, '### 1.3 完整档', '## 2.')
    T['commission_keys'] = len(a)
    chk(f'委托 YAML 键集两侧一致（{how}）', a == b and len(a) > 40,
        f'只在 01：{sorted(a - b)[:4]} 只在 skill：{sorted(b - a)[:4]} · 共 {len(a)}/{len(b)}')
    for k in ('validation.static_checks', 'visual.layout_decisions.toc_side', 'visual.layout_decisions.compared_with'):
        if k not in a or k not in b:
            fails.append(f'委托 YAML 缺键 {k}')
    # 解析器必须与 PyYAML 等价：装了就逐键对照，装了不报错、装不上也不改结论。
    # 没有这条，一个「有 pyyaml 走 A、没有走 B」的双路径会让同一份文档在 CI 与本地各判各的。
    try:
        import yaml  # type: ignore
        seg = d01.split('## 3. 完整字段版委托')[1].split('## 4.')[0]
        body = re.search(r'```yaml\n(.*?)```', seg, re.S).group(1)

        def _flat(d, pre=''):
            out = set()
            for k, v in (d or {}).items():
                kk = pre + str(k)
                out.add(kk)
                if isinstance(v, dict):
                    out |= _flat(v, kk + '.')
                if isinstance(v, list):
                    for it in v:
                        if isinstance(it, dict):
                            out |= _flat(it, kk + '.')
            return out
        py = _flat(yaml.safe_load(body))
        chk('委托 YAML 解析器与 PyYAML 逐键等价（装与不装同结论）', py == a,
            f'差 {sorted(py ^ a)[:6]} · pyyaml {len(py)} / 内置 {len(a)}')
    except ImportError:
        chk('委托 YAML 解析器与 PyYAML 逐键等价（装与不装同结论）', True,
            f'本环境无 pyyaml，只用内置解析器（{len(a)} 键）；CI 有 pyyaml 时逐键对照')
    except Exception as exc:  # pragma: no cover
        chk('委托 YAML 解析器与 PyYAML 逐键等价（装与不装同结论）', False, f'对照失败：{exc}')
except Exception as exc:  # pragma: no cover
    chk('委托 YAML 键集两侧一致', False, f'解析失败：{exc}')

# ---------- 8. 保留区常量 ----------
dz = T['zone']['desktop']
mz = T['zone']['mobile']
exp_sizes = {int(dz['size']), int(mz['size'])}
# 保留区 = 按钮本体（hover 的放大只用于「间隙是否被吃掉」，不扩大保留区本体）
exp_ranges = {
    'bottom': ((int(dz['bottom']), int(dz['bottom'] + dz['size'])), (int(mz['bottom']), int(mz['bottom'] + mz['size']))),
    'right': ((int(dz['right']), int(dz['right'] + dz['size'])), (int(mz['right']), int(mz['right'] + mz['size']))),
}
for key in TXT:
    for i, ln in lines_of(key):
        if 'home-button' not in ln and '保留区' not in ln:
            continue
        if not re.search(r'home-button|注入按钮|返回项目主页', ln):
            pairs = []
        else:
            pairs = re.findall(r'(\d{2,3})\s*[×x]\s*(\d{2,3})', ln)
        for a, b in pairs:
            if int(a) not in exp_sizes or int(b) not in exp_sizes:
                fails.append(f'{DOCS[key].name}:{i} 注入按钮尺寸写成 {a}×{b}，代码常量是 {sorted(exp_sizes)}')
        for lo, hi in re.findall(r'(?:bottom|距底)[^\d]{0,8}(\d{2,3})[–-](\d{3,4})\s*px', ln):
            if (int(lo), int(hi)) not in exp_ranges['bottom']:
                fails.append(f'{DOCS[key].name}:{i} 保留区 bottom 带写成 {lo}–{hi}px，按代码算是 '
                             f'{exp_ranges["bottom"][0][0]}–{exp_ranges["bottom"][0][1]}（桌面）/ '
                             f'{exp_ranges["bottom"][1][0]}–{exp_ranges["bottom"][1][1]}（窄屏）')
chk('保留区常量单点定义', int(mz['size']) == 42 and int(dz['size']) == 48,
    f"桌面 {dz['size']} · 窄屏 {mz['size']}")

# 反向断言①：真源必须真的被解析到。CSS 缺失/改坏时，上面的检查会因为「读不到」而变成
# 空过（None 已在这里被 int() 炸掉）——这里显式再用一条可读的红灯兜住。
chk('保留区真源可解析（_shared/home-button.css 的 --reserved-*）',
    all(t_z['size'] for t_z in (dz, mz)) and 'home-button.css' in T['zone_source'],
    f"源：{T['zone_source']}")

# 反向断言②：文档里不许再抄十进制。之前实测过：把 home-button.css 的 bottom 改成 3.2rem，
# 自检仍然 61/61 通过——因为它只核对文档之间是否一致，不核对「文档 vs CSS」。
# 现在规定：除真源 CSS 与解析它的脚本外，任何文档都不许出现 5.5rem/4.5rem 这类保留区数值。
_reserved_literals = re.compile(r'(?:bottom|距底)[^\d]{0,10}(?:5\.5rem|4\.5rem|88px|72px)|'
                                r'(?:48|42)\s*[×x]\s*(?:48|42)')
for key in TXT:
    for i, ln in lines_of(key):
        if 'home-button' not in ln and '保留区' not in ln:
            continue
        m = _reserved_literals.search(ln)
        if m:
            fails.append(f'{DOCS[key].name}:{i} 又抄了一份保留区数值「{m.group(0)}」——'
                         f'只写引用（见 _shared/home-button.css 的 --reserved-*）')

# 反向断言③：自检必须覆盖真源文件本身。以前 DOCS 表只收 agent-kit/**.md，
# 于是 _shared/home-button.css 与根 CONTRIBUTING/ARCHITECTURE 都不在核对范围内。
chk('自检覆盖根文档与保留区真源',
    (SITE_ROOT / 'CONTRIBUTING.md') in DOCS.values() and (SITE_ROOT / '_shared' / 'home-button.css') in DOCS.values(),
    '文档表含 CONTRIBUTING.md / ARCHITECTURE.md / _shared/home-button.css')
# 只允许「规则文件 02」保留一份尺寸（它是能单独贴进对话的完整规则，必须自洽）；
# skill 侧的 references 一律只写变量名引用，避免又长出一份会过期的常量。
chk('02 写了完整保留区数值（规则文件必须自洽）',
    f'{int(dz["size"])}×{int(dz["size"])}' in TXT['02'] and f'{int(mz["size"])}×{int(mz["size"])}' in TXT['02'],
    f'{sorted(exp_sizes)}')
for key in ('ref:frontend-engineering', 'ref:validation-playbook', 'SKILL', 'skill-README'):
    t = TXT[key]
    chk(f'{key} 只引用不抄写保留区数值',
        not (f'{int(dz["size"])}×{int(dz["size"])}' in t and f'{int(mz["size"])}×{int(mz["size"])}' in t),
        '写了 --reserved-* 引用即可')

# ---------- 9. 分层：03 不写判据阈值 ----------
banned_in_03 = [r'60%', rf'>{T["ch_fail"]} ?字', r'88[–-]136', r'4[28]×4[28]', r'≥ ?95%', r'1\.5rem', r'≥ ?1[08] ?px']
for pat in banned_in_03:
    for i, ln in lines_of('03'):
        if re.search(pat, ln):
            fails.append(f'03 第 {i} 行写了判据阈值 /{pat}/（按分工应指向 02 与 playbook）：{ln.strip()[:52]}…')

# ---------- 9b. 常驻顶栏偏移：两侧都写、检查 id 不许编 ----------
sc = (SCRIPTS / 'check_structure.py').read_text(encoding='utf-8')
ba_src = (SCRIPTS / 'browser_audit.mjs').read_text(encoding='utf-8')
sc_ids = set(re.findall(r'"check": "([a-z0-9-]+)"', sc))
ba_ids = set(re.findall(r"add\('(FAIL|WARN)', file, '([a-z0-9-]+)'", ba_src))
ba_ids = {m[1] for m in re.findall(r"add\('(FAIL|WARN)', file, '([a-z0-9-]+)'", ba_src)}
topbar_static = {'topbar-scroll-offset', 'topbar-focus-offset', 'topbar-zero-offset', 'topbar-double-offset'}
topbar_run = {'topbar-occlusion', 'topbar-over-offset', 'topbar-focus-occlusion'}
chk('顶栏偏移的静态检查 id 都在 check_structure.py 里', topbar_static <= sc_ids,
    f"缺 {sorted(topbar_static - sc_ids)}")
chk('顶栏遮挡与过偏的运行时检查 id 都在 browser_audit.mjs 里', topbar_run <= ba_ids,
    f"缺 {sorted(topbar_run - ba_ids)}")
mentioned = {m for t in TXT.values() for m in re.findall(r'`(topbar-[a-z-]+)`', t)}
chk('文档提到的 topbar-* 检查 id 全部真实存在', mentioned <= (sc_ids | ba_ids),
    f"编出来的：{sorted(mentioned - sc_ids - ba_ids)}" if mentioned - (sc_ids | ba_ids) else f"{len(mentioned)} 条与代码对得上")
css_src = (SCAFFOLD / '_shared' / 'style.css').read_text(encoding='utf-8')
css_src_no_comment = re.sub(r'/\*.*?\*/', '', css_src, flags=re.S)
chk('骨架把顶栏高度收进单点变量并接上 scroll-padding',
    '--topbar-h: 0px' in css_src_no_comment and 'scroll-padding-top: var(--topbar-h' in css_src_no_comment, '一个变量同时管住跳转与回跳偏移')
chk('骨架未在 scroll-margin-top 上重复叠加 --topbar-h',
    not re.search(r'scroll-margin(?:-top|-block-start)?\s*:[^;}]*--topbar-h', css_src_no_comment),
    'CSS 规范下 scroll-padding 与 scroll-margin 相加，重复写 --topbar-h 会双倍偏下')
for key in ('02', 'ref:frontend-engineering'):
    t = TXT[key]
    chk(f'{key} 写了顶栏偏移的两侧修法', 'scroll-padding-top' in t and 'scroll-margin-top' in t
        and 'Shift+Tab' in t, '')
for key, probe, pat in (('ref:validation-playbook', '顶栏', r'^\|\s*14\s*\|'), ('wb:02-validation-report', '顶栏', r'^\|\s*14\s*\|'),
                        ('02', '顶栏', r'^14\. ')):
    row = [ln for ln in TXT[key].splitlines() if re.match(pat, ln) and ('锚点' in ln or '回跳' in ln)]
    chk(f'{key} 第 14 项已含顶栏遮挡判据', bool(row) and probe in row[0], row[0][:44] if row else '没找到第 14 项那行')
vis_missing = []
for key, pat in (('02', r'^14\. '), ('ref:validation-playbook', r'^\|\s*14\s*\|'), ('wb:02-validation-report', r'^\|\s*14\s*\|')):
    rows = [ln for ln in TXT[key].splitlines() if re.match(pat, ln)]
    if not rows or ('截图' not in rows[0] or '视觉' not in rows[0]):
        vis_missing.append(DOCS[key].name)
chk('第 14 项在 02 / playbook / 报告模板中均要求实操点击与截图视觉确认', not vis_missing,
    f'缺：{", ".join(vis_missing)}' if vis_missing else '3 处一致')
chk('01 与 intake 的 topbar_mode 两侧都有', 'topbar_mode' in TXT['01'] and 'topbar_mode' in TXT['ref:intake-and-commission'], '委托字段 ↔ YAML 键集')

# ---------- 9b2. CDN 单源与单点按需加载（方案 B） ----------
cdn_static = {'cdn-pin', 'cdn-source', 'cdn-scattered'}
chk('CDN 静态检查 id 都在 check_structure.py 里', cdn_static <= sc_ids,
    f"缺 {sorted(cdn_static - sc_ids)}")
mentioned_cdn = {m for t in TXT.values() for m in re.findall(r'`(cdn-[a-z-]+)`', t)}
chk('文档提到的 cdn-* 检查 id 全部真实存在', mentioned_cdn <= (sc_ids | ba_ids),
    f"编出来的：{sorted(mentioned_cdn - sc_ids - ba_ids)}" if mentioned_cdn - (sc_ids | ba_ids) else f"{len(mentioned_cdn)} 条与代码对得上")
cdn_doc_missing = [
    DOCS[k].name for k in ('02', 'SKILL', 'ref:frontend-engineering')
    if not all(tok in TXT[k] for tok in ('fonts.googleapis.com', 'cdn.jsdelivr.net', 'fastly.jsdelivr.net', '_shared/style.css', '_shared/script.js'))
]
chk('02 / SKILL / frontend-engineering 均写了方案 B 的 CDN 单源单点约定', not cdn_doc_missing,
    f'缺：{", ".join(cdn_doc_missing)}' if cdn_doc_missing else '3 处一致')

# ---------- 9c. 登记条目的描述字段区间（基准 = check_handbook_entry.py 的 BANDS） ----------
ent = SCRIPTS / 'check_handbook_entry.py'
if ent.exists():
    band_src = re.search(r"BANDS = \{(.*?)\n\}", ent.read_text(encoding='utf-8'), re.S).group(1)
    pairs, bmax = {}, {}
    for fm in re.finditer(r"'(\w+)':\s*\{([^}]*)\}", band_src, re.S):
        nums = {k: int(v) for k, v in re.findall(r"'(min|max|item_min|item_max|total_min|total_max)':\s*(\d+)", fm.group(2))}
        prs = [(nums.get('min'), nums.get('max'))]
        if 'item_min' in nums:
            prs.append((nums['item_min'], nums['item_max']))
        if 'total_min' in nums:
            prs.append((nums['total_min'], nums['total_max']))
        pairs[fm.group(1)] = set(prs)
        bmax[fm.group(1)] = max(b for _, b in prs)
    chk('tags 除了项数与单项长度还有总字数上限',
        'total_max' in re.search(r"'tags':\s*\{([^}]*)\}", band_src, re.S).group(1),
        '首页那行标签的宽度由总字数决定，只卡项数 + 单项长度会漏掉「4 个 × 8 字」这类')
    chk('BANDS 覆盖六个描述字段', set(pairs) == {'subtitle', 'tags', 'summary', 'scale', 'structure', 'startHere'},
        f"脚本里是 {sorted(pairs)}")
    for key in ('01', '02', 'SKILL', 'root-README', 'skill-README', 'ref:intake-and-commission'):
        for i, ln in lines_of(key):
            for seg in re.split(r'[；;]', ln):
                fields = [f for f in pairs if f in seg]
                if not fields:
                    continue
                allowed = set().union(*(pairs[f] for f in fields))
                for a, b in re.findall(r'(\d{1,3})\s*[–-]\s*(\d{1,3})', seg):
                    if (int(a), int(b)) not in allowed:
                        fails.append(f'{DOCS[key].name}:{i} 描述字段 {fields} 的区间写成 {a}–{b}，脚本 BANDS 是 {sorted(allowed)}')
                for cap in re.findall(r'[≤<]=?\s*(\d{2,3})\s*字', seg):
                    if int(cap) > bmax[fields[0]]:
                        fails.append(f'{DOCS[key].name}:{i} 「≤ {cap} 字」超过 `{fields[0]}` 的 BANDS 上限 {bmax[fields[0]]}')

# ---------- 10. 残留模式 ----------
FORBID = [
    (r'check_layout_similarity\.py', '12c 已改 .mjs'),
    (r'跨本相似度检查|版式相似度检查', '该项现名「跨本版式决策比对」'),
    (r'前五步只依赖|前四步只依赖', '静态层现在有 5 个脚本（含 12d）；要浏览器的是 12c 与运行时审查，不是编号顺序'),
    (r'三轴全同|四轴全同', '改为「三轴全部命中」并给出 ≥60% 口径'),
    (r'跨本相似度|跨本相似 |版式相似度', '该项现名「跨本版式决策比对（12c）」'),
    (r'视觉主题六行|六行设定', '视觉设定是七行'),
    (r'9 件事', '无浏览器降级清单已扩到 11 件事（browser_audit.mjs 的步骤口径）'),
    (r'以下 9 项(运行时)?检查', '无浏览器时的运行时 SKIP 清单是 12 项，两侧必须一致'),
    (r'类名用 folder 前缀', '改名不是修复，12c 不看命名'),
    (r'\|\s*14\s*\|\s*锚点跳转后焦点位置', '第 14 项已扩写：还包括回跳落点不被常驻顶栏遮住'),
]
for pat, why in FORBID:
    hits = [f'{DOCS[k].name}:{i}' for k in TXT for i, ln in lines_of(k) if re.search(pat, ln)]
    chk(f'无残留：/{pat}/', not hits, f'{why} → {", ".join(hits[:3])}' if hits else '')

# ---------- 9c. 全库状态区块：文档里的表必须等于「现在跑出来的」 ----------
# 这一条治的是「验证结果转述」：以前 8 本的状态靠人逐本跑、手抄进对话与文档，抄过就会漂。
# 现在表由 tools/corpus_status.py 生成；这里要求两份文档的受管区块与实跑逐字一致。
# 只比结构（每本的 FAIL 数 + 合计），不比整张表——失败项明细里可能有自由文本。
import json  # noqa: E402
import subprocess  # noqa: E402

BLOCK_START, BLOCK_END = '<!-- BEGIN:corpus-status', '<!-- END:corpus-status -->'


def _block_of(text: str) -> str | None:
    if BLOCK_START not in text or BLOCK_END not in text:
        return None
    return text.split(BLOCK_START, 1)[1].split(BLOCK_END, 1)[0]


def _fails_from_block(block: str) -> dict[str, int] | None:
    rows = re.findall(r'^\|\s*`([\w-]+)`\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|', block, re.M)
    return {b: int(f) for b, _pages, f in rows} if rows else None


_doc_blocks = {k: _block_of(TXT[k]) for k in ('03', '04')}
chk('全库状态区块在 03 与 04 里都存在',
    all(v is not None for v in _doc_blocks.values()),
    '缺：' + ', '.join(DOCS[k].name for k, v in _doc_blocks.items() if v is None) if any(
        v is None for v in _doc_blocks.values()) else '两份都有一块（由 corpus_status.py --write 生成）')

_live = None
try:
    # 必须先写临时文件再读：`--json /dev/stdout` 会把脚本自己的进度输出与 JSON 混在一起
    # （实测 `JSONDecodeError: Extra data`），而 `json.loads(stdout[stdout.index('{'):])`
    # 又会把前面的 ✓/✗ 行当正文切掉一半。落盘最稳。
    import tempfile
    with tempfile.NamedTemporaryFile('w+', suffix='.json', delete=False) as _tf:
        _tmp = _tf.name
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'corpus_status.py'), '--json', _tmp],
                   capture_output=True, text=True, timeout=180)
    _live = json.loads(pathlib.Path(_tmp).read_text(encoding='utf-8'))
    pathlib.Path(_tmp).unlink(missing_ok=True)
except Exception as e:  # 跑不起来不是「文档错了」，但也不能当成通过
    chk('全库状态可实跑（用于核对文档区块）', False, f'{type(e).__name__}: {e}')

if _live:
    _truth = {b['book']: b['fail'] for b in _live['books']}
    _tot = sum(_truth.values())
    for k, block in _doc_blocks.items():
        if block is None:
            continue
        got = _fails_from_block(block)
        chk(f'{DOCS[k].name} 的状态表 = 实跑（每本 FAIL 数）',
            got == _truth,
            f'文档 {got} · 实跑 {_truth}' if got != _truth else f'{len(_truth)} 本一致')
        m = re.search(r'静态层合计 \*\*FAIL (\d+)\*\*', block)
        chk(f'{DOCS[k].name} 的合计 FAIL 数 = 实跑',
            bool(m) and int(m.group(1)) == _tot,
            f'文档写 {m.group(1) if m else "未写"} · 实跑 {_tot}')

# ---------- 9e. 交接入口唯一 + 报告由脚本出 ----------
# 本轮（2026-12 流程优化）治的两类人工开销，写成可判定项：
#   ① 交接靠人复述 → AGENTS.md 必须存在，且它引用的三个检查命令都真实存在
#   ② 状态靠人手抄 → corpus_status.py 必须存在，且 02/SKILL 里指向它而不是「手抄进对话」
_agents = SITE_ROOT / 'AGENTS.md'
chk('仓库根有 AGENTS.md（新会话的单一交接入口）', _agents.exists(),
    '没有它，换会话只能靠人复述上下文' if not _agents.exists() else '存在')
if _agents.exists():
    _at = _agents.read_text(encoding='utf-8')
    _cmds = ('project_tools.py', 'check_doc_consistency.py', 'verify_all.sh',
             'check_home_button_loop.py', 'corpus_status.py')
    _missing = [c for c in _cmds if c not in _at]
    chk('AGENTS.md 的入口链接都指向真实存在的脚本', not _missing, '缺：' + ', '.join(_missing))
    chk('AGENTS.md 守住长度上限（120 行）', len(_at.splitlines()) <= 120,
        f'{len(_at.splitlines())} 行——超了说明在往里塞细则，应挪进 reference')
chk('状态汇报由脚本生成（corpus_status.py 存在）',
    (ROOT / 'tools' / 'corpus_status.py').exists(), '')
_cs_missing = [DOCS[k].name for k in ('02', 'SKILL') if 'corpus_status' not in TXT[k]]
chk('规则层指向 corpus_status 而不是「手抄结果」', not _cs_missing,
    ('缺：' + ', '.join(_cs_missing) + '（Agent 会继续手工抄写验证结果）') if _cs_missing
    else '02 与 SKILL.md 都指向脚本')

# ---------- 9d. 过程纪律：默认值可见 / 交接文件 / 止损线三处都有落点 ----------
# 这三条是「脚本判不出对错、但判得出有没有写」的规则：多份文档必须同时出现，
# 否则 Agent 只读到规则文件时不知道要先列默认值、也不知道换会话该读什么。
WB = SK / 'assets' / 'workbench'
for name in ('progress.md', 'blocked.md'):
    chk(f'workbench 有 {name} 模板', (WB / name).exists(), '会话外记忆缺模板，SKILL.md 里指向它的链接会悬空')
disc = {
    '默认值四列（拍错的代价）': (r'拍错的代价', ('SKILL', '02', 'wb:01-plan-checklist', '01')),
    '进度文件 progress.md': (r'progress\.md', ('SKILL', '02', '01', 'wb:01-plan-checklist')),
    '受阻文件 blocked.md': (r'blocked\.md', ('SKILL', '02', '01', 'wb:01-plan-checklist')),
    '止损线（修满 3 轮换方案）': (r'(修满|修到) 3 轮', ('SKILL', '02', 'wb:01-plan-checklist', '03')),
    '交付不放过程噪音': (r'(过程噪音|只放三样|只放结论)', ('SKILL', '02', '01')),
    '反向验证（红 → 绿）': (r'(红 → 绿|变红|assert old in s)', ('SKILL', '02', 'wb:01-plan-checklist', '03')),
}
for label, (pat, must) in disc.items():
    missing = [k for k in must if not re.search(pat, TXT[k])]
    chk(f'{label} 在规则与执行层都有落点', not missing,
        f'缺：{", ".join(DOCS[k].name for k in missing)}' if missing else f'{len(must)} 处一致')

# 02 与 SKILL 的黑名单条数必须与 04 的自述一致（04 是唯一写实跑数字的地方）
def bl_rows(text, start, end):
    seg = text.split(start, 1)[1].split(end, 1)[0]
    return len(re.findall(r'^\|\s*\d+\s*\|', seg, re.M))
n02 = bl_rows(TXT['02'], '## 11. 反模式黑名单', '## 附：规则')
nsk = bl_rows(TXT['SKILL'], '## 反模式黑名单', '## 资源清单')
claim = re.search(r'`02` (\d+) 条 / `SKILL\.md` (\d+) 条', TXT['04'])
chk('02 / SKILL 黑名单条数与 04 自述一致',
    bool(claim) and (n02, nsk) == (int(claim.group(1)), int(claim.group(2))),
    f'实有 02 {n02} 条 / SKILL {nsk} 条，04 写 {claim.groups() if claim else "无"}')

# ---------- 末两条：文档里引用的数字必须是实跑数（引用者要自己承担过期风险） ----------
# 本条 + 下一条 = 2，所以「实跑应为」= 已通过的条数 + 2
claim_n = len(oks) + 2
claims = {int(x) for x in re.findall(r'(\d+) 项通过', TXT['root-README'] + TXT['04'])}
chk('文档引用的检查项数 = 实跑项数', claims == {claim_n}, f'文档写 {sorted(claims)} · 实跑应为 {claim_n}')
kn = T.get('commission_keys')
# 口径只认这一种写法：「现 N 个」；写成别的词就等于没声明，宁可不判也不要误判。
kclaims = {int(x) for x in re.findall(r'现 (\d+) 个', TXT['04'])}
chk('文档引用的委托键数 = 实跑键数（口径「现 N 个」，写别的词不判）',
    kn is not None and kclaims == {kn},
    f'文档写 {sorted(kclaims) or "未声明"} · 两侧 YAML 键路径实测 {kn}')

print('=' * 74)
print(' 文档 ↔ skill ↔ 脚本 一致性检查')
print('=' * 74)
for line in oks:
    print('  ✓ ' + line)
if fails:
    print('-' * 74)
    for line in sorted(set(fails)):
        print('  ✗ ' + line)
print('-' * 74)
print(f" 基准：{T['steps']} 步 = 静态 {T['static_steps']} + 运行时 {T['runtime_steps']} + 提示项 {T['advisory_steps']}"
      f"（提示项不计分：{T['advisory_steps']} 项）· 矩阵 {len(T['matrix'])} 项"
      f" · 测度 {T['ch_warn']}/{T['ch_fail']}ch · 12c {T['axes']} 轴（FAIL {T['fail_axes']} / WARN {T['warn_axes']}，"
      f"命中线 {int(T['axis_ratio'] * 100)}%，每轴 ≥{T['min_groups']} 组）· 档位 {T['bands']} / {T['viewports']}"
      f" · 开关 {len(T['nav_vals'])}×{len(T['outline_vals'])}")
print(f" 结果：{len(oks)} 项通过 · {len(set(fails))} 项不一致")
sys.exit(1 if fails else 0)
