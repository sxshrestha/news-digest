"""
Step 2 of the pipeline: turn the digest data into a web page.

We use Jinja2, a templating library: templates/page.html.j2 is an HTML file
with placeholders like {{ story.headline }}, and Jinja fills them in.
Keeping the HTML in a template means you can restyle the page without
touching any Python.
"""

import os
from datetime import datetime, timedelta

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src import settings

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")


def refresh_url() -> str:
    """
    Link for the "Refresh now" button.

    It points to the GitHub page where you press "Run workflow". Only you,
    as the repo owner, can press it there, so a stranger who finds the page
    can't run up your API bill. GitHub sets GITHUB_REPOSITORY automatically
    when the workflow runs; locally there's nothing to link to.
    """
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return ""
    return f"https://github.com/{repo}/actions/workflows/digest.yml"


def render_page(digest: dict, out_path: str) -> None:
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(["html", "j2"]),  # guards against stray HTML in the text
    )
    template = env.get_template("page.html.j2")

    generated = datetime.fromisoformat(digest["generated_at"])
    next_update = generated + timedelta(days=settings.UPDATE_EVERY_DAYS)

    html = template.render(
        digest=digest,
        updated_text=f"{generated:%A, %B} {generated.day} · {generated.hour % 12 or 12}:{generated:%M %p} ET",
        next_text=f"{next_update:%A, %B} {next_update.day}",
        refresh_url=refresh_url(),
        story_count=sum(len(s["stories"]) for s in digest["sections"]),
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {out_path}")
