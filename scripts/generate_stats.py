#!/usr/bin/env python3
"""Generate self-hosted Tokyo Night SVG cards for the GitHub profile README.

Avoids public github-readme-stats.vercel.app 503 outages by rendering crisp
SVGs directly from GitHub's GraphQL API (public, non-fork owned repositories).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    name
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        defaultBranchRef {
          target {
            ... on Commit {
              history { totalCount }
            }
          }
        }
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    repositoriesContributedTo(first: 50, contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) {
      totalCount
    }
  }
}
"""

FALLBACK_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Java": "#b07219",
    "HCL": "#844FBA",
    "Shell": "#89e051",
    "PowerShell": "#4C8BF5",
    "Dockerfile": "#384d54",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "Open Policy Agent": "#7d9199",
    "PLpgSQL": "#336790",
}

DARK_COLOR_OVERRIDES = {
    "#012456": "#4C8BF5",
}


def fetch_github_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "myselflove-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def compute_metrics(data: dict) -> tuple[dict, list[tuple[str, int, str]]]:
    user = data["data"]["user"]
    repos = user["repositories"]["nodes"]

    total_stars = sum(r.get("stargazerCount", 0) for r in repos)
    total_commits = 0
    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}

    for r in repos:
        ref = r.get("defaultBranchRef") or {}
        target = ref.get("target") or {}
        history = target.get("history") or {}
        total_commits += history.get("totalCount", 0)

        for edge in (r.get("languages") or {}).get("edges", []):
            name = edge["node"]["name"]
            size = edge["size"]
            color = edge["node"].get("color") or FALLBACK_COLORS.get(name, "#70a5fd")
            color = DARK_COLOR_OVERRIDES.get(color.lower(), color)
            lang_bytes[name] = lang_bytes.get(name, 0) + size
            lang_colors[name] = color

    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)
    top_langs = [(name, size, lang_colors[name]) for name, size in sorted_langs[:8]]

    stats = {
        "name": user.get("name") or user["login"],
        "public_repos": user["repositories"]["totalCount"],
        "commits": total_commits,
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "stars": total_stars,
        "followers": user["followers"]["totalCount"],
        "contributed_to": user["repositoriesContributedTo"]["totalCount"],
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }
    return stats, top_langs


def render_stats_svg(stats: dict) -> str:
    title = html.escape(f"{stats['name']}'s GitHub Stats")
    rows = [
        ("Public Repositories", stats["public_repos"], "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"),
        ("Commits (main)", stats["commits"], "M10.5 7.75a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm1.43.75a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 1 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 1 1 0 1.5Z"),
        ("Pull Requests", stats["prs"], "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z"),
        ("Stars Earned", stats["stars"], "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"),
        ("Followers", stats["followers"], "M2 5.5a3.5 3.5 0 1 1 5.898 2.549 5.508 5.508 0 0 1 3.034 4.084.75.75 0 1 1-1.482.235 4 4 0 0 0-7.9 0 .75.75 0 0 1-1.482-.236A5.507 5.507 0 0 1 3.102 8.05 3.493 3.493 0 0 1 2 5.5ZM11 4a3.001 3.001 0 0 1 2.22 5.018 5.01 5.01 0 0 1 2.56 3.012.749.749 0 0 1-.885.954.752.752 0 0 1-.549-.514 3.507 3.507 0 0 0-2.522-2.372.75.75 0 0 1-.574-.73v-.352a.75.75 0 0 1 .416-.672A1.5 1.5 0 0 0 11 5.5.75.75 0 0 1 11 4Z"),
    ]

    row_parts = []
    for idx, (label, value, icon_path) in enumerate(rows):
        y = 58 + idx * 24
        row_parts.append(
            f'<g transform="translate(25, {y})">'
            f'<svg width="14" height="14" y="-11" viewBox="0 0 16 16" fill="#bf91f3">'
            f'<path d="{icon_path}"/></svg>'
            f'<text x="24" y="0" class="label">{html.escape(label)}:</text>'
            f'<text x="215" y="0" class="value">{value}</text>'
            f'</g>'
        )

    updated = html.escape(stats["updated_utc"])
    return f"""<svg width="450" height="195" viewBox="0 0 450 195" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">
  <defs>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#70a5fd"/>
      <stop offset="100%" stop-color="#bf91f3"/>
    </linearGradient>
  </defs>
  <style>
    .title {{ font: 600 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
    .label {{ font: 600 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #38bdae; }}
    .value {{ font: 700 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #e4f0fb; }}
    .ring-num {{ font: 700 24px 'Segoe UI', Ubuntu, Sans-Serif; fill: #e4f0fb; }}
    .ring-sub {{ font: 600 10px 'Segoe UI', Ubuntu, Sans-Serif; fill: #bf91f3; letter-spacing: 0.8px; }}
    .meta {{ font: 400 10px 'Segoe UI', Ubuntu, Sans-Serif; fill: #565f89; }}
  </style>
  <rect x="0" y="0" rx="6" width="450" height="195" fill="#1a1b27"/>
  <text x="25" y="34" class="title">{title}</text>
  {"".join(row_parts)}
  <g transform="translate(362, 102)">
    <circle cx="0" cy="0" r="42" fill="none" stroke="#292e42" stroke-width="5"/>
    <circle cx="0" cy="0" r="42" fill="none" stroke="url(#ringGrad)" stroke-width="5" stroke-dasharray="264" stroke-dashoffset="36" stroke-linecap="round" transform="rotate(-90)"/>
    <text x="0" y="3" text-anchor="middle" class="ring-num">{stats['commits']}</text>
    <text x="0" y="20" text-anchor="middle" class="ring-sub">COMMITS</text>
  </g>
  <text x="25" y="182" class="meta">Public repos • Updated {updated}</text>
</svg>
"""


def render_langs_svg(top_langs: list[tuple[str, int, str]]) -> str:
    total = sum(size for _, size, _ in top_langs) or 1
    bar_width = 400.0

    rects = []
    cur_x = 0.0
    for name, size, color in top_langs:
        seg_w = (size / total) * bar_width
        if seg_w < 1.5 and size > 0:
            seg_w = 1.5
        rects.append(
            f'<rect x="{cur_x:.2f}" y="0" width="{seg_w:.2f}" height="10" fill="{html.escape(color)}"/>'
        )
        cur_x += seg_w

    legend_parts = []
    for idx, (name, size, color) in enumerate(top_langs):
        col = idx % 2
        row = idx // 2
        x = 25 + col * 205
        y = 86 + row * 22
        pct = (size / total) * 100
        pct_str = f"{pct:.1f}%" if pct >= 0.1 else "&lt;0.1%"
        legend_parts.append(
            f'<g transform="translate({x}, {y})">'
            f'<circle cx="5" cy="-4" r="5" fill="{html.escape(color)}"/>'
            f'<text x="16" y="0" class="lang-name">{html.escape(name)}</text>'
            f'<text x="190" y="0" text-anchor="end" class="lang-pct">{pct_str}</text>'
            f'</g>'
        )

    return f"""<svg width="450" height="175" viewBox="0 0 450 175" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Most Used Languages">
  <defs>
    <clipPath id="barClip">
      <rect x="0" y="0" width="400" height="10" rx="5"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font: 600 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
    .meta {{ font: 400 10.5px 'Segoe UI', Ubuntu, Sans-Serif; fill: #565f89; }}
    .lang-name {{ font: 500 12px 'Segoe UI', Ubuntu, Sans-Serif; fill: #a9b1d6; }}
    .lang-pct {{ font: 600 11.5px 'Segoe UI', Ubuntu, Sans-Serif; fill: #38bdae; }}
  </style>
  <rect x="0" y="0" rx="6" width="450" height="175" fill="#1a1b27"/>
  <text x="25" y="34" class="title">Most Used Languages</text>
  <text x="425" y="34" text-anchor="end" class="meta">Public repos</text>
  <g transform="translate(25, 50)" clip-path="url(#barClip)">
    <rect x="0" y="0" width="400" height="10" fill="#292e42"/>
    {"".join(rects)}
  </g>
  {"".join(legend_parts)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", "myselflove"))
    parser.add_argument("--input", type=Path, help="Optional pre-fetched GraphQL JSON file")
    parser.add_argument("--out-dir", type=Path, default=Path("assets"))
    args = parser.parse_args()

    if args.input:
        data = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("ERROR: GITHUB_TOKEN is required when --input is not provided.", file=sys.stderr)
            return 1
        data = fetch_github_data(args.username, token)

    stats, top_langs = compute_metrics(data)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "github-stats.svg").write_text(render_stats_svg(stats), encoding="utf-8")
    (args.out_dir / "top-langs.svg").write_text(render_langs_svg(top_langs), encoding="utf-8")
    print(f"Generated {args.out_dir / 'github-stats.svg'} and {args.out_dir / 'top-langs.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
