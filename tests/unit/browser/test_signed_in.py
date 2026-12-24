"""Which websites count as signed in to: a wrong name would tell the user a lie."""

import pytest

from kohakuterrarium.browser.kept.signed_in import SETTLED_S, SignIns
from kohakuterrarium.browser.live.logins import LoginSigns, signs_of

LATER = SETTLED_S + 1


def page(host, *cookies, asks=False, filled=False):
    return LoginSigns(host, asks, filled, frozenset(cookies))


FORM, FILLED = page("a.test", asks=True), page("a.test", asks=True, filled=True)


@pytest.mark.parametrize(
    ("looks", "names"),
    [
        # a password went in, and its field is gone
        ([FORM, FILLED, page("a.test"), page("a.test")], ["a.test"]),
        ([FILLED, page("b.test"), page("b.test")], ["a.test"]),
        # the page only loads anew and asks again: it was a wrong one
        ([FORM, FILLED, page("a.test"), FORM, page("a.test"), page("a.test")], []),
        ([FORM, page("a.test"), page("a.test")], []),
        # by a code on the phone: no password, a new cookie of the server
        ([FORM, page("a.test", "sid")], ["a.test"]),
        # with the account of another website, which knew the user already
        ([page("a.test"), page("b.test", "x"), page("a.test", "sid")], ["a.test"]),
        # a cart, on a website that never asked
        ([page("a.test"), page("a.test", "cart")], []),
    ],
)
def test_a_website_counts_when_a_login_went_through(looks, names):
    found = []
    sign_ins = SignIns(found.append)
    for number, signs in enumerate(looks):
        sign_ins.look(signs, number * LATER)
    assert found == names


def test_cookies_for_every_visitor_are_no_login():
    found = []
    sign_ins = SignIns(found.append)
    for now, signs in ((0, FORM), (1, page("a.test", "visitor", asks=True))):
        sign_ins.look(signs, now)
    sign_ins.look(page("a.test", "visitor"), LATER)
    assert found == []


def test_a_page_is_told_by_the_names_of_its_own_cookies():
    def cookie(name, domain, http_only=True):
        return {"name": name, "domain": domain, "value": "s3", "httpOnly": http_only}

    cookies = [
        cookie("sid", ".shop.test"),
        cookie("theme", "www.shop.test", http_only=False),
        cookie("track", ".ads.test"),
        cookie("cf_clearance", ".shop.test"),
        cookie("other", "p.test"),
    ]
    fields = [{"asks": False, "filled": False}, {"asks": True, "filled": True}]
    signs = signs_of("https://www.shop.test:8443/login?next=/", fields, cookies)
    assert signs == page("shop.test", "sid", asks=True, filled=True)
    assert signs_of("about:blank", [], []) is None
