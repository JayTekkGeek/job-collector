# Sources

How each source is read, as checked on **2026-12-06**. The live status of every
source on every run is in [`feed/coverage.json`](feed/coverage.json). Each source is
one module in `collector/sources/`. Settings (search terms, pages, limits) are in
[`config/sources.yml`](config/sources.yml).

Method order, per the brief: public API first, then RSS, then plain HTML. Every
request honors robots.txt (per RFC 9309: a missing or 4xx robots.txt means no
rules), waits ~1 second between requests to the same site, and uses the user
agent `job-collector/1.0 (personal daily job digest; +https://github.com/JayTekkGeek/job-collector)`.

## Company job boards (ATS)

Read for every company in `config/companies.yml` plus every company discovered
automatically (`state/discovered_companies.json`).

| Source | Module | Endpoint that works | Status | Notes |
|---|---|---|---|---|
| Greenhouse | `greenhouse.py` | `GET https://boards-api.greenhouse.io/v1/boards/<token>/jobs?content=true` | ✅ works | Full description (HTML-escaped), `first_published` date, location, `absolute_url`. |
| Lever | `lever.py` | `GET https://api.lever.co/v0/postings/<token>?mode=json` | ✅ works | `createdAt` (ms), `workplaceType`, `salaryRange`, `hostedUrl`. |
| Ashby | `ashby.py` | `GET https://api.ashbyhq.com/posting-api/job-board/<token>?includeCompensation=true` | ✅ works | `publishedAt`, `workplaceType`, `isRemote`, compensation summary, `jobUrl`. Its robots.txt answers 401, which RFC 9309 treats as "no rules". Some companies' boards (e.g. Toggl) aren't published through this API (404). |
| Workable | `workable.py` | `GET https://apply.workable.com/api/v1/widget/accounts/<token>?details=true` | ✅ works | Rate-limits at ~1 req/s (HTTP 429), so this host is paced at 1 request per 4 seconds and a 429 stops the loop for the day. |
| SmartRecruiters | `smartrecruiters.py` | `GET https://api.smartrecruiters.com/v1/companies/<token>/postings` | ⛔ blocked | The API works, but its robots.txt disallows every crawler except LinkedInBot, so it is skipped and logged. |
| Rippling | `rippling.py` | `GET https://api.rippling.com/platform/api/ats/v1/board/<token>/jobs` | ✅ works | Title, link and location only (no date or description, so roles are flagged `no_date` / `years_unknown`). |
| Breezy | `breezy.py` | `GET https://<token>.breezy.hr/json` | ⚠️ unverified | Each company has its own subdomain, which the build sandbox couldn't reach; GitHub Actions can. Check `coverage.json` after the first Actions run. |
| Personio | `personio.py` | `GET https://<token>.jobs.personio.de/xml` | ⚠️ unverified | Same as Breezy. No Personio companies are configured yet. |

**Auto-discovery:** whenever any source gives an employer link on one of these
ATSs, the company's token is saved to `state/discovered_companies.json` (up to
800) and its whole board is read on every later run. A discovered board that
fails 3 runs in a row is skipped (but remembered, so it isn't re-added).

## Job boards

| Source | Module | Method | Status | Notes |
|---|---|---|---|---|
| Career Hound | `careerhound.py` | HTML: `https://www.careerhound.io/remote/jobs/<role>/` | ✅ works (limited) | No public feed or API. Full search and job links need a sign-in, which we never do. Its public role pages show a sample (~5 per page) of the newest roles with title, company, location, pay and first-seen time. These are kept as `board_link_only`. Pages read: customer-success, marketing, marketing/entry-level, hiring-now. |
| NoDesk | `nodesk.py` | HTML: `https://nodesk.co/remote-jobs/<category>/` | ✅ works | Loads without JavaScript. Cards give title, company, location, `<time datetime>`. Matching jobs are opened (JSON-LD `JobPosting`) for the date and the employer's apply link. Categories: customer-success, customer-support, marketing, sales, entry-level, non-tech. |
| Wellfound | `wellfound.py` | HTML: `https://wellfound.com/role/r/<role>` | ⛔ blocked | Role pages answer HTTP 303 → `/remote` for non-browser clients. Skipped cleanly, as the brief asks. |
| We Work Remotely | `weworkremotely.py` | RSS: `https://weworkremotely.com/categories/<category>.rss` | ✅ works | Feeds: remote-customer-support-jobs, remote-sales-and-marketing-jobs, remote-management-and-finance-jobs, all-other-remote-jobs. Title is "Company: Title"; `region` says where it hires. Job pages are opened for the employer's apply link. |
| Remotive | `remotive.py` | HTML: `https://remotive.com/remote-jobs/<category>` | ✅ works | The JSON API (`/api/remote-jobs`) works but **robots.txt disallows `/api/*`**, so we read the public category pages (customer-service, marketing, sales, all-others) instead. Remotive's public listings run ~24h behind. |
| Himalayas | `himalayas.py` | API: `https://himalayas.app/jobs/api/search?q=<term>&country=US&sort=recent&page=N` | ✅ works | 20 per page, 3 pages per search term. Gives salary, location limits and description. Job pages answer 403, so employer links come only via other sources (roles are often `board_link_only`). |
| Remote OK | `remoteok.py` | API: `https://remoteok.com/api` | ✅ works | Terms: link back to Remote OK and name it as the source. Every role it supplies keeps "Remote OK" in `found_on` and its link in `board_links`. |
| Working Nomads | `workingnomads.py` | API: `https://www.workingnomads.com/api/exposed_jobs/` | ✅ works | Returns only the newest ~40 jobs. |
| Jobspresso | `jobspresso.py` | HTML: `https://jobspresso.co/<category-page>/` | ✅ works | The RSS feed (`/?feed=job_feed`) is disallowed by robots.txt (`Disallow: /*?`). Category pages list "Title at Company (Region) date". Job pages give JSON-LD and the employer's apply link. |
| Dynamite Jobs | `dynamitejobs.py` | — | ⏭️ skipped | Lists are drawn by JavaScript from a search service; the HTML has no listings and robots.txt disallows `/api/`. Skipped per the no-workarounds rule. Its jobs usually also appear on employer boards or WWR. |
| JustRemote | `justremote.py` | HTML (embedded JSON): `https://justremote.co/<category>` | ✅ works | `window.__PRELOADED_STATE__.jobsState.entity.all`: ~80 recent jobs with title, company, date ("06 Dec"), location limits. |
| Remote.co | `remoteco.py` | HTML: `https://remote.co/remote-jobs/<category>/` | ❌ fails | The site doesn't answer non-browser clients (connections time out). Fails soft and is logged. The parser reads JSON-LD or job links if it starts answering. |
| Remote Rocketship | `remoterocketship.py` | HTML (embedded JSON): `https://www.remoterocketship.com/remote-jobs/?jobTitle=<title>&locations=United+States&page=N` | ✅ works | `__NEXT_DATA__` gives 20 jobs a page with the **employer's own URL**, seniority flags, US-state limits and salary. The most productive board. |
| Built In / Built In NYC | `builtin.py` | HTML: `https://builtin.com/jobs/...` | ✅ works | Job cards give company, title, work mode (Remote / Hybrid / In-Office), location, pay, level and age. NYC pages use `?city=New+York&state=New+York&country=USA`. Job pages give JSON-LD (date, description); the apply link is drawn by JavaScript, so roles are often `board_link_only`. |
| YC jobs | `ycombinator.py` | HTML (embedded JSON): `https://www.ycombinator.com/jobs/role/<role>[/remote]` | ✅ works | `data-page` JSON with title, location, salary, minimum experience and relative age ("5 days", so dates are approximate). Applying goes through Work at a Startup (sign-in), so the url is the YC job page. |

## VC portfolio job boards

| Fund | Module | Platform | Status | Notes |
|---|---|---|---|---|
| Accel, General Catalyst, Insight Partners | `vc_getro.py` | Getro | ✅ works | Getro's API host (`api.getro.com`) disallows crawlers in robots.txt, so we read each fund's board page `https://jobs.<fund>.com/jobs?q=<term>`, whose `__NEXT_DATA__` has the first 20 results per search term with the employer's URL. |
| a16z | `vc_a16z.py` | custom (Next.js) | ✅ works | `https://jobs.a16z.com/jobs?q=<term>`: the server-rendered payload has 25 jobs per search with apply URLs. |
| Sequoia, Bessemer, Lightspeed | `vc_consider.py` | Consider | ⏭️ skipped | Pages load but jobs are drawn by JavaScript from the Consider API. Skipped per the no-workarounds rule. |
| Index Ventures | `vc_consider.py` | custom | ⏭️ skipped | Page loads; jobs are drawn by JavaScript. |
| Greylock | `vc_consider.py` | — | ⛔ blocked | `jobs.greylock.com` redirects to greylock.com, whose robots.txt disallows crawlers. |
| Base10 | `vc_consider.py` | — | ❌ fails | `jobs.base10.vc` didn't answer. |

## Not in scope

LinkedIn (its terms forbid scraping; the daily scan checks its public pages),
RepVue (the scan handles it), and anything behind a login.

## If a source breaks

Sites change their pages. When `coverage.json` shows a source failing for
several days, open its module: each one starts with a comment describing what
the page looked like when it was built. The fix is usually one selector or JSON
path.
