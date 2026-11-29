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
    r"^\s*Article\s+([0-9]+[A-Za-z]?)(?:\s+(.+?))?\s*$", re.IGNORECASE
)
ARTICLE_REFERENCE = re.compile(
    r"\bArticles?\s+(?P<targets>\d+[A-Za-z]?"
    r"(?:\s*(?:(?:,\s*(?:and\s+)?)|(?:and\s+)|(?:or\s+)|(?:to\s+))"
    r"\d+[A-Za-z]?)*)",
    re.IGNORECASE,
)
ARTICLE_NUMBER = re.compile(r"\d+[A-Za-z]?", re.IGNORECASE)
CLAUSE_START = re.compile(r"^(?:1(?:\.\d+)?[A-Za-z]?[.)]?\s+|\[Note:)", re.IGNORECASE)
NUMBERED_CLAUSE = re.compile(r"^\d+(?:\.\d+)?[A-Za-z]?[.)]?\s+", re.IGNORECASE)
SECTION_HEADING = re.compile(r"^SECTION\s+(.+?)\s*$", re.IGNORECASE)
SUBSECTION_HEADING = re.compile(r"^SUB-SECTION\s+(.+?)\s*$", re.IGNORECASE)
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

    # Some articles begin with an ordinary prose sentence instead of a numbered
    # clause or a [Note:]. In that case, use the first sentence-like body line.
    for next_index in range(index + 1, min(len(lines), index + 25)):
        stripped = lines[next_index].strip()
        if not stripped or ARTICLE_HEADING.match(stripped):
            continue
        letters = [character for character in stripped if character.isalpha()]
        if not letters:
            continue
        uppercase_ratio = sum(character.isupper() for character in letters) / len(letters)
        if uppercase_ratio < 0.8:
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
            title = (match.group(2) or "").strip()
            letters = [character for character in title if character.isalpha()]
            if letters and sum(character.isupper() for character in letters) / len(letters) < 0.8:
                continue
            if not letters:
                body_start = _article_body_start(lines, index)
                if body_start is None:
                    continue
                next_line = lines[body_start].strip()
                if not re.match(r"^\[Note:\s*Provision left blank\]", next_line, re.IGNORECASE):
                    continue
            body_start = _article_body_start(lines, index)
            if body_start is None:
                continue
            resolved_title = _heading_title(lines, index, title)
            if not letters:
                resolved_title = "PROVISION LEFT BLANK"
            starts.append(
                {
                    "annex": annex,
                    "article_number": match.group(1).upper(),
                    "title": resolved_title,
                    "page": page["physical_page"],
                    "line_index": index,
                    "body_start_index": body_start,
                }
            )
    return starts


def _hierarchy_id(annex: str, kind: str, number: str, title: str) -> str:
    title_without_number = re.sub(
        rf"^\s*{re.escape(number)}\b\s*", "", title, count=1, flags=re.IGNORECASE
    )
    slug = re.sub(r"[^a-z0-9]+", "-", f"{number}-{title_without_number}".lower()).strip("-")
    return f"annex-{annex.lower()}-{kind}-{slug}"


def _find_hierarchy_starts(
    pages: list[dict[str, Any]], page_annexes: dict[int, str]
) -> list[dict[str, Any]]:
    hierarchy = []
    for page in pages:
        annex = page_annexes[page["physical_page"]]
        if not annex:
            continue
        for line_index, line in enumerate(page["body_text"].splitlines()):
            stripped = line.strip()
            subsection = SUBSECTION_HEADING.match(stripped)
            section = SECTION_HEADING.match(stripped)
            if subsection:
                title = " ".join(subsection.group(1).split())
                number_match = re.match(r"(\d+[A-Za-z]?|[IVXLCDM]+)\b", title, re.IGNORECASE)
                number = number_match.group(1).upper() if number_match else str(len(hierarchy) + 1)
                hierarchy.append({
                    "annex": annex,
                    "kind": "subsection",
                    "number": number,
                    "title": title,
                    "page": page["physical_page"],
                    "line_index": line_index,
                })
            elif section:
                title = " ".join(section.group(1).split())
                number_match = re.match(r"(\d+[A-Za-z]?|[IVXLCDM]+)\b", title, re.IGNORECASE)
                number = number_match.group(1).upper() if number_match else str(len(hierarchy) + 1)
                hierarchy.append({
                    "annex": annex,
                    "kind": "section",
                    "number": number,
                    "title": title,
                    "page": page["physical_page"],
                    "line_index": line_index,
                })
    hierarchy.sort(key=lambda item: (item["page"], item["line_index"]))
    return hierarchy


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
            if line.strip()
            and not PAGE_MARKER.fullmatch(line.strip())
            and not SECTION_HEADING.match(line.strip())
            and not SUBSECTION_HEADING.match(line.strip())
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
        escaped_alias = re.escape(alias).replace(r"\ ", r"\s+")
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


def _part_category_label(part_name: str) -> str:
    canonical_name = AMENDMENT_PREFIX.sub("", part_name).strip()
    canonical_name = re.sub(r"\s+Part$", "", canonical_name, flags=re.IGNORECASE)
    if canonical_name.casefold() == "own funds (crr)":
        return "Own Funds (CRR)"
    return canonical_name


def _qualifier_distance(
    text: str,
    qualifier_start: int,
    qualifier_end: int,
    reference_start: int,
    reference_end: int,
) -> int | None:
    if qualifier_end <= reference_start:
        gap = text[qualifier_end:reference_start]
        if re.fullmatch(r"\s*(?:Articles?\s+\d+[A-Za-z]?(?:\s*(?:to|and|or|,)\s*\d+[A-Za-z]?)*)?\s*", gap, re.IGNORECASE):
            return reference_start - qualifier_end
        return None

    if qualifier_start >= reference_end:
        gap = text[reference_end:qualifier_start]
        if re.fullmatch(
            r"\s*(?:(?:(?:and|or)\s+)?Articles?\s+\d+[A-Za-z]?\s*)*"
            r"(?:of|in|under)\s+",
            gap,
            re.IGNORECASE,
        ):
            return qualifier_start - reference_end
    return None


def _infer_unresolved_category(
    text: str,
    start: int,
    end: int,
    aliases: dict[str, set[str]],
    part_names: dict[str, str],
    source_part_name: str,
) -> tuple[str, str]:
    context_start = max(0, start - 180)
    context_end = min(len(text), end + 180)
    context = text[context_start:context_end]
    candidates: list[tuple[int, str]] = []

    for alias, annexes in aliases.items():
        normalized_alias = re.sub(r"\s+", " ", alias).strip()
        pattern = re.compile(
            re.escape(normalized_alias).replace(r"\ ", r"\s+"),
            re.IGNORECASE,
        )
        for match in pattern.finditer(context):
            distance = _qualifier_distance(
                text,
                context_start + match.start(),
                context_start + match.end(),
                start,
                end,
            )
            if distance is None:
                continue
            for annex in annexes:
                part_name = part_names.get(annex, normalized_alias)
                if normalized_alias == "own funds (crr) part":
                    part_name = "Own Funds (CRR) Part"
                candidates.append((distance, _part_category_label(part_name)))

    external_part_pattern = re.compile(
        r"(?P<name>[A-Z][A-Za-z0-9’'&()/:-]*"
        r"(?:\s+(?:[A-Z(][A-Za-z0-9’'&()/:-]*|of|and|to|the|for|in|based|risk|approach)){0,10}"
        r"\s+Part)\b"
    )
    for match in external_part_pattern.finditer(context):
        raw_name = " ".join(match.group("name").split())
        category = _part_category_label(raw_name)
        if category:
            distance = _qualifier_distance(
                text,
                context_start + match.start(),
                context_start + match.end(),
                start,
                end,
            )
            if distance is not None:
                candidates.append((distance, category))

    if not candidates:
        return (
            f"Unqualified / source Part: {_part_category_label(source_part_name)}",
            "unqualified_source_part",
        )
    nearest_distance = min(distance for distance, _ in candidates)
    nearest_categories = sorted({
        category for distance, category in candidates if distance == nearest_distance
    })
    return " / ".join(nearest_categories), "nearby_part_qualifier"


def build_graph(pages: list[dict[str, Any]]) -> dict[str, Any]:
    page_annexes, part_names = _part_metadata(pages)
    starts = _find_article_starts(pages, page_annexes)

    nodes = []
    article_index: dict[tuple[str, str], dict[str, Any]] = {}
    node_segments: dict[str, list[dict[str, Any]]] = {}
    all_starts = sorted(starts, key=lambda item: (item["page"], item["line_index"]))
    hierarchy_starts = _find_hierarchy_starts(pages, page_annexes)

    hierarchy_nodes = []
    hierarchy_nodes_by_id = {}
    section_by_annex = {}
    subsection_by_annex = {}
    for item in hierarchy_starts:
        identifier = _hierarchy_id(
            item["annex"], item["kind"], item["number"], item["title"]
        )
        node = {
            "id": identifier,
            "type": item["kind"],
            "number": item["number"],
            "title": item["title"],
            "label": f"{item['kind'].replace('_', ' ').title()} {item['title']}",
            "part": {"annex": item["annex"], "name": part_names[item["annex"]]},
            "start_page": item["page"],
        }
        if item["kind"] == "section":
            node["parent"] = None
            section_by_annex[item["annex"]] = identifier
            subsection_by_annex[item["annex"]] = None
        else:
            parent = section_by_annex.get(item["annex"])
            node["parent"] = parent
            subsection_by_annex[item["annex"]] = identifier
        hierarchy_nodes.append(node)
        hierarchy_nodes_by_id[identifier] = node

    hierarchy_edges = []
    for node in hierarchy_nodes:
        if node["parent"]:
            hierarchy_edges.append({
                "id": f"{node['parent']}--contains--{node['id']}",
                "source": node["parent"],
                "target": node["id"],
                "type": "contains",
            })

    for position, start in enumerate(all_starts):
        next_start = None
        for following in all_starts[position + 1 :]:
            if following["annex"] != start["annex"]:
                break
            next_start = following
            break

        node_identifier = _node_id(start["annex"], start["article_number"])
        segments = _article_segments(start, next_start, pages, page_annexes)
        parent_section = None
        parent_subsection = None
        for hierarchy_item in hierarchy_starts:
            if hierarchy_item["annex"] != start["annex"]:
                continue
            if (hierarchy_item["page"], hierarchy_item["line_index"]) > (start["page"], start["line_index"]):
                break
            if hierarchy_item["kind"] == "section":
                parent_section = _hierarchy_id(
                    hierarchy_item["annex"], hierarchy_item["kind"],
                    hierarchy_item["number"], hierarchy_item["title"]
                )
                parent_subsection = None
            else:
                parent_subsection = _hierarchy_id(
                    hierarchy_item["annex"], hierarchy_item["kind"],
                    hierarchy_item["number"], hierarchy_item["title"]
                )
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
            "section": parent_section,
            "subsection": parent_subsection,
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
    unresolved_category_counts: dict[str, int] = defaultdict(int)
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
                    evidence = _evidence_snippet(
                        text, match.start(), match.end()
                    )

                    def keep_unresolved(reason: str) -> None:
                        category, category_source = _infer_unresolved_category(
                            text,
                            match.start(),
                            match.end(),
                            aliases,
                            part_names,
                            node["part"]["name"],
                        )
                        unresolved.append(
                            {
                                "source": node["id"],
                                "cited_article": target_number,
                                "page": segment["page"],
                                "reference": match.group(0),
                                "reason": reason,
                                "category": category,
                                "category_source": category_source,
                                "evidence": evidence,
                            }
                        )
                        unresolved_category_counts[category] += 1

                    if has_unmapped_qualifier:
                        keep_unresolved("qualified_part_not_in_document")
                        continue
                    if explicitly_qualified:
                        candidate_targets = [
                            article_index[(annex, target_number)]
                            for annex in qualified_annexes
                            if (annex, target_number) in article_index
                        ]
                        if len(candidate_targets) != 1:
                            keep_unresolved(
                                "ambiguous_qualified_target"
                                if len(candidate_targets) > 1
                                else "qualified_target_not_found"
                            )
                            continue
                        target = candidate_targets[0]
                    else:
                        target = article_index.get((source_annex, target_number))
                        if target is None:
                            keep_unresolved("target_not_found_in_source_part")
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
    for node in nodes:
        parent = node.get("subsection") or node.get("section")
        if parent:
            hierarchy_edges.append({
                "id": f"{parent}--contains--{node['id']}",
                "source": parent,
                "target": node["id"],
                "type": "contains",
            })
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
            "unresolved_by_category": dict(sorted(unresolved_category_counts.items())),
            "hierarchy_node_count": len(hierarchy_nodes),
            "hierarchy_edge_count": len(hierarchy_edges),
        },
        "nodes": nodes,
        "edges": edges,
        "hierarchy_nodes": hierarchy_nodes,
        "hierarchy_edges": hierarchy_edges,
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
