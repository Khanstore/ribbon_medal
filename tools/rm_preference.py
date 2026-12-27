"""A vote per order keeps a single unusually large purchase from overriding a pattern."""

from fractions import Fraction
from statistics import median


def split(total, pair):
    pins, velcro = pair
    if not pins + velcro:
        return total, 0
    n = (2 * pins * total + pins + velcro) // (2 * (pins + velcro))
    if total > 1 and pins and velcro:
        n = min(total - 1, max(1, n))
    return n, total - n


def preference(pairs, override='', default='pin'):
    recent = pairs[:10]
    last = pairs[0] if pairs else (0, 0)
    ratio = lambda p: Fraction(p[0], sum(p))
    regular = last if recent else (int(default == 'pin'), int(default != 'pin'))
    if len(recent) >= 3:
        votes = [int(not v) - int(not p) for p, v in recent]
        for choice in (-1, 0, 1):
            if votes.count(choice) * 2 > len(votes):
                share = median([ratio(pair) for pair, vote in zip(recent, votes) if vote == choice])
                regular = (share.numerator, share.denominator - share.numerator)
    if override:
        regular = (int(override == 'pin'), int(override == 'velcro'))
    return regular, last, bool(recent and (ratio(last) != ratio(regular) or all(last)))
