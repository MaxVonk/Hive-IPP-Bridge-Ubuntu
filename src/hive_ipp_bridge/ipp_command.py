#!/usr/bin/env python3
"""Translate an ippeveprinter job into a PaperCut Hive cloud submission.

Developed by Edge Case Software — https://edgecasesoftware.dev
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

try:
    from .config import valid_cloud_endpoint
except ImportError:
    from config import valid_cloud_endpoint


MEDIA_MICRONS = {
    "iso_a4_210x297mm": (210000, 297000),
    "na_letter_8.5x11in": (215900, 279400),
    "na_legal_8.5x14in": (215900, 355600),
    "na_ledger_11x17in": (279400, 431800),
}


def media_dimensions() -> tuple[int, int]:
    for key in ("IPP_MEDIA_COL", "IPP_MEDIA", "IPP_MEDIA_COL_DEFAULT", "IPP_MEDIA_DEFAULT"):
        value = os.environ.get(key, "").strip()
        if not value:
            continue
        if "MEDIA_COL" in key:
            size = re.search(r"(?:^|[\s{])media-size=\{([^{}]*)\}", value)
            if size:
                width = re.search(r"(?:^|\s)x-dimension=(\d+)(?=\s|$)", size.group(1))
                height = re.search(r"(?:^|\s)y-dimension=(\d+)(?=\s|$)", size.group(1))
                if width and height and int(width.group(1)) > 0 and int(height.group(1)) > 0:
                    return int(width.group(1)) * 10, int(height.group(1)) * 10
            name = re.search(r"(?:^|[\s{])media-size-name=([^\s}]+)", value)
            value = name.group(1) if name else value
        dimensions = MEDIA_MICRONS.get(value.lower())
        if dimensions:
            return dimensions
        raise ValueError(f"unsupported or invalid IPP media in {key}: {value}")
    return MEDIA_MICRONS["na_letter_8.5x11in"]


def secret(key: str) -> str:
    result = subprocess.run(
        ["secret-tool", "lookup", "application", "hive-ipp-bridge", "key", key],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode or not result.stdout.strip():
        raise RuntimeError(f"credential '{key}' is not available in the desktop keyring")
    return result.stdout.strip()


def main() -> int:
    if len(sys.argv) != 2:
        print("ERROR: PaperCut adapter expected one spool filename", file=sys.stderr)
        return 1

    document = Path(sys.argv[1])
    if not document.is_file():
        print(f"ERROR: PaperCut adapter cannot read {document}", file=sys.stderr)
        return 1

    try:
        width, height = media_dimensions()
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    sides = os.environ.get("IPP_SIDES", "one-sided")
    duplex = {
        "two-sided-long-edge": "LONG_EDGE",
        "two-sided-short-edge": "SHORT_EDGE",
    }.get(sides, "NO_DUPLEX")
    color_mode = os.environ.get("IPP_PRINT_COLOR_MODE", "color")
    color = "STANDARD_MONOCHROME" if color_mode in {"monochrome", "bi-level"} else "STANDARD_COLOR"

    try:
        credentials = {
            "PAPERCUT_HIVE_JWT": secret("jwt"),
            "PAPERCUT_HIVE_CLIENT_ID": secret("client-id"),
            "PAPERCUT_HIVE_ORG_ID": secret("org-id"),
        }
        endpoint = secret("endpoint")
        if not valid_cloud_endpoint(endpoint):
            raise RuntimeError("stored Hive cloud endpoint is invalid; rerun setup")
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    submitter = Path(__file__).with_name("submit.py")
    command = [
        sys.executable,
        str(submitter),
        str(document),
        "--copies",
        os.environ.get("IPP_COPIES", "1"),
        "--duplex",
        duplex,
        "--color",
        color,
        "--width",
        str(width),
        "--height",
        str(height),
        "--title",
        os.environ.get("IPP_JOB_NAME", document.stem),
        "--endpoint",
        endpoint,
    ]
    environment = os.environ.copy()
    environment.update(credentials)
    result = subprocess.run(command, env=environment, capture_output=True, text=True)
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip() or "PaperCut submission failed"
        print(f"ERROR: {message}", file=sys.stderr)
        return 1

    print("INFO: PaperCut Hive accepted the print job", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
