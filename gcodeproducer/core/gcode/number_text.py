"""Numbers and command words as G-code text."""

from __future__ import annotations


def format_number(value: float, decimals: int = 6) -> str:
    """A number as G-code text: no trailing zeros, no '-0'."""
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    s = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s


def _normalise_cmd(letter: str, num: str) -> str:
    letter = letter.upper()
    if "." in num:
        whole, frac = num.split(".", 1)
        whole = str(int(whole)) if whole.strip("+-") else "0"
        frac = frac.rstrip("0")
        return f"{letter}{whole}.{frac}" if frac else f"{letter}{whole}"
    return f"{letter}{int(num)}"
