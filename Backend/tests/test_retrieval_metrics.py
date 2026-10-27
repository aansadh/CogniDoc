import unittest
from math import log2

from evaluation.metrics import retrieval_metrics


class RetrievalMetricsTests(unittest.TestCase):
    def test_perfect_ranking(self):
        metrics = retrieval_metrics(
            ranked_results=[["a", "b", "c"]],
            relevant_results=[{"a", "b"}],
            k=3,
        )

        self.assertEqual(metrics["hit_rate@3"], 1.0)
        self.assertEqual(metrics["recall@3"], 1.0)
        self.assertAlmostEqual(metrics["precision@3"], 2 / 3)
        self.assertEqual(metrics["mrr@3"], 1.0)
        self.assertEqual(metrics["ndcg@3"], 1.0)

    def test_missed_relevant_results_have_zero_scores(self):
        metrics = retrieval_metrics(
            ranked_results=[["a", "b"]],
            relevant_results=[{"c"}],
            k=2,
        )

        self.assertEqual(metrics["hit_rate@2"], 0.0)
        self.assertEqual(metrics["recall@2"], 0.0)
        self.assertEqual(metrics["precision@2"], 0.0)
        self.assertEqual(metrics["mrr@2"], 0.0)
        self.assertEqual(metrics["ndcg@2"], 0.0)

    def test_metrics_average_across_queries(self):
        metrics = retrieval_metrics(
            ranked_results=[["a", "x"], ["x", "b"]],
            relevant_results=[{"a"}, {"b"}],
            k=2,
        )

        self.assertEqual(metrics["hit_rate@2"], 1.0)
        self.assertEqual(metrics["recall@2"], 1.0)
        self.assertEqual(metrics["mrr@2"], 0.75)
        self.assertAlmostEqual(metrics["ndcg@2"], (1.0 + 1 / log2(3)) / 2)

    def test_rejects_empty_gold_labels(self):
        with self.assertRaisesRegex(ValueError, "at least one relevant result"):
            retrieval_metrics([["a"]], [set()], k=1)

    def test_rejects_mismatched_query_counts(self):
        with self.assertRaisesRegex(ValueError, "equal length"):
            retrieval_metrics([["a"]], [], k=1)

    def test_rejects_invalid_k(self):
        with self.assertRaisesRegex(ValueError, "at least 1"):
            retrieval_metrics([["a"]], [{"a"}], k=0)


if __name__ == "__main__":
    unittest.main()
