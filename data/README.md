# 数据目录

所有原始数据、派生数据和研究产物都放在本目录，默认不进入 Git。

- <region>/<edition>/raw/：原始网页、表格、资源、镜像，保留官网路径。
- <region>/<edition>/state.sqlite3、manifest.csv、catalog.csv、failures.csv、excluded_links.csv、summary.json：下载状态及证据清单。
- <region>/<edition>/tables/：待实现的原始表格提取结果。
- <region>/<edition>/normalized/：待实现的标准化长表。
- <region>/studies/<study_id>/：跨年度统计、图表、报告、运行记录。
- cross_region/studies/<study_id>/：跨地区研究。

edition 指出版版本，而非数据所属年份。当前只有 shanghai 适配器。原始数据不应被分析程序覆盖；不要提交大型镜像或完整数据到 Git。
