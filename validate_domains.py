from __future__ import annotations

import argparse
import os
import re
import tempfile
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import List, Tuple


ERROR_REASONS = {
    "length": "invalid length",
    "characters": "invalid characters",
    "dot-bounds": "improper domain formatting (leading/trailing dot)",
    "hyphen-bounds": "improper domain formatting (leading/trailing hyphen)",
    "missing-dot": "improper domain formatting (missing dot)",
    "consecutive-dots": "improper domain formatting (consecutive dots)",
    "hyphen-dot": "improper domain formatting (hyphen before dot)",
    "missing-labels": "improper domain formatting (missing label)",
    "tld": "bad TLD",
}


@lru_cache(maxsize=1)
def load_tlds() -> set[str]:
    tld_url = "https://data.iana.org/TLD/tlds-alpha-by-domain.txt"
    with urllib.request.urlopen(tld_url, timeout=20) as response:
        text = response.read().decode("utf-8")

    tlds = set()
    for line in text.splitlines():
        line = line.strip().upper()
        if line and not line.startswith("#"):
            tlds.add(line)
    return tlds


def validate_domain(domain: str, tlds: set[str] | None = None) -> List[str]:
    if tlds is None:
        tlds = load_tlds()

    domain = domain.strip()
    if not domain or domain.startswith("#"):
        return []

    errors: List[str] = []

    if not 4 <= len(domain) <= 255:
        errors.append("length")

    if not re.fullmatch(r"[A-Za-z0-9._-]+", domain):
        errors.append("characters")

    if domain.startswith(".") or domain.endswith("."):
        errors.append("dot-bounds")

    if domain.startswith("-") or domain.endswith("-"):
        errors.append("hyphen-bounds")

    if domain.count(".") < 1:
        errors.append("missing-dot")

    if ".." in domain:
        errors.append("consecutive-dots")

    if "-." in domain:
        errors.append("hyphen-dot")

    labels = domain.split(".")
    if len(labels) < 2:
        errors.append("missing-labels")
    else:
        tld = labels[-1].upper()
        if tld != "ONION" and tld not in tlds:
            errors.append("tld")

    return errors


def iter_domain_files(root: Path | None = None) -> List[Path]:
    if root is None:
        root = Path(__file__).resolve().parent
    return sorted(root.glob("*.domains"))


def find_invalid_domains(root: Path | None = None) -> List[Tuple[Path, int, str, List[str]]]:
    if root is None:
        root = Path(__file__).resolve().parent
    tlds = load_tlds()
    invalid: List[Tuple[Path, int, str, List[str]]] = []

    for path in iter_domain_files(root):
        with path.open("r", encoding="utf-8") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                domain = raw_line.strip()
                if not domain:
                    continue
                errors = validate_domain(domain, tlds)
                if errors:
                    invalid.append((path, line_number, domain, errors))

    return invalid


def comment_invalid_domains(root: Path | None = None) -> int:
    if root is None:
        root = Path(__file__).resolve().parent
    tlds = load_tlds()
    commented = 0

    for path in iter_domain_files(root):
        temporary_path = None
        modified = False
        try:
            with path.open("r", encoding="utf-8", newline="") as source:
                with tempfile.NamedTemporaryFile(
                    "w",
                    encoding="utf-8",
                    newline="",
                    dir=path.parent,
                    prefix=f".{path.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as destination:
                    temporary_path = Path(destination.name)
                    for raw_line in source:
                        content = raw_line.rstrip("\r\n")
                        line_ending = raw_line[len(content):]
                        domain = content.strip()
                        errors = validate_domain(domain, tlds)
                        if errors:
                            reasons = list(dict.fromkeys(ERROR_REASONS[error] for error in errors))
                            destination.write(
                                f"# disabled [{'; '.join(reasons)}]: {content}{line_ending}"
                            )
                            commented += 1
                            modified = True
                        else:
                            destination.write(raw_line)

            if modified:
                os.replace(temporary_path, path)
                temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    return commented


def main(argv: List[str] | None = None, root: Path | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--comment-invalid",
        action="store_true",
        help="Comment out invalid entries and annotate the reasons.",
    )
    args = parser.parse_args(argv)

    if args.comment_invalid:
        count = comment_invalid_domains(root)
        print(f"Commented out {count} invalid domain entries.")

    invalid = find_invalid_domains(root)
    if invalid:
        print(f"Found {len(invalid)} invalid domain entries:")
        for path, line_number, domain, errors in invalid:
            print(f"{path.name}:{line_number}: {domain} -> {', '.join(errors)}")
    else:
        print("All domain entries passed validation.")


if __name__ == "__main__":
    main()
