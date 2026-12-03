"""数据模型层：商品数据、维度得分、可配置权重。

借鉴 Sorftime / 亚马逊选品 Skill 的建模思路：把「选品」拆成五件可量化的事——
市场容量、竞争强度、利润空间、口碑、趋势。所有原始指标先落到 ProductData，
再由 DimensionScorer 标准化成 0~100 的维度分，最后交给加权排序。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

# 五个标准维度，顺序即报告展示顺序
DIMENSIONS = ("market_capacity", "competition", "profit", "reputation", "trend")

DIMENSION_LABELS = {
    "market_capacity": "市场容量",
    "competition": "竞争强度",
    "profit": "利润空间",
    "reputation": "口碑评价",
    "trend": "增长趋势",
}


@dataclass
class ProductData:
    """一个候选商品的原始数据（模拟亚马逊/独立站选品数据）。"""

    sku: str
    title: str
    category: str
    monthly_sales: int          # 月销量（件）
    price: float                # 售价（美元）
    rating: float               # 评分 0~5
    review_count: int           # 评论数（口碑可信度的代理变量）
    competition: float          # 竞争度 0~100，越大越红海
    gross_margin: float         # 毛利率 0~1
    seasonality: float          # 季节性 0~1，越大越依赖旺季
    growth_rate: float = 0.0    # 近 30 天销量环比增长率，如 0.15 表示 +15%

    def __post_init__(self) -> None:
        """在构造时校验原始指标，避免脏数据进入打分链路。"""
        if not self.sku or not self.title:
            raise ValueError("SKU 和标题不能为空")
        if self.monthly_sales < 0 or self.price <= 0:
            raise ValueError("月销量需非负，售价必须为正")
        if not 0.0 <= self.rating <= 5.0:
            raise ValueError("评分必须在 0~5 之间")
        if self.review_count < 0:
            raise ValueError("评论数不能为负")
        if not 0.0 <= self.competition <= 100.0:
            raise ValueError("竞争度必须在 0~100 之间")
        if not 0.0 <= self.gross_margin <= 1.0:
            raise ValueError("毛利率必须在 0~1 之间")
        if not 0.0 <= self.seasonality <= 1.0:
            raise ValueError("季节性必须在 0~1 之间")

    @property
    def monthly_revenue(self) -> float:
        """月销售额 = 月销量 × 售价，是市场容量的原始度量。"""
        return self.monthly_sales * self.price


@dataclass
class DimensionScores:
    """一个商品在五个维度上的标准化得分（0~100，越高越好）。"""

    sku: str
    market_capacity: float
    competition: float
    profit: float
    reputation: float
    trend: float

    def as_dict(self) -> dict[str, float]:
        """返回维度名 -> 得分，便于报告与测试断言。"""
        return {name: getattr(self, name) for name in DIMENSIONS}

    def weighted_total(self, weights: "WeightConfig") -> float:
        """按权重计算综合得分（0~100）。"""
        normalized = weights.normalized()
        return round(
            sum(getattr(self, name) * normalized[name] for name in DIMENSIONS), 2
        )


@dataclass
class WeightConfig:
    """五个维度的权重，可按需配置；不要求和为 1，内部自动归一化。"""

    market_capacity: float = 0.25
    competition: float = 0.20
    profit: float = 0.25
    reputation: float = 0.15
    trend: float = 0.15

    def as_dict(self) -> dict[str, float]:
        return {name: getattr(self, name) for name in DIMENSIONS}

    def normalized(self) -> dict[str, float]:
        """归一化权重，确保总和为 1.0；全零或负值视为非法配置。"""
        raw = self.as_dict()
        if any(v < 0 for v in raw.values()):
            raise ValueError("权重不能为负数")
        total = sum(raw.values())
        if total <= 0:
            raise ValueError("权重总和必须大于 0")
        return {k: v / total for k, v in raw.items()}

    @classmethod
    def from_dict(cls, data: dict[str, float]) -> "WeightConfig":
        """从字典构造权重：未出现的维度视为 0，未知维度键直接拒绝。

        例如 from_dict({"market_capacity": 50, "profit": 50}) 表示只关心这两个维度，
        各占一半权重；不会偷偷带上默认配置的其他维度。
        """
        unknown = set(data) - set(DIMENSIONS)
        if unknown:
            raise ValueError(f"未知维度: {', '.join(sorted(unknown))}")
        zeroed = {name: 0.0 for name in DIMENSIONS}
        zeroed.update(data)
        return cls(**zeroed)

    def to_dict(self) -> dict[str, float]:
        return asdict(self)
