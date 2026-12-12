"""Supervisor verification for the local supervisor demo."""

import json
import os
import secrets
from io import BytesIO
from time import monotonic
from urllib.parse import urlencode
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont

ALPHABET = "23456789ACDEFGHJKMNPQRTUVWXY"
LIFETIME = 120
MAX_FAILURES = 5
COOLDOWN = 30


def render_code(code: str) -> bytes:
    """Return a raster image without embedding the answer as text or metadata."""
    image = Image.new("RGB", (300, 82), "#F1F6FF")
    draw = ImageDraw.Draw(image)
    for _ in range(12):
        draw.line(
            (0, secrets.randbelow(82), 300, secrets.randbelow(82)),
            fill="#C3D8FA",
            width=2,
        )
    font = ImageFont.load_default(size=43)
    for index, character in enumerate(code):
        tile = Image.new("RGBA", (60, 74))
        ink = secrets.choice(("#123E89", "#09284D", "#1649AC"))
        ImageDraw.Draw(tile).text(
            (30, 37), character, font=font, fill=ink, anchor="mm", stroke_width=1
        )
        tile = tile.rotate(
            secrets.randbelow(35) - 17, resample=Image.Resampling.BICUBIC
        )
        image.paste(tile, (5 + 46 * index, secrets.randbelow(9)), tile)
    for _ in range(140):
        draw.point((secrets.randbelow(300), secrets.randbelow(82)), fill="#789BCE")
    result = BytesIO()
    image.save(result, format="PNG")
    return result.getvalue()


def verification_mode():
    return os.getenv("ADVIPAY_VERIFICATION", "offline").strip().lower()


def configured():
    mode = verification_mode()
    if mode == "offline":
        return True
    return mode == "turnstile" and all(
        os.getenv(name, "").strip()
        for name in ("TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "TURNSTILE_HOSTNAME")
    )


def verify_turnstile(token: str, nonce: str) -> bool:
    if not isinstance(token, str) or not token or len(token) > 2048 or not configured():
        return False
    payload = urlencode(
        {"secret": os.getenv("TURNSTILE_SECRET_KEY"), "response": token}
    ).encode("ascii")
    try:
        with urlopen(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data=payload,
            timeout=5,
        ) as response:
            result = json.loads(response.read(16384))
    except (OSError, ValueError):
        return False
    return (
        isinstance(result, dict)
        and result.get("success") is True
        and result.get("hostname") == os.getenv("TURNSTILE_HOSTNAME")
        and result.get("action") == "supervisor_login"
        and result.get("cdata") == nonce
    )


class VerificationChallenge:
    def __init__(self):
        self.mode = verification_mode()
        self.nonce = secrets.token_hex(16)
        self.code = (
            "".join(secrets.choice(ALPHABET) for _ in range(6))
            if self.mode == "offline"
            else ""
        )
        self.expires_at = monotonic() + (LIFETIME if self.mode == "offline" else 300)
        self.used = False

    def consume(self, answer: str) -> bool:
        if self.used:
            return False
        self.used = True
        if (
            monotonic() >= self.expires_at
            or self.mode != verification_mode()
            or not configured()
        ):
            return False
        if self.mode == "turnstile":
            return verify_turnstile(answer, self.nonce)
        return (
            isinstance(answer, str)
            and answer.isascii()
            and secrets.compare_digest(answer.strip().upper(), self.code)
        )


class LoginAttempts:
    """Bound retries within a browser session, including after image refresh."""

    def __init__(self):
        self.failures = 0
        self.retry_at = 0.0

    def failed(self):
        self.failures += 1
        if self.failures >= MAX_FAILURES:
            self.retry_at = monotonic() + COOLDOWN
            self.failures = 0

    def blocked(self):
        return monotonic() < self.retry_at
