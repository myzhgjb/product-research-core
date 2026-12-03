# product-research-core — 跨境电商选品多维分析（核心功能精简实现）

> 用 Python 标准库复刻电商选品 Skill 的分析内核：**商品建模 / 多维标准化打分 / 需求-竞争交叉矩阵 / 带理由的机会排序**。零第三方依赖，开箱即跑。

本项目是「GitHub 简历贡献」电商系列的样板项目之一，思路借鉴 **Sorftime MCP Skill** 与亚马逊选品类 Skill 的常见工作流：先采集商品的销量、价格、评分、评论数、竞争度、毛利率、季节性，再按多个维度标准化打分，最后在「需求 × 竞争」平面上找市场空位。这里不追求复刻完整商业产品，而是把最值得展示的架构内核抽出来，做成一个人人能读懂、能运行、能改的完整实现。

## 一、它解决什么问题

| 选品痛点 | 本项目的解法 |
| --- | --- |
| 指标量纲不同，没法横向比较 | `DimensionScorer` 把五个维度统一标准化成 0~100 分 |
| 爆款样本把其他商品压成低分 | 市场容量用 `log(1+月销售额)` 做样本内 min-max |
| 只看销量容易踩红海 | `CrossAnalyzer` 输出需求-竞争四象限，定位市场空位 |
| 分数高但说不清为什么推荐 | `OpportunityRanker` 自动生成推荐理由与风险提示 |
| 不同人看重不同维度 | `WeightConfig` 可配置权重，改权重即可改变排序 |

## 二、核心架构

```
  原始商品数据 ProductData
  (销量/价格/评分/评论/竞争度/毛利率/季节性/增长率)
            │
            ▼
  DimensionScorer ── 五维标准化打分 (0~100)
  容量(log-minmax) / 竞争(反向) / 利润(目标比) / 口碑(评分×可信度) / 趋势(中轴50)
            │
      ┌─────┴──────┐
      ▼            ▼
 CrossAnalyzer   OpportunityRanker
 需求×竞争矩阵     加权综合分 + 推荐理由/风险
 (四象限/市场空位)        │
      └─────┬──────┘
            ▼
      MarketGapReport  →  文本报告 / JSON
```

关键设计：

- **改权重不改代码**：`WeightConfig.from_dict()` 支持只声明关心的维度（其余维度自动为 0），归一化后直接驱动排序。
- **口碑含可信度折减**：高评分但评论少的商品会被打折，避免「5 分 3 条评论」被误判为优质品。
- **交叉分析是真正的产品决策点**：`demand = 0.7×容量 + 0.3×趋势`，再与「竞争得分」比较，四个象限分别给出不同策略建议。
- **输出可解释**：每个推荐都附「理由」和「风险」，报告既能给人看，也能通过 `to_dict()` 接进其他系统。

## 三、目录结构

```
product-research/
├── src/
│   ├── __init__.py
│   ├── data.py       # ProductData / DimensionScores / WeightConfig
│   ├── scoring.py    # DimensionScorer 五维标准化打分
│   ├── analyzer.py   # CrossAnalyzer / OpportunityRanker / MarketGapReport
│   └── cli.py        # 命令行演示（含 5 款模拟商品）
├── tests/
│   ├── test_analysis.py    # 22 项单元测试
│   └── make_screenshots.py # 截图生成脚本
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

仅 Python 3.8+，无需 pip 安装任何包。生成截图时才需要 Pillow（可选）。

### 步骤 1：运行选品分析演示

```bash
cd product-research
python -m src.cli demo
```

实际输出见截图 `screenshots/01-cli-demo.png`：

![CLI 选品分析演示](screenshots/01-cli-demo.png)

演示依次验证五件事：

1. **灌入数据**：5 款模拟商品，刻意覆盖四个象限
2. **多维打分**：SKU-B02 得 76.3 分位居第一，SKU-E05 仅 28.3 分
3. **交叉分析**：明星品 `SKU-A01, SKU-B02`，红海品 `SKU-C03`，潜力品 `SKU-D04`，鸡肋品 `SKU-E05`
4. **机会排序**：Top1 `SKU-B02`，理由是「毛利空间充足 / 用户口碑扎实 / 近期增长势头明显」
5. **完整报告**：输出权重、五维得分表、四象限矩阵、逐品推荐与结论

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出见截图 `screenshots/02-unit-tests.png`：

![单元测试](screenshots/02-unit-tests.png)

22 项测试覆盖数据校验、五维打分公式、权重归一化、四象限判定、排序与理由生成、报告结构，全部通过。

### 步骤 3：导出结构化结果（可选）

```bash
python -m src.cli json
```

实测返回包含 `product_count`、`weights`、`scores`、`matrix`、`opportunities` 五段结构的 JSON，可直接接入前端或选品系统。

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
"C:/Users/mayuzhou/.workbuddy/binaries/python/envs/default/Scripts/python.exe" tests/make_screenshots.py
```

脚本用微软雅黑字体渲染真实命令输出，生成两张 PNG。

## 五、接真实选品数据

把 `src/cli.py` 里的 `sample_products()` 换成你的数据源即可，例如从 CSV 读取：

```python
import csv
from src.data import ProductData

with open("products.csv", encoding="utf-8") as f:
    products = [ProductData(**row) for row in csv.DictReader(f)]
```

> 真实场景的销量、竞争度、毛利率通常来自平台 API 或第三方选品工具；本项目只负责拿到数据后的分析链路。

## 六、和原版选品 Skill 的差距

这是教学向精简实现，刻意省略了：真实平台 API 对接、历史价格与评级的时序追踪、关键词/评论的文本挖掘、利润测算中的头程与关税明细、多站点本地化、可视化界面。保留的是最核心的设计思想——**多维标准化 + 交叉矩阵找空位 + 可解释推荐**。源码约 600 行，适合作为理解选品分析类项目的入口。

## 七、许可

MIT — 可自由使用、修改、商用。
