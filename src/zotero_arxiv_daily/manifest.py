"""Publish only the bibliographic fields of the papers selected for delivery."""

import json
import re
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .protocol import Paper


_ARXIV = re.compile(
    r"https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})"
    r"(?:v\d+)?(?:\.pdf)?/?(?:[?#].*)?", re.IGNORECASE,
)


def _record(paper: "Paper") -> dict:
    match = _ARXIV.fullmatch(paper.url) or _ARXIV.fullmatch(paper.pdf_url or "")
    # Keep this explicit: the Paper object also carries full text and personal scores.
    return {
        "arxiv_id": match[1] if match else None,
        "source": paper.source,
        "title": paper.title,
        "authors": paper.authors,
        "url": paper.url,
        "pdf_url": paper.pdf_url,
        "abstract": paper.abstract,
        "tldr": paper.tldr,
    }


def write_manifest(path: Path, day: str, papers: list["Paper"]) -> None:
    """Write a whole UTF-8 snapshot in email order, including an empty delivery."""
    manifest = {
        "schema_version": 1,
        "date": date.fromisoformat(day).isoformat(),
        "count": len(papers),
        "papers": [_record(p) for p in papers],
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
