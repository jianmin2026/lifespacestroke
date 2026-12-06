"""Pseudonymous intake, password verification, field encryption and local sessions."""

from __future__ import annotations

import base64
import binascii
import csv
from decimal import Decimal
import io
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from typing import Any

import pandas as pd
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _normalize_key(key: str) -> str:
    return re.sub(r"[\s_-]+", "", key.casefold())


_PII_KEYS = frozenset(map(_normalize_key, """
name patient_name full_name real_name surname given_name 姓名 患者姓名
phone phone_number mobile mobile_phone mobile_number telephone tel 手机号 电话 联系电话
id_card id_number national_id ssn 身份证 身份证号
address home_address 住址 家庭住址 email e_mail 邮箱
mrn hospital_mrn inpatient_no 住院号 病案号 医保号
""".split()))
_STUDY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,31}", re.ASCII)
_DECIMAL = re.compile(r"[+-]?(\d*)\.\d+(?:[eE][+-]?\d+)?")
_PII_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"(?<!\d)[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)",
    r"(?<!\d)[1-9]\d{5}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}(?!\d)",
    r"(?<!\d)1[3-9]\d[\s-]?\d{4}[\s-]?\d{4}(?!\d)",
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
))


class PIIDetectedError(ValueError):
    """The message and violations contain field paths only."""

    def __init__(self, violations: list[str]):
        self.violations = violations
        super().__init__("Potential PII blocked at " + ", ".join(violations))


def _looks_identifying(value: str) -> bool:
    # A complete decimal measurement may contain many fractional digits.
    # Still screen the integer part, including identifier strings ending in .0.
    value = value.strip()
    if len(value) <= 64:
        scientific = re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)[eE]([+-]?\d+)", value)
        if scientific and abs(int(scientific[1])) <= 25:
            value = format(Decimal(value), "f")
    decimal = _DECIMAL.fullmatch(value)
    if decimal:
        value = decimal.group(1)
    return any(pattern.search(value) for pattern in _PII_PATTERNS)


def validate_study_id(study_id: str) -> str:
    """Accept only a pseudonymous study code."""
    if isinstance(study_id, str) and (
        _looks_identifying(study_id) or re.fullmatch(r"[0-9]{17}[0-9Xx]", study_id)
    ):
        raise PIIDetectedError(["study_id"])
    if not isinstance(study_id, str) or not _STUDY_ID.fullmatch(study_id):
        raise ValueError("Study ID must contain 3–32 ASCII letters, numbers, underscores or hyphens and start with an alphanumeric character.")
    return study_id


def validate_no_pii(obj: Any, path: str = "root") -> None:
    """Report denied keys and identifier patterns without echoing values."""
    violations: list[str] = []

    def inspect(value: Any, location: str) -> None:
        if isinstance(value, dict):
            for index, (key, child) in enumerate(value.items()):
                field = str(key)
                if _looks_identifying(field):
                    violations.append(f"{location}[key#{index}]")
                    continue
                field_path = f"{location}.{field}" if field.isidentifier() else (
                    f"{location}[{json.dumps(field, ensure_ascii=False)}]"
                )
                if _normalize_key(field) in _PII_KEYS:
                    violations.append(field_path)
                else:
                    inspect(child, field_path)
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                inspect(item, f"{location}[{index}]")
        elif (
            isinstance(value, (str, int)) and _looks_identifying(str(value))
            or isinstance(value, float) and value.is_integer() and _looks_identifying(str(int(value)))
        ):
            violations.append(location)

    inspect(obj, path)
    if violations:
        raise PIIDetectedError(violations)


def read_screened_csv(source: str | Path | io.StringIO) -> pd.DataFrame:
    """Screen a path, CSV text, or text stream before type inference."""
    if hasattr(source, "read"):
        csv_text = source.read()
    elif isinstance(source, str) and any(c in source for c in ("\n", "\r", ",")):
        csv_text = source
    else:
        csv_text = Path(source).read_text(encoding="utf-8")
    # Check original cells before pandas infers numbers or rewrites duplicate headers.
    if "\x00" in csv_text:
        raise ValueError("Could not parse cohort CSV.")
    csv_text = csv_text.removeprefix("\ufeff")
    try:
        rows = csv.reader(io.StringIO(csv_text, newline=""), strict=True)
        header = next((row for row in rows if row and (len(row) > 1 or row[0].strip())), [])
        validate_no_pii(dict.fromkeys(header), "csv_headers")
        for number, row in enumerate(rows, start=2):
            validate_no_pii(row, f"csv_row[{number}]")
        return pd.read_csv(io.StringIO(csv_text))
    except PIIDetectedError:
        raise
    except (csv.Error, ValueError, TypeError):
        raise ValueError("Could not parse cohort CSV.") from None


def hash_password(password: str, iterations: int = 200_000) -> str:
    """Store an independently salted PBKDF2-HMAC-SHA256 password verifier."""
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${key.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        salt_bytes, expected_bytes = bytes.fromhex(salt), bytes.fromhex(expected)
        if algorithm != "pbkdf2_sha256" or not salt_bytes or len(expected_bytes) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, int(iterations))
        return hmac.compare_digest(actual, expected_bytes)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False


class FieldCipher:
    """Versioned AES-256-GCM envelopes bound to a caller-supplied record identity."""

    _PREFIX = b"LSS1"
    _NONCE_SIZE = 12

    def __init__(self, key: bytes):
        if len(key) != 32:
            raise ValueError("The master key must contain exactly 32 bytes.")
        self._aes = AESGCM(key)

    @classmethod
    def from_key_file(cls, key_path: Path) -> FieldCipher:
        override = os.environ.get("LIFESPACE_MASTER_KEY")
        if override is not None:
            try:
                key = bytes.fromhex(override) if re.fullmatch(r"[0-9a-fA-F]{64}", override) else (
                    base64.b64decode(override, altchars=b"-_", validate=True)
                )
            except (ValueError, binascii.Error):
                raise ValueError("LIFESPACE_MASTER_KEY must encode a 32-byte hex or base64 key.") from None
            return cls(key)

        key_path = Path(key_path).expanduser()
        key_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        # Publish a complete key atomically. Concurrent initializers all use the winner.
        if not key_path.exists():
            with NamedTemporaryFile(dir=key_path.parent, prefix=".lifespace-key-") as candidate:
                candidate.write(secrets.token_bytes(32))
                candidate.flush()
                os.fsync(candidate.fileno())
                try:
                    os.link(candidate.name, key_path)
                except FileExistsError:
                    pass
        with key_path.open("rb") as key_file:
            if hasattr(os, "fchmod"):
                os.fchmod(key_file.fileno(), 0o600)
            else:
                os.chmod(key_path, 0o600)
            key = key_file.read()
        return cls(key)

    def encrypt_json(self, data: dict, aad: str) -> bytes:
        if not isinstance(data, dict):
            raise ValueError("Encrypted JSON must be an object.")
        plaintext = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        nonce = secrets.token_bytes(self._NONCE_SIZE)
        return self._PREFIX + nonce + self._aes.encrypt(nonce, plaintext, aad.encode("utf-8"))

    def decrypt_json(self, blob: bytes, aad: str) -> dict:
        start = len(self._PREFIX)
        end = start + self._NONCE_SIZE
        if not blob.startswith(self._PREFIX) or len(blob) < end + 16:
            raise ValueError("Invalid encrypted field envelope.")
        plaintext = self._aes.decrypt(blob[start:end], blob[end:], aad.encode("utf-8"))
        data = json.loads(plaintext)
        if not isinstance(data, dict):
            raise ValueError("Encrypted JSON must be an object.")
        return data


_NURSE = frozenset({
    "assess:write", "patient:read", "patient:write", "simulate:run",
    "feedback:write", "feedback:read", "report:read",
})
_RESEARCHER = frozenset({
    "patient:read", "cohort:batch_qc", "cohort:export_deid", "model:train",
    "model:recalibrate", "model:benchmark", "model:export", "audit:verify",
    "feedback:read", "simulate:run",
})
ROLE_PERMISSIONS = {
    "nurse": _NURSE,
    "researcher": _RESEARCHER,
    "admin": _NURSE | _RESEARCHER | {"user:manage", "audit:read", "audit:verify", "model:load"},
}


class AuthError(ValueError):
    """Missing, invalid or expired authentication."""


class PermissionDeniedError(AuthError):
    """An authenticated user lacks the requested permission."""


class SessionManager:
    """In-process bearer sessions with a sliding monotonic idle timeout."""

    def __init__(self, idle_timeout_seconds: int = 900):
        if idle_timeout_seconds <= 0:
            raise ValueError("Idle timeout must be positive.")
        self.idle_timeout_seconds = idle_timeout_seconds
        self._sessions: dict[str, tuple[dict, float]] = {}
        self._lock = Lock()

    def create_session(self, user: dict, now: float | None = None) -> str:
        stamp = monotonic() if now is None else now
        token = secrets.token_urlsafe(32)
        with self._lock:
            expired = [
                key for key, (_, last_active) in self._sessions.items()
                if stamp - last_active > self.idle_timeout_seconds
            ]
            for key in expired:
                del self._sessions[key]
            self._sessions[token] = (user.copy(), stamp)
        return token

    def validate_session(self, token: str, now: float | None = None) -> dict:
        stamp = monotonic() if now is None else now
        with self._lock:
            if token not in self._sessions:
                raise AuthError("Authentication required.")
            user, last_active = self._sessions[token]
            if stamp - last_active > self.idle_timeout_seconds:
                del self._sessions[token]
                raise AuthError("Session expired.")
            self._sessions[token] = (user, max(last_active, stamp))
            return user.copy()

    def require_permission(self, token: str, permission: str, now: float | None = None) -> dict:
        user = self.validate_session(token, now)
        if permission not in ROLE_PERMISSIONS.get(user.get("role"), ()):
            raise PermissionDeniedError("Permission denied.")
        return user

    def revoke_session(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(token, None)
