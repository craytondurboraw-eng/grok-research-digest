#!/usr/bin/env python3
"""grok-research-digest: watch arXiv for new papers, summarize with Grok.

Standard library only. Usage:
    python3 digest.py [--topics topics.json] [--days 7] [--max-results 10]
                      [--out digests] [--dry-run]

Set XAI_API_KEY to enable Grok summaries; GROK_MODEL picks the model
(default: grok-4-fast). Without a key, the digest still lists the papers.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

ARXIV_API = "https://export.arxiv.org/api/query"
GROK_API = "https://api.x.ai/v1/chat/completions"
ATOM = "{http://www.w3.org/2005/Atom}"


def load_topics(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    topics = data.get("topics", [])
    if not topics:
        raise ValueError(f"no topics found in {path}")
    return topics


def fetch_arxiv(query, max_results):
    params = urllib.parse.urlencode({
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    req = urllib.request.Request(
        f"{ARXIV_API}?{params}", headers={"User-Agent": "grok-research-digest/0.1"}
    )
    # arXiv rate-limits shared CI IPs; retry transient failures with backoff
    # instead of failing the whole digest on one hiccup.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                root = ET.fromstring(resp.read())
            break
        except (urllib.error.URLError, TimeoutError, ET.ParseError) as exc:
            if attempt == 3:
                raise
            delay = 5 * (2 ** attempt)
            print(f"arXiv fetch failed ({exc}); retrying in {delay}s",
                  file=sys.stderr)
            time.sleep(delay)
    papers = []
    for entry in root.findall(f"{ATOM}entry"):
        title = " ".join((entry.findtext(f"{ATOM}title") or "").split())
        summary = " ".join((entry.findtext(f"{ATOM}summary") or "").split())
        published = entry.findtext(f"{ATOM}published") or ""
        link = ""
        for l in entry.findall(f"{ATOM}link"):
            if l.get("title") == "pdf":
                link = l.get("href", "")
        authors = [
            a.findtext(f"{ATOM}name")
            for a in entry.findall(f"{ATOM}author")
        ]
        papers.append({
            "title": title,
            "summary": summary,
            "published": published,
            "link": link,
            "authors": [a for a in authors if a],
        })
    return papers


def recent(papers, days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    kept = []
    for p in papers:
        try:
            pub = datetime.fromisoformat(p["published"].replace("Z", "+00:00"))
        except ValueError:
            continue
        if pub >= cutoff:
            kept.append(p)
    return kept


def grok_summarize(api_key, model, topic_name, papers):
    listing = "\n".join(
        f"{i + 1}. {p['title']} — {', '.join(p['authors'][:3])} "
        f"({p['published'][:10]})\n   Abstract: {p['summary'][:600]}"
        for i, p in enumerate(papers)
    )
    prompt = (
        f"Topic: {topic_name}. Rank these new arXiv papers by relevance to the "
        f"topic, most relevant first. For each, give a 2-3 sentence summary of "
        f"what the paper actually does or finds, and one line on why it matters "
        f"for someone following this topic. Reply in Markdown, keep it tight.\n\n{listing}"
    )
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(
        GROK_API,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    return data["choices"][0]["message"]["content"]


def render_digest(date_str, sections):
    lines = [f"# Research digest — {date_str}", ""]
    for name, body in sections:
        lines += [f"## {name}", "", body.strip(), ""]
    return "\n".join(lines)


def plain_section(papers):
    if not papers:
        return "No new papers in this window."
    lines = []
    for p in papers:
        lines.append(
            f"- **[{p['title']}]({p['link']})** — "
            f"{', '.join(p['authors'][:3])} ({p['published'][:10]})"
        )
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--topics", default="topics.json")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--max-results", type=int, default=10)
    ap.add_argument("--out", default="digests")
    ap.add_argument("--dry-run", action="store_true",
                    help="fetch only, skip the Grok API call")
    args = ap.parse_args(argv)

    topics = load_topics(args.topics)
    api_key = os.environ.get("XAI_API_KEY")
    model = os.environ.get("GROK_MODEL", "grok-4-fast")
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sections = []
    for i, t in enumerate(topics):
        if i:
            time.sleep(3)  # arXiv asks for >=3s between API calls
        papers = recent(fetch_arxiv(t["query"], args.max_results), args.days)
        print(f"{t['name']}: {len(papers)} new papers", file=sys.stderr)
        if api_key and not args.dry_run and papers:
            try:
                body = grok_summarize(api_key, model, t["name"], papers)
            except Exception as exc:  # keep the digest even if the API fails
                print(f"Grok API failed for {t['name']}: {exc}", file=sys.stderr)
                body = plain_section(papers)
        else:
            body = plain_section(papers)
        sections.append((t["name"], body))

    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, f"{date_str}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(render_digest(date_str, sections))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
