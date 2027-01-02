"""Deterministic block splitting, three-way diffing, and span-preserving splicing (Phase 4)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from draft_ir import TextSpan
from sync_ir import canonicalize_human, canonicalize_lean, hash_human_semantic, hash_lean_semantic


LEAN_DECL_HEAD_RE = re.compile(
    r"^(?:@\[[^\]]*\]\s*)*(?:private\s+|protected\s+|noncomputable\s+)*(?:theorem|lemma)\s+([a-zA-Z_][a-zA-Z0-9_']*)",
    re.MULTILINE,
)

# Matches Markdown theorem headings (`## Theorem \`name\`...`, `### Lemma \`name\`...`, or `## name`)
# or LaTeX `\begin{theorem}[name]`. Subheadings like `### Proof` or `#### Note` do not split blocks.
MD_THM_HEAD_RE = re.compile(
    r"^(?:##+\s*(?:Theorem|Lemma|Proposition|Claim)\s+`?([a-zA-Z_][a-zA-Z0-9_']*)`?.*"
    r"|##\s+`?([a-zA-Z_][a-zA-Z0-9_']*)`?(?:\s*[:—-].*)?$"
    r"|\\begin\{theorem\}(?:\[([^\]]+)\])?.*)$",
    re.MULTILINE,
)

# Top-level Lean declaration keywords that terminate a preceding theorem block.
LEAN_TOP_LEVEL_RE = re.compile(
    r"^(?:@\[[^\]]*\]\s*)*(?:private\s+|protected\s+|noncomputable\s+)*"
    r"(?:theorem|lemma|def|abbrev|axiom|inductive|structure|class|instance|namespace|section|end|import|open)\b",
    re.MULTILINE,
)


@dataclass
class LeanBlock:
    name: str
    start_offset: int
    end_offset: int
    span: TextSpan
    text: str
    header_text: str
    body_text: str
    semantic_hash: str
    header_hash: str
    body_hash: str


@dataclass
class HumanBlock:
    name: str
    start_offset: int
    end_offset: int
    span: TextSpan
    text: str
    semantic_hash: str


@dataclass
class BlockDelta:
    name: str
    change_kind: str  # "unchanged" | "cosmetic_edit" | "body_edit" | "header_edit" | "added" | "deleted"
    old_span: TextSpan | None = None
    new_span: TextSpan | None = None
    old_text: str = ""
    new_text: str = ""


def offset_to_line_col(text: str, offset: int) -> tuple[int, int]:
    clamped = max(0, min(offset, len(text)))
    prefix = text[:clamped]
    line = prefix.count("\n") + 1
    col = len(prefix.rsplit("\n", 1)[-1])
    return line, col


def span_from_offsets(text: str, start: int, end: int) -> TextSpan:
    sl, sc = offset_to_line_col(text, start)
    el, ec = offset_to_line_col(text, end)
    return TextSpan(sl, sc, el, ec)


def _split_lean_header_body(block_text: str) -> tuple[str, str]:
    """Split a Lean theorem block into `(header, body)` around the top-level `:=`."""
    depth = 0
    i = 0
    n = len(block_text)
    while i < n:
        ch = block_text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}" and depth > 0:
            depth -= 1
        elif ch == "-" and i + 1 < n and block_text[i + 1] == "-":
            nl = block_text.find("\n", i)
            i = n if nl < 0 else nl + 1
            continue
        elif depth == 0 and block_text[i : i + 2] == ":=":
            header = block_text[:i].rstrip()
            body = block_text[i + 2 :].strip()
            if re.match(r"^by\b", body):
                body = body[2:].strip()
            return header, body
        i += 1
    return block_text.strip(), ""


def split_lean_theorems(lean_text: str) -> list[LeanBlock]:
    """Deterministically segment a Lean 4 file into `LeanBlock` theorem/lemma spans."""
    decl_starts = [m.start() for m in LEAN_TOP_LEVEL_RE.finditer(lean_text)]
    blocks: list[LeanBlock] = []
    for m in LEAN_DECL_HEAD_RE.finditer(lean_text):
        start = m.start()
        name = m.group(1)
        later = [s for s in decl_starts if s > start]
        end = later[0] if later else len(lean_text)
        # Trim trailing blank lines from this block's owned span so splicing preserves formatting.
        raw_slice = lean_text[start:end]
        trimmed_end = start + len(raw_slice.rstrip())
        text = lean_text[start:trimmed_end]
        header, body = _split_lean_header_body(text)
        blocks.append(
            LeanBlock(
                name=name,
                start_offset=start,
                end_offset=trimmed_end,
                span=span_from_offsets(lean_text, start, trimmed_end),
                text=text,
                header_text=header,
                body_text=body,
                semantic_hash=hash_lean_semantic(text),
                header_hash=hash_lean_semantic(header),
                body_hash=hash_lean_semantic(body),
            )
        )
    return blocks


def split_human_theorems(human_text: str) -> list[HumanBlock]:
    """Deterministically segment a Markdown or LaTeX document into theorem blocks."""
    matches = list(MD_THM_HEAD_RE.finditer(human_text))
    if not matches:
        stripped = human_text.strip()
        if not stripped:
            return []
        start = human_text.find(stripped)
        end = start + len(stripped)
        return [
            HumanBlock(
                name="draft_thm_1",
                start_offset=start,
                end_offset=end,
                span=span_from_offsets(human_text, start, end),
                text=stripped,
                semantic_hash=hash_human_semantic(stripped),
            )
        ]

    blocks: list[HumanBlock] = []
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(human_text)
        raw_slice = human_text[start:end]
        trimmed_end = start + len(raw_slice.rstrip())
        text = human_text[start:trimmed_end]
        name = (m.group(1) or m.group(2) or m.group(3) or f"draft_thm_{idx + 1}").strip().replace("\\_", "_")
        blocks.append(
            HumanBlock(
                name=name,
                start_offset=start,
                end_offset=trimmed_end,
                span=span_from_offsets(human_text, start, trimmed_end),
                text=text,
                semantic_hash=hash_human_semantic(text),
            )
        )
    return blocks


def diff_lean_blocks(old_text: str, new_text: str) -> list[BlockDelta]:
    """Classify Lean theorem-level changes between `old_text` and `new_text`."""
    old_map = {b.name: b for b in split_lean_theorems(old_text)}
    new_map = {b.name: b for b in split_lean_theorems(new_text)}
    deltas: list[BlockDelta] = []

    for name, old_b in old_map.items():
        new_b = new_map.get(name)
        if new_b is None:
            deltas.append(BlockDelta(name=name, change_kind="deleted", old_span=old_b.span, old_text=old_b.text))
            continue
        if old_b.text == new_b.text:
            kind = "unchanged"
        elif old_b.semantic_hash == new_b.semantic_hash:
            kind = "cosmetic_edit"
        elif old_b.header_hash == new_b.header_hash:
            kind = "body_edit"
        else:
            kind = "header_edit"
        deltas.append(
            BlockDelta(
                name=name,
                change_kind=kind,
                old_span=old_b.span,
                new_span=new_b.span,
                old_text=old_b.text,
                new_text=new_b.text,
            )
        )

    for name, new_b in new_map.items():
        if name not in old_map:
            deltas.append(BlockDelta(name=name, change_kind="added", new_span=new_b.span, new_text=new_b.text))
    return deltas


def diff_human_blocks(old_text: str, new_text: str) -> list[BlockDelta]:
    """Classify Human theorem-level changes between `old_text` and `new_text`."""
    old_map = {b.name: b for b in split_human_theorems(old_text)}
    new_map = {b.name: b for b in split_human_theorems(new_text)}
    deltas: list[BlockDelta] = []

    for name, old_b in old_map.items():
        new_b = new_map.get(name)
        if new_b is None:
            deltas.append(BlockDelta(name=name, change_kind="deleted", old_span=old_b.span, old_text=old_b.text))
            continue
        if old_b.text == new_b.text:
            kind = "unchanged"
        elif canonicalize_human(old_b.text) == canonicalize_human(new_b.text):
            kind = "cosmetic_edit"
        else:
            kind = "body_edit"
        deltas.append(
            BlockDelta(
                name=name,
                change_kind=kind,
                old_span=old_b.span,
                new_span=new_b.span,
                old_text=old_b.text,
                new_text=new_b.text,
            )
        )

    for name, new_b in new_map.items():
        if name not in old_map:
            deltas.append(BlockDelta(name=name, change_kind="added", new_span=new_b.span, new_text=new_b.text))
    return deltas


def splice_block(full_text: str, start_offset: int, end_offset: int, replacement: str) -> str:
    """Replace only `[start_offset, end_offset]` inside `full_text`, preserving all surrounding bytes."""
    return full_text[:start_offset] + replacement + full_text[end_offset:]


def splice_lean_theorem(full_text: str, theorem_name: str, replacement_block: str) -> tuple[str, bool]:
    """Splice a single Lean theorem block in place (or append if new). Returns `(new_text, replaced)`."""
    blocks = {b.name: b for b in split_lean_theorems(full_text)}
    target = blocks.get(theorem_name)
    if target is None:
        sep = "\n\n" if full_text.strip() else ""
        return full_text.rstrip() + sep + replacement_block.strip() + "\n", False
    return splice_block(full_text, target.start_offset, target.end_offset, replacement_block.strip()), True


def splice_human_theorem(full_text: str, theorem_name: str, replacement_block: str) -> tuple[str, bool]:
    """Splice a single Human theorem block in place (or append if new). Returns `(new_text, replaced)`."""
    blocks = {b.name: b for b in split_human_theorems(full_text)}
    target = blocks.get(theorem_name)
    if target is None:
        sep = "\n\n" if full_text.strip() else ""
        return full_text.rstrip() + sep + replacement_block.strip() + "\n", False
    return splice_block(full_text, target.start_offset, target.end_offset, replacement_block.strip()), True


def detect_three_way_conflict(
    base_human_hash: str,
    new_human_hash: str,
    base_lean_hash: str,
    new_lean_hash: str,
) -> bool:
    """True when BOTH human and lean sides changed semantically relative to the base snapshot."""
    human_changed = bool(base_human_hash) and (new_human_hash != base_human_hash)
    lean_changed = bool(base_lean_hash) and (new_lean_hash != base_lean_hash)
    return human_changed and lean_changed


def has_semantic_sorry(lean_block_text: str) -> bool:
    cleaned = canonicalize_lean(lean_block_text)
    return bool(re.search(r"\b(sorry|admit)\b", cleaned))


def extract_axiom_deps_heuristic(lean_block_text: str, full_lean_text: str) -> list[str]:
    """Detect references to custom `axiom` declarations defined in `full_lean_text`."""
    declared = re.findall(r"^\s*axiom\s+([a-zA-Z_][a-zA-Z0-9_']*)\b", full_lean_text, re.MULTILINE)
    cleaned = canonicalize_lean(lean_block_text)
    return [ax for ax in declared if re.search(rf"\b{re.escape(ax)}\b", cleaned)]
