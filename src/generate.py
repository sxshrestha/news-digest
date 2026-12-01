"""
Step 1 of the pipeline: ask Claude to research and write the digest.

How it works
------------
We send one request to the Claude API with two "server tools" switched on:
web_search and web_fetch. "Server tool" means Anthropic runs the searches
for us; our code doesn't have to do anything while Claude researches.
Claude searches, reads articles, then replies with the digest as JSON.

If that JSON is malformed (for example, an unescaped quote inside a story),
we don't throw away the expensive research. We make one small extra call,
with no tools, that uses "structured outputs" to return the same digest as
guaranteed-valid JSON. This is like fixing one bad row with a cleaning step
instead of re-running the whole data collection.
"""

import json
import re
from datetime import datetime, timedelta

import anthropic

from src import settings
from src.clean import clean_digest
from src.prompt import SYSTEM_PROMPT, user_prompt


# The exact shape of a digest, as a JSON Schema. Used only by the repair
# step: structured outputs guarantee the reply parses and matches this shape.
# (We can't use structured outputs on the main research call, because web
# search results come with citations, and the API doesn't allow citations
# together with structured outputs.)
DIGEST_SCHEMA = {
    "type": "object",
    "properties": {
        "top_note": {"type": "string"},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "stories": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "emoji": {"type": "string"},
                                "headline": {"type": "string"},
                                "region": {"type": "string"},
                                "paragraphs": {"type": "array", "items": {"type": "string"}},
                                "sources": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "name": {"type": "string"},
                                            "url": {"type": "string"},
                                        },
                                        "required": ["name", "url"],
                                        "additionalProperties": False,
                                    },
                                },
                            },
                            "required": ["emoji", "headline", "region", "paragraphs", "sources"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["name", "stories"],
                "additionalProperties": False,
            },
        },
        "immigration_watch": {"type": "string"},
    },
    "required": ["top_note", "sections", "immigration_watch"],
    "additionalProperties": False,
}


def _tools():
    """The tools Claude may use, with caps that keep costs predictable."""
    return [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": settings.MAX_WEB_SEARCHES,
        },
        {
            "type": "web_fetch_20250910",
            "name": "web_fetch",
            "max_uses": settings.MAX_WEB_FETCHES,
            "max_content_tokens": settings.MAX_FETCH_TOKENS,
        },
    ]


def _call_claude(client, messages):
    """
    Send the conversation to Claude and return the final response.

    A long research turn can come back with stop_reason == "pause_turn",
    meaning "I'm not finished, send that back to me so I can keep going".
    We loop until Claude says it's done (stop_reason == "end_turn").
    """
    for attempt in range(6):
        response = client.messages.create(
            model=settings.MODEL,
            max_tokens=settings.MAX_OUTPUT_TOKENS,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=_tools(),
        )
        _log_usage(response)
        if response.stop_reason != "pause_turn":
            return response
        # Hand Claude's partial work back so it can continue.
        messages = messages + [{"role": "assistant", "content": response.content}]
    raise RuntimeError("Claude kept pausing; giving up for this run.")


def _log_usage(response, label=""):
    """Print what this call used, so you can see where the cost goes."""
    u = response.usage
    searches = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0)
    print(
        f"  {label}tokens in: {u.input_tokens:,}  out: {u.output_tokens:,}  "
        f"web searches: {searches}  stop: {response.stop_reason}"
    )


def _reply_text(response) -> str:
    """
    Join all the text in Claude's reply.

    The reply can be split across several text blocks (citations cause
    this), so we glue them back together.
    """
    return "".join(b.text for b in response.content if b.type == "text")


def _repair_json(client, broken: str) -> dict:
    """
    Turn almost-valid digest JSON into valid JSON with one cheap call.

    No tools, so no searching. output_config.format makes the API constrain
    Claude's reply to DIGEST_SCHEMA, so the result always parses.
    Costs about $0.05 (roughly 4k tokens in, 4k out), and only runs when the
    main reply was malformed.
    """
    print("  JSON was malformed; asking Claude to repair it (no tools, ~$0.05)...")
    response = client.messages.create(
        model=settings.MODEL,
        max_tokens=settings.MAX_OUTPUT_TOKENS,
        messages=[{
            "role": "user",
            "content": (
                "The text below is a news digest that was meant to be JSON but "
                "has syntax errors (for example unescaped quotation marks). "
                "Return the same digest as valid JSON. Keep every section, "
                "story, paragraph, source and URL exactly as written; only fix "
                "the syntax.\n\n" + broken
            ),
        }],
        # Sent via extra_body so it works whichever SDK version is installed.
        extra_body={
            "output_config": {
                "format": {"type": "json_schema", "schema": DIGEST_SCHEMA}
            }
        },
    )
    _log_usage(response, label="repair: ")
    if response.stop_reason != "end_turn":
        raise ValueError(f"JSON repair stopped early: {response.stop_reason}")
    return json.loads(_reply_text(response))


def _extract_json(client, response) -> dict:
    """Pull the digest JSON out of Claude's reply, repairing it if needed."""
    text = _reply_text(response)
    match = re.search(r"<digest_json>(.*?)</digest_json>", text, re.DOTALL)
    if not match:
        raise ValueError("No <digest_json> block in Claude's reply:\n" + text[-2000:])
    raw = match.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        # Show where it broke, so the log explains what went wrong.
        print(f"  JSON error: {e}")
        print(f"  Near: ...{raw[max(0, e.pos - 150):e.pos + 50]}...")
        return _repair_json(client, raw)


def _validate(digest: dict) -> None:
    """Basic checks so a malformed digest never replaces a good page."""
    sections = digest.get("sections")
    if not sections:
        raise ValueError("Digest has no sections.")
    count = sum(len(s.get("stories", [])) for s in sections)
    if not 3 <= count <= 10:
        raise ValueError(f"Expected about 5-7 stories, got {count}.")
    for s in sections:
        for story in s.get("stories", []):
            for key in ("headline", "paragraphs", "sources"):
                if not story.get(key):
                    raise ValueError(f"Story missing '{key}': {story.get('headline')}")
    if not digest.get("immigration_watch"):
        raise ValueError("Digest is missing the Immigration Watch note.")


def generate_digest(now: datetime, days_covered: int) -> dict:
    """Run the research and return the digest as a Python dict."""
    start = now - timedelta(days=days_covered)
    period = f"{start:%B} {start.day} to {now:%B} {now.day}, {now.year}"
    today = f"{now:%A, %B} {now.day}, {now.year}"

    # The client reads your key from the ANTHROPIC_API_KEY environment variable.
    client = anthropic.Anthropic(timeout=600)
    messages = [{"role": "user", "content": user_prompt(period, today)}]

    print(f"Asking {settings.MODEL} for the digest ({period})...")
    response = _call_claude(client, messages)
    digest = clean_digest(_extract_json(client, response))
    _validate(digest)

    digest["generated_at"] = now.isoformat()
    digest["period"] = period
    return digest
