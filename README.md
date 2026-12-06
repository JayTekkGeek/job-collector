# job-collector

Every morning this repo checks 20+ job sources, keeps the roles that fit Jay's
criteria, and publishes them as one list for the daily job scan.

- **The list of roles:** [`feed/candidates.json`](feed/candidates.json)
  (raw link: `https://raw.githubusercontent.com/JayTekkGeek/job-collector/main/feed/candidates.json`)
- **What each source returned today:** [`feed/coverage.json`](feed/coverage.json)

It only gathers and filters. It never writes to the job tracker, scores fit or
applies anywhere. The daily scan confirms each role on the employer's page and
makes the final call.

## When it runs

GitHub runs it automatically at 10:30 UTC every day: 5:30 AM Eastern in winter,
6:30 AM in summer. That's well before the 7:24 AM scan. A run takes about 2 to 6
minutes. When it finishes, it saves its results with a short note such as
`collect: 42 new, 19 sources ok, 2 failed`.

## Run it by hand

1. Open the repo on GitHub and click the **Actions** tab.
2. In the left list, click **collect**.
3. Click **Run workflow** (on the right), then the green **Run workflow** button.
4. Wait a few minutes. A green check means it worked; the new feed is already saved.

A red X means something went wrong. Click the run to see what. If every source
failed, yesterday's list is kept, so the scan still has something to read.

## Add a company

Use this when a company you like posts on its own job board (Greenhouse, Lever,
Ashby and similar). Adding it means its whole board is read on every run.

1. Open one of the company's job postings and look at the link:
   - `job-boards.greenhouse.io/acme/jobs/123`: the board is **greenhouse**, the token is `acme`
   - `jobs.lever.co/acme/...`: the board is **lever**, the token is `acme`
   - `jobs.ashbyhq.com/acme/...`: the board is **ashby**, the token is `acme`
   - `apply.workable.com/acme/...`: the board is **workable**, the token is `acme`
2. On GitHub, open [`config/companies.yml`](config/companies.yml) and click the
   pencil icon (Edit).
3. Add a line under `companies:` in the same style as the others:

   ```yaml
     - {name: Acme, ats: greenhouse, token: acme}
   ```

   Keep the two spaces at the start of the line. Write the company name the way
   the tracker writes it, because the role ids are built from it.
4. Click **Commit changes**. The next run reads it.

The collector also adds companies by itself. When any board links to a company's
Greenhouse, Lever, Ashby (or similar) posting, it saves that company in
`state/discovered_companies.json` and reads its whole board from then on. A
saved board that fails three runs in a row is skipped after that.

## Change a filter

All the rules are in [`config/filters.yml`](config/filters.yml). Each section has
a comment saying what it does. Open the file, click the pencil icon, change a
list, and click **Commit changes**. Some examples:

- **Keep a new kind of title:** add a phrase under `role_types`, in the right
  group, e.g. `- partner success` under `Customer Success`.
- **Drop a kind of title:** add it under `exclude_titles`, e.g. `- field`.
- **Allow more experience:** change `max_years: 3` to `max_years: 4`.
- **Allow hybrid in another town:** add it under `hybrid_ok_places`.
- **Look back further:** change `max_age_days` (how old a posting may be) or
  `feed_window_days` (how long a role stays in the list after first being seen).

Matching ignores upper and lower case and matches whole words, so `lead`
matches "Team Lead" but not "Leadership".

The filter is loose on purpose. If a rule can't be checked from the listing, the
role stays in and gets a **flag** so the scan can check it:

| Flag | Meaning |
|---|---|
| `no_date` | the listing shows no posting date |
| `years_unknown` | a Manager title, but the listing doesn't say how many years it asks for |
| `board_link_only` | we couldn't find the employer's own posting; `url` is the job board's page |
| `possibly_public` | the company name is on [`config/public_companies.yml`](config/public_companies.yml) |
| `region_unclear` | remote, but it doesn't say which countries it hires in |
| `state_limited_check` | remote, but mentions one US state; check whether New York residents qualify |
| `work_mode_unclear` | no remote/hybrid/on-site wording; the location is NYC-area or a state |
| `location_unclear` | no location given |
| `carried_over` | the source that found it failed today, so the role was kept from yesterday's list |

## What's in the feed

`feed/candidates.json` lists roles **first seen in the last 7 days**, newest
first, up to 300. Each role looks like this:

```json
{
  "id": "toggl-onboarding-specialist",
  "company": "Toggl",
  "title": "Onboarding Specialist",
  "role_type": "Customer Success",
  "url": "https://jobs.ashbyhq.com/toggl/b71bbb04-...",
  "ats": "ashby",
  "location": "United States",
  "work_mode": "Remote",
  "pay": "Not listed",
  "experience": "Not listed",
  "years_asked": null,
  "years_phrase": "",
  "tools": ["HubSpot"],
  "posted": "2026-11-30",
  "first_seen": "2026-12-06",
  "found_on": ["Remote Rocketship"],
  "board_links": {"Remote Rocketship": "https://www.remoterocketship.com/..."},
  "flags": [],
  "description_excerpt": "first 600 characters"
}
```

- `id` is the company and title in lowercase with hyphens, the same style as the
  tracker's ids, so the scan can skip roles it already has.
- `url` is the employer's own posting whenever one was found.
- `found_on` lists every source that had the role (the same role on three boards
  appears once).
- `years_phrase` is the exact wording the years were read from, e.g. "2-4 years
  of experience".

`feed/coverage.json` shows, for each source: whether it loaded, how many listings
it read, how many matched, and the error if it failed.

`state/seen.json` remembers when each role was first seen, so a role counts as
new only once.

## Rules it follows

- Free: runs on GitHub Actions (free for public repos), no paid APIs or proxies.
- Polite: one request at a time per site, about 1 second apart, with a user
  agent that names this project. Honors robots.txt.
- No workarounds: never signs in, solves captchas, rotates IPs or pretends to be
  a browser. A source that blocks it is skipped and logged in `coverage.json`.
- Fails soft: one broken source never stops the run or empties the feed.
- Private: no resumes, emails, phone numbers, API keys or tracker data in this repo.

See [`SOURCES.md`](SOURCES.md) for exactly how each source is read and which
ones are currently blocked.

## For developers

```bash
pip install -r requirements.txt
python -m pytest -q                       # unit tests
python -m collector.run --dry-run         # full run without writing files
python -m collector.run --only nodesk,greenhouse --dry-run
python -m collector.run --dry-run --debug-dump /tmp/decisions.json   # why each role was kept/dropped
```

Layout: `collector/sources/` (one module per source), `collector/filters.py`,
`collector/normalize.py`, `collector/merge.py`, `collector/run.py`, `config/`,
`feed/`, `state/`, `tests/`, `.github/workflows/collect.yml`.

To add a source, write `collector/sources/<name>.py` with `NAME`, `METHOD`,
`KEY` and `collect(ctx) -> list[Listing]` (optionally `enrich(ctx, listing)`),
add its name to `MODULES` in `collector/sources/__init__.py`, and add settings in
`config/sources.yml`.

Remote OK data is provided by [Remote OK](https://remoteok.com); Remotive data
by [Remotive](https://remotive.com). Each role keeps a link back to the board
that listed it.
