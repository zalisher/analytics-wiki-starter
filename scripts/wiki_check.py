#!/usr/bin/env python3
"""OpenWiki-style finalizer for this knowledge base (stdlib only).

Validates OKF v0.2 front matter, source evidence, and internal links, then
synchronizes one index.md per wiki directory. `--check` validates without writing.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".githooks", ".cursor", ".claude", "sources", "scripts", "tracker", "__pycache__"}
RESERVED = {"index.md", "log.md", "INSTRUCTIONS.md", "README.md", "hw2-report.md"}
AGENT_FILES = {"AGENTS.md", "CLAUDE.md"}
PAGE_SUFFIXES = {".md", ".sql", ".yaml", ".yml"}
REQUIRED = ["type", "description", "status", "sources"]
STATUSES = {"draft", "stable", "deprecated"}
LEGACY_STATUSES = {"current", "approved", "needs-review"}
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
KEY_RE = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$")
EXTERNAL = ("http://", "https://", "mailto:", "#")
INDEX_FILES_HEADING = "# Файлы"
INDEX_DIRS_HEADING = "# Папки"


def split_top(text):
    parts, depth, quote, buf = [], 0, None, ""
    for ch in text:
        if quote:
            buf += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(buf.strip())
            buf = ""
            continue
        buf += ch
    if buf.strip():
        parts.append(buf.strip())
    return parts


def parse_value(raw):
    value = (raw or "").strip()
    if value.startswith("[") and value.endswith("]"):
        return [parse_value(x) for x in split_top(value[1:-1])]
    if value.startswith("{") and value.endswith("}"):
        mapping = {}
        for item in split_top(value[1:-1]):
            key, _, val = item.partition(":")
            mapping[key.strip()] = parse_value(val)
        return mapping
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_block(lines):
    """Restricted YAML: top-level keys, flow lists/maps, block lists of scalars or mappings."""
    meta, i = {}, 0
    while i < len(lines):
        m = KEY_RE.match(lines[i])
        i += 1
        if not m:
            continue
        key, raw = m.group(1), m.group(2)
        if raw:
            meta[key] = parse_value(raw)
            continue
        items = []
        while i < len(lines) and (not lines[i].strip() or lines[i][0] in " \t-"):
            stripped = lines[i].strip()
            if stripped.startswith("- "):
                body = stripped[2:].strip()
                km = KEY_RE.match(body)
                items.append({km.group(1): parse_value(km.group(2))} if km else parse_value(body))
            elif stripped and items and isinstance(items[-1], dict):
                km = KEY_RE.match(stripped)
                if km:
                    items[-1][km.group(1)] = parse_value(km.group(2))
            i += 1
        meta[key] = items
    return meta


def split_page(path, text):
    """Return (metadata or None, body)."""
    if path.suffix == ".md":
        if not text.startswith("---\n"):
            return None, text
        end = text.find("\n---", 4)
        if end == -1:
            return None, text
        return parse_block(text[4:end].splitlines()), text[end + 4:]
    if path.suffix == ".sql":
        header = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if not stripped.startswith("--"):
                break
            header.append(stripped[2:].removeprefix(" "))
        return parse_block(header) or None, text
    if path.suffix in {".yaml", ".yml"}:
        lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
        return parse_block(lines) or None, text
    return None, text


def first_h1(body):
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None


def title_of(path, meta, body):
    title = meta.get("title") if isinstance(meta.get("title"), str) else ""
    return title or (first_h1(body) if path.suffix == ".md" else None) or path.stem


def relative_links(text):
    text = CODE_RE.sub("", text)
    return [l for l in LINK_RE.findall(text) if not l.startswith(EXTERNAL)]


def resolve_link(page, link):
    return (page.parent / link.split("#")[0]).resolve()


def in_skipped_dir(rel):
    return any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1])


def collect_pages():
    pages = []
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if not p.is_file() or p.suffix not in PAGE_SUFFIXES or in_skipped_dir(rel):
            continue
        if p.name in RESERVED or p.name in AGENT_FILES or p.name.startswith("."):
            continue
        pages.append(p)
    return pages


def validate_page(p, meta, body, errors, warnings):
    rel = p.relative_to(ROOT)
    concept = p.suffix == ".md"
    if not meta:
        errors.append(f"{rel}: нет шапки с метаданными")
        return
    missing = [k for k in REQUIRED if not meta.get(k)]
    if missing:
        errors.append(f"{rel}: не заполнены поля {', '.join(missing)}")
    if concept and not meta.get("title"):
        warnings.append(f"{rel}: нет title, в индексе будет H1")
    status = meta.get("status")
    if status and status not in STATUSES:
        if status in LEGACY_STATUSES:
            warnings.append(f"{rel}: устаревший status '{status}', ожидается draft | stable | deprecated")
        else:
            errors.append(f"{rel}: недопустимый status '{status}'")
    tags = meta.get("tags")
    if tags is not None and (not isinstance(tags, list) or not all(isinstance(t, str) and t for t in tags)):
        errors.append(f"{rel}: tags должен быть списком непустых строк")
    if "updated" in meta:
        warnings.append(f"{rel}: устаревшее поле updated, используй generated: {{by, at}}")
    generated = meta.get("generated")
    if generated is not None:
        if not isinstance(generated, dict) or not generated.get("by"):
            errors.append(f"{rel}: generated должен быть {{by, at}} с непустым by")
        elif generated.get("at") and not ISO_RE.match(generated["at"]):
            errors.append(f"{rel}: generated.at должен быть ISO 8601 с часовым поясом")
    sources = meta.get("sources")
    if sources and not isinstance(sources, list):
        errors.append(f"{rel}: sources должен быть списком")
    elif sources:
        for entry in sources:
            if isinstance(entry, str):
                warnings.append(f"{rel}: источник '{entry}' без id/resource (устаревший формат)")
                resource = entry
            elif isinstance(entry, dict) and entry.get("resource"):
                resource = entry["resource"]
            else:
                errors.append(f"{rel}: у источника нет resource")
                continue
            if not (ROOT / resource.removeprefix("repo://")).exists():
                errors.append(f"{rel}: источник не найден -> {resource}")
    wiki_links = [
        l for l in relative_links(body)
        if "sources/" not in l.split("#")[0] and resolve_link(p, l) != p.resolve()
    ]
    if not wiki_links:
        (errors if concept else warnings).append(f"{rel}: в тексте нет ни одной ссылки на другую страницу вики")


def render_index(directory, pages, meta_by_page, is_root):
    files = [p for p in pages if p.parent == directory]
    subdirs = sorted({
        p.relative_to(directory).parts[0]
        for p in pages
        if p.parent != directory and directory in p.parents
    })
    lines = ["---", 'okf_version: "0.2"', "---", ""] if is_root else []
    if files:
        lines += [INDEX_FILES_HEADING, ""]
        for p in sorted(files, key=lambda x: x.name):
            meta, body = meta_by_page[p]
            label = title_of(p, meta, body).replace("[", "\\[").replace("]", "\\]")
            lines.append(f"- [{label}]({p.name}) - {meta.get('description', '')}")
        lines.append("")
    if subdirs:
        lines += [INDEX_DIRS_HEADING, ""]
        lines += [f"- [{d}]({d}/)" for d in subdirs]
        lines.append("")
    return "\n".join(lines)


def main():
    check_only = "--check" in sys.argv
    errors, warnings = [], []
    pages = collect_pages()
    meta_by_page = {}
    for p in pages:
        meta, body = split_page(p, p.read_text(encoding="utf-8"))
        meta_by_page[p] = (meta or {}, body)
        validate_page(p, meta, body, errors, warnings)

    directories = {ROOT} | {d for p in pages for d in p.parents if ROOT in d.parents}
    for directory in sorted(directories):
        rendered = render_index(directory, pages, meta_by_page, directory == ROOT)
        target = directory / "index.md"
        current = target.read_text(encoding="utf-8") if target.exists() else None
        if current == rendered:
            continue
        if check_only:
            errors.append(f"{target.relative_to(ROOT)}: индекс устарел, запусти без --check")
        else:
            target.write_text(rendered, encoding="utf-8")

    linkable = set(pages)
    linkable |= {d / "index.md" for d in directories}
    for name in ("log.md", "INSTRUCTIONS.md", "AGENTS.md", "CLAUDE.md"):
        if (ROOT / name).exists():
            linkable.add(ROOT / name)
    linkable |= set((ROOT / "tracker").rglob("*.md"))
    inbound = {p.resolve(): set() for p in pages}
    for page in sorted(linkable):
        if not page.exists():
            continue
        for link in relative_links(page.read_text(encoding="utf-8")):
            target = resolve_link(page, link)
            if not target.exists():
                errors.append(f"{page.relative_to(ROOT)}: битая ссылка -> {link}")
            elif target in inbound and page.name != "index.md" and target != page.resolve():
                inbound[target].add(page)
    for target, linked_from in inbound.items():
        if not linked_from:
            warnings.append(f"{target.relative_to(ROOT)}: на страницу никто не ссылается, кроме индекса")

    for w in warnings:
        print(f"WARN  {w}")
    if errors:
        print("WIKI CHECK FAILED:")
        for e in errors:
            print(f" - {e}")
        sys.exit(1)
    print(f"WIKI CHECK OK: {len(pages)} pages, {len(directories)} indexes, {len(warnings)} warnings.")


if __name__ == "__main__":
    main()
