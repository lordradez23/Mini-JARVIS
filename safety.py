"""Hides passwords, keys and card numbers before text leaves this PC.

Adapted from OpenUltron (Copyright 2026 Nitish, Apache License 2.0) and changed for Mini-JARVIS:
shortened to the patterns below. See licenses/README.md.
"""
import os
import re

HIDDEN = "[hidden]"

# shortcut: pattern-based, so a secret in an unusual format can slip through
_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    re.compile(r"\bAQ\.[0-9A-Za-z_-]{20,}"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]
# "password: hunter2", "PIN is 4821", "API_KEY=abc"
_LABELLED = re.compile(
    r"(?i)(password|passcode|passwd|\bpwd|\bpin|\bcvv|\bcvc|secret|api[ _-]?key|access[ _-]?token|auth[ _-]?token)"
    r"(\s*(?:\bis\b|:|=)\s*)([^\s&]+)")
# "Your OTP is 482913", "verification code: 5521"
_CODE = re.compile(
    r"(?i)\b(otp|one[- ]time|verification|security code|login code|confirmation code)\b([^.\n\d]{0,40}?)\b(\d{4,8})\b")
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits):
    """The check digit rule that real card numbers follow."""
    total = 0
    for i, digit in enumerate(map(int, reversed(digits))):
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def redact(text):
    # This PC's own keys, whatever they look like
    for name, value in os.environ.items():
        if len(value) >= 8 and re.search(r"KEY|TOKEN|PASSWORD|SECRET", name.upper()):
            text = text.replace(value, HIDDEN)
    for pattern in _PATTERNS:
        text = pattern.sub(HIDDEN, text)
    text = _LABELLED.sub(rf"\1\2{HIDDEN}", text)
    text = _CODE.sub(rf"\1\2{HIDDEN}", text)
    return _CARD.sub(lambda m: HIDDEN if _luhn(re.sub(r"\D", "", m.group())) else m.group(), text)
