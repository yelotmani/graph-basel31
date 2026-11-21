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
   `data/graph/pra_graph.json`. The current first model has 283 article nodes,
   548 directed edges, 871 resolved citation mentions, 292 unresolved
   citations, and 418 excluded external-CRR citations. These are parser counts,
   not a claim of complete regulatory coverage.
4. Added seven graph-builder unit tests. The last recorded test run passed all
   seven.
5. Built a dependency-free local browser explorer in `app/` with full-text
   search, a selectable whole-graph overview, search-result highlighting,
   cursor and keyboard neighbor highlighting, animated article drill-down,
   correctly directed and paginated citation neighborhoods, source evidence,
   PDF page links, and zoom controls. The article neighborhood appears above
   the extracted article text.
6. Documented design choices and current limitations in
   `documents/graph_documentation.tex`; `PROJECT_PLAN.md` tracks phases and
   validation.

## Current limitations

- Article-heading detection is incomplete; the current nodes were detected in
  Annexes B–J, O, R, U, and W.
- The 292 unresolved citations are intentionally retained without speculative
  links and may be investigated later.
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
- Recompile the LaTeX documentation after the current source edits.
