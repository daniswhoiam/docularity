"""Link targets for generated documents.

Every host is under the reserved ``example.*`` domains (RFC 2606), so no
generated document points at a real site or mailbox. Hrefs are ASCII and are
never visible text: link text is always ordinary words.
"""

from __future__ import annotations

from typing import Final

from docularity.rng import Rng

HOSTS: Final = (
    "example.org",
    "www.example.org",
    "example.com",
    "intranet.example.com",
    "example.net",
    "shop.example.net",
)

PATHS: Final = (
    "",
    "kontakt",
    "anmeldung",
    "projekte/nordlicht",
    "news/sommerfest",
    "downloads/protokoll.pdf",
    "rezepte/apfelkuchen",
    "products/lumo",
    "events/open-day",
    "about/team",
    "reports/2025/q3",
    "help/faq",
)

MAILBOXES: Final = ("info", "kontakt", "team", "presse", "office", "events", "support")
MAIL_HOSTS: Final = ("example.org", "example.com", "example.net")

SCHEMES: Final = (("https", 12), ("http", 3), ("mailto", 5))


def href(rng: Rng) -> str:
    """An http, https or mailto target on a reserved example domain."""
    scheme = rng.weighted_choice(SCHEMES)
    if scheme == "mailto":
        return f"mailto:{rng.choice(MAILBOXES)}@{rng.choice(MAIL_HOSTS)}"
    return f"{scheme}://{rng.choice(HOSTS)}/{rng.choice(PATHS)}"
