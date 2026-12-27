"""Finding a number on a page. No network."""
import pytest

from regret import pages
from regret.pages import NOT_ON_PAGE, ON_PAGE, UNREADABLE, check_address, check_number, find_number, html_text, read_page


@pytest.mark.parametrize("number, text, there", [
    ("£15,000", "rent was £15,000 a year", True),
    ("15,000", "rent was 15000 a year", True),
    ("15 000", "аренда 15\u00a0000 рублей", True),
    ("£42.6k", "median pay: £42.6k.", True),
    ("7.83", "from £7.83, then", True),
    ("9.89%", "ставка 9,89%", True),
    ("£100,000-£150,000", "between £100,000 and £150,000", True),
    ("£100,000-£150,000", "about £100,000", False),
    ("15,000", "it was 115,000", False),
    ("15,000", "it was 15,000,000", False),
    ("42.6", "it was 42.65", False),
    ("5", "it was 15, 5.2 and 50", False),
    ("no digits", "no digits", False),
])
def test_number_is_found_in_other_forms_but_not_inside_other_numbers(number, text, there):
    assert (find_number(number, "", text) is not None) == there


def test_the_piece_is_the_place_that_speaks_about_the_same_thing():
    text = "Restaurants pay 30 people. " + "x " * 400 + "Cafe staff costs are 30 percent of sales."
    assert "Cafe staff" in find_number("30", "staff costs of a cafe", text)


def test_the_closest_words_win_when_two_places_are_near_each_other():
    text = ("The average salary is between £42.6k in Bury and £52.1k in Manchester. " + "x " * 60 +
            "The median salary is between £37.9k in Bury and £42.6k in Manchester.")
    piece = find_number("£42.6k", "the median full-time salary for Manchester: £42.6k", text)
    assert piece.endswith("£42.6k in Manchester.")


def test_text_in_scripts_does_not_count():
    text = html_text("<p>Rent: <b>£15,000</b></p><script>var a = 18000</script><style>p {width: 77px}</style><p>end</p>")
    assert text == "Rent: £15,000 end"


def test_three_results():
    assert check_number("5", "", "we have 5 cafes")["check"] == ON_PAGE
    assert check_number("6", "", "we have 5 cafes") == {"check": NOT_ON_PAGE, "page_text": ""}
    assert check_number("5", "", None)["check"] == UNREADABLE


@pytest.mark.parametrize("url", ["http://127.0.0.1/a", "http://10.1.2.3/", "http://169.254.169.254/", "http://[::1]/", "file:///etc/hosts"])
def test_the_page_check_never_opens_the_local_network(url, monkeypatch):
    monkeypatch.setattr(pages.urllib.request, "build_opener", lambda *_: pytest.fail("must not open"))
    with pytest.raises(ValueError):
        check_address(url)
    assert read_page(url) is None


def test_a_percent_is_not_a_date():
    # it happened on a real GOV.UK page: "6%" was found in "6 April 2024"
    assert find_number("6%", "tax", "New limits from 6 April 2024.") is None
    for page in ("The rate is 6% now", "The rate is 6 % now", "The rate is 6 per cent now", "ставка 6 процентов"):
        assert find_number("6%", "rate", page)
    assert find_number("20% and 9%", "tax", "Income tax 20%, Class 4: 9%.")
    assert find_number("20% and 9%", "tax", "Income tax 20%, 9 April.") is None


@pytest.mark.parametrize("kind, body, readable", [
    ("text/html", "<p>Please turn on JavaScript</p>", False),
    ("text/html", "<p>" + "word " * 400 + "</p>", True),
    ("text/csv", "2020,1080", True),
])
def test_an_almost_empty_page_counts_as_not_read(kind, body, readable, monkeypatch):
    from email.message import Message

    class Page:
        headers = Message()
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self, most): return body.encode()
        def open(self, request, timeout): return self
    Page.headers["Content-Type"] = kind
    monkeypatch.setattr(pages, "check_address", lambda url: None)
    monkeypatch.setattr(pages.urllib.request, "build_opener", lambda *_: Page())
    assert (read_page("https://example.org/a") is not None) == readable
