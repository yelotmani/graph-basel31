import argparse
import json
import os
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "extracted" / "ps126app1.pages.jsonl"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "graph" / "pra_graph.json"

ANNEX_LINE = re.compile(r"Annex\s+([A-Z]+)", re.IGNORECASE)
ARTICLE_HEADING = re.compile(
    r"^\s*Article\s+([0-9]+[A-Za-z]?)\s+(.+?)\s*$", re.IGNORECASE
)
ARTICLE_REFERENCE = re.compile(
    r"\bArticles?\s+(?P<targets>\d+[A-Za-z]?"
    r"(?:\s*(?:(?:,\s*(?:and\s+)?)|(?:and\s+)|(?:or\s+)|(?:to\s+))"
    r"\d+[A-Za-z]?)*)",
    re.IGNORECASE,
)
ARTICLE_NUMBER = re.compile(r"\d+[A-Za-z]?", re.IGNORECASE)
CLAUSE_START = re.compile(r"^(?:1(?:\.\d+)?[A-Za-z]?[.)]?\s+|\[Note:)", re.IGNORECASE)
PAGE_MARKER = re.compile(r"^(?:PRA2026/1|Page\s+\d+\s+of\s+\d+)\s*$", re.IGNORECASE)
AMENDMENT_PREFIX = re.compile(r"^Amendments to (?:the )?", re.IGNORECASE)


def _read_pages(path: Path) -> list[dict[str, Any]]:
    pages = []
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            try:
                page = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at line {line_number}: {error}") from error
            pages.append(page)

    if not pages:
        raise ValueError(f"No page records found in {path}")
    expected_pages = list(range(1, len(pages) + 1))
    actual_pages = [page.get("physical_page") for page in pages]
    if actual_pages != expected_pages:
        raise ValueError("Input page records are not sequential and one-based")
    return pages


def _part_metadata(
    pages: list[dict[str, Any]],
) -> tuple[dict[int, str], dict[str, str]]:
    page_annexes: dict[int, str] = {}
    part_names: dict[str, str] = {}
    active_annex = ""

    for page in pages:
        lines = [line.strip() for line in page["body_text"].splitlines() if line.strip()]
        for index, line in enumerate(lines[:6]):
            match = ANNEX_LINE.fullmatch(line)
            if match and index + 1 < len(lines) and "Part" in lines[index + 1]:
                active_annex = match.group(1).upper()
                part_names[active_annex] = lines[index + 1]
                break
        page_annexes[page["physical_page"]] = active_annex

    return page_annexes, part_names


def _article_body_start(lines: list[str], index: int) -> int | None:
    for next_index in range(index + 1, min(len(lines), index + 25)):
        line = lines[next_index]
        stripped = line.strip()
        if not stripped:
            continue
        if ARTICLE_HEADING.match(stripped):
            return None
        if CLAUSE_START.match(stripped):
            return next_index
    return None


def _heading_title(lines: list[str], index: int, first_line_title: str) -> str:
    title_parts = [first_line_title.strip()]
    for line in lines[index + 1 : index + 5]:
        stripped = line.strip()
        if not stripped or CLAUSE_START.match(stripped):
            break
        letters = [character for character in stripped if character.isalpha()]
        if not letters or sum(character.isupper() for character in letters) / len(letters) < 0.8:
            break
        if ARTICLE_HEADING.match(stripped):
            break
        title_parts.append(stripped)
    return " ".join(" ".join(title_parts).split())


def _find_article_starts(
    pages: list[dict[str, Any]], page_annexes: dict[int, str]
) -> list[dict[str, Any]]:
    starts = []
    for page in pages:
        annex = page_annexes[page["physical_page"]]
        if not annex:
            continue
        lines = page["body_text"].splitlines()
        for index, line in enumerate(lines):
            match = ARTICLE_HEADING.match(line)
            if not match:
                continue
            title = match.group(2).strip()
            letters = [character for character in title if character.isalpha()]
            if not letters or sum(character.isupper() for character in letters) / len(letters) < 0.8:
                continue
            body_start = _article_body_start(lines, index)
            if body_start is None:
                continue
            starts.append(
                {
                    "annex": annex,
                    "article_number": match.group(1).upper(),
                    "title": _heading_title(lines, index, title),
                    "page": page["physical_page"],
                    "line_index": index,
                    "body_start_index": body_start,
                }
            )
    return starts


def _node_id(annex: str, article_number: str) -> str:
    return f"annex-{annex.lower()}-article-{article_number.lower()}"


def _article_segments(
    start: dict[str, Any],
    next_start: dict[str, Any] | None,
    pages: list[dict[str, Any]],
    page_annexes: dict[int, str],
) -> list[dict[str, Any]]:
    segments = []
    start_page = start["page"]
    end_page = next_start["page"] if next_start else len(pages)

    for page_number in range(start_page, end_page + 1):
        if page_annexes[page_number] != start["annex"]:
            break
        lines = pages[page_number - 1]["body_text"].splitlines()
        line_start = start["body_start_index"] if page_number == start_page else 0
        line_end = len(lines)
        if next_start and page_number == next_start["page"]:
            line_end = next_start["line_index"]

        content = [
            line.rstrip()
            for line in lines[line_start:line_end]
            if line.strip() and not PAGE_MARKER.fullmatch(line.strip())
        ]
        text = "\n".join(content).strip()
        if text:
            segments.append({"page": page_number, "text": text})
        if next_start and page_number == next_start["page"]:
            break

    return segments


def _part_aliases(part_names: dict[str, str]) -> dict[str, set[str]]:
    aliases: dict[str, set[str]] = defaultdict(set)
    for annex, part_name in part_names.items():
        aliases[part_name.casefold()].add(annex)
        canonical_name = AMENDMENT_PREFIX.sub("", part_name).casefold()
        aliases[canonical_name].add(annex)
    if "B" in part_names:
        aliases["own funds (crr) part"].add("B")
    return aliases


def _qualified_annexes(
    text: str,
    start: int,
    end: int,
    aliases: dict[str, set[str]],
) -> set[str]:
    result = set()
    for alias, annexes in aliases.items():
        escaped_alias = re.escape(alias)
        before = text[max(0, start - len(alias) - 40) : start]
        after = text[end : min(len(text), end + len(alias) + 60)]
        follows_part_name = re.search(
            rf"{escaped_alias}\s*$", before, re.IGNORECASE
        )
        follows_citation = re.match(
            rf"\s*(?:(?:of|in|under)\s+)?(?:the\s+)?{escaped_alias}\b",
            after,
            re.IGNORECASE,
        )
        if follows_part_name or follows_citation:
            result.update(annexes)
    return result


def _has_unmapped_part_qualifier(text: str, start: int) -> bool:
    before = text[max(0, start - 180) : start]
    return bool(re.search(r"\bPart\s+$", before, re.IGNORECASE))


def _evidence_snippet(text: str, start: int, end: int) -> str:
    excerpt = text[max(0, start - 100) : min(len(text), end + 100)]
    return " ".join(excerpt.split())


def build_graph(pages: list[dict[str, Any]]) -> dict[str, Any]:
    page_annexes, part_names = _part_metadata(pages)
    starts = _find_article_starts(pages, page_annexes)

    nodes = []
    article_index: dict[tuple[str, str], dict[str, Any]] = {}
    node_segments: dict[str, list[dict[str, Any]]] = {}
    all_starts = sorted(starts, key=lambda item: (item["page"], item["line_index"]))

    for position, start in enumerate(all_starts):
        next_start = None
        for following in all_starts[position + 1 :]:
            if following["annex"] != start["annex"]:
                break
            next_start = following
            break

        node_identifier = _node_id(start["annex"], start["article_number"])
        segments = _article_segments(start, next_start, pages, page_annexes)
        node = {
            "id": node_identifier,
            "article_number": start["article_number"],
            "title": start["title"],
            "label": f"Article {start['article_number']} — {start['title']}",
            "part": {
                "annex": start["annex"],
                "name": part_names[start["annex"]],
            },
            "start_page": start["page"],
            "source_pages": [segment["page"] for segment in segments],
            "text": "\n\n".join(segment["text"] for segment in segments),
        }
        if (start["annex"], start["article_number"]) in article_index:
            raise ValueError(f"Duplicate article node: {node_identifier}")
        nodes.append(node)
        article_index[(start["annex"], start["article_number"])] = node
        node_segments[node_identifier] = segments

    aliases = _part_aliases(part_names)
    edges_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    unresolved = []
    external_reference_count = 0
    citation_count = 0
    resolved_reference_count = 0

    for node in nodes:
        source_annex = node["part"]["annex"]
        for segment in node_segments[node["id"]]:
            text = segment["text"]
            for match in ARTICLE_REFERENCE.finditer(text):
                target_numbers = [
                    item.group(0).upper()
                    for item in ARTICLE_NUMBER.finditer(match.group("targets"))
                ]
                if not target_numbers:
                    continue
                citation_count += len(target_numbers)
                qualified_annexes = _qualified_annexes(
                    text, match.start(), match.end(), aliases
                )
                explicitly_qualified = bool(qualified_annexes)
                has_unmapped_qualifier = (
                    not explicitly_qualified
                    and _has_unmapped_part_qualifier(text, match.start())
                )
                sentence_tail = re.split(
                    r"[.!?;]", text[match.end() : match.end() + 180], maxsplit=1
                )[0]
                if (
                    not explicitly_qualified
                    and not has_unmapped_qualifier
                    and re.search(
                        r"\b(?:of|under)\s+(?:the\s+)?CRR\b",
                        sentence_tail,
                        re.IGNORECASE,
                    )
                ):
                    external_reference_count += len(target_numbers)
                    continue

                for target_number in target_numbers:
                    if has_unmapped_qualifier:
                        unresolved.append(
                            {
                                "source": node["id"],
                                "cited_article": target_number,
                                "page": segment["page"],
                                "reference": match.group(0),
                                "reason": "qualified_part_not_in_document",
                                "evidence": _evidence_snippet(
                                    text, match.start(), match.end()
                                ),
                            }
                        )
                        continue
                    if explicitly_qualified:
                        candidate_targets = [
                            article_index[(annex, target_number)]
                            for annex in qualified_annexes
                            if (annex, target_number) in article_index
                        ]
                        if len(candidate_targets) != 1:
                            unresolved.append(
                                {
                                    "source": node["id"],
                                    "cited_article": target_number,
                                    "page": segment["page"],
                                    "reference": match.group(0),
                                    "reason": (
                                        "ambiguous_qualified_target"
                                        if len(candidate_targets) > 1
                                        else "qualified_target_not_found"
                                    ),
                                    "evidence": _evidence_snippet(
                                        text, match.start(), match.end()
                                    ),
                                }
                            )
                            continue
                        target = candidate_targets[0]
                    else:
                        target = article_index.get((source_annex, target_number))
                        if target is None:
                            unresolved.append(
                                {
                                    "source": node["id"],
                                    "cited_article": target_number,
                                    "page": segment["page"],
                                    "reference": match.group(0),
                                    "reason": "target_not_found_in_source_part",
                                    "evidence": _evidence_snippet(
                                        text, match.start(), match.end()
                                    ),
                                }
                            )
                            continue

                    resolved_reference_count += 1
                    pair = (node["id"], target["id"])
                    edge = edges_by_pair.setdefault(
                        pair,
                        {
                            "id": f"{pair[0]}--{pair[1]}",
                            "source": pair[0],
                            "target": pair[1],
                            "type": "explicit_article_reference",
                            "evidence": [],
                        },
                    )
                    evidence = {
                        "page": segment["page"],
                        "reference": match.group(0),
                        "evidence": _evidence_snippet(
                            text, match.start(), match.end()
                        ),
                    }
                    if evidence not in edge["evidence"]:
                        edge["evidence"].append(evidence)

    edges = list(edges_by_pair.values())
    return {
        "schema_version": 1,
        "source_pdf": pages[0]["source_pdf"],
        "source_sha256": pages[0]["source_sha256"],
        "page_count": pages[0]["page_count"],
        "method": {
            "nodes": "Detected Article headings followed by article clause text, scoped by Annex/Part.",
            "edges": "Explicit Article/Articles citations resolved within the same Part or an explicitly named Part.",
            "unresolved_references": "Citations without a uniquely detected in-document target are listed separately.",
        },
        "stats": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "citation_count": citation_count,
            "resolved_reference_count": resolved_reference_count,
            "unresolved_reference_count": len(unresolved),
            "external_crr_reference_count_excluded": external_reference_count,
        },
        "nodes": nodes,
        "edges": edges,
        "unresolved_references": unresolved,
    }


def write_graph(graph: dict[str, Any], output: Path) -> None:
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
            json.dump(graph, temp_file, ensure_ascii=False, indent=2)
            temp_file.write("\n")
        os.replace(temp_path, output)
    except Exception:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build article nodes and explicit reference edges from extracted PDF pages."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    graph = build_graph(_read_pages(args.input))
    write_graph(graph, args.output)
    print(
        f"Built {graph['stats']['node_count']} nodes and "
        f"{graph['stats']['edge_count']} edges "
        f"({graph['stats']['unresolved_reference_count']} unresolved references) "
        f"to {args.output}"
    )


if __name__ == "__main__":
    main()
