"""product-research-core 单元测试：覆盖数据、打分、权重、矩阵、排序与报告。

运行：python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analyzer import CrossAnalyzer, MarketGapReport, OpportunityRanker  # noqa: E402
from src.cli import build_analysis, sample_products  # noqa: E402
from src.data import DimensionScores, ProductData, WeightConfig  # noqa: E402
from src.scoring import DimensionScorer  # noqa: E402


class TestProductData(unittest.TestCase):
    def test_monthly_revenue(self):
        product = sample_products()[0]
        self.assertAlmostEqual(product.monthly_revenue, 12000 * 39.9)

    def test_invalid_fields(self):
        base = dict(
            sku="X", title="测试", category="测试类", monthly_sales=10, price=9.9,
            rating=4.0, review_count=10, competition=50.0, gross_margin=0.3,
            seasonality=0.1,
        )
        with self.assertRaises(ValueError):
            ProductData(**{**base, "rating": 6.0})
        with self.assertRaises(ValueError):
            ProductData(**{**base, "price": 0})
        with self.assertRaises(ValueError):
            ProductData(**{**base, "gross_margin": 1.2})


class TestDimensionScorer(unittest.TestCase):
    def setUp(self):
        self.products = sample_products()
        self.scores = DimensionScorer().score_all(self.products)

    def test_competition_inverse(self):
        self.assertAlmostEqual(self.scores["SKU-A01"].competition, 65.0)
        self.assertAlmostEqual(self.scores["SKU-C03"].competition, 12.0)

    def test_profit_cap(self):
        self.assertAlmostEqual(self.scores["SKU-D04"].profit, 100.0)
        rich = ProductData(
            sku="R", title="高毛利", category="测试", monthly_sales=100, price=10,
            rating=4, review_count=10, competition=10, gross_margin=0.8, seasonality=0,
        )
        score = DimensionScorer().score_one(rich, 0, 1)
        self.assertEqual(score.profit, 100.0)  # 超过目标毛利率按满分处理

    def test_reputation_confidence(self):
        high = self.scores["SKU-A01"].reputation
        low = self.scores["SKU-E05"].reputation
        self.assertGreater(high, low)
        self.assertAlmostEqual(high, 94.4)  # 4.6/5*100*0.7 + 30

    def test_trend_scoring(self):
        self.assertAlmostEqual(self.scores["SKU-B02"].trend, 74.0)
        self.assertEqual(self.scores["SKU-E05"].trend, 26.0)
        falling = ProductData(
            sku="F", title="下滑品", category="测试", monthly_sales=100, price=10,
            rating=4, review_count=10, competition=10, gross_margin=0.3,
            seasonality=0, growth_rate=-0.5,
        )
        self.assertEqual(DimensionScorer().score_one(falling, 0, 1).trend, 0.0)

    def test_market_capacity_relative(self):
        self.assertEqual(self.scores["SKU-C03"].market_capacity, 100.0)
        self.assertEqual(self.scores["SKU-D04"].market_capacity, 0.0)

    def test_single_product_capacity_is_midpoint(self):
        only = sample_products()[:1]
        self.assertEqual(DimensionScorer().score_all(only)["SKU-A01"].market_capacity, 50.0)

    def test_weighted_total(self):
        dims = self.scores["SKU-B02"]
        self.assertGreater(dims.weighted_total(WeightConfig()), 70)
        self.assertLess(dims.weighted_total(WeightConfig()), 80)


class TestWeightConfig(unittest.TestCase):
    def test_normalized(self):
        weights = WeightConfig.from_dict({"market_capacity": 50, "profit": 50})
        normalized = weights.normalized()
        self.assertAlmostEqual(sum(normalized.values()), 1.0)
        self.assertAlmostEqual(normalized["market_capacity"], 0.5)
        self.assertAlmostEqual(normalized["competition"], 0.0)

    def test_reject_unknown_dimension(self):
        with self.assertRaises(ValueError):
            WeightConfig.from_dict({"unknown": 1.0})

    def test_reject_invalid_weights(self):
        with self.assertRaises(ValueError):
            WeightConfig.from_dict({"profit": -1}).normalized()
        with self.assertRaises(ValueError):
            WeightConfig.from_dict({
                "market_capacity": 0, "competition": 0, "profit": 0,
                "reputation": 0, "trend": 0,
            }).normalized()


class TestCrossAnalyzer(unittest.TestCase):
    def setUp(self):
        self.products = sample_products()
        self.scores = DimensionScorer().score_all(self.products)
        self.matrix = CrossAnalyzer().analyze(self.scores, self.products)

    def test_quadrant_assignments(self):
        self.assertIn("SKU-A01", self.matrix.star)
        self.assertIn("SKU-B02", self.matrix.star)
        self.assertEqual(self.matrix.red_ocean, ["SKU-C03"])
        self.assertEqual(self.matrix.potential, ["SKU-D04"])
        self.assertEqual(self.matrix.weak, ["SKU-E05"])

    def test_find_gaps(self):
        self.assertEqual(
            sorted(CrossAnalyzer.find_gaps(self.matrix)), ["SKU-A01", "SKU-B02"]
        )

    def test_demand_score_formula(self):
        dims = DimensionScores("T", 80, 50, 50, 50, 60)
        self.assertAlmostEqual(CrossAnalyzer.demand_score(dims), 74.0)

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            CrossAnalyzer(demand_threshold=120)

    def test_missing_score_raises(self):
        with self.assertRaises(KeyError):
            CrossAnalyzer().analyze({}, self.products)


class TestOpportunityRanker(unittest.TestCase):
    def setUp(self):
        self.products = sample_products()
        self.scores, self.matrix, self.ranked, _, _ = build_analysis(self.products)

    def test_ranking_order(self):
        self.assertEqual(self.ranked[0].sku, "SKU-B02")
        self.assertEqual([item.rank for item in self.ranked], [1, 2, 3, 4, 5])
        scores = [item.total_score for item in self.ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_reasons_and_risks(self):
        by_sku = {item.sku: item for item in self.ranked}
        self.assertIn("毛利空间充足", by_sku["SKU-B02"].reasons)
        self.assertIn("竞争激烈，推广成本高", by_sku["SKU-C03"].risks)
        self.assertIn("季节性强，需把握备货节奏", by_sku["SKU-E05"].risks)

    def test_custom_weights_change_rank(self):
        custom = WeightConfig.from_dict({"market_capacity": 100})
        _, _, custom_ranked, _, _ = build_analysis(self.products, custom)
        self.assertEqual(custom_ranked[0].sku, "SKU-C03")  # 容量最大者登顶


class TestMarketGapReport(unittest.TestCase):
    def setUp(self):
        self.products = sample_products()
        self.scores, self.matrix, self.ranked, self.report, self.weights = build_analysis(
            self.products
        )

    def test_render_contains_sections(self):
        text = self.report.render(
            self.products, self.scores, self.matrix, self.ranked, self.weights
        )
        for token in ["跨境电商选品机会报告", "维度权重", "四象限矩阵", "选品推荐", "SKU-B02"]:
            self.assertIn(token, text)

    def test_to_dict(self):
        data = self.report.to_dict(self.scores, self.matrix, self.ranked, self.weights)
        self.assertEqual(data["product_count"], 5)
        self.assertEqual(len(data["opportunities"]), 5)
        self.assertAlmostEqual(sum(data["weights"].values()), 1.0)
        self.assertIn("star", data["matrix"])


if __name__ == "__main__":
    unittest.main()
