from datetime import datetime

# Approximate UTC windows for Asia / London / New York cash sessions.
_SESSION_HOURS = frozenset(
    {
        *range(0, 9),    # Asia
        *range(7, 16),   # London
        *range(13, 22),  # New York
    }
)


def in_trading_session(moment: datetime) -> bool:
    return moment.hour in _SESSION_HOURS
