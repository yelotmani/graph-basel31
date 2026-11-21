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


if __name__ == "__main__":
    unittest.main()
