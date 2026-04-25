#!/usr/bin/env python3
"""
Check whether a Minecraft (Java) username currently has a Mojang profile (no auth).

This uses the public profile endpoint only. It does NOT call the authenticated
`.../name/<name>/available` API, so you cannot get DUPLICATE / AVAILABLE /
NOT_ALLOWED from here.

Interpretation:
  - HTTP 200: a profile exists for that name right now (name is in use as an account).
  - HTTP 404: no profile is returned for that name. That usually means the name
    is not currently tied to an account, but it may still be blocked, on the
    37-day change cooldown, or otherwise not claimable — only the official
    client/website (or the authenticated API) can confirm that.

Mojang may rate-limit this endpoint; add delays if you batch many names.

Reference: https://minecraft.wiki/w/Mojang_API
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

_MOJANG_PROFILE_URL = "https://api.mojang.com/users/profiles/minecraft/{name}"

_USER_AGENT = "MinecraftJavaUsernameCheck/1.0 (+https://minecraft.wiki/w/Mojang_API)"


@dataclass(frozen=True)
class CheckResult:
    username: str
    http_status: int | None
    kind: str
    detail: str
    profile: dict[str, Any] | None = None
    retry_after_s: float | None = None


def _parse_retry_after(headers: Any) -> float | None:
    if not headers:
        return None
    raw = headers.get("Retry-After")
    if not raw:
        return None
    try:
        s = float(str(raw).strip())
        if s > 0:
            return s
    except ValueError:
        pass
    return None


def _validate_minecraft_username(name: str) -> str | None:
    """Return error message if invalid, else None."""
    if not 3 <= len(name) <= 16:
        return "username must be 3-16 characters"
    if not re.fullmatch(r"[a-zA-Z0-9_]+", name):
        return "only letters, digits, and underscore are allowed"
    return None


def check_username(
    name: str,
    *,
    timeout: float = 15.0,
) -> CheckResult:
    err = _validate_minecraft_username(name)
    if err:
        return CheckResult(
            username=name,
            http_status=None,
            kind="invalid_name",
            detail=err,
            profile=None,
        )

    url = _MOJANG_PROFILE_URL.format(name=urllib.parse.quote(name, safe=""))
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": _USER_AGENT},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            data = json.loads(body) if body.strip() else {}
        if not isinstance(data, dict):
            return CheckResult(
                username=name,
                http_status=resp.status,
                kind="error",
                detail="unexpected JSON shape from API",
                profile=None,
            )
        return CheckResult(
            username=name,
            http_status=resp.status,
            kind="profile_exists",
            detail="a Mojang profile exists for this name (taken for lookup purposes)",
            profile=data,
        )
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return CheckResult(
                username=name,
                http_status=404,
                kind="no_profile",
                detail="no profile returned (often treated as 'available to try', but not a full availability check)",
                profile=None,
            )
        if e.code == 400:
            return CheckResult(
                username=name,
                http_status=400,
                kind="invalid_name",
                detail="Mojang rejected the username (format or other)",
                profile=None,
            )
        if e.code == 429:
            return CheckResult(
                username=name,
                http_status=429,
                kind="error",
                detail="rate limited by Mojang — wait and retry",
                profile=None,
                retry_after_s=_parse_retry_after(e.headers),
            )
        return CheckResult(
            username=name,
            http_status=e.code,
            kind="error",
            detail=f"HTTP {e.code}",
            profile=None,
        )
    except urllib.error.URLError as e:
        return CheckResult(
            username=name,
            http_status=None,
            kind="error",
            detail=f"network error: {e.reason!s}",
            profile=None,
        )
    except json.JSONDecodeError as e:
        return CheckResult(
            username=name,
            http_status=None,
            kind="error",
            detail=f"invalid JSON: {e}",
            profile=None,
        )


def _print_result(r: CheckResult, *, as_json: bool) -> None:
    if as_json:
        out = {
            "username": r.username,
            "http_status": r.http_status,
            "result": r.kind,
            "message": r.detail,
        }
        if r.profile is not None:
            out["profile"] = r.profile
        if r.retry_after_s is not None:
            out["retry_after_s"] = r.retry_after_s
        print(json.dumps(out, indent=2))
        return

    print(f"username: {r.username}")
    if r.http_status is not None:
        print(f"http:     {r.http_status}")
    print(f"result:   {r.kind}")
    print(f"detail:   {r.detail}")
    if r.profile:
        print("profile:")
        print(json.dumps(r.profile, indent=2))


def main() -> int:
    p = argparse.ArgumentParser(
        description="Public Mojang profile lookup (see docstring for limits)."
    )
    p.add_argument(
        "usernames",
        nargs="*",
        help="one or more usernames; if empty, read from stdin (one per line)",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="print machine-readable JSON per line (NDJSON) for multiple names",
    )
    p.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="seconds to sleep between requests when checking multiple names",
    )
    args = p.parse_args()

    names: list[str]
    if args.usernames:
        names = list(args.usernames)
    else:
        names = [line.strip() for line in sys.stdin if line.strip()]

    if not names:
        p.error("no usernames provided")

    first = True
    for n in names:
        if not first and args.delay > 0:
            time.sleep(args.delay)
        first = False
        r = check_username(n)
        if len(names) == 1 and not args.json:
            _print_result(r, as_json=False)
        else:
            if args.json:
                out = {
                    "username": r.username,
                    "http_status": r.http_status,
                    "result": r.kind,
                    "message": r.detail,
                }
                if r.profile is not None:
                    out["profile"] = r.profile
                if r.retry_after_s is not None:
                    out["retry_after_s"] = r.retry_after_s
                print(json.dumps(out, ensure_ascii=False))
            else:
                status = r.http_status if r.http_status is not None else "—"
                print(f"{r.username}\t{status}\t{r.kind}\t{r.detail}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
