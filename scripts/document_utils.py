"""Shared document paths, links, images, dates, and generated-file cleanup."""

import locale
import os
import re
from datetime import date
from urllib.parse import quote, unquote, urlsplit

from atomic_io import filesystem_path


AUTO_GENERATED_SUBJECT = "<!-- AUTO-GENERATED: Log2Topic hierarchical subject. -->"


AUTO_GENERATED_REVIEW = "<!-- AUTO-GENERATED: Log2Topic hierarchical review. -->"


def _language_preference(settings_path):
    requested = os.environ.get("LOG2TOPIC_LANGUAGE", "Auto")
    if settings_path is None:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        settings_path = os.path.join(script_dir, ".runtime", "tray_settings.json")
    if requested.casefold() == "auto" and settings_path and os.path.isfile(settings_path):
        try:
            import json

            with open(settings_path, "r", encoding="utf-8") as file_obj:
                data = json.load(file_obj)
            if isinstance(data, dict):
                requested = str(data.get("ui_language", requested))
        except Exception:
            pass
    return requested


def ui_language_settings(settings_path=None):
    """Return the configured UI language or a system fallback for non-browser clients."""
    requested = _language_preference(settings_path).strip().casefold()
    auto = requested in {"", "auto"}
    if auto:
        requested = (locale.getlocale()[0] or "").casefold()
    primary = requested.replace("-", "_").split("_")[0].split(".")[0]
    return {"language": "ko" if primary in {"ko", "korean"} else "en", "language_auto": auto}


def resolve_ui_language(settings_path=None):
    return ui_language_settings(settings_path)["language"]


def resolve_document_language(settings_path=None):
    """Return 'en' when English is explicitly configured, otherwise 'ko'."""
    if _language_preference(settings_path).casefold() in {"en", "en-us"}:
        return "en"
    return "ko"


def normalize_rel_path(path):
    return path.replace("\\", "/")


def validate_category_name(name):
    """Require a portable directory name, never a path or Windows device."""
    if (
        not name or name in {".", ".."} or name.endswith((".", " "))
        or re.search(r'[\\/<>:"|?*\x00-\x1f]', name)
        or re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", name, re.I)
    ):
        raise ValueError(f"Unsafe category name: {name!r}")


def resolve_generated_path(vault_dir, root_name, relative_path):
    """Reject output paths (including symlinks) outside their generated root."""
    vault = os.path.realpath(vault_dir)
    expected_root = os.path.abspath(os.path.join(vault, root_name))
    root = os.path.realpath(expected_root)
    target = os.path.realpath(os.path.join(vault, relative_path))
    try:
        safe = (
            os.path.normcase(root) == os.path.normcase(expected_root)
            and os.path.commonpath([vault, root]) == vault and root != vault
            and os.path.commonpath([root, target]) == root and target != root
        )
    except ValueError:
        safe = False
    if not safe:
        raise ValueError(f"Generated path escapes its output root: {relative_path!r}")
    return target


def sanitize_filename(name):
    name = re.sub(r'[\\/*?:"<>|]', "_", name or "")
    return name.strip().rstrip(".") or "Untitled"


def is_generated_marker(line, marker):
    return marker in {AUTO_GENERATED_SUBJECT, AUTO_GENERATED_REVIEW} and line.strip() == marker


def preflight_generated_paths(vault_dir, root_name, desired_paths, marker):
    """Resolve the entire batch and refuse to replace files we do not own."""
    destinations = {
        relative: resolve_generated_path(vault_dir, root_name, relative)
        for relative in desired_paths
    }
    for relative, destination in destinations.items():
        path = filesystem_path(destination)
        if not os.path.exists(path):
            parent = os.path.dirname(path)
            while parent and not os.path.exists(parent):
                ancestor = os.path.dirname(parent)
                if parent == ancestor:
                    break
                parent = ancestor
            if not os.path.isdir(parent):
                raise ValueError(f"Generated destination parent is not a directory: {relative}")
            continue
        if not os.path.isfile(path):
            raise ValueError(f"Generated destination already exists and is not a file: {relative}")
        try:
            with open(path, encoding="utf-8-sig") as source:
                owned = is_generated_marker(source.readline(), marker)
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"Cannot verify ownership of generated destination: {relative}") from exc
        if not owned:
            raise ValueError(f"Refusing to overwrite an unmanaged file: {relative}")
    return destinations


def _inline_code_spans(text):
    """Yield matching, unescaped backtick runs within one paragraph."""
    runs = list(re.finditer(r"`+", text))
    next_by_width = {}
    closing = {}
    for run in reversed(runs):
        width = len(run[0])
        if width in next_by_width:
            closing[run.start()] = next_by_width[width]
        next_by_width[width] = run.end()
    cursor = 0
    for run in runs:
        left = run.start()
        if left < cursor or left not in closing:
            continue
        slash_start = left
        while slash_start > 0 and text[slash_start - 1] == "\\":
            slash_start -= 1
        if (left - slash_start) % 2:
            continue
        cursor = closing[left]
        yield left, cursor


def transform_markdown_prose(content, transform):
    """Rewrite links outside inline and fenced code, including in blockquotes."""
    def inline(text):
        if "`" not in text:
            return transform(text)
        parts = []
        protected = []
        prefix = "\ue000code"
        while prefix in text:
            prefix += "_"
        start = 0
        for left, end in _inline_code_spans(text):
            parts.append(text[start:left])
            parts.append(f"{prefix}{len(protected)}\ue001")
            protected.append(text[left:end])
            start = end
        parts.append(text[start:])
        rewritten = transform("".join(parts))
        if not protected:
            return rewritten
        return re.sub(re.escape(prefix) + r"(\d+)\ue001",
                      lambda match: protected[int(match[1])], rewritten)

    return _map_markdown_paragraphs(content, inline)


def markdown_image_scan_lines(content):
    """Keep line and column positions while hiding image openers in code spans.

    Line-based consumers must not split a paragraph at an image example in
    the middle of a multiline code span. They still render the original text.
    """
    def mask(text):
        if "`" not in text or "![" not in text:
            return text
        parts = []
        start = 0
        for left, end in _inline_code_spans(text):
            parts.extend((text[start:left], text[left:end].replace("![", "?[")))
            start = end
        parts.append(text[start:])
        return "".join(parts)

    if "`" not in content or "![" not in content:
        return content.splitlines()
    return _map_markdown_paragraphs(content, mask).splitlines()


def _map_markdown_paragraphs(content, transform):
    """Pass each prose paragraph through transform and retain fenced blocks."""
    result = []
    prose = []
    fence = None
    fence_depth = 0
    prose_depth = 0
    for line in content.splitlines(keepends=True):
        prefix = re.match(r"^(?:[ \t]*>[ \t]?)+", line)
        depth = prefix.group(0).count(">") if prefix else 0
        visible = (line[prefix.end():] if prefix else line).lstrip(" \t")
        match = re.match(r"^(`{3,}|~{3,})([^\r\n]*)", visible)
        if prose and depth != prose_depth:
            result.append(transform("".join(prose)))
            prose.clear()
        prose_depth = depth
        if fence is not None and depth < fence_depth:
            # A blockquote ending also ends an unclosed fence inside it.
            fence = None
        if fence is not None:
            result.append(line)
            if depth == fence_depth and match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2).strip():
                fence = None
            continue
        if match and (match.group(1)[0] != "`" or "`" not in match.group(2)):
            result.append(transform("".join(prose)))
            prose.clear()
            result.append(line)
            fence = match.group(1)
            fence_depth = depth
        elif not visible.strip():
            # Inline spans cannot cross a paragraph boundary.
            result.append(transform("".join(prose)))
            prose.clear()
            result.append(line)
        else:
            prose.append(line)
    result.append(transform("".join(prose)))
    return "".join(result)


def is_prefix(prefix, path):
    return len(prefix) <= len(path) and tuple(path[: len(prefix)]) == tuple(prefix)


def escape_markdown_link_label(value):
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def make_markdown_link(from_rel_path, target_rel_path, label=None):
    source_dir = os.path.dirname(normalize_rel_path(from_rel_path)) or "."
    target = normalize_rel_path(target_rel_path)
    relative_target = normalize_rel_path(os.path.relpath(target, source_dir))
    encoded_target = quote(relative_target, safe="/-._~")
    display_text = label or os.path.splitext(os.path.basename(target))[0]
    return f"[{escape_markdown_link_label(display_text)}]({encoded_target})"


IMAGE_TOKEN_RE = re.compile(
    r"!\[\[([^\]]+)\]\]|!\[([^\]\n]*)\]\((<[^>\n]+>(?:\s+[\"'][^\"'\n]*[\"'])?|(?:[^()\n]|\([^()\n]*\))+)\)"
)

BLOCKED_SEARCH_DIRECTORIES = {
    ".git",
    ".obsidian",
    ".agents",
    ".codex",
    ".gemini",
    "scripts",
    "subject",
    "topic_reviews",
    "_generated",
}


def strip_markdown_target_title(raw_target):
    target = str(raw_target or "").strip()
    if target.startswith("<"):
        end = target.find(">")
        if end != -1:
            return target[1:end].strip()
    if not target.casefold().startswith("data:"):
        match = re.match(r'^(.*?)\s+(?:"[^"]*"|\'[^\']*\')\s*$', target)
        if match and match.group(1).strip():
            target = match.group(1).strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    return target


def _normalize_image_target(raw_target):
    target = strip_markdown_target_title(raw_target)
    target = unquote(target)
    target = target.split("#", 1)[0].strip()
    target = target.split("|", 1)[0].strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    return target


def _is_within_directory(path, directory):
    try:
        real_dir = os.path.realpath(directory)
        return os.path.commonpath([os.path.realpath(path), real_dir]) == real_dir
    except ValueError:
        return False


def _resolve_source_image_path(raw_target, source_filepath, vault_dir):
    target = _normalize_image_target(raw_target)
    if not target or urlsplit(target).scheme:
        return None

    vault_root = os.path.realpath(os.path.abspath(vault_dir))
    source_dir = os.path.dirname(os.path.abspath(source_filepath))
    candidates = []
    if os.path.isabs(target):
        candidates.append(target)
    else:
        candidates.extend(
            (
                os.path.join(source_dir, target),
                os.path.join(vault_root, target),
                os.path.join(vault_root, "attachments", os.path.basename(target)),
            )
        )

    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        resolved = os.path.realpath(os.path.abspath(candidate))
        try:
            if os.path.commonpath((resolved, vault_root)) == vault_root:
                return resolved
        except ValueError:
            continue

    basename = os.path.basename(target)
    for root, dirs, files in os.walk(vault_root):
        dirs[:] = sorted(
            d for d in dirs if d.casefold() not in BLOCKED_SEARCH_DIRECTORIES
        )
        for filename in sorted(files):
            if filename.casefold() == basename.casefold():
                resolved = os.path.realpath(os.path.join(root, filename))
                if _is_within_directory(resolved, vault_root):
                    return resolved
    return None


def extract_frontmatter_date(content):
    """Extract an explicit ISO date from YAML frontmatter or preamble."""
    if not content:
        return None, None
    lines = str(content).splitlines()
    in_frontmatter = bool(lines and lines[0].strip() == "---")
    limit = min(len(lines), 30 if in_frontmatter else 6)
    for idx in range(1 if in_frontmatter else 0, limit):
        stripped = lines[idx].strip()
        if in_frontmatter and stripped == "---":
            break
        match = re.match(
            r"^(?:\*\*(?:Date|날짜)\*\*|date|created)\s*:\s*['\"]?([^\s'\"#]+)",
            stripped,
            re.IGNORECASE,
        )
        if match:
            iso_date, prefix = parse_stem_date(match.group(1))
            if iso_date:
                return iso_date, prefix
    return None, None


def parse_stem_date(stem):
    """Return (iso_date, matched_prefix) or (None, None) from a filename stem."""
    text = str(stem or "").strip()
    for pattern, short_year in (
        (r"^(\d{4})[-._](\d{2})[-._](\d{2})(?!\d)", False),
        (r"^(\d{4})(\d{2})(\d{2})(?!\d)", False),
        (r"^(\d{2})\.(\d{2})\.(\d{2})(?!\d)", True),
        (r"^(\d{2})-(\d{2})-(\d{2})(?!\d)", True),
        (r"^(\d{2})(\d{2})(\d{2})(?!\d)", True),
    ):
        match = re.match(pattern, text)
        if match:
            year = int(match.group(1)) + (2000 if short_year else 0)
            try:
                return date(year, int(match.group(2)), int(match.group(3))).isoformat(), match.group(0)
            except ValueError:
                return None, None
    return None, None


def source_date_key(value):
    filename = os.path.basename(str(value or ""))
    if not filename.casefold().endswith(".md"):
        return "0000-00-00"
    iso_date, _prefix = parse_stem_date(filename[:-3])
    return iso_date or "0000-00-00"


def cleanup_generated_root(vault_dir, root_name, desired_paths, marker):
    root_path = os.path.join(vault_dir, root_name)
    fs_root_path = filesystem_path(root_path)
    if not os.path.isdir(fs_root_path):
        return 0
    desired = {os.path.normcase(os.path.normpath(path)) for path in desired_paths}
    deleted = 0
    for dirpath, _dirnames, filenames in os.walk(root_path):
        for filename in filenames:
            if not filename.casefold().endswith(".md"):
                continue
            full_path = os.path.join(dirpath, filename)
            rel_path = os.path.relpath(full_path, vault_dir)
            if os.path.normcase(os.path.normpath(rel_path)) in desired:
                continue
            fs_full_path = filesystem_path(full_path)
            try:
                with open(fs_full_path, "r", encoding="utf-8-sig") as file_obj:
                    first_line = file_obj.readline().strip()
                if is_generated_marker(first_line, marker):
                    os.remove(fs_full_path)
                    deleted += 1
            except (OSError, UnicodeError):
                pass
    for dirpath, _dirnames, _filenames in os.walk(root_path, topdown=False):
        if dirpath == root_path:
            continue
        fs_dirpath = filesystem_path(dirpath)
        try:
            if not os.listdir(fs_dirpath):
                os.rmdir(fs_dirpath)
        except OSError:
            pass
    return deleted
