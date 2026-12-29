#!/usr/bin/env python3
"""Daily scan of senior legal / compliance / QHSE / sustainability postings in Northern Italy.

Sources: Indeed Italia and LinkedIn (guest) through python-jobspy. Everything is driven by config.json
(search terms, locations, title filters). Output: latest.md (human and LLM readable), latest.csv,
and seen.csv (memory of every URL already reported, so new postings are marked NEW).

No personal data lives in this repository: only search terms, cities and filter words.
"""
import json, re, sys, os, html, datetime as dt
from zoneinfo import ZoneInfo
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
ROME = ZoneInfo("Europe/Rome")
NOW = dt.datetime.now(ROME)
TODAY = NOW.date()

INC = re.compile("|".join(CFG["title_include"]), re.I)
EXC = re.compile("|".join(CFG["title_exclude"]), re.I)
TIER_A = re.compile("|".join(CFG["director_words"]), re.I)
SECTOR_FLAG = re.compile("|".join(CFG["sector_flag_words"]), re.I)
SENIOR_SITES = CFG.get("sites", ["indeed", "linkedin"])
MAX_DAYS = int(CFG.get("max_days_old", 14))


def clean(s, n=260):
    if not isinstance(s, str):
        return ""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = re.sub(r"[\*\#\|`_]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n]


def scrape():
    from jobspy import scrape_jobs
    frames = []
    for term in CFG["search_terms"]:
        for loc in CFG["locations"]:
            try:
                df = scrape_jobs(
                    site_name=SENIOR_SITES,
                    search_term=term,
                    location=loc,
                    results_wanted=int(CFG.get("results_per_term", 25)),
                    hours_old=int(CFG.get("hours_old", 336)),
                    country_indeed=CFG.get("country_indeed", "Italy"),
                    linkedin_fetch_description=False,
                )
                if df is not None and len(df):
                    df["search_term"] = term
                    frames.append(df)
                print(f"ok   {term!r} @ {loc!r}: {0 if df is None else len(df)}", flush=True)
            except Exception as e:  # one failing call never kills the run
                print(f"fail {term!r} @ {loc!r}: {str(e)[:120]}", flush=True)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def main():
    raw = scrape()
    cols = ["title", "company", "location", "job_url", "site", "date_posted", "description", "search_term", "job_type", "is_remote"]
    for c in cols:
        if c not in raw.columns:
            raw[c] = None
    df = raw[cols].copy()
    df["title"] = df["title"].astype(str).str.strip()
    df["company"] = df["company"].astype(str).str.strip().replace({"nan": "", "None": ""})
    df = df[df["title"].str.len() > 2]
    # freshness
    df["date_posted"] = pd.to_datetime(df["date_posted"], errors="coerce").dt.date
    df["days_old"] = df["date_posted"].apply(lambda d: None if (d is None or pd.isna(d)) else (TODAY - d).days)
    df = df[(df["days_old"].isna()) | (df["days_old"] <= MAX_DAYS)]
    # title filters
    df = df[df["title"].str.contains(INC) & ~df["title"].str.contains(EXC)]
    # dedupe
    df["key"] = (df["title"].str.lower().str.replace(r"\W+", " ", regex=True).str.strip() + "|" + df["company"].str.lower().str.strip())
    df = df.drop_duplicates(subset=["job_url"]).drop_duplicates(subset=["key"])
    # tiering and sector flag
    df["tier"] = df["title"].apply(lambda t: "A" if TIER_A.search(t) else "B")
    blob = (df["company"].fillna("") + " " + df["description"].fillna("").astype(str).str[:1500])
    df["sector_flag"] = blob.str.contains(SECTOR_FLAG)
    df["snippet"] = df["description"].apply(clean)
    # memory of what was already reported
    seen_path = os.path.join(HERE, "seen.csv")
    seen = pd.read_csv(seen_path) if os.path.exists(seen_path) else pd.DataFrame(columns=["job_url", "first_seen", "title", "company"])
    seen_urls = set(seen["job_url"].astype(str))
    df["new"] = ~df["job_url"].astype(str).isin(seen_urls)
    add = df[df["new"]][["job_url", "title", "company"]].copy()
    add["first_seen"] = TODAY.isoformat()
    seen = pd.concat([seen, add[["job_url", "first_seen", "title", "company"]]], ignore_index=True).drop_duplicates(subset=["job_url"])
    seen.to_csv(seen_path, index=False)
    # order: new first, tier A first, freshest first
    df = df.sort_values(["new", "tier", "days_old"], ascending=[False, True, True], na_position="last")
    df.to_csv(os.path.join(HERE, "latest.csv"), index=False)
    write_markdown(df)
    write_html(df)
    print(f"done: {len(raw)} raw rows -> {len(df)} matches ({int(df['new'].sum())} new)")


def row_md(r):
    posted = r["date_posted"].isoformat() if (r["date_posted"] is not None and pd.notna(r["date_posted"])) else "n/a"
    flag = " ⚠ sector check (pharma/chemicals words in text)" if r["sector_flag"] else ""
    new = "NEW " if r["new"] else ""
    site = str(r["site"]).capitalize()
    loc = clean(r["location"], 60) or "n/a"
    return (f"- {new}**{r['title']}**, {r['company'] or 'company not shown'}, {loc}. Posted {posted} ({site}).{flag}\n"
            f"  Link: {r['job_url']}\n"
            f"  Snippet: {r['snippet'] or 'no text captured, open the link'}\n")


def write_html(df):
    import html as _h
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    def esc(x): return _h.escape(str(x) if x is not None else "")
    parts = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Daily scan: senior legal, compliance, QHSE and sustainability roles, Northern Italy</title>'
             '<meta name="viewport" content="width=device-width, initial-scale=1"><style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;line-height:1.45}li{margin:0 0 1rem}small{color:#555}</style></head><body>',
             '<h1>Daily scan: senior legal, compliance, QHSE and sustainability roles, Northern Italy</h1>',
             f'<p>Run: {NOW.strftime("%Y-%m-%d %H:%M")} Europe/Rome. Window: postings from the last {MAX_DAYS} days. Sources: {", ".join(s_.capitalize() for s_ in SENIOR_SITES)}. '
             f'Matches: {len(df)}, new since the previous run: {int(df["new"].sum())}.</p>',
             '<p>Tier A titles carry director-level words (head of, director, direttore, general counsel, chief, responsabile); tier B are manager or lead titles that may still have director scope, check the posting. '
             'NEW means not seen in any earlier run. A sector warning means the company or text mentions pharma or chemicals; verify before applying. Open every link before judging it, listings can close within days.</p>']
    for tier, label in (("A", "Tier A: director-level titles"), ("B", "Tier B: manager and lead titles, check scope")):
        sub = df[df["tier"] == tier]
        parts.append(f"<h2>{label} ({len(sub)})</h2>")
        if not len(sub):
            parts.append("<p>None in this window.</p>"); continue
        parts.append("<ol>")
        for _, r in sub.head(int(CFG.get("max_rows_per_tier", 40))).iterrows():
            posted = r["date_posted"].isoformat() if (r["date_posted"] is not None and pd.notna(r["date_posted"])) else "n/a"
            flag = " <strong>Sector check: pharma or chemicals words in text.</strong>" if r["sector_flag"] else ""
            new = "<strong>NEW</strong> " if r["new"] else ""
            parts.append(f'<li>{new}<strong>{esc(r["title"])}</strong>, {esc(r["company"]) or "company not shown"}, {esc(clean(r["location"], 60) or "n/a")}. '
                         f'Posted {posted} ({esc(str(r["site"]).capitalize())}).{flag}<br>'
                         f'<a href="{esc(r["job_url"])}">{esc(r["job_url"])}</a><br><small>{esc(r["snippet"]) or "no text captured, open the link"}</small></li>')
        parts.append("</ol>")
    parts.append('<p><a href="latest.md">Markdown version</a> · <a href="latest.csv">CSV</a></p></body></html>')
    open(os.path.join(HERE, "docs", "index.html"), "w", encoding="utf-8").write("\n".join(parts))
    import shutil
    shutil.copy2(os.path.join(HERE, "latest.md"), os.path.join(HERE, "docs", "latest.md"))
    shutil.copy2(os.path.join(HERE, "latest.csv"), os.path.join(HERE, "docs", "latest.csv"))


def load_latest():
    """Rebuild the frame from latest.csv (render-only mode, no scraping)."""
    df = pd.read_csv(os.path.join(HERE, "latest.csv"))
    df["date_posted"] = pd.to_datetime(df["date_posted"], errors="coerce").dt.date
    for c in ("new", "sector_flag"):
        df[c] = df[c].astype(str).str.lower().eq("true")
    df["snippet"] = df["snippet"].fillna("")
    return df


def write_markdown(df):
    out = [f"# Daily scan: senior legal, compliance, QHSE and sustainability roles, Northern Italy\n",
           f"Run: {NOW.strftime('%Y-%m-%d %H:%M')} Europe/Rome. Window: postings from the last {MAX_DAYS} days. "
           f"Sources: {', '.join(s.capitalize() for s in SENIOR_SITES)}. Matches: {len(df)}, new since the previous run: {int(df['new'].sum())}.\n",
           "How to read this: tier A titles carry director-level words (head of, director, direttore, general counsel, chief, responsabile); "
           "tier B are manager or lead titles that may still have director scope, check the posting. "
           "Rows marked NEW were not in any earlier run. A sector warning means the company or text mentions pharma or chemicals; verify before applying. "
           "Open every link before judging it, listings can close within days.\n"]
    for tier, label in (("A", "Tier A: director-level titles"), ("B", "Tier B: manager and lead titles, check scope")):
        sub = df[df["tier"] == tier]
        out.append(f"\n## {label} ({len(sub)})\n")
        if not len(sub):
            out.append("None in this window.\n")
        for _, r in sub.head(int(CFG.get("max_rows_per_tier", 40))).iterrows():
            out.append(row_md(r))
    out.append("\nRaw table: latest.csv in this repository.\n")
    open(os.path.join(HERE, "latest.md"), "w", encoding="utf-8").write("\n".join(out))


if __name__ == "__main__":
    if "--render-only" in sys.argv:
        _df = load_latest(); write_markdown(_df); write_html(_df); print("rendered from latest.csv:", len(_df))
    else:
        main()
