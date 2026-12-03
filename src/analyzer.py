"""交叉分析、机会排序与四象限报告。

选品分析的产出不是一堆分数，而是「哪些品值得做、为什么」。
本模块把打分结果转成 2×2 需求-竞争矩阵，再输出带理由的推荐清单。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .data import (
    DIMENSION_LABELS,
    DimensionScores,
    ProductData,
    WeightConfig,
)


@dataclass
class Quadrant:
    """一个象限的说明与成员。"""

    name: str
    meaning: str
    skus: list[str] = field(default_factory=list)


@dataclass
class GapMatrix:
    """需求 × 竞争 的 2×2 矩阵，用于定位市场空位。"""

    star: list[str] = field(default_factory=list)       # 高需求 + 低竞争
    red_ocean: list[str] = field(default_factory=list)  # 高需求 + 高竞争
    potential: list[str] = field(default_factory=list)  # 低需求 + 低竞争
    weak: list[str] = field(default_factory=list)       # 低需求 + 高竞争
    demand_threshold: float = 60.0
    competition_threshold: float = 60.0

    def quadrants(self) -> list[Quadrant]:
        """按展示顺序返回四个象限。"""
        return [
            Quadrant("明星品", "高需求·低竞争，优先试销", self.star),
            Quadrant("红海品", "高需求·高竞争，需差异化", self.red_ocean),
            Quadrant("潜力品", "低需求·低竞争，可低成本培育", self.potential),
            Quadrant("鸡肋品", "低需求·高竞争，建议放弃", self.weak),
        ]

    def as_dict(self) -> dict[str, list[str]]:
        return {
            "star": list(self.star),
            "red_ocean": list(self.red_ocean),
            "potential": list(self.potential),
            "weak": list(self.weak),
        }


class CrossAnalyzer:
    """把五维得分投影到「需求—竞争」平面，寻找市场空位。"""

    def __init__(
        self, demand_threshold: float = 60.0, competition_threshold: float = 60.0
    ):
        if not 0 <= demand_threshold <= 100 or not 0 <= competition_threshold <= 100:
            raise ValueError("阈值必须在 0~100 之间")
        self.demand_threshold = demand_threshold
        self.competition_threshold = competition_threshold

    @staticmethod
    def demand_score(scores: DimensionScores) -> float:
        """需求热度 = 70% 市场容量 + 30% 增长趋势。"""
        return round(scores.market_capacity * 0.7 + scores.trend * 0.3, 2)

    def analyze(
        self, scores: dict[str, DimensionScores], products: list[ProductData]
    ) -> GapMatrix:
        """逐商品判定象限；注意 competition 维度得分越高代表竞争越小。"""
        matrix = GapMatrix(
            demand_threshold=self.demand_threshold,
            competition_threshold=self.competition_threshold,
        )
        for product in products:
            if product.sku not in scores:
                raise KeyError(f"缺少 {product.sku} 的维度得分")
            dims = scores[product.sku]
            high_demand = self.demand_score(dims) >= self.demand_threshold
            low_competition = dims.competition >= self.competition_threshold
            if high_demand and low_competition:
                matrix.star.append(product.sku)
            elif high_demand:
                matrix.red_ocean.append(product.sku)
            elif low_competition:
                matrix.potential.append(product.sku)
            else:
                matrix.weak.append(product.sku)
        return matrix

    @staticmethod
    def find_gaps(matrix: GapMatrix) -> list[str]:
        """市场空位即「高需求低竞争」的明星品集合。"""
        return list(matrix.star)


@dataclass
class Opportunity:
    """一个带推荐理由与风险提示的选品机会。"""

    rank: int
    sku: str
    title: str
    total_score: float
    quadrant: str
    reasons: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "sku": self.sku,
            "title": self.title,
            "total_score": self.total_score,
            "quadrant": self.quadrant,
            "reasons": list(self.reasons),
            "risks": list(self.risks),
        }


class OpportunityRanker:
    """按加权综合分排序，并为每个商品生成可解释的推荐理由。"""

    def __init__(self, weights: WeightConfig | None = None):
        self.weights = weights or WeightConfig()

    def rank(
        self,
        scores: dict[str, DimensionScores],
        products: list[ProductData],
        matrix: GapMatrix,
    ) -> list[Opportunity]:
        """返回按综合得分降序排列的机会列表。"""
        quadrant_of = {
            sku: q.name for q in matrix.quadrants() for sku in q.skus
        }
        ranked: list[Opportunity] = []
        for product in products:
            dims = scores[product.sku]
            ranked.append(
                Opportunity(
                    rank=0,
                    sku=product.sku,
                    title=product.title,
                    total_score=dims.weighted_total(self.weights),
                    quadrant=quadrant_of.get(product.sku, "未分类"),
                    reasons=self._reasons(dims),
                    risks=self._risks(product, dims),
                )
            )
        ranked.sort(key=lambda o: (-o.total_score, o.sku))
        for index, item in enumerate(ranked, start=1):
            item.rank = index
        return ranked

    @staticmethod
    def _reasons(dims: DimensionScores) -> list[str]:
        """把高分维度翻译成人话，作为推荐理由。"""
        rules = [
            ("market_capacity", 70, "市场容量大，需求基数足"),
            ("competition", 75, "竞争度低，进入门槛友好"),
            ("profit", 70, "毛利空间充足"),
            ("reputation", 75, "用户口碑扎实"),
            ("trend", 70, "近期增长势头明显"),
        ]
        values = dims.as_dict()
        reasons = [text for name, threshold, text in rules if values[name] >= threshold]
        return reasons or ["各维度表现均衡，无明显亮点"]

    @staticmethod
    def _risks(product: ProductData, dims: DimensionScores) -> list[str]:
        """把低分维度和季节性翻译成风险提示。"""
        values = dims.as_dict()
        rules = [
            ("market_capacity", 40, "市场容量偏小"),
            ("competition", 35, "竞争激烈，推广成本高"),
            ("profit", 40, "毛利偏薄"),
            ("reputation", 50, "口碑基础弱"),
            ("trend", 35, "增长乏力或下滑"),
        ]
        risks = [text for name, threshold, text in rules if values[name] < threshold]
        if product.seasonality >= 0.7:
            risks.append("季节性强，需把握备货节奏")
        return risks or ["暂无明显风险"]


class MarketGapReport:
    """把打分、矩阵、排序结果汇总成一份可读的选品报告。"""

    def __init__(self, title: str = "跨境电商选品机会报告"):
        self.title = title

    def to_dict(
        self,
        scores: dict[str, DimensionScores],
        matrix: GapMatrix,
        ranked: list[Opportunity],
        weights: WeightConfig,
    ) -> dict:
        return {
            "title": self.title,
            "product_count": len(scores),
            "weights": weights.normalized(),
            "scores": {sku: dims.as_dict() for sku, dims in scores.items()},
            "matrix": matrix.as_dict(),
            "opportunities": [item.to_dict() for item in ranked],
        }

    def render(
        self,
        products: list[ProductData],
        scores: dict[str, DimensionScores],
        matrix: GapMatrix,
        ranked: list[Opportunity],
        weights: WeightConfig,
    ) -> str:
        """渲染成人可直接阅读的文本报告（每行控制在 110 字符内）。"""
        lines: list[str] = []
        lines.append("=" * 66)
        lines.append(f"  {self.title}  |  样本 {len(products)} 款  |  五维加权模型")
        lines.append("=" * 66)

        w = weights.normalized()
        lines.append("")
        lines.append("[维度权重] " + " | ".join(
            f"{DIMENSION_LABELS[name]} {w[name]:.0%}" for name in w
        ))

        lines.append("")
        lines.append("[五维得分]  SKU        容量  竞争  利润  口碑  趋势  综合")
        for product in products:
            dims = scores[product.sku]
            v = dims.as_dict()
            total = dims.weighted_total(weights)
            lines.append(
                f"  {product.sku:<10} {v['market_capacity']:5.1f} "
                f"{v['competition']:5.1f} {v['profit']:5.1f} "
                f"{v['reputation']:5.1f} {v['trend']:5.1f} {total:6.1f}"
            )

        lines.append("")
        lines.append(
            f"[四象限矩阵] 需求阈值 {matrix.demand_threshold:.0f} / "
            f"低竞争阈值 {matrix.competition_threshold:.0f}"
        )
        lines.append("  +------------------------------------------+------------------------------------------+")
        for top, bottom in [
            (matrix.quadrants()[0], matrix.quadrants()[1]),
            (matrix.quadrants()[2], matrix.quadrants()[3]),
        ]:
            left = ", ".join(top.skus) or "-"
            right = ", ".join(bottom.skus) or "-"
            lines.append(
                f"  | {top.name}({top.meaning.split('，')[0]}): {left[:16]:<16}| "
                f"{bottom.name}({bottom.meaning.split('，')[0]}): {right[:16]:<16}|"
            )
            lines.append("  +------------------------------------------+------------------------------------------+")

        lines.append("")
        lines.append("[选品推荐]")
        for item in ranked:
            lines.append(
                f"  {item.rank}. [{item.sku}] {item.title[:20]:<20} "
                f"综合 {item.total_score:5.1f}  {item.quadrant}"
            )
            lines.append(f"     理由: {'; '.join(item.reasons)}")
            lines.append(f"     风险: {'; '.join(item.risks)}")

        best = ranked[0] if ranked else None
        if best:
            lines.append("")
            lines.append(
                f"[结论] 优先试销 {best.sku}（{best.quadrant}，"
                f"综合 {best.total_score:.1f} 分）。"
            )
        lines.append("=" * 66)
        return "\n".join(lines)
