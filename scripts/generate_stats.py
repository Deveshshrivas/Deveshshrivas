#!/usr/bin/env python3
"""Generate animated dark-mode GitHub telemetry SVGs matching deveshshrivas.github.io."""

from __future__ import annotations

import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
USERNAME = os.environ.get("GITHUB_USERNAME", "Deveshshrivas")
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    followers { totalCount }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        stargazerCount
        forkCount
        primaryLanguage { name color }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

LANG_COLORS = {
    "Python": "#22d3ee",
    "JavaScript": "#a78bfa",
    "TypeScript": "#38bdf8",
    "Jupyter Notebook": "#f472b6",
    "Web UI (HTML/CSS)": "#818cf8",
    "C++": "#34d399",
}


def fetch_github_data(token: str, login: str) -> dict:
    """Query GitHub GraphQL API across all owned non-fork repository pages."""
    cursor = None
    all_repos: list[dict] = []
    user_payload: dict | None = None

    while True:
        payload = json.dumps({"query": QUERY, "variables": {"login": login, "cursor": cursor}}).encode("utf-8")
        req = urllib.request.Request(
            GITHUB_GRAPHQL_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "devesh-profile-stats-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        if "errors" in body:
            raise RuntimeError(f"GitHub GraphQL error: {body['errors']}")

        user = body["data"]["user"]
        if user_payload is None:
            user_payload = user
        repos_conn = user["repositories"]
        all_repos.extend(repos_conn["nodes"])
        if not repos_conn["pageInfo"]["hasNextPage"]:
            break
        cursor = repos_conn["pageInfo"]["endCursor"]

    assert user_payload is not None
    user_payload["repositories"]["nodes"] = all_repos
    return user_payload


def compute_metrics(user: dict) -> dict:
    """Aggregate contribution streaks, totals, and primary stack breakdown."""
    repos = user["repositories"]["nodes"]
    contrib = user["contributionsCollection"]
    cal = contrib["contributionCalendar"]
    weeks = cal["weeks"]

    total_stars = sum(r["stargazerCount"] for r in repos)
    total_repos = user["repositories"]["totalCount"]
    total_commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    total_contribs = cal["totalContributions"]

    days = [day for week in weeks for day in week["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_day = max((d["contributionCount"] for d in days), default=0)

    best_streak = 0
    cur_streak = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur_streak += 1
            best_streak = max(best_streak, cur_streak)
        else:
            cur_streak = 0

    lang_counts: dict[str, int] = {}
    for repo in repos:
        pl = repo.get("primaryLanguage")
        if not pl:
            continue
        name = pl["name"]
        if name in ("HTML", "CSS", "EJS", "SCSS"):
            name = "Web UI (HTML/CSS)"
        lang_counts[name] = lang_counts.get(name, 0) + 1

    total_tagged = sum(lang_counts.values()) or 1
    top_langs = sorted(lang_counts.items(), key=lambda x: -x[1])[:5]

    weekly_totals = [sum(day["contributionCount"] for day in w["contributionDays"]) for w in weeks]

    return {
        "total_contribs": total_contribs,
        "total_commits": total_commits,
        "total_repos": total_repos,
        "total_stars": total_stars,
        "active_days": active_days,
        "best_streak": best_streak,
        "peak_day": peak_day,
        "top_langs": [(name, count, round(count * 100 / total_tagged, 1)) for name, count in top_langs],
        "weeks": weeks,
        "weekly_totals": weekly_totals,
    }


def build_stats_svg(m: dict) -> str:
    """Render assets/github-stats.svg with animated progress ring and stack bars."""
    radius = 50
    circumference = round(2 * math.pi * radius, 2)
    # Show visual progress relative to 600-contrib target (clamped 25%..95% for crisp arc)
    ratio = min(0.95, max(0.25, m["total_contribs"] / 650.0))
    dash_offset = round(circumference * (1.0 - ratio), 2)

    lang_rows = []
    y_start = 74
    bar_width = 240
    for idx, (name, count, pct) in enumerate(m["top_langs"]):
        y = y_start + idx * 27
        color = LANG_COLORS.get(name, "#8b5cf6")
        bar_w = max(16, round(368 * pct / 100.0, 1))
        delay = f"{idx * 0.12:.2f}s"
        lang_rows.append(
            f"""    <g>
      <circle cx="494" cy="{y - 4}" r="4" fill="{color}"/>
      <text x="506" y="{y}" class="sans" font-size="11.5" font-weight="600" fill="#e2e8f0">{name}</text>
      <text x="858" y="{y}" text-anchor="end" class="mono" font-size="10.5" fill="#94a3b8">{count} repos · {pct}%</text>
      <rect x="490" y="{y + 6}" width="368" height="6" rx="3" fill="#0f172a"/>
      <rect x="490" y="{y + 6}" width="{bar_w}" height="6" rx="3" fill="{color}" fill-opacity="0.9">
        <animate attributeName="width" from="0" to="{bar_w}" dur="0.9s" begin="{delay}" fill="freeze"/>
      </rect>
    </g>"""
        )

    lang_svg = "\n".join(lang_rows)
    updated_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 225" width="100%" role="img" aria-label="Devesh Shrivas GitHub Engineering Telemetry">
  <defs>
    <linearGradient id="statsBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.5"/>
      <stop offset="50%" stop-color="#334155" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#06b6d4" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#a78bfa"/>
      <stop offset="50%" stop-color="#e879f9"/>
      <stop offset="100%" stop-color="#22d3ee"/>
    </linearGradient>
    <clipPath id="statsClip">
      <rect x="2" y="2" width="896" height="221" rx="20"/>
    </clipPath>
  </defs>

  <style>
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: "Cascadia Code", "Fira Code", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; }}
  </style>

  <g clip-path="url(#statsClip)">
    <rect x="2" y="2" width="896" height="221" rx="20" fill="#070b14"/>
  </g>
  <rect x="2" y="2" width="896" height="221" rx="20" fill="none" stroke="url(#statsBorder)" stroke-width="1.4"/>

  <!-- Left Card: GitHub Telemetry -->
  <rect x="22" y="18" width="430" height="189" rx="16" fill="#0b111d" stroke="#1e293b" stroke-width="1.2"/>
  <text x="40" y="42" class="mono" font-size="10.5" font-weight="600" letter-spacing="1.6" fill="#a78bfa">GITHUB TELEMETRY</text>
  <text x="434" y="42" text-anchor="end" class="mono" font-size="9.5" fill="#64748b">SYNCED {updated_str}</text>

  <!-- Animated Contribution Ring -->
  <g transform="translate(102, 124)">
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="#1e293b" stroke-width="9"/>
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="url(#ringGrad)" stroke-width="9" stroke-linecap="round" stroke-dasharray="{circumference}" stroke-dashoffset="{dash_offset}" transform="rotate(-90)">
      <animate attributeName="stroke-dashoffset" from="{circumference}" to="{dash_offset}" dur="1.2s" fill="freeze"/>
    </circle>
    <text x="0" y="-2" text-anchor="middle" class="sans" font-size="24" font-weight="800" fill="#f8fafc">{m["total_contribs"]}</text>
    <text x="0" y="15" text-anchor="middle" class="mono" font-size="8.5" font-weight="600" letter-spacing="0.8" fill="#94a3b8">1Y CONTRIBS</text>
  </g>

  <!-- 2x2 Stat Pills -->
  <g>
    <rect x="176" y="64" width="122" height="58" rx="11" fill="#070b14" stroke="#1e293b"/>
    <text x="190" y="84" class="mono" font-size="9.5" fill="#64748b">COMMITS (1Y)</text>
    <text x="190" y="109" class="sans" font-size="20" font-weight="700" fill="#22d3ee">{m["total_commits"]}</text>

    <rect x="310" y="64" width="122" height="58" rx="11" fill="#070b14" stroke="#1e293b"/>
    <text x="324" y="84" class="mono" font-size="9.5" fill="#64748b">OWNED REPOS</text>
    <text x="324" y="109" class="sans" font-size="20" font-weight="700" fill="#a78bfa">{m["total_repos"]}</text>

    <rect x="176" y="132" width="122" height="58" rx="11" fill="#070b14" stroke="#1e293b"/>
    <text x="190" y="152" class="mono" font-size="9.5" fill="#64748b">TOTAL STARS</text>
    <text x="190" y="177" class="sans" font-size="20" font-weight="700" fill="#f472b6">{m["total_stars"]}</text>

    <rect x="310" y="132" width="122" height="58" rx="11" fill="#070b14" stroke="#1e293b"/>
    <text x="324" y="152" class="mono" font-size="9.5" fill="#64748b">ACTIVE / STREAK</text>
    <text x="324" y="177" class="sans" font-size="18" font-weight="700" fill="#34d399">{m["active_days"]}d · {m["best_streak"]}d</text>
  </g>

  <!-- Right Card: Primary Stack Distribution -->
  <rect x="468" y="18" width="410" height="189" rx="16" fill="#0b111d" stroke="#1e293b" stroke-width="1.2"/>
  <text x="490" y="42" class="mono" font-size="10.5" font-weight="600" letter-spacing="1.6" fill="#22d3ee">PRIMARY STACK BY REPO</text>
  <text x="858" y="42" text-anchor="end" class="mono" font-size="9.5" fill="#64748b">NON-FORK</text>

{lang_svg}
</svg>
"""


def heatmap_color(count: int) -> str:
    """Return obsidian-violet-cyan color for daily contribution intensity."""
    if count == 0:
        return "#111827"
    if count <= 2:
        return "#4c1d95"
    if count <= 6:
        return "#7c3aed"
    if count <= 14:
        return "#d946ef"
    return "#22d3ee"


def build_activity_wave_svg(m: dict) -> str:
    """Render assets/activity-wave.svg with weekly velocity spline + 53-week heatmap."""
    weeks = m["weeks"]
    weekly = m["weekly_totals"]
    n_weeks = max(len(weekly), 1)
    max_w = max(weekly) or 1

    # Spline chart box: x from 30 to 870 (w=840), y from 46 to 98 (h=52)
    x0, x1 = 32.0, 868.0
    y_base, y_top = 96.0, 46.0
    pts: list[tuple[float, float]] = []
    for i, val in enumerate(weekly):
        x = x0 + (i / max(n_weeks - 1, 1)) * (x1 - x0)
        scaled = math.pow(val / max_w, 0.62) if val > 0 else 0.0
        y = y_base - scaled * (y_base - y_top)
        pts.append((round(x, 1), round(y, 1)))

    # Smooth path via midpoint quadratic Bezier segments
    path_d = f"M {pts[0][0]},{pts[0][1]}"
    for i in range(1, len(pts)):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        mx, my = round((px + cx) / 2, 1), round((py + cy) / 2, 1)
        path_d += f" Q {px},{py} {mx},{my}"
    path_d += f" L {pts[-1][0]},{pts[-1][1]}"
    area_d = f"{path_d} L {pts[-1][0]},{y_base} L {pts[0][0]},{y_base} Z"

    # Heatmap cells: 53 weeks centered across 840px -> step=15.8px, cell=11.5px, y=108..176
    cells = []
    cell_size = 8.5
    step_x = 15.8
    step_y = 10.2
    start_x = 32.0
    start_y = 106.0
    for wi, week in enumerate(weeks[-53:]):
        cx = round(start_x + wi * step_x, 1)
        for di, day in enumerate(week["contributionDays"]):
            cy = round(start_y + di * step_y, 1)
            col = heatmap_color(day["contributionCount"])
            cells.append(f'<rect x="{cx}" y="{cy}" width="{cell_size}" height="{cell_size}" rx="2.2" fill="{col}"/>')
    heatmap_svg = "\n    ".join(cells)

    last_x, last_y = pts[-1]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 192" width="100%" role="img" aria-label="52-Week Contribution Velocity and Heatmap">
  <defs>
    <linearGradient id="actBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.5"/>
      <stop offset="50%" stop-color="#334155" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#06b6d4" stop-opacity="0.5"/>
    </linearGradient>
    <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#8b5cf6"/>
      <stop offset="55%" stop-color="#e879f9"/>
      <stop offset="100%" stop-color="#22d3ee"/>
    </linearGradient>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#06b6d4" stop-opacity="0.02"/>
    </linearGradient>
    <clipPath id="actClip">
      <rect x="2" y="2" width="896" height="188" rx="20"/>
    </clipPath>
  </defs>

  <style>
    .mono {{ font-family: "Cascadia Code", "Fira Code", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace; }}
    @keyframes drawLine {{
      from {{ stroke-dashoffset: 1400; }}
      to {{ stroke-dashoffset: 0; }}
    }}
    .curve {{
      stroke-dasharray: 1400;
      stroke-dashoffset: 0;
      animation: drawLine 2.1s ease-out forwards;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .curve {{ animation: none; }}
    }}
  </style>

  <g clip-path="url(#actClip)">
    <rect x="2" y="2" width="896" height="188" rx="20" fill="#070b14"/>
  </g>
  <rect x="2" y="2" width="896" height="188" rx="20" fill="none" stroke="url(#actBorder)" stroke-width="1.4"/>

  <!-- Header -->
  <text x="32" y="30" class="mono" font-size="10.5" font-weight="600" letter-spacing="1.6" fill="#a78bfa">// CONTRIBUTION VELOCITY · LAST 52 WEEKS</text>
  <rect x="646" y="15" width="224" height="22" rx="11" fill="#8b5cf6" fill-opacity="0.12" stroke="#8b5cf6" stroke-opacity="0.32"/>
  <text x="758" y="29.5" text-anchor="middle" class="mono" font-size="9.5" font-weight="600" fill="#ddd6fe">{m["total_contribs"]} CONTRIBS · PEAK {m["peak_day"]}/DAY</text>

  <!-- Baseline & Velocity Spline -->
  <line x1="32" y1="96" x2="868" y2="96" stroke="#1e293b" stroke-width="1"/>
  <path d="{area_d}" fill="url(#areaGrad)"/>
  <path d="{path_d}" fill="none" stroke="url(#lineGrad)" stroke-width="2.2" stroke-linecap="round" class="curve"/>
  <circle cx="{last_x}" cy="{last_y}" r="5" fill="#22d3ee" fill-opacity="0.45">
    <animate attributeName="r" values="3.5;8.5;3.5" dur="2.1s" repeatCount="indefinite"/>
    <animate attributeName="fill-opacity" values="0.6;0.08;0.6" dur="2.1s" repeatCount="indefinite"/>
  </circle>
  <circle cx="{last_x}" cy="{last_y}" r="3.2" fill="#22d3ee"/>

  <!-- 53-Week Micro Heatmap -->
  <g>
    {heatmap_svg}
  </g>
</svg>
"""


def main() -> int:
    token = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Error: set GH_STATS_TOKEN or GITHUB_TOKEN.", file=sys.stderr)
        return 1

    user = fetch_github_data(token, USERNAME)
    metrics = compute_metrics(user)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "github-stats.svg").write_text(build_stats_svg(metrics), encoding="utf-8")
    (ASSETS_DIR / "activity-wave.svg").write_text(build_activity_wave_svg(metrics), encoding="utf-8")

    print(
        f"Generated stats SVGs for {USERNAME}: "
        f"{metrics['total_contribs']} contribs, {metrics['total_commits']} commits, "
        f"{metrics['total_repos']} repos, {metrics['total_stars']} stars"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
