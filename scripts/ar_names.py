#!/usr/bin/env python3
"""Club names in Arabic, everywhere.

The Arabic feed still prints a couple of clubs in Latin, and it hangs a Latin word off the end
of an Arabic name («الفايكنج FK»). Everything the app shows comes through one rule here, so a
fixture, a table row and a match page never disagree and no Latin club name reaches a page.
A name that is Latin and not in the table is left as it is: an invented Arabic name is worse
than a Latin one.
"""
import re

# the clubs the feed prints in Latin, with the Arabic name the Arabic press and the source's
# own Arabic pages use for them
LATIN = {
    'Sabah Masazir': 'صباح',
    'Sabah FK': 'صباح',
    'Sabah': 'صباح',
}

LAT = re.compile(r'[A-Za-z]')
ROUND = re.compile(r'^(?:الجولة\s*)?(\d+)$')


def ar_name(n):
    """The Arabic form of a club name, or the name itself when nothing better is known."""
    s = str(n or '').strip()
    if s in LATIN:
        return LATIN[s]
    parts = [p for p in s.split() if p]
    if len(parts) > 1:
        keep = [p for p in parts if not LAT.search(p)]
        if keep:
            return ' '.join(keep)
    return s


def round_label(r):
    """«7» and «الجولة 7» are the same round; the page always shows the second form."""
    s = str(r or '').strip()
    m = ROUND.match(s)
    return ('الجولة ' + m.group(1)) if m else s
