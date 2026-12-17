#!/usr/bin/env python3
r"""
ECSHub automatic updater

Scans only first year/, second year/, and third year/ and automatically:
1. Updates ONLY the existing `const fileTree = ...;` data inside index.html.
2. Ensures the <noscript> fallback links to catalog.html.
3. Generates catalog.html with direct HTML links to every content file.
4. Generates sitemap.xml with the homepage, catalog, and all content files.
5. Generates llms.txt with a year -> semester -> subject map and direct URLs.

The normal ECSHub JavaScript UI, CSS, and application behavior are preserved.
Run from the repository root with: python update.py
"""

from pathlib import Path
from datetime import datetime
from urllib.parse import quote
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape
import json
import os
import re
import sys
import tempfile

# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent
INDEX_FILE = ROOT / "index.html"
SITEMAP_FILE = ROOT / "sitemap.xml"
CATALOG_FILE = ROOT / "catalog.html"
LLMS_FILE = ROOT / "llms.txt"

# Keep Windows backups in E:\backups when E:\ is available; otherwise fall back
# to the OS temp directory (on Linux GitHub Actions and machines without E:\)
# so we never create a backup folder inside the repository or crash on missing E:\.
if os.name == "nt" and Path("E:\\").exists():
    BACKUP_DIR = Path(r"E:\backups")
else:
    BACKUP_DIR = Path(tempfile.gettempdir()) / "ecshub-backups"

SCAN_ROOTS = ["first year", "second year", "third year"]
SITE_URL = "https://ecshub4u.github.io/ecshub/"

IGNORED_NAMES = {
    ".git",
    ".github",
    ".gitignore",
    ".gitattributes",
    ".DS_Store",
    "Thumbs.db",
    "__pycache__",
}
IGNORED_EXTENSIONS = {".tmp", ".temp", ".bak", ".swp", ".swo"}

EXTENSION_TYPES = {
    ".pdf": "pdf",
    ".doc": "doc",
    ".docx": "docx",
    ".ppt": "ppt",
    ".pptx": "pptx",
    ".txt": "txt",
    ".html": "html",
    ".htm": "html",
    ".js": "js",
    ".css": "css",
    ".py": "py",
    ".c": "c",
    ".h": "h",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".java": "java",
    ".sql": "sql",
    ".json": "json",
    ".xml": "xml",
    ".csv": "csv",
    ".jpg": "jpg",
    ".jpeg": "jpg",
    ".png": "png",
    ".gif": "gif",
    ".webp": "webp",
    ".svg": "svg",
    ".bmp": "bmp",
    ".ico": "ico",
    ".exe": "exe",
    ".zip": "zip",
    ".rar": "rar",
    ".7z": "7z",
}

SUBJECT_ICONS = {
    "aptitude": "fa-solid fa-calculator",
    "constitution of india": "fa-solid fa-scale-balanced",
    "digital electronics and microprocessors": "fa-solid fa-microchip",
    "english for communication-i": "fa-solid fa-comments",
    "english for communication-ii": "fa-solid fa-comments",
    "introduction to iks in science": "fa-solid fa-atom",
    "introduction to web design": "devicon-html5-plain",
    "numerical methods": "fa-solid fa-square-root-variable",
    "office automation": "fa-solid fa-briefcase",
    "oop’s with c++-i": "devicon-cplusplus-plain",
    "oops with c++-i": "devicon-cplusplus-plain",
    "oops with c++-ii": "devicon-cplusplus-plain",
    "advanced web designing": "devicon-bootstrap-plain",
    "advanced python programming": "fa-brands fa-python",
    "python programming-i": "fa-brands fa-python",
    "python programming -ii": "fa-brands fa-python",
    "database management systems": "fa-solid fa-database",
    "data structures using c++": "devicon-cplusplus-plain",
    "operating systems": "fa-solid fa-server",
    "reading texts in indian english-i": "fa-solid fa-book-open",
    "reading texts in indian english-ii": "fa-solid fa-book-open",
    "statistics for data science  i": "fa-solid fa-chart-line",
    "statistics for data science - ii": "fa-solid fa-chart-line",
    "yoga education": "fa-solid fa-om",
    "computer networks": "fa-solid fa-network-wired",
    "core java": "fa-brands fa-java",
    "relational database management system": "fa-solid fa-table-list",
    "software testing and quality assurance": "fa-solid fa-bug",
    "software engineering": "fa-solid fa-gears",
    "environmental studies": "fa-solid fa-leaf",
    "introduction to microcontroller and embedded system": "fa-solid fa-robot",
    "soft skin and personality development": "fa-solid fa-user-tie",
}


# ============================================================
# FILE TREE (existing ECSHub JavaScript data)
# ============================================================

def is_ignored(path: Path) -> bool:
    return (
        path.name in IGNORED_NAMES
        or path.name.startswith(".")
        or (path.is_file() and path.suffix.lower() in IGNORED_EXTENSIONS)
    )


def is_ignored_in_tree(path: Path, root: Path) -> bool:
    """Return True if path or any ancestor inside root is ignored."""
    current = path
    while True:
        if is_ignored(current):
            return True
        if current == root or current.parent == current:
            break
        current = current.parent
    return False


def children(path: Path):
    items = [p for p in path.iterdir() if not is_ignored(p)]
    return sorted(items, key=lambda p: (p.is_file(), p.name.casefold()))


def file_type(path: Path) -> str:
    return EXTENSION_TYPES.get(path.suffix.lower(), "file")


def folder_tree(path: Path):
    result = {"type": "folder"}
    for item in children(path):
        if item.is_dir():
            result[item.name] = folder_tree(item)
        else:
            result[item.name] = file_type(item)
    return result


def subject_tree(path: Path):
    files = {}
    for item in children(path):
        if item.is_dir():
            files[item.name] = folder_tree(item)
        else:
            files[item.name] = file_type(item)
    return {
        "type": "subject",
        "icon": SUBJECT_ICONS.get(path.name.casefold(), "fa-solid fa-folder-open"),
        "files": files,
    }


def year_tree(path: Path):
    result = {}
    for item in children(path):
        if item.is_dir():
            if item.name.casefold().startswith("sem "):
                semester = {}
                for subject_or_file in children(item):
                    if subject_or_file.is_dir():
                        semester[subject_or_file.name] = subject_tree(subject_or_file)
                    else:
                        semester[subject_or_file.name] = file_type(subject_or_file)
                result[item.name] = semester
            else:
                result[item.name] = folder_tree(item)
        else:
            result[item.name] = file_type(item)
    return result


def build_file_tree():
    tree = {}
    for name in SCAN_ROOTS:
        path = ROOT / name
        if not path.exists():
            print(f"WARNING: {name}/ not found")
            tree[name] = {}
        elif not path.is_dir():
            print(f"WARNING: {name} exists but is not a folder")
            tree[name] = {}
        else:
            tree[name] = year_tree(path)
    return tree


def collect_content_files():
    """Return every non-ignored file beneath the three study-year folders."""
    files = []
    for root_name in SCAN_ROOTS:
        root = ROOT / root_name
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and not is_ignored_in_tree(path, root):
                files.append(path)
    return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix().casefold())


# ============================================================
# PATHS AND SMALL FILE HELPERS
# ============================================================

def url_encode_path(relative_path: Path) -> str:
    """Percent-encode special characters while preserving '/' path separators."""
    return quote(relative_path.as_posix(), safe="/-._~")


def relative_url(path: Path) -> str:
    return url_encode_path(path.relative_to(ROOT))


def public_url(path: Path) -> str:
    return SITE_URL.rstrip("/") + "/" + relative_url(path)


def write_if_changed(path: Path, content: str) -> bool:
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


# ============================================================
# INDEX.HTML UPDATE
# ============================================================

def _find_json_object_end(text: str, start: int) -> int:
    """Find the matching } for a JSON object, respecting quoted strings."""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        else:
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return index + 1
    raise RuntimeError("Malformed fileTree object: no matching closing brace found.")


def add_catalog_link_to_noscript(original: str) -> str:
    """Ensure the <noscript> fallback includes a direct link to catalog.html."""
    noscript_match = re.search(
        r"<noscript>.*?<p>This site needs JavaScript enabled.*?</noscript>",
        original,
        flags=re.DOTALL,
    )
    if not noscript_match or 'href="catalog.html"' in noscript_match.group(0):
        return original

    fallback_match = re.search(
        r"(?m)^(\s*)<p>This site needs JavaScript enabled",
        noscript_match.group(0),
    )
    if not fallback_match:
        return original

    insert_at = noscript_match.start() + fallback_match.start()
    indent = fallback_match.group(1)
    link = (
        f'{indent}<p><a href="catalog.html">Browse all ECSHub study material '
        '(static file index)</a></p>\n'
    )
    return original[:insert_at] + link + original[insert_at:]


def add_catalog_link_to_sidebar_footer(original: str) -> str:
    """Ensure the visible sidebar footer has one direct link to catalog.html."""
    footer_match = re.search(
        r'(<div\s+class=["\']sidebar-footer["\'][^>]*>)(.*?)(</div>)',
        original,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if not footer_match:
        # Do not break an update if a future UI revision removes the footer.
        return original

    footer_body = footer_match.group(2)
    if re.search(r'href=["\']catalog\.html["\']', footer_body, flags=re.IGNORECASE):
        return original

    link = (
        ' · <a href="catalog.html" '
        'style="color:inherit;text-decoration:underline;text-underline-offset:2px;">'
        'All Files Index</a>'
    )
    updated_body = footer_body.rstrip() + link
    replacement = footer_match.group(1) + updated_body + footer_match.group(3)
    return original[:footer_match.start()] + replacement + original[footer_match.end():]


def update_index(original: str, tree: dict) -> str:
    """Update fileTree and ensure catalog links in the noscript fallback and visible footer."""
    marker = re.search(r"const\s+fileTree\s*=\s*", original)
    if not marker or marker.end() >= len(original) or original[marker.end()] != "{":
        raise RuntimeError(
            "Could not find `const fileTree = { ... };` in index.html. "
            "No index.html changes were made."
        )

    obj_start = marker.end()
    obj_end = _find_json_object_end(original, obj_start)
    tail_match = re.match(r"\s*;", original[obj_end:])
    after = obj_end + (tail_match.end() if tail_match else 0)
    closing = original[obj_end:after] or ";"

    data = json.dumps(tree, ensure_ascii=False, separators=(",", ":"))
    replacement = original[marker.start():marker.end()] + data + closing
    updated = original[:marker.start()] + replacement + original[after:]
    updated = add_catalog_link_to_noscript(updated)
    return add_catalog_link_to_sidebar_footer(updated)


# ============================================================
# STATIC CATALOG.HTML
# ============================================================

CATALOG_CSS = """
:root{color-scheme:light;--green:#008069;--ink:#182126;--muted:#65747b;--line:#e6ecef;--soft:#f5f8f8}
*{box-sizing:border-box}
body{margin:0;background:#fff;color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:28px 20px;background:var(--soft);border-bottom:1px solid var(--line)}
.container{width:min(100% - 32px,1000px);margin:0 auto}
h1{margin:0 0 6px;font-size:clamp(26px,4vw,36px);line-height:1.2}
.subtitle{margin:0;color:var(--muted)}
nav{margin-top:14px;font-size:14px}
a{color:var(--green);text-decoration:none;overflow-wrap:anywhere}
a:hover{text-decoration:underline}
main{padding:24px 0 48px}
.year{margin:0 0 28px}
.year>h2{margin:0 0 12px;padding-bottom:8px;border-bottom:2px solid var(--green);font-size:24px}
.folder{margin:12px 0 12px 16px;padding-left:16px;border-left:2px solid var(--line)}
.folder-title{font-weight:650;margin:7px 0}
ul.files{list-style:disc;margin:4px 0 10px 22px;padding:0}
ul.files li{padding:3px 0}
footer{padding:18px 0;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
""".strip()


def render_folder(directory: Path, files: list[Path]) -> str:
    """Render a static nested list. All links exist in the raw HTML source."""
    direct_files = [p for p in files if p.parent == directory]
    subdirs = [p for p in children(directory) if p.is_dir()]
    parts = []

    if direct_files:
        parts.append('<ul class="files">')
        for path in direct_files:
            label = html_escape(path.name)
            href = html_escape(relative_url(path), quote=True)
            parts.append(f'<li><a href="{href}">{label}</a></li>')
        parts.append("</ul>")

    for subdir in subdirs:
        subdir_files = [p for p in files if subdir == p or subdir in p.parents]
        if not subdir_files:
            continue
        name = html_escape(subdir.name)
        nested = render_folder(subdir, subdir_files)
        parts.append(
            '<div class="folder">'
            f'<div class="folder-title">{name}</div>{nested}'
            "</div>"
        )

    return "\n".join(parts)


def generate_catalog(files: list[Path]) -> str:
    total = len(files)
    lines = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8">',
        '  <meta name="viewport" content="width=device-width, initial-scale=1">',
        "  <title>All Files Index | ECSHub</title>",
        '  <meta name="description" content="Browse direct links to ECSHub B.Sc. ECS syllabi, notes, previous year question papers, practicals and study files, organized by year and semester.">',
        f'  <link rel="canonical" href="{SITE_URL.rstrip("/")}/catalog.html">',
        f"  <style>{CATALOG_CSS}</style>",
        "</head>",
        "<body>",
        '<header><div class="container">',
        "  <h1>ECSHub — All Files Index</h1>",
        '  <p class="subtitle">Direct links to study material, organized by year, semester and subject.</p>',
        '  <nav><a href="./">← Back to ECSHub homepage</a> · <a href="sitemap.xml">Sitemap</a> · <a href="llms.txt">llms.txt</a></nav>',
        "</div></header>",
        '<main class="container">',
        f"  <p>{total} files are listed below. These links are included directly in this HTML page and do not require JavaScript.</p>",
    ]

    for root_name in SCAN_ROOTS:
        root = ROOT / root_name
        if not root.is_dir():
            continue
        root_files = [p for p in files if root == p or root in p.parents]
        if not root_files:
            continue
        lines.append('<section class="year">')
        lines.append(f"  <h2>{html_escape(root_name)}</h2>")
        lines.append(render_folder(root, root_files))
        lines.append("</section>")

    lines.extend([
        "</main>",
        '<footer><div class="container">ECSHub · Free B.Sc. Entire Computer Science study material</div></footer>',
        "</body>",
        "</html>",
        "",
    ])
    return "\n".join(lines)


# ============================================================
# SITEMAP.XML
# ============================================================

def generate_sitemap(files: list[Path]) -> tuple[str, int]:
    """Generate sitemap.xml without fabricating lastmod dates."""
    urls = {SITE_URL.rstrip("/") + "/", SITE_URL.rstrip("/") + "/catalog.html"}
    urls.update(public_url(path) for path in files)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for url in sorted(urls):
        lines.extend(["  <url>", f"    <loc>{xml_escape(url)}</loc>", "  </url>"])
    lines.append("</urlset>")
    return "\n".join(lines) + "\n", len(urls)


# ============================================================
# LLMS.TXT
# ============================================================

def llms_group_for_file(path: Path):
    parts = path.relative_to(ROOT).parts
    year = parts[0] if parts else "Other files"

    if len(parts) >= 2 and parts[1].casefold().startswith("sem "):
        semester = parts[1]
        if len(parts) >= 4:
            subject = parts[2]
            item_label = " / ".join(parts[3:])
        else:
            subject = "General files"
            item_label = " / ".join(parts[2:]) if len(parts) > 2 else path.name
    elif len(parts) >= 3:
        semester = "Other folders"
        subject = parts[1]
        item_label = " / ".join(parts[2:])
    else:
        semester = "Other files"
        subject = "General files"
        item_label = " / ".join(parts[1:]) if len(parts) > 1 else path.name

    return year, semester, subject, item_label or path.name


def generate_llms_txt(files: list[Path]) -> str:
    grouped = {}
    for path in files:
        year, semester, subject, label = llms_group_for_file(path)
        grouped.setdefault(year, {}).setdefault(semester, {}).setdefault(subject, []).append((label, path))

    lines = [
        "# ECSHub",
        "",
        "> ECSHub is a free study-material portal for B.Sc. Entire Computer Science (ECS) students. It provides syllabus PDFs, notes, previous-year question papers, practical material and question banks organized by year, semester and subject.",
        "",
        "## Main resources",
        f"- Homepage: {SITE_URL}",
        f"- Complete static file catalog: {SITE_URL.rstrip('/')}/catalog.html",
        f"- Sitemap: {SITE_URL.rstrip('/')}/sitemap.xml",
        "",
        "## Study material",
        "",
    ]

    for year in sorted(grouped, key=str.casefold):
        lines.extend([f"### {year}", ""])
        for semester in sorted(grouped[year], key=str.casefold):
            lines.extend([f"#### {semester}", ""])
            for subject in sorted(grouped[year][semester], key=str.casefold):
                lines.append(f"- **{subject}**")
                for label, path in sorted(grouped[year][semester][subject], key=lambda item: item[0].casefold()):
                    markdown_label = label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
                    lines.append(f"  - [{markdown_label}]({public_url(path)})")
                lines.append("")

    lines.extend([
        "## Usage notes",
        "- Use the complete catalog for a plain-HTML list of all available files.",
        "- File URLs are direct links and can be opened without using the ECSHub JavaScript interface.",
        "- The catalog, sitemap and this file are regenerated from the repository folders during the GitHub Actions deployment workflow.",
        "",
    ])
    return "\n".join(lines)


# ============================================================
# BACKUP
# ============================================================

def create_index_backup(original: str) -> Path:
    backup_root = BACKUP_DIR
    try:
        backup_root.mkdir(parents=True, exist_ok=True)
    except OSError:
        backup_root = Path(tempfile.gettempdir()) / "ecshub-backups"
        backup_root.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%d%b%y-%Hhr%Mmin")
    backup = backup_root / f"index-{timestamp}.html"
    counter = 2
    while backup.exists():
        backup = backup_root / f"index-{timestamp}-{counter}.html"
        counter += 1
    backup.write_text(original, encoding="utf-8")
    return backup


# ============================================================
# MAIN
# ============================================================

def main():
    print("==============================================")
    print(" ECSHub - Automatic Website Updater")
    print("==============================================\n")

    if not INDEX_FILE.is_file():
        print("ERROR: index.html was not found.")
        print(f"Expected location: {INDEX_FILE}")
        sys.exit(1)

    print("Scanning study folders:")
    for name in SCAN_ROOTS:
        print(f"  {name}/")
    print()

    original_index = INDEX_FILE.read_text(encoding="utf-8")
    tree = build_file_tree()
    updated_index = update_index(original_index, tree)
    index_changed = updated_index != original_index

    content_files = collect_content_files()
    catalog_content = generate_catalog(content_files)
    sitemap_content, url_count = generate_sitemap(content_files)
    llms_content = generate_llms_txt(content_files)

    # Back up the old homepage before writing any index changes.
    backup = create_index_backup(original_index) if index_changed else None

    if index_changed:
        INDEX_FILE.write_text(updated_index, encoding="utf-8")

    catalog_changed = write_if_changed(CATALOG_FILE, catalog_content)
    sitemap_changed = write_if_changed(SITEMAP_FILE, sitemap_content)
    llms_changed = write_if_changed(LLMS_FILE, llms_content)

    print("Generated file status:")
    print(f"  index.html:   {'UPDATED' if index_changed else 'No change'}")
    print(f"  catalog.html: {'UPDATED' if catalog_changed else 'No change'} ({len(content_files)} direct file links)")
    print(f"  sitemap.xml:  {'UPDATED' if sitemap_changed else 'No change'} ({url_count} URLs)")
    print(f"  llms.txt:     {'UPDATED' if llms_changed else 'No change'}")
    if backup:
        print(f"  index backup: {backup}")

    if not any([index_changed, catalog_changed, sitemap_changed, llms_changed]):
        print("\nNo changes detected. All generated files are already up to date.")
    else:
        print("\nSUCCESS: ECSHub static indexes have been generated.")

    print("\nOnly first year/, second year/, and third year/ are scanned.")
    print("The normal ECSHub JavaScript UI and styling are preserved.")


if __name__ == "__main__":
    main()
