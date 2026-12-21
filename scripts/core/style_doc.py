"""STYLE.md 结构与内容校验：五节齐全、无模板占位符、分章画面含三行。"""
import re

REQUIRED_SECTIONS = ["风格", "规格与品牌", "版式分区与常驻框架", "全局运动语法", "分章画面"]
CHAPTER_ITEM = re.compile(r"^\s*-\s+\*\*.+\*\*")
CHAPTER_FIELDS = ["画面：", "动效：", "素材："]


def parse_sections(text):
    """按二级标题切分，返回 [(标题, 正文)]。"""
    sections = []
    cur_title = None
    cur_lines = []
    for line in text.splitlines():
        if line.startswith("## "):
            if cur_title is not None:
                sections.append((cur_title, "\n".join(cur_lines).strip()))
            cur_title = line[3:].strip()
            cur_lines = []
        elif cur_title is not None:
            cur_lines.append(line)
    if cur_title is not None:
        sections.append((cur_title, "\n".join(cur_lines).strip()))
    return sections


def check_text(text):
    """返回错误列表（空列表为通过）。"""
    errs = []
    if not (text or "").strip():
        return ["STYLE.md 为空"]
    if "{{" in text or "}}" in text:
        errs.append("STYLE.md 仍有模板占位符 {{ }}，按 skills/kivi-design/references/style-template.md 填完")
    sections = parse_sections(text)
    titles = [t for t, _ in sections]
    bodies = {}
    for name in REQUIRED_SECTIONS:
        hit = next((i for i, t in enumerate(titles) if name in t), None)
        if hit is None:
            errs.append("缺小节：%s" % name)
            continue
        body = sections[hit][1]
        if not body.strip():
            errs.append("小节「%s」内容为空" % name)
            continue
        bodies[name] = body
    chapter_body = bodies.get("分章画面", "")
    if chapter_body:
        if not any(CHAPTER_ITEM.match(x) for x in chapter_body.splitlines()):
            errs.append("分章画面缺章节条目：每章写成 `- **章节名**（id）｜起句「…」`")
        for field in CHAPTER_FIELDS:
            if field not in chapter_body:
                errs.append("分章画面缺「%s」行" % field.rstrip("："))
    return errs


def check_file(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return ["读不到 STYLE.md：%s" % e]
    return check_text(text)
