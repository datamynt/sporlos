"""The questions page on the Trackless front. The page and its FAQPage data are made from this
one list, so they always say the same. The facts follow the terms, the privacy notice and the
data processing agreement in app/legal_en.py."""

from __future__ import annotations

from app import pricing

TITLE = "Questions and answers about Trackless"
DESC = "Do you need a cookie banner? What is stored about your visitors? What does it cost? Straight answers about web analytics without cookies."


def items() -> list[tuple[str, str]]:
    p = pricing.PLAN_EUR_CENTS
    return [
        (
            "Do I need a cookie banner?",
            "Not for cookies from Trackless, because it sets none and saves nothing in the visitor's browser. "
            "The rules on consent for web analytics still differ between countries, and some of them also cover "
            "methods without cookies. Check what applies where you and your visitors are. Other tools on your "
            "site, such as ads and embedded videos, may need a banner of their own.",
        ),
        (
            "How can you count visitors without cookies?",
            "We make a code from the visitor's IP address and browser, together with a random key. The key is "
            "replaced and deleted every night. The same person gets a new code the next day, and nobody can "
            "connect the two.",
        ),
        (
            "What do you store about my visitors?",
            "For each page view we store the page, the source, country and region, device type, browser, operating "
            "system, any UTM campaign values and the code that lasts one day. For a purchase we also store the "
            "amount, the product names and the payment method. IP addresses are never stored. Single records are "
            "deleted after 90 days, and after that only daily totals remain.",
        ),
        (
            "Are the numbers correct without cookies?",
            "People who would click “reject” in a banner are counted too. Visitors who send Do Not Track or Global "
            "Privacy Control are left out. Unique visitors are counted per day and not per month, because nobody "
            "is followed from one day to the next.",
        ),
        (
            "What does it cost?",
            f"From {pricing.eur(p['liten'])} a month for 10,000 page views to {pricing.eur(p['pro'])} a month for "
            "1 million, excluding VAT. Every plan has every feature. You can try it free for 30 days without a "
            "card. If you go over the limit, we keep measuring and tell you, and you never get a surprise bill.",
        ),
        (
            "How do I install it?",
            "Paste one line of code into the head of your site. It works with WordPress, Shopify, Wix, "
            "Squarespace, Webflow, Ghost and Framer, and with sites you have built yourself.",
        ),
        (
            "What does it mean that the numbers are sealed?",
            "Each night we make a digital fingerprint of the daily totals and publish the proof on a public "
            "blockchain. If a sealed number is changed later, it no longer matches. That is useful when you "
            "report to a client, a sponsor or a board. Your numbers are not published.",
        ),
        (
            "Where is the data?",
            "On our own server in Oslo, Norway. Trackless is made and run by Datamynt AS, a Norwegian company. The "
            "source code is open, so you can read it or run the service on your own server.",
        ),
        (
            "Can I take my data with me if I leave?",
            "Yes. You can download everything we have stored as a ZIP of spreadsheet files (CSV), for one site or "
            "for the whole account. When the customer relationship ends, we send one e-mail 14 days before the "
            "account is deleted, with a link to download everything.",
        ),
    ]
