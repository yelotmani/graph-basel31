# Manual Explorer Evaluation

Run the local application from the project root:

```powershell
.\.venv\Scripts\python.exe -m http.server --bind 127.0.0.1 --directory . 8000
```

Open `http://127.0.0.1:8000/app/`, then run each test. The expected counts
below are based on the current generated graph and will need updating if that
graph changes.

## Test 1: Exact article lookup

1. Search for `annex-b-article-92`.
2. Confirm there is exactly one result: **Article 92 — OWN FUNDS REQUIREMENTS**,
   Annex B, starting at PDF page 12.
3. Confirm exactly one node is highlighted in the whole graph.
4. Open the result. Confirm the article neighborhood appears before the
   article text.
5. Use the PDF link to check page 12.

**Pass if:** the search identifies the single intended article, its location
is correct, and the graph and PDF links lead to that article.

**outocome:** Passed


## Test 2: Multi-result title/topic search

1. Return to the whole graph and search for `own funds requirements`.
2. Confirm the search reports **76 matching articles** (the result list shows
   the first 30).
3. Confirm Article 92 appears first. The strongest likely matches are labeled
   and strongly highlighted in the results and whole graph; the remaining matches
   remain distinguishable without replacing the strongest matches.
4. Select Article 92 and confirm its article view opens.

**Pass if:** the multiple results are ranked with the strongest matches clearly
identified, the overview distinguishes likely matches, and selecting a result
opens the matching article.

**outocome:** Passed

## Test 3: Search across article body text

1. Search for `standardised total risk exposure amount`.
2. Confirm the current graph reports **26 matching articles**.
3. Confirm Article 92 appears in the results and its node is highlighted in
   the whole graph.
4. Open Article 92 and find the searched phrase in its extracted text; use the
   page link to verify the text against the PDF.

**Pass if:** search finds body-text matches (not only article titles), highlights
the corresponding nodes, and the extracted passage can be checked in the PDF.

**outocome:** Passed with caveats. Search terms are now highlighted in the opened article, and the implementation is recorded in the project plan.


## Test 4: Follow a citation neighborhood

1. Search for `annex-e-article-191` and open **Article 191 — INTERNAL AUDIT**.
2. Confirm the article starts on PDF page 144.
3. In the neighborhood, confirm there is one incoming link and 24 outgoing
   links; it now has 24 outgoing links because Article 185 is also resolved.
   The graph shows up to eight neighbors on each side, while the full
   connection evidence list below contains all 24 resolved links.
4. Follow a listed citation to Article 153 and inspect its citation evidence
   and PDF page link. The current edge evidence is on page 145.
5. Return to the overview, then reopen Article 191 to confirm navigation
   remains usable.

**Pass if:** incoming and outgoing directions are understandable, the graph
has enough spacing, all 24 outgoing connections remain available in the evidence
list, and a citation can be checked at its cited source page.

**outocome:** Passed with caveats. The article text now merges extraction line wraps and preserves only meaningful paragraph breaks, which removes excessive vertical spacing. The fix is recorded in the project plan.


## Test 5: Search with no matching article

1. Return to the whole graph and search for `xyznonexistentquery`.
2. Confirm the result count is zero.
3. Confirm no graph nodes are highlighted as search matches and the overview
   remains visible.
4. Clear the query and confirm the starting overview returns to its normal
   unfiltered appearance.

**Pass if:** the application clearly reports no results, does not imply a
match, and recovers when the search is cleared.

**outocome:** Passed

## Results to record

For each test, record **Pass**, **Fail**, or **Unclear** and any observed
article/page/count that differs from expectation. Search counts reflect the
current graph and are not legal completeness claims.
