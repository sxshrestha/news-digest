"""
Cleans the digest text before it's saved or shown.

Web search makes Claude used to citing its sources inline, so it sometimes
writes citation markup like <cite index='111-3'>...</cite> straight into the
story text. The page template shows text literally (that's a safety
feature), so those tags appeared on the page.

This is a predictable, rule-based fix, so it lives in code rather than in
the prompt: like stripping stray HTML from a scraped text column before
analysis. The prompt also asks Claude not to do it.
"""

import re

# Any HTML/XML-style tag, e.g. <cite index='1-2'>, </cite>, <b>.
# Requires a letter (or /letter) right after "<", so text like "x < 5" is safe.
_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
_SPACES = re.compile(r"[ \t]{2,}")


def clean_text(text: str) -> str:
    """Remove markup tags and tidy the spaces they leave behind."""
    text = _TAG.sub("", text)
    text = _SPACES.sub(" ", text)
    return text.strip()


def clean_digest(digest: dict) -> dict:
    """Return the digest with every piece of reader-facing text cleaned."""
    digest["top_note"] = clean_text(digest.get("top_note", ""))
    digest["immigration_watch"] = clean_text(digest.get("immigration_watch", ""))
    for section in digest.get("sections", []):
        for story in section.get("stories", []):
            for key in ("headline", "region"):
                story[key] = clean_text(story.get(key, ""))
            story["paragraphs"] = [clean_text(p) for p in story.get("paragraphs", [])]
            for source in story.get("sources", []):
                source["name"] = clean_text(source.get("name", ""))
    return digest
