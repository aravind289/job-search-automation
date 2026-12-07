"""Postings that rule out someone who needs a work visa: no sponsorship, citizenship, clearance. Used only when
need_sponsorship is on (prefilter, build_queue, tailor_queue, watchlist).

2026-12-07: moved here from build_queue.py, and now also catches "visa sponsorship is not available", "sponsorship
will not be provided", "sponsorship unavailable", "don't offer sponsorship" and "no H-1B sponsorship".
"""
import re

SPON = re.compile(r"(not|n[’']t|unable to|cannot|will not|won.t|no)\s+(be\s+)?(able to\s+)?(provide\s+|offer\s+|pursue\s+|support\s+)?(visa\s+|employment\s+|immigration\s+|h-?1b\s+)?sponsor|"
                  r"sponsorship(\s+[\w.,'-]+){0,4}?\s*:?\s*(is\s+|will\s+|can\s+)?(not|n.t)\s+(be\s+)?(available|provided|offered|possible|supported|considered)|"
                  r"sponsorship(\s+[\w.,'-]+){0,4}?\s*:?\s*(is\s+)?(unavailable|none)\b|"
                  r"not eligible for (visa )?sponsorship|without (the need for |requiring )?(current or future )?(visa |employer |employment |company )?sponsorship|"
                  r"must be (a )?u\.?s\.? citizen|citizenship.{0,20}required|security clearance|green card holders?|\bU\.?S\.? persons?\b|\bITAR\b|work in Canada", re.I)


def refuses(text):
    """The words that rule the job out, or None."""
    m = SPON.search(text or "")
    return m.group(0) if m else None
