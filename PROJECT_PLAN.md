# Project Plan

## Project objective

Create an interactive graph for exploring and searching the PRA text in the PDF in `inputs/`, and discover how its articles relate to and interact with one another.

Maintain reader-friendly LaTeX documentation of the system and the reasons for its design decisions, and compile the documentation to PDF.

The project is also a learning exercise in:

- Graphs: nodes, edges, and relationships.
- Building a “second brain”: organizing and connecting useful information.
- Retrieval-augmented generation (RAG): retrieving relevant source material before generating an answer.

## Guiding principles

- Learn by building in small, verifiable steps.
- Keep each result traceable to the source PDF, including article and page references where possible.
- Start with simple search and explicit relationships; add complexity only when a clear need appears.
- Retrieve only relevant passages for a question rather than sending the whole document to an AI model.
- Treat AI-generated explanations as aids to exploration, not authoritative legal or regulatory advice.
- Keep `documents/graph_documentation.tex` up to date and compile it to a PDF after meaningful documentation changes.

## Phases

### 1. Inspect the source PDF

- Check whether text can be extracted reliably.
- Examine how articles, references, and page numbers are represented.
- Inspect representative pages with running headers, tables, formulae and
  subscripts/superscripts, and diagrams.
- Identify scanned pages or other extraction problems.

**Learn:** document structure and the importance of source quality.  
**Complete when:** we understand the PDF’s structure, have a viable extraction
approach, and know which content still requires visual verification.

**Status:** Complete for initial inspection. The PDF has extractable text on
all 492 pages. `pypdf` layout mode is the current lightweight extraction
candidate, paired with its ordinary text output for Unicode and reading-order
checks. Representative pages showed that tables and formulae remain imperfect
in text form, and diagrams lose their connecting lines. The original PDF must
remain the visual reference. The extraction approach still needs broader
validation during Phase 2.

### 2. Extract and organize searchable text

- Extract per-page text in UTF-8 while preserving physical page numbers.
- Compare ordinary text and layout-preserving extraction for representative
  pages; preserve headers without letting repeated boilerplate dominate search.
- Check tables, formulae, subscript/superscript notation, and diagrams against
  the PDF; record where visual verification is required.
- Address extraction problems before building on top of the text.

**Learn:** preparing and organizing information for retrieval.  
**Complete when:** extracted text is searchable by page and can be traced back
to the source; known layout limitations are documented.

**Status:** Complete for the initial extraction. The repeatable script
`scripts/extract_pdf.py` creates
`data/extracted/ps126app1.pages.jsonl` with one UTF-8 JSON record per physical
page. All 492 records were validated. The running header and watermark are
retained separately and excluded from `body_text`; raw plain and layout text
are also preserved. Output is deterministic and includes the source PDF's
SHA-256. Tables, formula layout, and diagrams still require visual reference
to the PDF.

Run with the project environment using
`.\.venv\Scripts\python.exe scripts\extract_pdf.py`. Install the pinned
dependency with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

### 3. Build the first graph

- Represent articles as nodes.
- Add explicit article-to-article references as edges.
- Store the text evidence and source location for each edge.
- Keep explicit references distinct from any relationships inferred later.

**Learn:** nodes, edges, graph data, and evidence-backed relationships.  
**Complete when:** we can inspect an article, follow its links, and verify why each link exists.

**Status:** The first graph has been generated at
`data/graph/pra_graph.json`: 283 article nodes and 548 directed edges, with
page evidence and unresolved citations kept separate. The builder is
`scripts/build_graph.py`, and its unit tests pass. This is a conservative first
model, not complete coverage: article-style headings were detected only in
Annexes B–J, O, R, U, and W. Unresolved citations remain separate and
unchanged; detailed investigation and any supported fixes are deferred until
later. The initial graph remains limited to this PDF, so citations to other
PRA/CRR Parts should not be linked speculatively.

Run with `.\.venv\Scripts\python.exe scripts\build_graph.py`.
Test with `.\.venv\Scripts\python.exe -m unittest tests.test_build_graph -v`.

### 4. Build interactive exploration

- Add search across article text.
- Display the graph and let the user select an article.
- Show the selected article’s text, source location, and connections.

**Learn:** how graph data becomes an interactive application.  
**Complete when:** search results lead to source-backed articles that can be explored through the graph.

**Status:** The first local browser interface is in `app/`. It searches article
numbers, titles, Part names, and extracted text; selection shows article text,
the article's Annex/Part/Article breadcrumb and source-page range above the
text, then a focused citation-neighborhood diagram before the article text,
PDF page links, and all resolved connections with their evidence. While searching, the whole graph is shown
with all matching article nodes highlighted; selecting a result opens its
article view. Both the whole-graph overview and article-neighborhood graph have
zoom-in, zoom-out, and reset controls. Zoom is centered and bounded to keep
nodes within a usable view. It loads the existing graph without changing
or resolving any citations; unresolved citations for the selected article are
shown separately with reason and page evidence. The start view shows all
detected article nodes grouped by Annex, with clickable nodes for choosing a
starting article. Citation arrows point from citer to cited article, and
neighborhood diagrams page through eight nodes at a time to keep dense regions
legible. Hovering or keyboard-focusing a whole-graph node highlights its
immediate neighbors and links; selecting it animates a drill-down to the
article's focused citation subgraph. A button in the article view returns to
the whole-graph overview. Serve the project root locally with
`.\.venv\Scripts\python.exe -m http.server --bind 127.0.0.1 --directory . 8000`,
then open `http://127.0.0.1:8000/app/`.

### 5. Add RAG only where useful

- Begin with retrieval of relevant article-sized passages.
- Assess whether search and retrieval answer the questions we care about.
- If useful, add AI-generated explanations grounded in retrieved passages and accompanied by citations.

**Learn:** retrieval, context selection, generation, citations, and token efficiency.  
**Complete when:** any generated explanation points to supporting PRA text and uses retrieved context rather than the whole PDF.

### 6. Evaluate and improve

- Try representative questions and searches.
- Check retrieved passages, article links, and citations against the PDF.
- Fix extraction or relationship errors that affect the results.

**Learn:** how to evaluate a knowledge system rather than relying on plausible-sounding results.  
**Complete when:** search results, graph connections, and citations can be checked against the source.

## Working assumptions to revisit

These are provisional and should be reconsidered when the relevant evidence or need appears.

| Assumption | Revisit when |
|---|---|
| The PDF in `inputs/` is the only source for the initial version. | We want to include additional PRA documents or other sources. |
| Text, article boundaries, and page references can be extracted reliably. | PDF inspection reveals scanned pages, broken text, or inconsistent numbering. |
| Articles are the initial node type, and explicit article references are the initial edge type. | We want to represent concepts, definitions, obligations, or inferred relationships. |
| Search results and graph connections should expose their supporting source text. | We decide how much evidence and surrounding context the interface should display. |
| Retrieval should be implemented before optional AI-generated answers. | Search and retrieval prove insufficient for the questions we want to ask. |
| The initial system is a learning project and can prioritize simplicity over scale. | Document size, responsiveness, or usage creates a concrete scaling need. |
| “Second brain” initially means connected, searchable knowledge with provenance. | We want personal notes, annotations, or automatically generated summaries. |
| The tool supports exploration and learning, not authoritative legal or regulatory interpretation. | We consider using it to support professional decisions or advice. |
| Document processing and retrieval should not send the PDF to an external service unless explicitly accepted. | An AI feature requires an external API and we have decided whether that is acceptable. |

## How to use this plan

Work through the phases in order, updating this plan when an assumption changes or a decision is made. Explain the system and the rationale for its design in `documents/graph_documentation.tex`. Keep the next step small and define how it will be verified before implementation.
