import unittest

from scripts.build_graph import build_graph


def page(number: int, body: str) -> dict[str, object]:
    return {
        "physical_page": number,
        "page_count": 2,
        "source_pdf": "inputs/example.pdf",
        "source_sha256": "example-hash",
        "body_text": body,
    }


class BuildGraphTests(unittest.TestCase):
    def test_builds_nodes_and_same_part_reference_with_evidence(self) -> None:
        pages = [
            page(
                1,
                "Annex A\nSample Part\nArticle 1 FIRST ARTICLE\n"
                "1. See Article 2 for details.\n"
                "Article 2 SECOND ARTICLE\n1. This is the target article.\n",
            ),
            page(2, "Continued text for the target."),
        ]

        graph = build_graph(pages)

        self.assertEqual(graph["stats"]["node_count"], 2)
        self.assertEqual(graph["stats"]["edge_count"], 1)
        edge = graph["edges"][0]
        self.assertEqual(edge["source"], "annex-a-article-1")
        self.assertEqual(edge["target"], "annex-a-article-2")
        self.assertEqual(edge["evidence"][0]["page"], 1)
        self.assertIn("Article 2", edge["evidence"][0]["evidence"])
        target = next(node for node in graph["nodes"] if node["id"] == edge["target"])
        self.assertIn("Continued text", target["text"])
        self.assertEqual(target["source_pages"], [1, 2])

    def test_accepts_article_starting_with_numbered_clause_not_clause_one(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex R\nSample Part\nArticle 306 TRADE EXPOSURES\n"
                    "â€¦\n4. Calculate trade exposure amounts.\n",
                )
            ]
        )

        article_306 = next(
            node for node in graph["nodes"]
            if node["id"] == "annex-r-article-306"
        )
        self.assertIn("Calculate trade exposure amounts", article_306["text"])

    def test_accepts_blank_provision_article_and_hierarchy(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nSECTION 1 MAIN SECTION\n"
                    "SUB-SECTION 2 SAMPLE SUBSECTION\n"
                    "Article 202\n[Note: Provision left blank]\n"
                    "Article 203 NEXT ARTICLE\n1. Body text.\n",
                )
            ]
        )

        article_202 = next(
            node for node in graph["nodes"]
            if node["id"] == "annex-a-article-202"
        )
        self.assertEqual(article_202["title"], "PROVISION LEFT BLANK")
        self.assertEqual(article_202["text"], "[Note: Provision left blank]")
        self.assertEqual(article_202["section"], "annex-a-section-1-main-section")
        self.assertEqual(
            article_202["subsection"],
            "annex-a-subsection-2-sample-subsection",
        )
        self.assertTrue(
            any(node["type"] == "section" for node in graph["hierarchy_nodes"])
        )
        self.assertTrue(
            any(node["type"] == "subsection" for node in graph["hierarchy_nodes"])
        )

    def test_accepts_article_whose_body_starts_with_unnumbered_prose(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nArticle 184 FIRST ARTICLE\n"
                    "1. See Article 185.\n"
                    "SUB-SECTION 3 VALIDATION\n"
                    "Article 185 VALIDATION OF INTERNAL ESTIMATES\n"
                    "An institution shall validate its internal estimates.\n",
                )
            ]
        )

        article_185 = next(
            node for node in graph["nodes"]
            if node["id"] == "annex-a-article-185"
        )
        self.assertEqual(article_185["title"], "VALIDATION OF INTERNAL ESTIMATES")
        self.assertIn("An institution shall validate", article_185["text"])
        self.assertTrue(
            any(
                edge["source"] == "annex-a-article-184"
                and edge["target"] == "annex-a-article-185"
                for edge in graph["edges"]
            )
        )

    def test_ignores_contents_entries_without_article_body(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nARTICLE 1 FIRST ARTICLE\n"
                    "ARTICLE 2 SECOND ARTICLE\n",
                )
            ]
        )
        self.assertEqual(graph["stats"]["node_count"], 0)
        self.assertEqual(graph["stats"]["edge_count"], 0)

    def test_does_not_treat_contents_entries_as_nodes_when_body_follows(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nARTICLE 1 FIRST ARTICLE\n"
                    "ARTICLE 2 SECOND ARTICLE\n"
                    "Article 1 FIRST ARTICLE\n1. See Article 2.\n"
                    "Article 2 SECOND ARTICLE\n1. Body.\n",
                )
            ]
        )

        self.assertEqual(graph["stats"]["node_count"], 2)
        self.assertEqual(graph["stats"]["edge_count"], 1)

    def test_excludes_citation_to_external_crr_article(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nArticle 1 FIRST ARTICLE\n"
                    "1. This corresponds to Articles 2(1) and (2) of CRR.\n"
                    "Article 2 SECOND ARTICLE\n1. Body.\n",
                )
            ]
        )
        self.assertEqual(graph["stats"]["edge_count"], 0)
        self.assertEqual(graph["stats"]["external_crr_reference_count_excluded"], 1)

    def test_keeps_unresolved_references_separate(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nSample Part\nArticle 1 FIRST ARTICLE\n"
                    "1. See Article 99.\n",
                )
            ]
        )
        self.assertEqual(graph["stats"]["edge_count"], 0)
        self.assertEqual(graph["unresolved_references"][0]["cited_article"], "99")
        self.assertEqual(
            graph["unresolved_references"][0]["reason"],
            "target_not_found_in_source_part",
        )

    def test_resolves_part_qualified_articles_across_extracted_line_breaks(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex C\nGeneral Part\nArticle 110 FIRST ARTICLE\n"
                    "1. Use Credit Risk:\nInternal Ratings Based Approach (CRR) Part Articles 148 and 150.\n",
                ),
                page(
                    2,
                    "Annex E\nCredit Risk: Internal Ratings Based Approach (CRR) Part\n"
                    "Article 148 FIRST IRB ARTICLE\n1. Body.\n"
                    "Article 150 SECOND IRB ARTICLE\n1. Body.\n",
                ),
            ]
        )

        targets = {
            edge["target"]
            for edge in graph["edges"]
            if edge["source"] == "annex-c-article-110"
        }
        self.assertIn("annex-e-article-148", targets)
        self.assertIn("annex-e-article-150", targets)

    def test_resolves_explicitly_named_part_and_article_lists(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nFirst Part\nArticle 1 FIRST ARTICLE\n"
                    "1. See Second Part Articles 2 and 3.\n",
                ),
                page(
                    2,
                    "Annex B\nSecond Part\nArticle 2 SECOND ARTICLE\n"
                    "1. Body.\nArticle 3 THIRD ARTICLE\n1. Body.\n",
                ),
            ]
        )

        self.assertEqual(graph["stats"]["edge_count"], 2)
        self.assertEqual(
            {edge["target"] for edge in graph["edges"]},
            {"annex-b-article-2", "annex-b-article-3"},
        )
        self.assertEqual(graph["stats"]["unresolved_reference_count"], 0)

    def test_does_not_guess_when_named_part_is_not_in_source_document(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nFirst Part\nArticle 1 FIRST ARTICLE\n"
                    "1. See Other Part Article 2.\n"
                    "Article 2 SECOND ARTICLE\n1. Body.\n",
                )
            ]
        )

        self.assertEqual(graph["stats"]["edge_count"], 0)
        self.assertEqual(
            graph["unresolved_references"][0]["reason"],
            "qualified_part_not_in_document",
        )

    def test_categorizes_unresolved_references_by_qualified_part(self) -> None:
        graph = build_graph(
            [
                page(
                    1,
                    "Annex A\nGeneral Part\nArticle 1 SOURCE ARTICLE\n"
                    "1. See point (c) of Own Funds (CRR) Part Article 62 and "
                    "paragraph 2 of Counterparty Credit Risk (CRR) Part Article 274. "
                    "See Article 395 of Large Exposures (CRR) Part. "
                    "See Article 99.\n",
                ),
                page(
                    2,
                    "Annex B\nOwn Funds (CRR) Part\nArticle 1 OTHER ARTICLE\n1. Body.\n",
                ),
                page(
                    3,
                    "Annex R\nCounterparty Credit Risk (CRR) Part\n"
                    "Article 1 OTHER ARTICLE\n1. Body.\n",
                ),
                page(
                    4,
                    "Annex S\nLarge Exposures (CRR) Part\n"
                    "Article 1 OTHER ARTICLE\n1. Body.\n",
                ),
            ]
        )

        unresolved = {
            record["cited_article"]: record
            for record in graph["unresolved_references"]
        }
        self.assertEqual(unresolved["62"]["category"], "Own Funds (CRR)")
        self.assertEqual(
            unresolved["274"]["category"],
            "Counterparty Credit Risk (CRR)",
        )
        self.assertEqual(unresolved["395"]["category"], "Large Exposures (CRR)")
        self.assertEqual(
            unresolved["99"]["category"],
            "Unqualified / source Part: General",
        )
        self.assertEqual(
            unresolved["99"]["category_source"],
            "unqualified_source_part",
        )


if __name__ == "__main__":
    unittest.main()
