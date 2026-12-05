# Architecture & pipeline

## 目标
把年鉴视为可追溯的版本化数据资产，逐步扩展为跨省市、全国的研究工具。第一阶段只交付下载模块；后续目录是接口边界，不代表功能已完成。

| Stage | Input | Output (relative to data/) | Status |
|---|---|---|---|
| Download | 官方入口、年度 | region/edition/raw + manifest/catalog | Shanghai implemented |
| Extract | raw + catalog | region/edition/tables | planned |
| Normalize | extracted tables | region/edition/normalized | planned |
| Quality | normalized + source notes | edition/quality | planned |
| Analyze | validated normalized tables | region/studies/study_id/analysis | planned |
| Visualize | analysis results | study_id/charts | planned |
| Report | figures + results + provenance | study_id/reports | planned |

## Adapter contract
新增地区时实现 download/base.py 中 DownloaderFactory / EditionDownloader，注册到 download/registry.py，提供官方入口、允许的 URL 范围、文件格式解析及下载状态语义；用本地 fixture 做集成测试。每个 adapter 必须写到 output/<edition>/，并产生 summary.json、manifest.csv 等证据文件；不要假定所有网站与上海结构相同。北京、江西、全国仅预留，不填入未经核实的链接。

## Statistical contract (planned)
事实表至少包含 region_code, edition_year, data_year, table_id, indicator_id, indicator_name, value, unit, dimensions, statistical_scope, price_basis, revision_status, source_url, source_sha256, source_locator。保留原始字符串与缺失原因；不把空值、破折号或未披露强行转为零；不得混用现价、不变价、不同口径或修订前后序列。跨版本同一指标按明确策略选取，保留历史版本。

## 上海首批研究
1. 2021—2026 年鉴目录与表格数量变迁、指标新增和缺失。
2. 人口、就业、工资、GDP、产业结构、财政、投资和房地产的长序列。
3. 居民收支、教育、医疗、养老、研发及16区比较。
4. 跨版重叠年份的统计修订、单位与口径变化审计。
每个研究产物需记录输入文件哈希、使用的版本、参数、生成日期、统计方法和局限。

## Quality gates
下载阶段非零退出不能视为完整完成；检查每年 summary.json、failures.csv、catalog.csv。LINKED_CRAWL_OK 仅代表链接覆盖启发式检查通过，不是服务器全量证明。后续阶段必须显式标记缺失及不可比数据，并保留追溯至原始表格的路径。
