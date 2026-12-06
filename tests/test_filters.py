from datetime import date, timedelta

import pytest

from collector.filters import (check_company, check_date, check_level, classify_role, decide_location,
                               evaluate, extract_years, load_filters)
from collector.models import Listing

CFG = load_filters()
TODAY = date(2026, 12, 6)


def L(**kw):
    base = dict(source="Test", company="Acme", title="Customer Success Manager", url="https://x")
    base.update(kw)
    return Listing(**base)


# ---- role type (title) --------------------------------------------------------------

@pytest.mark.parametrize("title,expected", [
    ("Customer Success Manager", "Customer Success"),
    ("Jr. Customer Success Manager (Remote)", "Customer Success"),
    ("Associate CSM", "Customer Success"),
    ("Onboarding Specialist", "Customer Success"),
    ("Implementation Specialist", "Customer Success"),
    ("Renewals Manager", "Customer Success"),
    ("Scaled CS Associate", "Customer Success"),
    ("Account Manager", "Account Manager"),
    ("Client Success Account Manager", "Customer Success"),
    ("Expansion Manager, SMB", "Account Manager"),
    ("Lifecycle Marketing Manager", "Lifecycle / Email"),
    ("CRM Marketing Specialist", "Lifecycle / Email"),
    ("Email Marketing Specialist", "Lifecycle / Email"),
    ("Retention Marketing Manager", "Lifecycle / Email"),
])
def test_title_kept(title, expected):
    assert classify_role(title, CFG)[0] == expected


@pytest.mark.parametrize("title", [
    "Customer Support Specialist",
    "Technical Support Engineer",
    "SDR", "BDR",
    "Sales Development Representative",
    "Account Executive",
    "Solutions Engineer",
    "Customer Success Engineer",
    "Software Engineer",
    "Product Designer",
    "Technical Account Manager",
    "Inside Sales Account Manager",
])
def test_title_dropped(title):
    assert classify_role(title, CFG)[0] is None


# ---- level ----------------------------------------------------------------------------

@pytest.mark.parametrize("title", [
    "Senior Customer Success Manager", "Sr. Customer Success Manager", "Customer Success Lead",
    "Principal CSM", "Staff Account Manager", "Enterprise Customer Success Manager",
    "Strategic Account Manager", "Director, Customer Success", "Head of Customer Success",
    "VP, Customer Success", "Customer Success Manager III",
])
def test_level_dropped_by_title(title):
    keep, *_ = check_level(title, "", CFG)
    assert keep is False


@pytest.mark.parametrize("title", [
    "Associate Customer Success Manager", "Junior Account Manager", "Onboarding Specialist",
    "Implementation Coordinator", "Customer Success Representative", "Customer Success Manager I",
    "Account Manager II",
])
def test_level_kept_early_titles(title):
    keep, flags, *_ = check_level(title, "", CFG)
    assert keep is True
    assert "years_unknown" not in flags


def test_manager_without_years_is_kept_and_flagged():
    keep, flags, years, *_ = check_level("Customer Success Manager", "Great team.", CFG)
    assert keep and years is None and "years_unknown" in flags


def test_manager_with_few_years_kept():
    keep, flags, years, phrase, _ = check_level(
        "Customer Success Manager", "You have 2-4 years of experience in B2B SaaS.", CFG)
    assert keep and years == 2 and "2-4 years" in phrase and not flags


def test_four_plus_years_dropped():
    keep, _, years, phrase, reason = check_level(
        "Account Manager", "Requirements: 4+ years of account management experience.", CFG)
    assert not keep and years == 4 and "4+ years" in phrase


@pytest.mark.parametrize("text,years", [
    ("3+ years of experience in customer success", 3),
    ("At least 5 years experience managing accounts", 5),
    ("two years of experience in SaaS", 2),
    ("1-3 years of customer-facing experience", 1),
    ("Minimum of 6 yrs experience", 6),
    ("2+ years in a customer success role; 5+ years of experience overall preferred", 5),
    ("Founded 10 years ago, we serve 3,000 customers.", None),
    ("We offer 20 days of PTO.", None),
])
def test_extract_years(text, years):
    assert extract_years(text)[0] == years


# ---- location -------------------------------------------------------------------------

@pytest.mark.parametrize("loc,workplace", [
    ("Remote (US)", ""),
    ("Remote - United States", ""),
    ("US or Canada", "remote"),
    ("Remote, USA", ""),
    ("ET/CT/PT Remote", ""),
    ("New York, NY", "hybrid"),
    ("Hybrid - Brooklyn, NY", ""),
    ("Stamford, CT (Hybrid)", ""),
    ("Jersey City, NJ", "hybrid"),
    ("United States (Texas, New York, South Carolina)", "remote"),
])
def test_location_kept(loc, workplace):
    assert decide_location(L(location=loc, workplace=workplace), CFG).keep, loc


@pytest.mark.parametrize("loc,workplace", [
    ("San Francisco, CA", "onsite"),
    ("New York, NY (In-Office)", ""),
    ("Hybrid - Austin, TX", ""),
    ("Chicago, IL", "hybrid"),
    ("Remote - United Kingdom", ""),
    ("Remote - EMEA", ""),
    ("Remote, Canada", ""),
    ("Remote - LATAM", ""),
    ("United States (Arizona, Texas)", "remote"),
    ("Denver, CO", ""),                  # a plain city with no remote signal
])
def test_location_dropped(loc, workplace):
    assert not decide_location(L(location=loc, workplace=workplace), CFG).keep, loc


def test_remote_excluding_new_york_in_description_dropped():
    d = decide_location(L(location="Remote (US)",
                          description="We are unable to hire in New York, California or Hawaii."), CFG)
    assert not d.keep


def test_remote_board_with_vague_region_kept_and_flagged():
    d = decide_location(L(location="", remote_board=True), CFG)
    assert d.keep and d.work_mode == "Remote" and "region_unclear" in d.flags


def test_single_state_remote_with_city_flagged_not_dropped():
    d = decide_location(L(location="Remote - Austin, TX"), CFG)
    assert d.keep and "state_limited_check" in d.flags


def test_state_only_location_treated_as_remote_by_region():
    assert decide_location(L(location="New Jersey, USA; United States"), CFG).keep is False
    d = decide_location(L(location="New York, United States"), CFG)
    assert d.keep


# ---- date ---------------------------------------------------------------------------------

def test_date_rules():
    assert check_date(TODAY - timedelta(days=30), TODAY, CFG)[0] is True
    assert check_date(TODAY - timedelta(days=31), TODAY, CFG)[0] is False
    ok, flags, _ = check_date(None, TODAY, CFG)
    assert ok and flags == ["no_date"]


# ---- company ---------------------------------------------------------------------------------

def test_staffing_and_unnamed_dropped():
    assert not check_company(L(company="Robert Half"), CFG)[0]
    assert not check_company(L(company="Confidential"), CFG)[0]
    assert not check_company(L(description="On behalf of our client, a fast-growing SaaS firm..."), CFG)[0]
    assert check_company(L(company="Acme", description="We help our clients grow."), CFG)[0]


# ---- all together ---------------------------------------------------------------------------

def test_evaluate_end_to_end():
    d = evaluate(L(company="HubSpot", title="Associate Customer Success Manager", location="Remote - US",
                   posted=TODAY), CFG, TODAY, {"hubspot"})
    assert d.keep and d.role_type == "Customer Success" and d.work_mode == "Remote"
    assert "possibly_public" in d.flags and d.experience == "Early career"

    assert not evaluate(L(title="Senior CSM", location="Remote - US"), CFG, TODAY).keep
    assert not evaluate(L(location="Remote - US", posted=TODAY - timedelta(days=45)), CFG, TODAY).keep
    assert not evaluate(L(location="Boston, MA", workplace="onsite"), CFG, TODAY).keep


@pytest.mark.parametrize("loc,title", [
    ("Germany (DE)", "Customer Success Manager (Europe)"),
    ("Remote or Mississauga (CA)", "(CAD) Customer Success Manager"),
    ("Remote", "Account Manager - EMEA"),
    ("Remote - Toronto, ON", "Customer Success Manager"),
])
def test_country_codes_are_not_us_states(loc, title):
    assert not decide_location(L(location=loc, title=title), CFG).keep


def test_us_and_canada_together_kept():
    assert decide_location(L(location="Remote - US or Canada"), CFG).keep
    assert decide_location(L(location="Toronto, ON; New York, NY (Remote)"), CFG).keep
