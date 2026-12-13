"""Number and text formatting shared by the intelligence features (plain English, no invented precision)."""
from __future__ import annotations


def f_int(value):
    return '—' if value is None else f'{int(round(value)):,}'


def f_dec(value, digits=1):
    return '—' if value is None else f'{value:,.{digits}f}'


def f_signed(value, digits=0):
    if value is None:
        return '—'
    text = f'{abs(value):,.{digits}f}'
    return ('+' if value > 0 else '−' if value < 0 else '') + text


def f_pct(value, digits=1, signed=True):
    if value is None:
        return '—'
    return (f_signed(value, digits) if signed else f'{value:,.{digits}f}') + '%'


def pct_change(new, old):
    """Percentage change, or None when the base is zero/missing."""
    if new is None or old in (None, 0):
        return None
    return (new - old) / old * 100


def pct_words(value, digits=1):
    """'12.4% above' / '3.0% below' / 'unchanged'."""
    if value is None:
        return 'not comparable'
    if round(value, digits) == 0:
        return 'unchanged'
    return f'{abs(value):,.{digits}f}% {"above" if value > 0 else "below"}'


def join(items):
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return ''.join(items)
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def plural(n, word, plural_word=None):
    return f'{f_int(n)} {word if n == 1 else (plural_word or word + "s")}'
