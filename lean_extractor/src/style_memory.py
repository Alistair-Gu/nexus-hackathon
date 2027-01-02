"""Editable User Proof-Style Memory (profile JSON loader, validator, and CLI)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_PROFILE_PATH = Path("output/style/profile.json")
# Style profiles are data files under the repository output tree. CLI and HTTP
# callers may name a profile, but it must stay inside this directory.
PROFILE_ROOT = Path(__file__).resolve().parents[2] / "output"

ALLOWED_EXPOSITION_ORDER = ("match_lean", "forward", "backward")
ALLOWED_LAYOUT = ("flowing_paragraphs", "numbered_steps", "structured_bullets")
ALLOWED_SIGNPOSTING = ("explicit", "minimal")
ALLOWED_BASE_CASE = ("explicit_label", "inline")

DEFAULT_PHRASING: dict[str, str] = {
    "introduce_variable": "Let",
    "introduce_assumption": "Assume",
    "introduce_goal": "It suffices to show",
    "induction": "We proceed by induction on",
    "cases": "We consider cases on",
    "contradiction": "This gives a contradiction",
    "reflexivity": "This holds by reflexivity",
    "simplification": "Simplifying yields",
    "intermediate_claim": "We claim that",
}


@dataclass
class StyleProfile:
    exposition_order: str = "match_lean"
    layout: str = "flowing_paragraphs"
    lemma_signposting: str = "explicit"
    base_case_style: str = "explicit_label"
    phrasing: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PHRASING))
    custom_notes: list[str] = field(default_factory=list)

    def validate(self) -> None:
        if self.exposition_order not in ALLOWED_EXPOSITION_ORDER:
            raise ValueError(
                f"exposition_order must be one of {ALLOWED_EXPOSITION_ORDER}, got {self.exposition_order!r}"
            )
        if self.layout not in ALLOWED_LAYOUT:
            raise ValueError(
                f"layout must be one of {ALLOWED_LAYOUT}, got {self.layout!r}"
            )
        if self.lemma_signposting not in ALLOWED_SIGNPOSTING:
            raise ValueError(
                f"lemma_signposting must be one of {ALLOWED_SIGNPOSTING}, got {self.lemma_signposting!r}"
            )
        if self.base_case_style not in ALLOWED_BASE_CASE:
            raise ValueError(
                f"base_case_style must be one of {ALLOWED_BASE_CASE}, got {self.base_case_style!r}"
            )
        if not isinstance(self.phrasing, dict):
            raise ValueError("phrasing must be a JSON object mapping keys to strings.")
        for k, v in self.phrasing.items():
            if not isinstance(k, str) or not isinstance(v, str) or not v.strip():
                raise ValueError(f"phrasing entry {k!r}: {v!r} must be non-empty strings.")
        if not isinstance(self.custom_notes, list) or not all(
            isinstance(n, str) for n in self.custom_notes
        ):
            raise ValueError("custom_notes must be a list of strings.")


def default_profile() -> StyleProfile:
    return StyleProfile()



def resolve_profile_path(path: Path, root: Path = PROFILE_ROOT) -> Path:
    """Resolve a profile path and require it to stay inside the configured output root."""
    root = root.expanduser().resolve()
    candidate = path.expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(
            f"Style profile path must stay inside `{root}`."
        )
    return resolved


def load_profile(
    path: Path = DEFAULT_PROFILE_PATH,
    create_if_missing: bool = True,
    *,
    root: Path = PROFILE_ROOT,
) -> StyleProfile:
    """Load and validate a StyleProfile JSON file, optionally initializing defaults."""
    path = resolve_profile_path(path, root=root)
    if not path.exists():
        profile = default_profile()
        if create_if_missing:
            save_profile(profile, path, root=root)
        return profile

    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    merged_phrasing = dict(DEFAULT_PHRASING)
    if isinstance(raw.get("phrasing"), dict):
        merged_phrasing.update(raw["phrasing"])

    profile = StyleProfile(
        exposition_order=str(raw.get("exposition_order", "match_lean")),
        layout=str(raw.get("layout", "flowing_paragraphs")),
        lemma_signposting=str(raw.get("lemma_signposting", "explicit")),
        base_case_style=str(raw.get("base_case_style", "explicit_label")),
        phrasing=merged_phrasing,
        custom_notes=list(raw.get("custom_notes", [])),
    )
    profile.validate()
    return profile


def save_profile(
    profile: StyleProfile,
    path: Path = DEFAULT_PROFILE_PATH,
    *,
    root: Path = PROFILE_ROOT,
) -> Path:
    path = resolve_profile_path(path, root=root)
    profile.validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(profile), indent=2, ensure_ascii=False) + "\n"
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{id(profile)}.tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return path


def apply_rule_override(profile: StyleProfile, rule: str) -> StyleProfile:
    """Apply a single `key=value` override (supports `phrasing.<key>=<value>`)."""
    if "=" not in rule:
        raise ValueError(f"Expected KEY=VALUE, got {rule!r}")
    key, value = (part.strip() for part in rule.split("=", 1))
    if not key or not value:
        raise ValueError(f"Both key and value must be non-empty in {rule!r}")

    if key.startswith("phrasing."):
        p_key = key.split(".", 1)[1].strip()
        if not p_key:
            raise ValueError(f"Empty phrasing key in {rule!r}")
        profile.phrasing[p_key] = value
    elif key == "exposition_order":
        profile.exposition_order = value
    elif key == "layout":
        profile.layout = value
    elif key == "lemma_signposting":
        profile.lemma_signposting = value
    elif key == "base_case_style":
        profile.base_case_style = value
    else:
        raise ValueError(
            f"Unknown rule {key!r}. Use exposition_order, layout, "
            "lemma_signposting, base_case_style, or phrasing.<name>."
        )

    profile.validate()
    return profile


def format_style_instructions(profile: StyleProfile) -> str:
    """Render concise prompt instructions for src/refiner.py (fidelity always wins)."""
    lines = [
        "Apply the following user proof-style preferences ONLY for tone, layout, and wording.",
        "Do NOT drop hypotheses, weaken quantifiers, hide `sorry`/axioms, or add unverified claims.",
        f"- Exposition order: {profile.exposition_order}",
        f"- Layout: {profile.layout}",
        f"- Lemma/step signposting: {profile.lemma_signposting}",
        f"- Base-case handling: {profile.base_case_style}",
        "- Preferred phrasing:",
    ]
    for k, v in profile.phrasing.items():
        lines.append(f"  - {k}: \"{v}\"")
    if profile.custom_notes:
        lines.append("- Additional user notes:")
        for note in profile.custom_notes:
            lines.append(f"  - {note}")
    return "\n".join(lines)


def suggest_style_updates(
    before_human: str,
    after_human: str,
    profile: StyleProfile,
) -> list[dict[str, str]]:
    """Detect opt-in style preference candidates from a user's human-proof edits.

    Never mutates `profile` directly — callers surface these suggestions in
    `style_suggestions[]` for explicit user accept/dismiss.
    """
    suggestions: list[dict[str, str]] = []
    if not before_human.strip() or not after_human.strip() or before_human == after_human:
        return suggestions

    phrase_pairs: list[tuple[str, tuple[str, ...]]] = [
        ("introduce_variable", ("Let", "Fix", "Take", "Given")),
        ("introduce_assumption", ("Assume", "Suppose")),
        ("introduce_goal", ("It suffices to show", "We want to prove", "We show that")),
    ]
    for p_key, candidates in phrase_pairs:
        current = profile.phrasing.get(p_key, "")
        if not current:
            continue
        for alt in candidates:
            if alt.lower() == current.lower():
                continue
            before_curr = before_human.count(f"{current} ")
            after_curr = after_human.count(f"{current} ")
            before_alt = before_human.count(f"{alt} ")
            after_alt = after_human.count(f"{alt} ")
            if after_curr < before_curr and after_alt > before_alt:
                suggestions.append(
                    {
                        "rule_key": f"phrasing.{p_key}",
                        "current_value": current,
                        "suggested_value": alt,
                        "evidence": f"Replaced '{current}' with '{alt}' in edited proof.",
                    }
                )
                break

    # Layout shift detection: bullets/paragraphs -> numbered steps.
    import re as _re

    before_num = len(_re.findall(r"^\s*\d+[.)]\s+", before_human, _re.MULTILINE))
    after_num = len(_re.findall(r"^\s*\d+[.)]\s+", after_human, _re.MULTILINE))
    if profile.layout != "numbered_steps" and after_num >= 2 and after_num > before_num:
        suggestions.append(
            {
                "rule_key": "layout",
                "current_value": profile.layout,
                "suggested_value": "numbered_steps",
                "evidence": f"Added numbered steps ({before_num} -> {after_num}).",
            }
        )
    return suggestions


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect or edit the User Proof-Style Memory profile."
    )
    parser.add_argument(
        "--style",
        type=Path,
        default=DEFAULT_PROFILE_PATH,
        help=f"Path to style profile JSON (default: {DEFAULT_PROFILE_PATH}).",
    )
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Update a rule (repeatable), e.g. --set layout=numbered_steps --set phrasing.introduce_variable=Fix",
    )
    parser.add_argument(
        "--add-note",
        action="append",
        default=[],
        help="Append a free-text style preference note (repeatable).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset the profile to default rules.",
    )
    parser.add_argument(
        "--prompt",
        action="store_true",
        help="Print the rendered prompt instruction block for refiner.py.",
    )
    args = parser.parse_args()

    try:
        profile = default_profile() if args.reset else load_profile(args.style, create_if_missing=True)
        changed = args.reset

        for rule in args.overrides:
            apply_rule_override(profile, rule)
            changed = True

        for note in args.add_note:
            note_clean = note.strip()
            if note_clean and note_clean not in profile.custom_notes:
                profile.custom_notes.append(note_clean)
                changed = True

        if changed:
            save_profile(profile, args.style)
            print(f"Saved style profile to {args.style}")

        if args.prompt:
            print(format_style_instructions(profile))
        elif not changed:
            print(json.dumps(asdict(profile), indent=2, ensure_ascii=False))
    except ValueError as exc:
        print(f"Style profile error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())