#!/usr/bin/env python3
"""
Interactive Minecraft username checker: random usernames, writes likely-free names to output.txt.
"""

from __future__ import annotations

import random
import string
import sys
import time
from pathlib import Path

from check_mc_username import CheckResult, check_username

OUTPUT_NAME = "output.txt"
_MAX_429_PER_NAME = 80

GITHUB_URL = "https://github.com/uobq"

_BANNER = r"""                  _
   ___  ___   ____     _   _  ____  _____  ____      ____  _   _  ( ) ____  _____  ____
  /  / /  /  /  __/   / / / //  __//  ___//  _ \    /  __// \ / // //  _ \/  ___//  _ \
 /  / /  /  /  /     / / / / \  \  /  __/_/  _ <    \  \  /   / / //  __/ /  __/_/  _ <
/__/ /__/   \____/    \___/ /____//_____//_/ \_\   /____//_/ \_//_//_/    /_____//_/ \_\
"""


def _print_splash() -> None:
    for _ in range(5):
        print(GITHUB_URL, flush=True)
    print()
    print(_BANNER, flush=True)
    print()


def _wait_after_429(retry_from_header: float | None, attempt: int) -> float:
    """
    How long to sleep before re-trying the same username after a 429.
    Respects Retry-When when the API sends a positive value; otherwise exponential backoff.
    """
    if retry_from_header is not None and retry_from_header > 0:
        return min(retry_from_header, 300.0)
    return min(4.0 * (2.0 ** (attempt - 1)), 120.0)


def _check_until_not_rate_limited(name: str) -> tuple[CheckResult, int]:
    """
    Returns (CheckResult, num_429s_handled). Retries the same name while response is 429.
    """
    total_429 = 0
    attempt = 0
    while True:
        r = check_username(name)
        if r.http_status != 429:
            return r, total_429
        total_429 += 1
        attempt += 1
        if attempt > _MAX_429_PER_NAME:
            print(
                f"  Gave up on {name!r} after {_MAX_429_PER_NAME} rate limits — "
                "increase the delay between checks (try 0.5s–2s) and run again.",
                file=sys.stderr,
            )
            return r, total_429
        wait = _wait_after_429(r.retry_after_s, attempt)
        print(
            f"  (Mojang rate limit 429, waiting {wait:.1f}s before retry {attempt}/{_MAX_429_PER_NAME}...)",
            flush=True,
        )
        time.sleep(wait)


def _script_dir() -> Path:
    return Path(__file__).resolve().parent


def _output_path() -> Path:
    return _script_dir() / OUTPUT_NAME


def _prompt_int(message: str, min_value: int, max_value: int) -> int:
    while True:
        raw = input(f"{message} ").strip()
        try:
            n = int(raw)
        except ValueError:
            print(f"  Please enter a whole number between {min_value} and {max_value}.")
            continue
        if not min_value <= n <= max_value:
            print(f"  Must be between {min_value} and {max_value}.")
            continue
        return n


def _prompt_yes_no(message: str) -> bool:
    while True:
        raw = input(f"{message} (y/n) ").strip().lower()
        if raw in ("y", "yes", "1", "true"):
            return True
        if raw in ("n", "no", "0", "false"):
            return False
        print("  Type y for yes or n for no.")


def _prompt_float(message: str, min_value: float) -> float:
    while True:
        raw = input(f"{message} ").strip().replace(",", ".")
        try:
            x = float(raw)
        except ValueError:
            print("  Please enter a number (e.g. 0, 0.5, 2).")
            continue
        if x < min_value:
            print(f"  Must be {min_value} or greater.")
            continue
        return x


def _build_charset(include_numbers: bool, include_underscore: bool) -> str:
    chars = string.ascii_lowercase
    if include_numbers:
        chars += string.digits
    if include_underscore:
        chars += "_"
    return chars


def _random_username(length: int, charset: str) -> str:
    return "".join(random.choice(charset) for _ in range(length))


def _maybe_delete_output() -> None:
    path = _output_path()
    choice = input("output.txt: 1=delete, Enter=append: ").strip()
    if choice == "1":
        if path.is_file():
            try:
                path.unlink()
                print(f"Deleted: {path}")
            except OSError as e:
                print(f"Could not delete {path}: {e}", file=sys.stderr)
        else:
            print("output.txt is not there, nothing to delete.")


def main() -> int:
    _print_splash()
    _maybe_delete_output()
    print()

    count = _prompt_int("How many usernames do you want to check?", 1, 10_000)
    include_numbers = _prompt_yes_no("Include numbers (0-9) in random usernames?")
    include_underscore = _prompt_yes_no("Include underscore (_) in random usernames?")
    length = _prompt_int("How long should each random username be? (3-16 characters)", 3, 16)
    delay = _prompt_float(
        "How long to wait between each check, in seconds? "
        "(0 = no extra wait; for 50+ checks use at least 0.4–1.0 to reduce 429 rate limits)",
        0.0,
    )

    charset = _build_charset(include_numbers, include_underscore)
    print()
    print("Each run builds a brand new random list of names—rerun anytime and you'll get different ones.")
    print(f"Charset: letters a-z" + (" + 0-9" if include_numbers else "") + (" + _" if include_underscore else ""))
    print(f"Running {count} checks, length {length}, delay {delay}s between requests.")
    print(f"Names that look free (no profile) are appended to: {_output_path()}")
    print()

    out_path = _output_path()
    seen: set[str] = set()
    found = 0
    for i in range(1, count + 1):
        for _ in range(50_000):
            name = _random_username(length, charset)
            if name not in seen:
                seen.add(name)
                break
        else:
            print("Could not generate a new unique name; try a longer length or more charset options.", file=sys.stderr)
            return 1

        if i > 1 and delay > 0:
            time.sleep(delay)

        r, _n429 = _check_until_not_rate_limited(name)
        status = f"[{i}/{count}] {name!r}"
        if r.kind == "no_profile":
            found += 1
            print(f"{status} -> no profile (saving to output.txt)")
            with out_path.open("a", encoding="utf-8") as f:
                f.write(name + "\n")
        elif r.kind == "profile_exists":
            print(f"{status} -> taken")
        elif r.kind == "invalid_name":
            print(f"{status} -> invalid: {r.detail}", file=sys.stderr)
        else:
            print(f"{status} -> {r.kind}: {r.detail}", file=sys.stderr)

    print()
    print(f"Done. Check finished. Saved {found} usernames to {out_path} (if any).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
