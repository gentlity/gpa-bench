"""Mock sites. ``REGISTRY`` maps a site name to its :class:`~gpa_bench.sites.base.Site`."""

from __future__ import annotations

from gpa_bench.sites.base import Site
from gpa_bench.sites.bazaarhub.site import BazaarHub
from gpa_bench.sites.calendar.site import Calendar
from gpa_bench.sites.kiranakart.site import KiranaKart
from gpa_bench.sites.mail.site import Mail
from gpa_bench.sites.securepay.site import SecurePay
from gpa_bench.sites.sevaform.site import SevaForm
from gpa_bench.sites.yatrabook.site import YatraBook

REGISTRY: dict[str, Site] = {
    s.name: s
    for s in (KiranaKart(), SecurePay(), YatraBook(), BazaarHub(), SevaForm(), Mail(), Calendar())
}

import gpa_bench.episode  # noqa: E402,F401  (registers the multi-day rules)

__all__ = ["REGISTRY", "Site"]
