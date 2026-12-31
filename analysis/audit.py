# -*- coding: utf-8 -*-
"""
全书校对：扫描 source/ch01–ch10.html，生成校对清单（表 A1–A6）。
输出：校对清单.md 与 analysis/results/audit.json

检查项：
  A1 术语一致性（定义、关键术语出现次数与首次定义位置）
  A2 公式编号连续性 + 正文引用是否有效
  A3 表/图编号连续性 + 交叉引用是否有效
  A4 C 级数据清单（自动检出所有"质量 C""指示性"标注位置）
  A5 章节交叉引用是否有效（第X章 / 表X.X / 图X.X / 式(X.X)）
  A6 参考文献：正文引用的作者-年份 vs 章节末参考表
"""
import html
import json
import os
import re
from collections import defaultdict

BOOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENT = os.path.join(BOOK, "source")
OUT = os.path.join(BOOK, "analysis", "results")
CHAPTERS = sorted(f for f in os.listdir(CONTENT)
                  if re.fullmatch(r"ch\d+\.html", f))


def read_all():
    docs = {}
    for c in CHAPTERS:
        p = os.path.join(CONTENT, c)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                docs[c] = f.read()
    return docs


def strip_tags(h):
    return html.unescape(re.sub(r"<[^>]+>", "", h))


R = {}
docs = read_all()
texts = {k: strip_tags(v) for k, v in docs.items()}

# ---------------------------------------------------------------- A1 术语
TERMS = ["租佃份额", "垄断份额", "不可逆轴", "脆弱性", "组织复杂度", "地缘耦合",
         "代理", "螺旋", "相空间", "熵", "局部可描述性", "反垄断", "半衰期"]
term_report = {}
for t in TERMS:
    hits, first = [], None
    for c in CHAPTERS:
        if c not in texts:
            continue
        n = texts[c].count(t)
        if n:
            hits.append((c, n))
            if first is None:
                first = c
    term_report[t] = {"total": sum(n for _, n in hits), "by_chapter": hits, "first": first}
R["A1_terms"] = term_report

# 定义编号
defs = {}
for c in CHAPTERS:
    if c not in texts:
        continue
    for m in re.finditer(r"定义\s*(\d+\.\d+)", texts[c]):
        defs.setdefault(m.group(1), c)
R["A1_definitions"] = defs

# ---------------------------------------------------------------- A2 公式
formulas = defaultdict(list)   # number -> chapter
formula_refs = defaultdict(list)
for c in CHAPTERS:
    if c not in docs:
        continue
    for m in re.finditer(r'<span class="num">\((\d+\.\d+)\)</span>', docs[c]):
        formulas[m.group(1)].append(c)
    for m in re.finditer(r"式\((\d+\.\d+)\)", texts[c]):
        formula_refs[m.group(1)].append(c)
R["A2_formulas_defined"] = sorted(formulas.keys())
R["A2_formula_refs"] = {k: v for k, v in sorted(formula_refs.items())}
R["A2_refs_missing_def"] = sorted(set(formula_refs) - set(formulas))
# 编号连续性（按章）
cont = {}
for c in CHAPTERS:
    nums = sorted(int(x.split(".")[1]) for x in formulas if c in formulas[x])
    if nums:
        cont[c] = {"numbers": nums, "continuous": nums == list(range(1, len(nums) + 1))}
R["A2_continuity"] = cont

# ---------------------------------------------------------------- A3 表/图
tables, figures = defaultdict(list), defaultdict(list)
tref, fref = defaultdict(list), defaultdict(list)
for c in CHAPTERS:
    if c not in texts:
        continue
    for m in re.finditer(r"表\s*(\d+\.\d+)", texts[c]):
        (tref if texts[c].count("表 " + m.group(1)) else tref)[m.group(1)].append(c)
    for m in re.finditer(r"图\s*(\d+\.\d+)", texts[c]):
        fref[m.group(1)].append(c)
    for m in re.finditer(r'<caption class="cap"><b>表\s*(\d+\.\d+)', docs[c]):
        tables[m.group(1)].append(c)
    for m in re.finditer(r'<b>图\s*(\d+\.\d+)', docs[c]):
        figures[m.group(1)].append(c)
R["A3_tables_defined"] = sorted(tables.keys())
R["A3_figures_defined"] = sorted(figures.keys())
R["A3_table_refs_missing_def"] = sorted(set(tref) - set(tables))
R["A3_figure_refs_missing_def"] = sorted(set(fref) - set(figures))
R["A3_tables_unreferenced"] = sorted(set(tables) - set(tref))
R["A3_figures_unreferenced"] = sorted(set(figures) - set(fref))

# ---------------------------------------------------------------- A4 C级数据
cgrade = []
for c in CHAPTERS:
    if c not in texts:
        continue
    for m in re.finditer(r"[^。；\n]{0,40}(质量等级[：:]\s*C|指示性|质量 C|示意)[^。；\n]{0,40}", texts[c]):
        cgrade.append({"chapter": c, "snippet": m.group(0).strip()[:90]})
R["A4_c_grade"] = cgrade

# ---------------------------------------------------------------- A5 交叉引用
chref = defaultdict(list)
for c in CHAPTERS:
    if c not in texts:
        continue
    for m in re.finditer(r"第\s*(\d+)\s*章", texts[c]):
        chref[m.group(1)].append(c)
R["A5_chapter_refs"] = {k: sorted(set(v)) for k, v in sorted(chref.items())}
R["A5_chapter_refs_invalid"] = sorted(
    n for n in chref if n not in {str(i) for i in range(1, len(CHAPTERS) + 1)})
sec_refs = defaultdict(list)
for c in CHAPTERS:
    if c not in texts:
        continue
    for m in re.finditer(r"§?\s*(\d+\.\d+)", texts[c]):
        sec_refs[m.group(1)].append(c)
R["A5_section_refs"] = {k: sorted(set(v)) for k, v in sorted(sec_refs.items())}

# ---------------------------------------------------------------- A6 参考文献
# 章节文献区标题有两种写法：“本章参考文献”（附录）与“N　本章文献（引用与延伸）”（正文章）。
REF_HEADING = re.compile(r"<h3[^>]*>[^<]*(?:本章文献|本章参考文献)[^<]*</h3>")
REF_DIV = re.compile(r'<div class="refs">(.*?)</div>', re.S)
# 条目形如“Acemoglu, D., & Robinson, J. A. (2012)…”或“★ Cohen, S. B. (2015)…”
REF_ENTRY = re.compile(r"\s*(?:★\s*)?([A-Z][A-Za-z\-]+).*?\((\d{4})")


def parse_refs(block):
    """把 <div class="refs"> 内的条目解析为 {姓氏: {年份}}。"""
    out = defaultdict(set)
    for para in re.findall(r"<p(?:[^>]*)>(.*?)</p>", block, re.S):
        t = strip_tags(para).strip()
        r = REF_ENTRY.match(t)
        if r:
            out[r.group(1)].add(r.group(2))
    return out


cit_by_chap = {}
cit_en = defaultdict(set)
cit_cn = defaultdict(set)
for c in CHAPTERS:
    if c not in texts:
        continue
    per = defaultdict(set)
    for m in re.finditer(r"(?<![A-Za-z\-]\s)([A-Z][A-Za-z\-]+)(?:\s*(?:&|and|等|，|,)\s*[A-Za-z\-]+)?\s*\((\d{4})\)", texts[c]):
        per[m.group(1)].add(m.group(2))
    for m in re.finditer(r"（([A-Z][A-Za-z\-]+)[，,]\s*(\d{4})）", texts[c]):
        per[m.group(1)].add(m.group(2))
    cit_by_chap[c] = per
    for k, v in per.items():
        cit_en[k] |= v

refs_defined = defaultdict(set)
for c in CHAPTERS:
    if c not in docs:
        continue
    m = REF_HEADING.search(docs[c])
    if not m:
        continue
    tail = docs[c][m.end():]
    d = REF_DIV.search(tail)
    block = d.group(1) if d else tail
    for k, v in parse_refs(block).items():
        refs_defined[k] |= v

refs_global = defaultdict(set)
GLOBAL_REF = os.path.join(CONTENT, "back_references.html")
if os.path.exists(GLOBAL_REF):
    with open(GLOBAL_REF, encoding="utf-8") as f:
        gd = f.read()
    d = REF_DIV.search(gd)
    if d:
        refs_global = parse_refs(d.group(1))

R["A6_cited"] = {k: sorted(v) for k, v in sorted(cit_en.items())}
R["A6_defined"] = {k: sorted(v) for k, v in sorted(refs_defined.items())}
R["A6_defined_global"] = {k: sorted(v) for k, v in sorted(refs_global.items())}
R["A6_cited_not_in_chapter"] = sorted(
    "%s: %s(%s)" % (c, a, "/".join(sorted(y)))
    for c, per in cit_by_chap.items() for a, y in per.items() if a not in refs_defined
)
R["A6_cited_not_defined"] = sorted(set(cit_en) - set(refs_defined) - set(refs_global))


# 全书总表内部疑似重复条目（同一著作被列两次）
def _ref_key(text):
    years = tuple(sorted(re.findall(r"(\d{4})", text)))
    parts = [p.strip() for p in text.split(".") if p.strip()]
    # 定位年份所在段，其下一段即著作标题（年份置于末尾时取上一段）
    yi = next((i for i, p in enumerate(parts) if re.search(r"\d{4}", p)), None)
    if yi is None:
        title = ""
    elif yi + 1 < len(parts):
        title = parts[yi + 1]
    else:
        title = parts[yi - 1] if yi > 0 else ""
    title = re.sub(r"[^a-z0-9]", "", title.lower())
    surname = re.match(r"[A-Z][A-Za-z\-]+", text.strip())
    return (surname.group(0) if surname else ""), years, title


dup_groups = []
if refs_global and os.path.exists(GLOBAL_REF):
    entries = [strip_tags(p).strip() for p in
               re.findall(r"<p(?:[^>]*)>(.*?)</p>", REF_DIV.search(gd).group(1), re.S)]
    entries = [e for e in entries if e]
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            ka, kb = _ref_key(entries[i]), _ref_key(entries[j])
            if ka[0] and ka[0] == kb[0] and ka[1] == kb[1]:
                a, b = ka[2], kb[2]
                if a and b and (a == b or a.startswith(b) or b.startswith(a)):
                    dup_groups.append({"a": entries[i][:90], "b": entries[j][:90]})
R["A6_global_duplicates"] = dup_groups
R["A6_global_count"] = len(entries) if refs_global else 0

# ---------------------------------------------------------------- A7 插图文件存在性
img_missing = []
for c in CHAPTERS:
    if c not in docs:
        continue
    for m in re.finditer(r'<img[^>]*src="([^"]+)"', docs[c]):
        src = m.group(1)
        if not os.path.exists(os.path.join(BOOK, src)):
            img_missing.append({"chapter": c, "src": src})
R["A7_images_missing"] = img_missing

# ---------------------------------------------------------------- A8 公式块结构
eq_malformed = []
for c in CHAPTERS:
    if c not in docs:
        continue
    for m in re.finditer(r'<div class="eq">(.*?)</div>', docs[c], re.S):
        blk = m.group(1)
        if 'class="body"' not in blk or 'class="num"' not in blk:
            eq_malformed.append({"chapter": c, "snippet": strip_tags(blk).strip()[:70]})
R["A8_eq_malformed"] = eq_malformed

# ---------------------------------------------------------------- A9 内部/调试字串
BAD_PATTERNS = ["本机", "无网络", "TODO", "FIXME", "XXX", "DEBUG", "localhost",
                "概念概念", "等级等级", "证据证据", "，，", "。。", "、、"]
debug_hits = []
for c in CHAPTERS:
    if c not in texts:
        continue
    for pat in BAD_PATTERNS:
        for m in re.finditer(re.escape(pat), texts[c]):
            s = max(0, m.start() - 18)
            debug_hits.append({"chapter": c, "pattern": pat,
                               "snippet": texts[c][s:m.end() + 22].strip()})
R["A9_debug_strings"] = debug_hits

# ---------------------------------------------------------------- A10 编号前缀一致性
# 块标签形如“警告 8.10.1”“情景 10.8.1”“案例 6.1”“定义 5.3”：章号须等于所在章，
# 警告与情景的三段编号中段须等于所在小节号（内容被搬动后常遗留旧编号）。
LABEL_RE = re.compile(
    r'(?:<span class="bt">|<span class="ct">|<div class="ct">)'
    r"(定义|警告|命题|定理|引理|推论|情景|案例)\s*([A-Za-z0-9]+\.\d+(?:\.\d+)?)"
)
HEAD_RE = re.compile(r"<h[234][^>]*>(\d+\.\d+)")
label_bad = []
for c in CHAPTERS:
    if c not in docs:
        continue
    ch = int(re.match(r"ch(\d+)", c).group(1))
    heads = [(m.start(), m.group(1)) for m in HEAD_RE.finditer(docs[c])]
    for m in LABEL_RE.finditer(docs[c]):
        kind, num = m.group(1), m.group(2)
        sec = None
        for pos, s in heads:
            if pos <= m.start():
                sec = s
            else:
                break
        parts = num.split(".")
        head = parts[0]
        if not head.isdigit() or int(head) != ch:
            label_bad.append({"chapter": c, "section": sec, "label": "%s %s" % (kind, num),
                              "issue": "章号不符"})
        elif kind in ("警告", "情景") and len(parts) == 3 and sec:
            if parts[1] != sec.split(".")[1]:
                label_bad.append({"chapter": c, "section": sec, "label": "%s %s" % (kind, num),
                                  "issue": "节号不符"})
R["A10_label_numbering"] = label_bad

# 同章同类标签重号（两块共用一个编号）
seen_lab = defaultdict(list)
for c in CHAPTERS:
    if c not in docs:
        continue
    for m in LABEL_RE.finditer(docs[c]):
        seen_lab[(c, m.group(1), m.group(2))].append(m.start())
dup_labels = [{"chapter": k[0], "label": "%s %s" % (k[1], k[2]), "count": len(v)}
              for k, v in seen_lab.items() if len(v) > 1]
R["A10_duplicate_labels"] = dup_labels

# ---------------------------------------------------------------- A11 章末文献覆盖
ref_cov = []
for c in CHAPTERS:
    if c not in docs:
        continue
    has_block = bool(REF_HEADING.search(docs[c]))
    cites = sorted(cit_by_chap.get(c, {}))
    ref_cov.append({"chapter": c, "has_refs": has_block, "citations": cites})
R["A11_refs_coverage"] = ref_cov
R["A11_chapters_without_refs"] = [d["chapter"] for d in ref_cov if not d["has_refs"]]
R["A11_chapters_without_refs_but_citing"] = [
    d["chapter"] for d in ref_cov if not d["has_refs"] and d["citations"]
]

# ---------------------------------------------------------------- A12 工作痕迹
# 正文与附录里残留的写作过程语会把读者指向无法核对的内部索引（「提问 47」查不到
# 是什么），或暴露取数动作与生产轮次（「用户导出」）。这类痕迹此前只在人工复读时
# 被发现，故并入自动检查。只查无歧义的模式：结构装置（「本章主提问」「六个提问」）
# 与已定义的证据状态（「素材转述」「待核读」）不进模式表，避免把正常术语报成痕迹。
TRACE = [
    ("访谈轮次编号", r"提问\s?[0-9]{1,2}(?![0-9])"),
    ("取数动作", r"用户导出|用户整理|用户下载"),
]
trace_hits = []
for _tf in sorted(os.listdir(CONTENT)):
    if not _tf.endswith(".html"):
        continue
    with open(os.path.join(CONTENT, _tf), encoding="utf-8") as _fh:
        _tt = html.unescape(re.sub(r"<[^>]+>", "", _fh.read()))
    for _lab, _pat in TRACE:
        for _mm in re.finditer(_pat, _tt):
            trace_hits.append({"file": _tf, "issue": _lab,
                               "text": _tt[max(0, _mm.start() - 18):_mm.start() + 22].replace("\n", " ")})
R["A12_traces"] = {"patterns": [x[0] for x in TRACE], "total": len(trace_hits),
                   "by_label": {k: sum(1 for h in trace_hits if h["issue"] == k)
                                for k in [x[0] for x in TRACE]},
                   "hits": trace_hits}

# ---------------------------------------------------------------- A5 延伸 docs 附录引用
# docs/*.md 不在上面 CHAPTERS 的扫描范围内，悬空的附录引用会长期漏检；此块以
# source/appendix_*.html 的实际结构为准，校验 docs 里「附录 X」「附录 X.N」
# 「表 X.N」「图 X.N」四种指向。系列约定字母是语义槽、允许留空不建，故同一行
# 写明「留空／不建」的字母提及不算悬空。
APPX = sorted(f for f in os.listdir(CONTENT)
              if f.startswith("appendix_") and f.endswith(".html"))
APPX_LETTERS, APPX_SECS, APPX_TABS, APPX_FIGS = set(), set(), set(), set()
for f in APPX:
    with open(os.path.join(CONTENT, f), encoding="utf-8") as fh:
        s = fh.read()
    APPX_LETTERS.add(f[len("appendix_"):-len(".html")].upper())
    for h in re.findall(r"<h3[^>]*>(.*?)</h3>", s, re.S):
        m = re.match(r"([A-Z])\s*\.\s*(\d+)", strip_tags(h).strip())
        if m:
            APPX_SECS.add("%s.%s" % (m.group(1), m.group(2)))
    APPX_TABS |= set(re.findall(r'<caption[^>]*><b>表\s*([A-Z]\.\d+)', s))
    APPX_FIGS |= set(re.findall(r'<b>图\s*([A-Z]\.\d+)', s))
EMPTY_MARK = ("留空", "不建", "未建")
DOCS_DIR = os.path.join(BOOK, "docs")
DOC_FILES = sorted(os.listdir(DOCS_DIR)) if os.path.isdir(DOCS_DIR) else []
docs_bad = []
for f in DOC_FILES:
    if not f.endswith(".md"):
        continue
    with open(os.path.join(DOCS_DIR, f), encoding="utf-8") as fh:
        doc_lines = fh.read().split("\n")
    for i, ln in enumerate(doc_lines, 1):
        for m in re.finditer(r"附录\s*([A-Z])(?!\w)", ln):
            if m.group(1) in APPX_LETTERS or any(k in ln for k in EMPTY_MARK):
                continue
            docs_bad.append({"file": f, "line": i, "issue": "附录字母不存在 " + m.group(1),
                             "text": ln.strip()[:80]})
        for m in re.finditer(r"附录\s*([A-Z])\.(\d+)", ln):
            k = "%s.%s" % (m.group(1), m.group(2))
            if m.group(1) in APPX_LETTERS and k not in APPX_SECS:
                docs_bad.append({"file": f, "line": i, "issue": "附录子节不存在 " + k,
                                 "text": ln.strip()[:80]})
        for pat, valid, vletters, label in ((r"表\s*([A-Z])\.(\d+)", APPX_TABS,
                                            {x.split(".")[0] for x in APPX_TABS}, "附录表号不存在"),
                                           (r"图\s*([A-Z])\.(\d+)", APPX_FIGS,
                                            {x.split(".")[0] for x in APPX_FIGS}, "附录图号不存在")):
            for m in re.finditer(pat, ln):
                k = "%s.%s" % (m.group(1), m.group(2))
                if m.group(1) in vletters and k not in valid:
                    docs_bad.append({"file": f, "line": i, "issue": label + " " + k,
                                     "text": ln.strip()[:80]})
R["A5_docs_appendix"] = {"appendix_files": APPX, "letters": sorted(APPX_LETTERS),
                         "sections": sorted(APPX_SECS), "tables": len(APPX_TABS),
                         "figures": len(APPX_FIGS), "bad": docs_bad}

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "audit.json"), "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- Markdown 报告
L = []
L.append("# 《社会系统熵增螺旋与脆弱性诊断》校对清单\n")
L.append(f"自动生成，覆盖 {len(docs)} 章。原始数据见 `analysis/results/audit.json`。\n")

L.append("## 表 A1　术语与定义一致性\n")
L.append("| 术语 | 出现次数 | 首次出现 | 分布 |")
L.append("|---|---:|---|---|")
for t, v in term_report.items():
    dist = "、".join(f"{c}({n})" for c, n in v["by_chapter"])
    L.append(f"| {t} | {v['total']} | {v['first']} | {dist} |")
L.append("\n**定义编号与所在章：**\n")
L.append("| 定义 | 章 |")
L.append("|---|---|")
for k, v in sorted(defs.items()):
    L.append(f"| 定义 {k} | {v} |")

L.append("\n## 表 A2　公式编号与引用\n")
L.append(f"已定义公式：{', '.join('('+x+')' for x in R['A2_formulas_defined'])}\n")
L.append("| 章 | 公式序号 | 连续？ |")
L.append("|---|---|---|")
for c, v in cont.items():
    L.append(f"| {c} | {v['numbers']} | {'✓' if v['continuous'] else '✗'} |")
L.append(f"\n正文引用但未定义：{R['A2_refs_missing_def'] or '无'}")

L.append("\n## 表 A3　表格与图表编号\n")
L.append(f"已定义表：{', '.join(R['A3_tables_defined'])}\n")
L.append(f"已定义图：{', '.join(R['A3_figures_defined'])}\n")
L.append(f"- 引用但未定义的表：{R['A3_table_refs_missing_def'] or '无'}")
L.append(f"- 引用但未定义的图：{R['A3_figure_refs_missing_def'] or '无'}")
L.append(f"- 定义但正文未引用的表：{R['A3_tables_unreferenced'] or '无'}")
L.append(f"- 定义但正文未引用的图：{R['A3_figures_unreferenced'] or '无'}")

L.append("\n## 表 A4　C 级数据清单（需替换为官方序列）\n")
L.append(f"检出 {len(cgrade)} 处。前 30 处：\n")
L.append("| # | 章 | 片段 |")
L.append("|---:|---|---|")
for i, d in enumerate(cgrade[:30], 1):
    L.append(f"| {i} | {d['chapter']} | {d['snippet']} |")

L.append("\n## 表 A5　章节交叉引用\n")
L.append(f"- 引用到的章：{', '.join(sorted(R['A5_chapter_refs'], key=lambda x:int(x)))}")
L.append(f"- 无效章节引用：{R['A5_chapter_refs_invalid'] or '无'}")
L.append(f"- 引用到的小节号数：{len(sec_refs)} 个")

L.append("\n## 表 A6　参考文献\n")
L.append(f"- 全书总表条目数：{R['A6_global_count']}")
L.append(f"- 正文引用作者数：{len(R['A6_cited'])}；章末文献作者数：{len(R['A6_defined'])}；总表作者数：{len(R['A6_defined_global'])}")
L.append(f"- 正文引用但本章文献未列出的作者：{R['A6_cited_not_in_chapter'] or '无'}")
L.append(f"- 正文引用但全书均未定义的作者：{R['A6_cited_not_defined'] or '无'}")
L.append(f"- 总表疑似重复条目：{len(R['A6_global_duplicates'])} 组")
for d in R["A6_global_duplicates"]:
    L.append(f"  - A: {d['a']}")
    L.append(f"    B: {d['b']}")

L.append("\n## 表 A7　插图文件存在性\n")
L.append(f"缺失的插图文件：{R['A7_images_missing'] or '无'}")

L.append("\n## 表 A8　公式块结构\n")
L.append(f"缺少 body/num 的公式块：{R['A8_eq_malformed'] or '无'}")

L.append("\n## 表 A9　内部／调试字串扫描\n")
L.append(f"检出的内部或调试字串（应为空）：{R['A9_debug_strings'] or '无'}")

L.append("\n## 表 A10　块标签编号一致性\n")
L.append(f"- 编号与所在章／节不符：{len(label_bad)} 处")
for d in label_bad:
    L.append(f"  - {d['chapter']}（{d['section']} 节）{d['label']}：{d['issue']}")
L.append(f"- 同章同类重号：{R['A10_duplicate_labels'] or '无'}")

L.append("\n## 表 A11　章末文献覆盖\n")
L.append(f"- 无章末文献区的章：{R['A11_chapters_without_refs'] or '无'}")
L.append(f"- 其中正文有作者—年份引用却无文献区：{R['A11_chapters_without_refs_but_citing'] or '无'}")

L.append("\n## 表 A5-1　docs 附录引用（A5 延伸）\n")
L.append(f"- 附录文件：{', '.join(R['A5_docs_appendix']['appendix_files']) or '无'}；字母 {', '.join(R['A5_docs_appendix']['letters']) or '无'}")
L.append(f"- 已核结构：子节 {len(R['A5_docs_appendix']['sections'])} 个、表 {R['A5_docs_appendix']['tables']} 个、图 {R['A5_docs_appendix']['figures']} 个")
L.append(f"- docs 中悬空的附录引用：{len(R['A5_docs_appendix']['bad'])} 处")
for d in R["A5_docs_appendix"]["bad"]:
    L.append(f"  - `{d['file']}` L{d['line']} {d['issue']}：{d['text']}")

with open(os.path.join(BOOK, "校对清单.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(L))

print("=== 校对摘要 ===")
print("公式：", R["A2_formulas_defined"])
print("公式引用缺失定义：", R["A2_refs_missing_def"])
print("表：", R["A3_tables_defined"])
print("图：", R["A3_figures_defined"])
print("表引用缺失：", R["A3_table_refs_missing_def"], "图引用缺失：", R["A3_figure_refs_missing_def"])
print("未引用表：", R["A3_tables_unreferenced"], "未引用图：", R["A3_figures_unreferenced"])
print("C 级片段数：", len(cgrade))
print("无效章引用：", R["A5_chapter_refs_invalid"])
print("引用未列文献（章末）：", R["A6_cited_not_in_chapter"])
print("引用未列文献（全书）：", R["A6_cited_not_defined"])
print("总表条目数：", R["A6_global_count"], "疑似重复：", len(R["A6_global_duplicates"]))
print("缺失插图文件：", R["A7_images_missing"])
print("异常公式块：", R["A8_eq_malformed"])
print("内部／调试字串：", R["A9_debug_strings"])
print("编号不符：", R["A10_label_numbering"], "重号：", R["A10_duplicate_labels"])
print("无章末文献区的章：", R["A11_chapters_without_refs"],
      "其中有引用的：", R["A11_chapters_without_refs_but_citing"])
print("docs 悬空附录引用：", R["A5_docs_appendix"]["bad"] or "无")
print("工作痕迹：", R["A12_traces"]["total"], "处", R["A12_traces"]["by_label"])
print("wrote 校对清单.md")