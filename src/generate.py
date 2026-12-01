"""
Step 1 of the pipeline: ask Claude to research and write the digest.

How it works
------------
We send one request to the Claude API with two "server tools" switched on:
web_search and web_fetch. "Server tool" means Anthropic runs the searches
for us; our code doesn't have to do anything while Claude researches.
Claude searches, reads articles, then replies with the digest as JSON.
"""

import json
import re
from datetime import datetime, timedelta

import anthropic

from src import settings
from src.prompt import SYSTEM_PROMPT, user_prompt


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


def _log_usage(response):
    """Print what this call used, so you can see where the cost goes."""
    u = response.usage
    searches = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0)
    print(
        f"  tokens in: {u.input_tokens:,}  out: {u.output_tokens:,}  "
        f"web searches: {searches}  stop: {response.stop_reason}"
    )


def _extract_json(response) -> dict:
    """
    Pull the JSON out of Claude's reply.

    The reply can be split across several text blocks (citations cause
    this), so we join all the text, then take what's between the
    <digest_json> tags.
    """
    text = "".join(b.text for b in response.content if b.type == "text")
    match = re.search(r"<digest_json>(.*?)</digest_json>", text, re.DOTALL)
    if not match:
        raise ValueError("No <digest_json> block in Claude's reply:\n" + text[-2000:])
    return json.loads(match.group(1))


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
    digest = _extract_json(response)
    _validate(digest)

    digest["generated_at"] = now.isoformat()
    digest["period"] = period
    return digest
