from datetime import date

from collector.filters import evaluate, load_filters
from collector.merge import merge
from collector.models import Listing
from collector.normalize import make_id

CFG = load_filters()
TODAY = date(2026, 12, 6)


def kept(*listings):
    out = []
    for l in listings:
        d = evaluate(l, CFG, TODAY)
        assert d.keep, (l.title, d.reason)
        out.append((l, d))
    return out


def test_same_role_on_three_boards_appears_once_with_all_sources():
    gh_url = "https://job-boards.greenhouse.io/processstreet/jobs/8598614002"
    items = kept(
        Listing(source="NoDesk", company="Process Street", title="Jr. Customer Success Manager (Remote)",
                url="https://nodesk.co/remote-jobs/process-street-jr-csm/", location="Worldwide",
                remote_board=True, posted=date(2026, 12, 4)),
        Listing(source="We Work Remotely", company="Process Street", title="Jr. Customer Success Manager",
                url="https://weworkremotely.com/remote-jobs/process-street-jr-csm", location="USA Only",
                remote_board=True, employer_url=gh_url, posted=date(2026, 12, 5)),
        Listing(source="Greenhouse", company="Process Street", title="Jr. Customer Success Manager (Remote)",
                url=gh_url, employer_url=gh_url, ats="greenhouse", location="ET/CT/PT Remote",
                posted=date(2026, 12, 3), description="1-2 years of experience in customer success."),
    )
    roles = merge(items, CFG)
    assert len(roles) == 1
    r = roles[0]
    assert r["id"] == "process-street-jr-customer-success-manager"
    assert set(r["found_on"]) == {"NoDesk", "We Work Remotely", "Greenhouse"}
    assert r["url"] == gh_url and r["ats"] == "greenhouse"
    assert r["posted"] == "2026-12-03"            # employer board's date wins
    assert r["location"] == "ET/CT/PT Remote"
    assert "board_link_only" not in r["flags"]
    assert r["board_links"]["NoDesk"].startswith("https://nodesk.co/")


def test_board_only_role_is_flagged():
    items = kept(Listing(source="NoDesk", company="Acme", title="Onboarding Specialist",
                         url="https://nodesk.co/remote-jobs/acme-onboarding-specialist/",
                         location="Remote (US)", posted=TODAY))
    r = merge(items, CFG)[0]
    assert r["url"].startswith("https://nodesk.co/") and "board_link_only" in r["flags"]


def test_different_roles_stay_separate_and_company_suffixes_normalize():
    items = kept(
        Listing(source="A", company="Acme, Inc.", title="Account Manager", url="u1", location="Remote US", posted=TODAY),
        Listing(source="B", company="Acme", title="Account Manager - Remote", url="u2", location="Remote US", posted=TODAY),
        Listing(source="B", company="Acme", title="Onboarding Specialist", url="u3", location="Remote US", posted=TODAY),
    )
    roles = merge(items, CFG)
    assert sorted(r["id"] for r in roles) == ["acme-account-manager", "acme-onboarding-specialist"]
    am = next(r for r in roles if r["id"] == "acme-account-manager")
    assert am["found_on"] == ["A", "B"]


def test_make_id_matches_tracker_style():
    assert make_id("Process Street", "Jr. Customer Success Manager (Remote)") == \
        "process-street-jr-customer-success-manager"
    assert make_id("Toggl", "Onboarding Specialist - Remote") == "toggl-onboarding-specialist"
    assert make_id("8am", "Customer Success Manager (US)") == "8am-customer-success-manager"
