"""多维标准化打分：把原始商品指标换算成可比的 0~100 维度分。

设计要点：
- 市场容量用 log(1+月销售额) 做样本内 min-max，避免头部爆款把其他商品压成 0 分；
- 竞争度是「越小越好」的反向指标，直接取 100 - competition；
- 口碑同时考虑评分和评论数，评论少的高分商品要打折扣（可信度折减）；
- 趋势以 50 分为中轴，环比增长 +15% 约得 80 分，下跌则扣分。
"""

from __future__ import annotations

import math

from .data import DIMENSIONS, DimensionScores, ProductData


class DimensionScorer:
    """维度打分器：先算出样本基准，再给每个商品打分。"""

    def __init__(self, margin_target: float = 0.5, trend_scale: float = 200.0):
        """margin_target: 视为「满分」的毛利率；trend_scale: 增长率放大系数。"""
        if margin_target <= 0 or trend_scale <= 0:
            raise ValueError("margin_target 与 trend_scale 必须为正数")
        self.margin_target = margin_target
        self.trend_scale = trend_scale

    def score_all(self, products: list[ProductData]) -> dict[str, DimensionScores]:
        """对一批商品统一打分，返回 sku -> 维度得分。"""
        if not products:
            return {}
        logs = [math.log10(1.0 + p.monthly_revenue) for p in products]
        low, high = min(logs), max(logs)
        return {p.sku: self.score_one(p, low, high) for p in products}

    def score_one(
        self, product: ProductData, log_low: float, log_high: float
    ) -> DimensionScores:
        """给单个商品打分；log_low/log_high 是样本内 log 销售额的最小/最大值。"""
        return DimensionScores(
            sku=product.sku,
            market_capacity=self._market_capacity(product, log_low, log_high),
            competition=self._competition(product),
            profit=self._profit(product),
            reputation=self._reputation(product),
            trend=self._trend(product),
        )

    def _market_capacity(
        self, product: ProductData, log_low: float, log_high: float
    ) -> float:
        """市场容量：log 销售额在样本中的相对位置；单商品样本给中位 50 分。"""
        span = log_high - log_low
        if span < 1e-9:
            return 50.0
        value = (math.log10(1.0 + product.monthly_revenue) - log_low) / span
        return round(max(0.0, min(100.0, value * 100.0)), 2)

    def _competition(self, product: ProductData) -> float:
        """竞争强度得分：原始竞争度越低，得分越高（低竞争=机会）。"""
        return round(100.0 - product.competition, 2)

    def _profit(self, product: ProductData) -> float:
        """利润空间：毛利率相对目标毛利率的比例，超过目标记满分。"""
        return round(min(100.0, product.gross_margin / self.margin_target * 100.0), 2)

    @staticmethod
    def _reputation(product: ProductData) -> float:
        """口碑：70% 来自评分，30% 来自评论数可信度（log 刻度，1000 条为满分）。"""
        rating_score = product.rating / 5.0 * 100.0
        confidence = min(1.0, math.log10(1.0 + product.review_count) / 3.0)
        return round(rating_score * 0.7 + confidence * 100.0 * 0.3, 2)

    def _trend(self, product: ProductData) -> float:
        """增长趋势：50 分为持平，增长加分、下滑扣分，截断到 0~100。"""
        raw = 50.0 + product.growth_rate * self.trend_scale
        return round(max(0.0, min(100.0, raw)), 2)

    @staticmethod
    def describe(product: ProductData, scores: DimensionScores) -> str:
        """把单个商品的五维得分拼成一行摘要，供 CLI 与报告复用。"""
        parts = [f"{scores.as_dict()[name]:5.1f}" for name in DIMENSIONS]
        return f"{product.sku:<10} " + " ".join(parts)
