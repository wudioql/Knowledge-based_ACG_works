#!/usr/bin/env python3
"""右下角保留区检查：CI 注入的「返回项目主页」悬浮按钮占位不能被手册内容占用。

为什么需要这条检查（事实来源：站点仓库的 `_shared/home-button.css` 与部署工作流）：
  部署时 CI 向 doc/**/*.html（**不含 doc/<folder>/index.html**）注入
      <link rel="stylesheet" href="<rel>/_shared/home-button.css">
      <script src="<rel>/_shared/home-button.js" data-home-href="<rel>/index.html"></script>
  它生成的 #home-button 是 position:fixed，位置与尺寸由那份 CSS 写死：
      桌面（默认）            bottom 5.5rem=88px  right 1.5rem=24px  48×48  z-index:90  :hover scale(1.1)
      窄屏（max-width:768px） bottom 4.5rem=72px  right 1rem=16px    42×42
  **手册作者没有写它，但线上一定有它**，本地打开文件还看不到——右下角不是自由区。

判定口径（只扫同时写了 `position:fixed`、`bottom`、`right` 的规则，按 @media 归属分带评估）：
  保留区 = 桌面 bottom 88–136px × right 24–72px ；窄屏 bottom 72–114px × right 16–58px
  ✓ 与保留区同列堆叠（在其上方，间隔 ≥10px）—— 推荐写法，回顶按钮放主页按钮正上方
  ✓ 完全在保留区下方（间隔 ≥8px）—— 合法，回顶按钮放它正下方也行
  ✓ 水平不重叠（例如锚在左下角）—— 与本检查无关
  ✗ 与保留区相交、相切，或同列间隔不足 → FAIL
  ⚠ 间隙够但 :hover 带 scale/位移、伸进保留区 <12px → WARN
  ⚠ 几何折不出来（% / vw / 复杂 calc）→ 记「未判定」，**不记通过**

局限（如实声明）：只读静态 CSS，不看 `position:absolute`、不跟踪 JS 动态改值、
不实现完整级联（同一选择器在多个媒体段各写一半几何值时按各自段求值）。
所以 PASS 的含义是「静态可判的部分没冲突」，真实矩形仍由 browser_audit.mjs 在四个视口复核。
"""
import argparse
import json
import re
import sys
from pathlib import Path

# ── 保留区数值的唯一真源：站点仓库的 _shared/home-button.css 里的 --reserved-* ──
# 历史教训：这里原来另写一份常量表（bottom=88 / right=24 / size=48 …），
# 于是同一组数字在 9 个文件里各有一份，改一处漏七处。现在只从这里解析；
# 解析不到就**记 SKIP 并说清原因**，绝不回退到内置数字——
# 内置数字会让「CSS 改成 3.2rem」这种漂移静默通过。
RESERVED_VARS = (
    '--reserved-bottom', '--reserved-right', '--reserved-size',
    '--reserved-gap-above', '--reserved-gap-below',
    '--reserved-bottom-mobile', '--reserved-right-mobile', '--reserved-size-mobile',
)
SITE_CSS_REL = Path('_shared') / 'home-button.css'


def find_site_css(start: Path) -> Path | None:
    """向上找到站点仓库的 _shared/home-button.css（独立安装 skill 时没有，属正常）。"""
    d = start.resolve()
    for _ in range(9):
        cand = d / SITE_CSS_REL
        if cand.exists():
            return cand
        if (d / '_data' / 'handbooks.json').exists() and cand.exists():
            return cand
        up = d.parent
        if up == d:
            break
        d = up
    return None


def load_zone(site_css: Path | None) -> tuple[dict, str]:
    """从 home-button.css 读出保留区。返回 (zone, 说明或空串)。"""
    if site_css is None:
        return {}, f'未找到 {SITE_CSS_REL}（独立安装 skill 时属正常）→ 保留区数值不可知'
    text = re.sub(r'/\*.*?\*/', ' ', site_css.read_text(encoding='utf-8'), flags=re.S)
    raw = {m.group(1): m.group(2).strip()
           for m in re.finditer(r'(--reserved-[\w-]+)\s*:\s*([^;}]+)', text)}
    missing = [k for k in RESERVED_VARS if k not in raw]
    if missing:
        return {}, f'{site_css} 缺 {missing} → 保留区数值不完整，不猜'

    def px(name):
        val = raw[name]
        m = re.fullmatch(r'([0-9.]+)(px|rem|em)', val)
        if not m:
            return None
        return float(m.group(1)) * (16.0 if m.group(2) in ('rem', 'em') else 1.0)

    zone = {
        'desktop': dict(bottom=px('--reserved-bottom'), right=px('--reserved-right'),
                        size=px('--reserved-size'),
                        gap_above=px('--reserved-gap-above'), gap_below=px('--reserved-gap-below')),
        'mobile': dict(bottom=px('--reserved-bottom-mobile'), right=px('--reserved-right-mobile'),
                       size=px('--reserved-size-mobile'),
                       gap_above=px('--reserved-gap-above'), gap_below=px('--reserved-gap-below')),
    }
    bad = [k for band in zone.values() for k, v in band.items() if v is None]
    if bad:
        return {}, f'{site_css} 的 --reserved-* 有不可折算的值（{sorted(set(bad))}）'
    zone['_source'] = str(site_css)
    return zone, ''


ZONE: dict = {}          # 由 main() 用 load_zone() 填；空 = 未加载（SKIP，不判 PASS）
LABEL = {'desktop': '桌面', 'mobile': '窄屏'}
BAND_RANGE = {'mobile': (0.0, 768.0), 'desktop': (768.0, float('inf'))}
DEFAULT_SIZE = 40.0
ROOT_VARS = {}          # 由 check_dir 逐条规则刷新，供 to_px 解析 var()


# ---------------------------------------------------------------- 值与 CSS 解析
def to_px(value, depth=0):
    """长度值 → px。支持 px/rem/em、裸 var(--x[,fallback])，以及只含加减
    （和「数字*数字」）的 calc()。折不出来返回 None——由调用方记「未判定」，
    绝不静默跳过，否则「算不出」会伪装成「没冲突」。"""
    if value is None or depth > 6:
        return None
    value = value.strip()
    mv = re.fullmatch(r'var\(([^()]*)\)', value)
    if mv:
        inner = mv.group(1).strip()
        if ',' in inner:
            name, fallback = inner.split(',', 1)
            value = (ROOT_VARS.get(name.strip()) or fallback.strip()).strip()
        else:
            value = ROOT_VARS.get(inner, value).strip()
    for unit, factor in (('px', 1.0), ('rem', 16.0), ('em', 16.0)):
        m = re.match(r'^([0-9.]+)' + unit + r'$', value)
        if m:
            return float(m.group(1)) * factor
    m = re.match(r'^calc\((.*)\)$', value, re.S)
    if m:
        expr = _resolve_vars(m.group(1))
        if expr is None:
            return None
        total, ok = _eval_sum(expr, depth)
        return total if ok and abs(total) < 1e7 else None
    return None


def _resolve_vars(expr):
    def repl(m):
        inner = m.group(1).strip()
        if ',' in inner:
            name, fallback = inner.split(',', 1)
            return ROOT_VARS.get(name.strip(), fallback.strip())
        return ROOT_VARS.get(inner, '\x00')
    out = re.sub(r'var\(([^()]*)\)', repl, expr)
    return None if '\x00' in out else out


def _eval_sum(expr, depth):
    if not re.fullmatch(r'[0-9A-Za-z.%+*/() \t-]+', expr):
        return 0.0, False
    total, ok = 0.0, True
    for m in re.finditer(r'([+-]?)([^+-]+)', expr):
        sign, term = m.group(1), m.group(2).strip()
        if not term:
            continue
        mul = re.fullmatch(r'\(?([0-9.]+)(px|rem|em)?\)?\s*\*\s*\(?([0-9.]+)\)?', term)
        if mul:
            a = float(mul.group(1)) * {'px': 1.0, 'rem': 16.0, 'em': 16.0, None: 1.0}[mul.group(2)]
            v = a * float(mul.group(3))
        else:
            v = to_px(term, depth + 1)
            if v is None:
                ok = False
                break
        total += -v if sign == '-' else v
    return total, ok


def prop(body, *names):
    for name in names:
        m = re.search(r'(?:^|[;{\s])' + name + r'\s*:\s*([^;}]+)', body)
        if m and m.group(1).strip():
            # 去掉 !important 与行内注释，否则 `6rem !important` 会折不出来
            val = re.sub(r'\s*!important\s*$', '', m.group(1).strip())
            val = val.split('/*')[0].strip()
            if val:
                return val
    return None


def _skip_ws(t, i):
    n = len(t)
    while i < n:
        if t[i].isspace():
            i += 1
        elif t.startswith('/*', i):
            j = t.find('*/', i)
            i = n if j == -1 else j + 2
        else:
            break
    return i


def iter_rules(css, media='(base)'):
    """产出 (selector, body, media)。递归进 @media / @supports，媒体上下文跟到
    规则头上——窄屏段里改过的 bottom 不会串到 (base)。"""
    i, n = 0, len(css)
    while i < n:
        i = _skip_ws(css, i)
        if i >= n:
            break
        if css[i] == '}':
            i += 1
            continue
        if css[i] == '@':
            j = css.find('{', i)
            if j == -1:
                break
            head, i = css[i:j].strip(), j + 1
            depth, start = 1, i
            while i < n and depth:
                if css[i] == '{':
                    depth += 1
                elif css[i] == '}':
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            inner = css[start:i]
            i += 1
            if head.startswith('@media') or head.startswith('@supports'):
                yield from iter_rules(inner, ' '.join(head.split()))
            continue
        j = css.find('{', i)
        k = css.find('}', i)
        if j == -1:
            break
        if k != -1 and k < j:
            i = k + 1
            continue
        sel = ' '.join(css[i:j].split())
        body = css[j + 1:k] if k != -1 else css[j + 1:]
        i = (k + 1) if k != -1 else n
        yield sel, body, media


def media_range(media):
    if not media or media == '(base)':
        return (0.0, float('inf'))
    conds = re.findall(r'(max|min)-width\s*:\s*([0-9.]+)(px|rem|em)', media)
    if not conds:
        return (0.0, float('inf'))
    lo, hi = 0.0, float('inf')
    for kind, val, unit in conds:
        v = float(val) * (16.0 if unit in ('rem', 'em') else 1.0)
        if kind == 'max':
            hi = min(hi, v)
        else:
            lo = max(lo, v)
    return (lo, hi)


def media_viewports(media):
    """@media 条件 → 需要校验的视口带；与两条带都无交集（如 print）→ 空。
    解析不了 → 两条带都查，宁可多报不漏报。"""
    if media == '(base)':
        return ('desktop', 'mobile')
    if 'print' in media:
        return ()
    lo, hi = media_range(media)
    if re.findall(r'(max|min)-width', media) == []:
        return ('desktop', 'mobile')
    out = []
    if lo <= BAND_RANGE['mobile'][1]:
        out.append('mobile')
    if hi > BAND_RANGE['desktop'][0]:
        out.append('desktop')
    return tuple(out)


def collect_root_vars(css_files):
    """按媒体段收集 :root 自定义属性，用于折算 calc(var(--…))。"""
    by_media = {}
    for css in css_files:
        for sel, body, media in iter_rules(css.read_text(encoding='utf-8')):
            if 'root' not in sel and ':host' not in sel:
                continue
            d = by_media.setdefault(media, {})
            for m in re.finditer(r'(--[\w-]+)\s*:\s*([^;}]+)', body):
                d.setdefault(m.group(1), m.group(2).split('/*')[0].strip())
    return by_media


def vars_for(by_media, band):
    """近似级联：base 打底，再叠加「与该带相交」的媒体块（文档顺序覆盖）。
    窄屏里重定义的 --home-* 才会进入窄屏那次求值。"""
    out = dict(by_media.get('(base)', {}))
    mlo, mhi = BAND_RANGE[band]
    for media, d in by_media.items():
        if media == '(base)' or not d:
            continue
        lo, hi = media_range(media)
        if lo < mhi and mlo < hi:
            out.update(d)
    return out


def hover_grows(css_text, sel):
    """该选择器的 :hover / :active 是否缩放或位移 —— 决定「间隙多大才算够」。"""
    base = sel.strip().split(',')[0].strip()
    if not base:
        return False
    for m in re.finditer(re.escape(base) + r'[^{,]*:(hover|active)[^{]*\{([^}]*)\}', css_text):
        if re.search(r'transform:[^;]*(scale|translate)', m.group(2)):
            return True
    return False


def judge(b, h, r, w, zone):
    """返回 (级别, 说明)。级别 None / 'fail' / 'warn'。b/h/r/w = 距底/高/距右/宽。"""
    z0, z1 = zone['bottom'], zone['bottom'] + zone['size']
    h0, h1 = zone['right'], zone['right'] + zone['size']
    if not (r < h1 and r + w > h0):
        return None, '水平方向与保留区不重叠'
    if b >= z1:
        gap = b - z1
        if gap + 0.5 < zone['gap_above']:
            return 'fail', (f'同列堆叠但只隔 {gap:.0f}px，与注入按钮需留 ≥'
                            f'{zone["gap_above"]:.0f}px')
        return None, f'同列堆叠在上方，间隙 {gap:.0f}px'
    if b + h <= z0:
        gap = z0 - (b + h)
        if gap < 0.5:
            return 'fail', '与保留区下缘相切（0px），hover 或位移即重叠'
        if gap + 0.5 < zone['gap_below']:
            return 'warn', f'在主页按钮下方但只隔 {gap:.0f}px，需 ≥{zone["gap_below"]:.0f}px'
        return None, f'放在主页按钮下方，间隙 {gap:.0f}px'
    vo = min(b + h, z1) - max(b, z0)
    ho = min(r + w, h1) - max(r, h0)
    return 'fail', f'与注入的 #home-button 重叠 {vo:.0f}×{ho:.0f}px'


# ---------------------------------------------------------------- 主检查
def check_dir(root: Path):
    css_files = sorted(root.rglob('*.css'))
    html_files = sorted(root.rglob('*.html'))
    rec = {}

    def add(kind, rel, sel, media, stat, msg):
        if not msg:
            return
        r = rec.setdefault((kind, rel, sel, msg),
                           {'kind': kind, 'file': rel, 'sel': sel, 'media': set(),
                            'stat': stat, 'msgs': []})
        r['media'].add(media)
        if msg not in r['msgs']:
            r['msgs'].append(msg)

    global ROOT_VARS
    by_media = collect_root_vars(css_files)

    for css in css_files:
        rel = str(css.relative_to(root))
        css_text = css.read_text(encoding='utf-8')
        for sel, body, media in iter_rules(css_text):
            if 'fixed' not in (prop(body, 'position') or ''):
                continue
            raw_b = prop(body, 'bottom', 'inset-block-end')
            raw_r = prop(body, 'right', 'inset-inline-end')
            if raw_b is None or raw_r is None:
                continue                      # 不是右下角锚定的悬浮层
            bands = media_viewports(media)
            if not bands:
                continue
            grows = hover_grows(css_text, sel)
            touched, unresolved = False, False
            for band in bands:
                ROOT_VARS = vars_for(by_media, band)
                b, r = to_px(raw_b), to_px(raw_r)
                w = to_px(prop(body, 'width')) or DEFAULT_SIZE
                h = to_px(prop(body, 'height')) or w
                if b is None or r is None:
                    unresolved = True
                    continue
                stat = f'bottom={b:.0f}px right={r:.0f}px {w:.0f}×{h:.0f}'
                level, why = judge(b, h, r, w, ZONE[band])
                label = LABEL[band]
                if level:
                    add(level, rel, sel, media, stat, f'{label}：{why}')
                    touched = True
                    continue
                gap_note = re.search(r'间隙 (\d+)px', why or '')
                if grows and gap_note and float(gap_note.group(1)) < 12:
                    add('warn', rel, sel, media, stat,
                        f'{label}：:hover 带 scale/位移，与保留区只隔 {gap_note.group(1)}px，'
                        f'悬停后会压进保留区')
                    touched = True
                    continue
                add('clear', rel, sel, media, stat, f'{label}：{why}')
                touched = True
            if unresolved:
                add('warn', rel, sel, media, f'bottom={raw_b} right={raw_r}',
                    '几何值无法静态折算（含 % / vw / 折不开的 calc），本项**未判定**——'
                    '需在有浏览器的环境由 browser_audit.mjs 量真实矩形')
            elif not touched:
                add('warn', rel, sel, media, f'bottom={raw_b} right={raw_r}',
                    '该规则所属媒体段与已定义视口带无交集，未判定')

    def bucket(kind):
        out, seen = [], set()
        for r in sorted(rec.values(), key=lambda x: (x['file'], x['sel'], x['kind'])):
            key = (kind, r['file'], r['sel'])
            if r['kind'] != kind or key in seen:
                continue
            seen.add(key)
            media = ' / '.join(sorted(r['media']))
            head = f"{r['file']} · {r['sel']} [{media}]"
            same = [x for x in rec.values() if (x['file'], x['sel'], x['kind']) == (r['file'], r['sel'], kind)]
            if kind == 'clear':
                bad = any(x['kind'] in ('fail', 'warn') and (x['file'], x['sel']) == (r['file'], r['sel'])
                          for x in rec.values())
                if bad:
                    continue          # 另一条带已经报了问题，不再贴「不冲突」
                lines = sorted({f'{m}（{x["stat"]}）' for x in same for m in x['msgs']})
                out.append(f"{head} → " + '；'.join(lines))
            else:
                lines = sorted({f'{m}（{x["stat"]}）' for x in same for m in x['msgs']})
                out.append(head + '\n' + '\n'.join(f'      {ln}' for ln in lines))
        return out

    fails, warns, notes = bucket('fail'), bucket('warn'), bucket('clear')
    info = {'css_files': len(css_files), 'html_files': len(html_files),
            'checked': len({(r['file'], r['sel']) for r in rec.values()}),
            'clear': len({(r['file'], r['sel']) for r in rec.values() if r['kind'] == 'clear'})}
    return fails, warns, notes, info


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='右下角保留区检查：悬浮元素与部署时 CI 注入的 #home-button 是否争位')
    ap.add_argument('dir', help='手册目录')
    ap.add_argument('--json', dest='json_out', help='把结果写成 JSON 供报告留存')
    a = ap.parse_args(argv[1:] if argv else None)
    root = Path(a.dir)
    if not root.is_dir():
        print(f'[错误] 目录不存在：{root}')
        return 2

    zone, zone_note = load_zone(find_site_css(root))
    if zone:
        ZONE.update(zone)
    else:
        print('=' * 68)
        print(f'右下角保留区检查  {root}')
        print(f'  结果：SKIP —— {zone_note}')
        print('  （保留区数值不内置：内置一份就等于又抄了一份，漂移会静默通过）')
        if a.json_out:
            Path(a.json_out).write_text(json.dumps(
                {'zone': None, 'status': 'SKIP', 'reason': zone_note,
                 'expected': list(RESERVED_VARS)}, ensure_ascii=False, indent=2), encoding='utf-8')
        return 2

    fails, warns, notes, info = check_dir(root)
    info['clear'] = len(notes)
    print('=' * 68)
    print(f'右下角保留区检查  {root}')
    dz, mz = ZONE['desktop'], ZONE['mobile']
    print(f'  页面 {info["html_files"]} · 样式表 {info["css_files"]} · '
          f'保留区（读自 {ZONE["_source"]}）')
    print(f'    桌面 bottom {dz["bottom"]:.0f}–{dz["bottom"] + dz["size"]:.0f}px'
          f'（锚右 {dz["right"]:.0f}–{dz["right"] + dz["size"]:.0f}px）'
          f' / 窄屏 {mz["bottom"]:.0f}–{mz["bottom"] + mz["size"]:.0f}px'
          f'（锚右 {mz["right"]:.0f}–{mz["right"] + mz["size"]:.0f}px）')
    print('=' * 68)
    if not info['css_files']:
        print('  ⚠ [float-zone] 目录内没有 .css 文件，本检查无事可做（不代表通过）')
    for line in fails:
        print(f'  ✗ [float-zone] {line}')
    for line in warns:
        print(f'  ⚠ [float-zone] {line}')
    for line in notes:
        print(f'  · [float-zone] {line}')
    print('--------------------------------------------------------------------')
    print(f'结果：FAIL {len(fails)} · WARN {len(warns)}'
          f'（右下角 fixed 元素 {info["checked"]} 个已按桌面/窄屏两条带逐个判定，'
          f'{info["clear"]} 个两带都不冲突）')
    if fails:
        print('  修法：让开保留区，或与注入按钮同列堆叠并留 ≥10px；'
              '详见 references/frontend-engineering.md §10')
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(
            {'zone': ZONE, 'fails': fails, 'warns': warns, 'clear': notes, 'info': info},
            ensure_ascii=False, indent=2), encoding='utf-8')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
