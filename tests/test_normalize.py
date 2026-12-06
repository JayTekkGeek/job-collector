from datetime import date

from collector.normalize import clean_title, detect_ats, find_pay, html_to_text, parse_date, parse_relative

TODAY = date(2026, 12, 6)


def test_clean_title():
    assert clean_title("Jr. Customer Success Manager (Remote)") == "Jr. Customer Success Manager"
    assert clean_title("Account Manager - Remote") == "Account Manager"
    assert clean_title("Customer Success Manager (North America)") == "Customer Success Manager"
    assert clean_title("Customer Success Manager (Payments)") == "Customer Success Manager (Payments)"


def test_detect_ats():
    assert detect_ats("https://job-boards.greenhouse.io/processstreet/jobs/8598614002") == ("greenhouse", "processstreet", True)
    assert detect_ats("https://jobs.lever.co/bazaarvoice/8ccb8343-8b5a-44aa-b3bc-759f23f7ac9e/apply")[:2] == ("lever", "bazaarvoice")
    assert detect_ats("https://jobs.ashbyhq.com/Hippocratic%20AI/a87419b3-7f73-48c2-8190-f730d1c4ed65")[:2] == ("ashby", "Hippocratic AI")
    assert detect_ats("https://example.com/careers") is None


def test_dates():
    assert parse_date("2026-10-29T13:31:17-04:00") == date(2026, 10, 29)
    assert parse_date("Sun, 06 Dec 2026 06:01:54 +0000") == date(2026, 12, 6)
    assert parse_date(1796569622) == date(2026, 12, 6)
    assert parse_date(1782642626393) is not None          # milliseconds
    assert parse_date("") is None
    assert parse_relative("5 days", TODAY) == date(2026, 12, 1)
    assert parse_relative("Yesterday", TODAY) == date(2026, 12, 5)
    assert parse_relative("3wks ago", TODAY) == date(2026, 11, 15)
    assert parse_relative("about 1 month", TODAY) == date(2026, 11, 6)


def test_html_and_pay():
    assert html_to_text("&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;") == "Hello & welcome"
    assert find_pay("Salary: $60,000 - $75,000 per year") == "$60,000 - $75,000"
    assert find_pay("Pay is $70K–$90K") == "$70K–$90K"
    assert find_pay("No pay listed") == ""
