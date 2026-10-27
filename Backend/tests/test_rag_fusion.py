import unittest

from scripts.evaluate_dense_postgres import _reciprocal_rank_fusion


class ReciprocalRankFusionTests(unittest.TestCase):
    def test_fuses_complementary_rankings_and_deduplicates_results(self):
        fused = _reciprocal_rank_fusion(
            ["dense-a", "shared", "dense-c"],
            ["shared", "sparse-b", "dense-a"],
            limit=4,
        )

        self.assertEqual(fused, ["shared", "dense-a", "sparse-b", "dense-c"])

    def test_uses_stable_chunk_id_order_for_equal_scores(self):
        fused = _reciprocal_rank_fusion(["chunk-b"], ["chunk-a"], limit=2)

        self.assertEqual(fused, ["chunk-a", "chunk-b"])

    def test_respects_requested_limit(self):
        fused = _reciprocal_rank_fusion(["a", "b"], ["c", "d"], limit=2)

        self.assertEqual(len(fused), 2)


if __name__ == "__main__":
    unittest.main()
