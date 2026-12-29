"""Constants of the Nortif integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "nortif"

# Until Nortif Control's production launch only the staging hosts exist (api.nortif.com and control.nortif.com do not
# resolve yet). At launch, switch both here in one new version. Users never type an address.
DEFAULT_API_URL: Final = "https://staging-api.nortif.com"
TOKENS_PAGE: Final = "https://staging-control.nortif.com/account/tokens"

CONF_TOKEN: Final = "token"
CONF_STATIONS: Final = "stations"

# The state is read this often only while the live stream is down.
FALLBACK_INTERVAL: Final = timedelta(seconds=30)
