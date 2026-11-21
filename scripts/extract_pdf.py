import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from pypdf import PdfReader


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT_ROOT / "inputs" / "ps126app1.pdf"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "extracted" / "ps126app1.pages.jsonl"
RUNNING_HEADER = re.compile(
    r"This document is effective from 1 January 2027 to accompany PS1/26\."
    r"\s*Please see: www\.bankofengland\.co\.uk/prudential-regulation/"
    r"publication/2026/january/implementation-of-basel-3-1-final-rules-policy-statement\."
)
RUNNING_WATERMARK = re.compile(r"\s*Effective from 1 January 2027\s*$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_label(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def extract_pdf(source: Path, output: Path) -> int:
    if not source.is_file():
        raise FileNotFoundError(f"PDF not found: {source}")

    reader = PdfReader(str(source))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError(f"PDF requires a password: {source}")

    page_count = len(reader.pages)
    source_hash = sha256_file(source)
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            for index, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                layout_text = page.extract_text(extraction_mode="layout") or ""
                if not text.strip() and not layout_text.strip():
                    raise ValueError(f"No text extracted from PDF page {index}")

                header_match = RUNNING_HEADER.search(text)
                repeated_header = header_match.group(0).strip() if header_match else ""
                body_text = (
                    text[: header_match.start()] + text[header_match.end() :]
                    if header_match
                    else text
                )
                watermark_match = RUNNING_WATERMARK.search(body_text)
                repeated_watermark = (
                    watermark_match.group(0).strip() if watermark_match else ""
                )
                if watermark_match:
                    body_text = body_text[: watermark_match.start()]
                record = {
                    "schema_version": 1,
                    "source_pdf": source_label(source),
                    "source_sha256": source_hash,
                    "page_count": page_count,
                    "physical_page": index,
                    "repeated_header": repeated_header,
                    "repeated_watermark": repeated_watermark,
                    "body_text": body_text,
                    "text": text,
                    "layout_text": layout_text,
                }
                temp_file.write(
                    json.dumps(record, ensure_ascii=False, separators=(",", ":"))
                    + "\n"
                )

        os.replace(temp_path, output)
    except Exception:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise

    return page_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract page-level text from a PDF into UTF-8 JSONL."
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    count = extract_pdf(args.source, args.output)
    print(f"Extracted {count} pages to {args.output}")


if __name__ == "__main__":
    main()
