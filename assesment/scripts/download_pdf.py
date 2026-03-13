"""
Download the Cyber Ireland 2022 PDF.

Usage:
    python scripts/download_pdf.py
"""

import os
import urllib.request
from pathlib import Path

PDF_URL = (
    "https://cyberireland.ie/wp-content/uploads/2022/05/"
    "State-of-the-Cyber-Security-Sector-in-Ireland-2022-Report.pdf"
)
DEFAULT_OUTPUT = "./data/cyberireland_2022.pdf"


def download(url: str = PDF_URL, output_path: str = DEFAULT_OUTPUT) -> None:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.exists():
        print(f"[download] File already exists: {out}  (skipping)")
        return

    print(f"[download] Fetching {url}")
    print(f"[download] -> {out}")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as response, open(out, "wb") as fh:
        fh.write(response.read())

    size_kb = out.stat().st_size // 1024
    print(f"[download] Done ({size_kb} KB) saved to {out}")


if __name__ == "__main__":
    download()
