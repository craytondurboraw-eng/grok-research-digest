# grok-research-digest

A small scheduled digest tool: watch arXiv for new papers on the topics you care about, rank and summarize them with the Grok API, and publish the result as a Markdown digest.

This is an early-stage starter project. It does one thing, it runs with only the Python standard library, and it is meant to grow: more sources (bioRxiv, PubMed), scheduled runs, and better ranking are on the roadmap below.

## Why this exists

Keeping up with new papers means re-running the same searches every day. This tool automates the boring part — fetching, filtering by date, and drafting a first-pass summary — so a human only has to read the digest and decide what matters.

## How it works

1. `topics.json` lists the topics to watch (each with an arXiv search query).
2. `digest.py` queries the arXiv API for recent papers in each topic.
3. If `XAI_API_KEY` is set, it asks the Grok API to rank the papers by relevance and write a short summary of each.
4. It writes one Markdown file per run into `digests/` (e.g. `digests/2026-12-05.md`).

Without an API key it still works: it fetches the papers and writes the digest with titles, authors and links, just without the AI summaries (`--dry-run` does the same and skips the API call entirely).

## Usage

```bash
# Python 3.11+, no third-party dependencies
cp topics.example.json topics.json   # then edit the topics
export XAI_API_KEY=<redacted>
python3 digest.py --days 7 --max-results 10
```

Options:

- `--topics PATH` — topic file (default: `topics.json`)
- `--days N` — only papers from the last N days (default: 7)
- `--max-results N` — papers fetched per topic (default: 10)
- `--out DIR` — digest output directory (default: `digests`)
- `--dry-run` — fetch only, no Grok API call

The Grok model is set with `GROK_MODEL` (default: `grok-4-fast`); check the xAI docs for current model IDs.

## Example topics

`topics.example.json` ships with two example topics — MASLD / liver fibrosis research, and AI model releases — because those are what the maintainer actually follows. Replace them with your own.

## Scheduled runs

A GitHub Actions workflow (`.github/workflows/digest.yml`) runs the digest daily at 01:00 UTC and commits the result to `digests/`. It uses `topics.json` if present, otherwise `topics.example.json`. To get the AI-ranked summaries in scheduled runs, add your xAI key as a repository secret named `XAI_API_KEY` (Settings → Secrets and variables → Actions); without it the workflow still publishes a fetch-only digest.

## Roadmap

- [ ] bioRxiv / medRxiv and PubMed sources
- [x] Scheduled runs via GitHub Actions, digest committed back to the repo
- [ ] Deduplication against previous digests
- [ ] Relevance feedback: mark papers and tune ranking over time

## License

MIT — see [LICENSE](LICENSE).
