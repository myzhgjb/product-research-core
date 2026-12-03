"""CLI 演示入口：一条命令跑通「灌数据 → 打分 → 交叉分析 → 出报告」。

用法：
  python -m src.cli demo   # 完整演示（默认）
  python -m src.cli json    # 输出结构化 JSON，便于对接其他系统
"""

from __future__ import annotations

import json
import sys

from .analyzer import CrossAnalyzer, MarketGapReport, OpportunityRanker
from .data import ProductData, WeightConfig
from .scoring import DimensionScorer


def sample_products() -> list[ProductData]:
    """五款模拟商品，刻意覆盖四个象限，便于演示交叉分析。"""
    return [
        ProductData(
            sku="SKU-A01", title="便携折叠蓝牙键盘", category="3C配件",
            monthly_sales=12000, price=39.9, rating=4.6, review_count=1800,
            competition=35.0, gross_margin=0.42, seasonality=0.20, growth_rate=0.18,
        ),
        ProductData(
            sku="SKU-B02", title="硅胶厨房铲具套装", category="家居厨房",
            monthly_sales=20000, price=24.9, rating=4.4, review_count=950,
            competition=38.0, gross_margin=0.48, seasonality=0.15, growth_rate=0.12,
        ),
        ProductData(
            sku="SKU-C03", title="无线降噪耳机 Pro", category="3C音频",
            monthly_sales=25000, price=89.9, rating=4.3, review_count=5200,
            competition=88.0, gross_margin=0.22, seasonality=0.30, growth_rate=0.05,
        ),
        ProductData(
            sku="SKU-D04", title="宠物慢食碗", category="宠物用品",
            monthly_sales=2600, price=18.9, rating=4.5, review_count=420,
            competition=30.0, gross_margin=0.52, seasonality=0.25, growth_rate=0.08,
        ),
        ProductData(
            sku="SKU-E05", title="节日装饰灯串", category="节庆用品",
            monthly_sales=3200, price=15.9, rating=3.9, review_count=180,
            competition=82.0, gross_margin=0.18, seasonality=0.92, growth_rate=-0.12,
        ),
    ]


def build_analysis(products: list[ProductData], weights: WeightConfig | None = None):
    """复用同一条分析流水线：打分 → 交叉矩阵 → 排序 → 报告。"""
    weights = weights or WeightConfig()
    scores = DimensionScorer().score_all(products)
    matrix = CrossAnalyzer().analyze(scores, products)
    ranked = OpportunityRanker(weights).rank(scores, products, matrix)
    report = MarketGapReport()
    return scores, matrix, ranked, report, weights


def demo() -> None:
    print("=" * 66)
    print("product-research-core · 跨境电商选品多维分析演示")
    print("=" * 66)

    products = sample_products()

    print("\n[1] 灌入模拟商品数据（5 款，覆盖四个象限）")
    print("  SKU        品类       月销量   售价    评分  评论数  竞争度  毛利率")
    for p in products:
        print(
            f"  {p.sku:<10} {p.category:<9} {p.monthly_sales:>6}  "
            f"${p.price:>5.1f}  {p.rating:>3.1f}  {p.review_count:>5}  "
            f"{p.competition:>5.1f}  {p.gross_margin:>5.0%}"
        )

    scores, matrix, ranked, report, weights = build_analysis(products)

    print("\n[2] 多维标准化打分（市场容量 / 竞争强度 / 利润空间 / 口碑 / 趋势）")
    print("  SKU        容量  竞争  利润  口碑  趋势  综合")
    for p in products:
        dims = scores[p.sku]
        v = dims.as_dict()
        print(
            f"  {p.sku:<10} {v['market_capacity']:5.1f} {v['competition']:5.1f} "
            f"{v['profit']:5.1f} {v['reputation']:5.1f} {v['trend']:5.1f} "
            f"{dims.weighted_total(weights):6.1f}"
        )

    print("\n[3] 交叉分析：需求-竞争矩阵")
    for quadrant in matrix.quadrants():
        print(f"  {quadrant.name:<6} {quadrant.meaning:<22} {', '.join(quadrant.skus) or '-'}")
    print(f"  市场空位（高需求低竞争）: {', '.join(CrossAnalyzer.find_gaps(matrix)) or '-'}")

    print("\n[4] 机会排序与推荐理由")
    for item in ranked[:3]:
        print(
            f"  {item.rank}. {item.sku} 综合 {item.total_score:5.1f} "
            f"[{item.quadrant}] {'; '.join(item.reasons)}"
        )

    print("\n[5] 完整选品报告")
    print(report.render(products, scores, matrix, ranked, weights))


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    elif cmd == "json":
        products = sample_products()
        scores, matrix, ranked, report, weights = build_analysis(products)
        print(json.dumps(report.to_dict(scores, matrix, ranked, weights), ensure_ascii=False, indent=2))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
