from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from backend.app.core.config import load_skills_taxonomy


@dataclass(frozen=True)
class SkillMatch:
    canonical: str
    surface: str
    char_start: int
    char_end: int
    match_type: str  # "exact" | "alias" | "paraphrase"


class SkillNormalizer:
    def __init__(self, taxonomy: dict | None = None) -> None:
        raw = taxonomy or load_skills_taxonomy()
        self.version: str = raw.get("version", "skills-v1.0.0")
        self.skills: dict[str, dict] = raw.get("skills", {})
        self._patterns: list[tuple[str, str, re.Pattern[str]]] = []
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        # Sort longest terms first so e.g. "PostgreSQL" or "Next.js" matches before shorter fragments
        entries: list[tuple[str, str, str]] = []
        for canonical, spec in self.skills.items():
            entries.append((canonical, "exact", canonical))
            for alias in spec.get("aliases", []):
                if alias.lower() != canonical.lower():
                    entries.append((canonical, "alias", alias))
            for para in spec.get("paraphrases", []):
                entries.append((canonical, "paraphrase", para))

        entries.sort(key=lambda x: len(x[2]), reverse=True)
        for canonical, mtype, term in entries:
            escaped = re.escape(term)
            # Word-boundary aware matching that tolerates punctuation like C++, Node.js, HTML/CSS, CI/CD
            pattern = re.compile(rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])", re.IGNORECASE)
            self._patterns.append((canonical, mtype, pattern))

    def normalize_term(self, term: str) -> str | None:
        t = term.strip()
        if not t:
            return None
        for canonical, _, pat in self._patterns:
            if pat.fullmatch(t):
                return canonical
        return None

    def extract_from_text(self, text: str, base_offset: int = 0) -> list[SkillMatch]:
        """Find canonical skills in text with exact character offsets relative to base_offset."""
        matches: list[SkillMatch] = []
        occupied: list[tuple[int, int]] = []

        for canonical, mtype, pat in self._patterns:
            for m in pat.finditer(text):
                s, e = m.start(), m.end()
                # Avoid overlapping shorter matches inside an already matched longer term
                # unless it's a distinct canonical skill
                overlap = any(not (e <= os_ or s >= oe_) for os_, oe_ in occupied)
                if overlap:
                    continue
                occupied.append((s, e))
                matches.append(
                    SkillMatch(
                        canonical=canonical,
                        surface=m.group(0),
                        char_start=base_offset + s,
                        char_end=base_offset + e,
                        match_type=mtype,
                    )
                )

        matches.sort(key=lambda x: x.char_start)
        return matches


@lru_cache(maxsize=1)
def get_skill_normalizer() -> SkillNormalizer:
    return SkillNormalizer()
