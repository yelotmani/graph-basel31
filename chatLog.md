# Project Discussion Record

This is a concise record of the project's goals, decisions, and progress. It is
not a verbatim transcript.

## Goal

Build a local, interactive graph for exploring the PRA text in
`inputs/ps126app1.pdf`. The project is also intended to teach graph concepts,
second-brain organization, retrieval-augmented generation (RAG), and how to
work with a large document without sending unnecessary text to a model.
Maintain reader-friendly LaTeX documentation that explains the system and its
design rationale.

## Decisions and rationale

- Keep the original PDF as the source of truth and retain physical page
  provenance throughout extraction, graph construction, search, and display.
- Use `pypdf` for lightweight page-aware extraction. Preserve ordinary and
  layout text; separate repeated headers and watermarks from searchable body
  text. Check tables, formulas, and diagrams against the PDF because text
  extraction cannot fully preserve their visual structure.
- Represent detected articles as Annex-scoped graph nodes. Create directed
  edges only for explicit article citations and preserve page evidence.
- Do not guess links. Keep unresolved citations separately; the initial graph
  is scoped to this PDF, and references to other PRA/CRR Parts remain outside
  scope. Detailed investigation and possible corrections are deferred.
- Categorize each unresolved citation by an explicitly named Part when the
  reference text supports it. Otherwise label it unqualified and group it by
  its source Part. Keep Own Funds (CRR), Counterparty Credit Risk (CRR), and
  other external-Part targets unresolved; do not create guessed target nodes.
- Begin with local search and graph exploration before adding RAG or generated
  answers. Any future generated explanations should use relevant retrieved
  text and cite supporting sources.
- Keep processing local by default; do not send the PDF to an external service
  without an explicit decision.

## Work completed

1. Inspected the 492-page PDF and compared extraction behavior on
   representative contents, formula, table, and diagram pages.
2. Added `scripts/extract_pdf.py` and generated
   `data/extracted/ps126app1.pages.jsonl`, with one record per physical page.
3. Added `scripts/build_graph.py` and generated
   `data/graph/pra_graph.json`. The latest model has 298 article nodes, 633
   directed citation edges, 1,001 resolved citation mentions, 151 unresolved
   citations, and 414 excluded external-CRR citations. The graph also contains
   89 section/subsection nodes and 287 hierarchy containment edges. These are
   parser counts, not a claim of complete regulatory coverage.
4. Added graph-builder unit tests for article construction, unresolved and
   external citations, unnumbered article prose, blank provisions, hierarchy,
   and duplicate-heading filtering. The latest run passed all ten tests.
5. Built a dependency-free local browser explorer in `app/` with full-text
   search, a selectable whole-graph overview, search-result highlighting,
   cursor and keyboard neighbor highlighting, animated article drill-down,
   correctly directed and paginated citation neighborhoods, source evidence,
   PDF page links, and zoom controls. The article neighborhood appears above
   the extracted article text.
6. Documented design choices and current limitations in
   `documents/graph_documentation.tex`; `PROJECT_PLAN.md` tracks phases and
   validation.
7. Fixed the Article 185 parser gap by supporting ordinary-prose article bodies.
   The graph now resolves Article 185 at PDF page 141 and links its citations
   into the same Annex. Audit and recovery work also restored blank provision
   Articles 202, 217, and 225, and identified the parser/hierarchy support needed
   for Article 306 and 308.
8. Added section and subsection hierarchy detection to the graph model. Article
   nodes record their containing section and subsection, hierarchy nodes are
   represented separately, and the browser shows the hierarchy breadcrumb above
   selected article text. Structural section/subsection headings are not
   duplicated in article text.
9. Fixed qualified cross-Part citations split by PDF extraction line breaks. The
   parser now treats whitespace, including newline breaks, as equivalent within
   a named Part title, resolving Article 110 → Article 150 and many similar
   links. The unresolved-citation count dropped from 256 to 151 in the rebuilt
   graph.
10. Added unresolved-citation categories based on a directly associated named
   Part, with a source-Part fallback for unqualified references. The explorer
   displays the category alongside the reason and source evidence. The latest
   graph classifies 59 records by named Part and 92 as unqualified/source-Part;
   Article 62 is grouped under Own Funds (CRR), and Articles 274/282 under
   Counterparty Credit Risk (CRR). No external target nodes are created.
11. Updated `EVALUATION_TESTS.md` with actual outcomes. Search text matching and
   Article 191 neighborhood fixes passed with caveats, and the search-term
   highlighting, compact article text, hierarchy breadcrumbs, and parser fixes
   were implemented. All 12 graph-builder unit tests pass.
12. Added an app-wide **Unresolved citations** page at `#unresolved`. It lists all
   unresolved records, shows the cited article, source article, PDF page, parser
   reason, evidence, and category, and provides category and text filters. Source
   article names link back to their article views. The page was verified in the
   browser with the rebuilt 151-record graph.

## Current limitations

- Article-heading detection was expanded but is not complete. Blank provisions
  and repeated headings are now handled more carefully, but unresolved citations
  remain intentionally separate rather than speculative links.
- The 151 unresolved citations remain intentionally unlinked; Part categories
  make the named external groups easier to review later.
- Text extraction does not reliably preserve table-cell structure, formula
  layout, or diagram geometry.
- The LaTeX source has a compiled PDF in the project, but it should be
  recompiled after subsequent documentation edits.

## Next steps

- Evaluate the explorer with representative PRA search questions; verify
  results, graph relationships, and citations against the PDF.
- Use those checks to decide whether article-sized retrieval is needed before
  considering AI-generated answers.
- Improve graph coverage only where source review supports a change.
- Continue the hierarchy and missing-article sub-plan: verify the remaining
  unresolved targets against the PDF, add confirmed article-heading coverage,
  and complete hierarchy browser navigation and tests.
- Recompile the LaTeX documentation after the current source edits.
