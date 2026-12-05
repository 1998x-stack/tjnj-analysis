# TJNJ Analysis · 中国统计年鉴研究工程

从官方统计年鉴构建可复现、可溯源的城市与区域统计研究流水线。首个实现是上海统计年鉴下载器，后续逐步支持北京、江西、全国年鉴及跨地区研究。

## Quick start

Python 3.10+，在仓库根目录运行：

```bash
git clone https://github.com/1998x-stack/tjnj-analysis.git
cd tjnj-analysis
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
tjnj regions
tjnj download --region shanghai --years 2025 --limit 30 --no-archive
tjnj download --region shanghai --years 2026 2025 2024 2023 2022 2021
```

也可运行 `python -m tjnj download`，默认尝试上海 2026—2021 年鉴。下载保存到 `data/shanghai/<edition>/raw/`，状态文件位于同一年度目录。2026 版是否发布仍需本地核验；不可访问年份会记录 ENTRY_UNAVAILABLE，程序继续其他年份，最终退出码 2 表示存在不完整年份。需要只下载已确认的版本，可用 `--years 2025 2024 2023 2022 2021`。

## 下载与恢复

- 原始下载器支持递归 HTML、框架页面、d1 参数、CSS/JS、可发现的表格与光盘镜像。
- 再次执行相同命令可复用已校验的文件；`--refresh` 重新获取；`--no-archive` 跳过大镜像；`--limit` 用于测试。
- 网络不稳定：`tjnj download --years 2025 --delay 1 --timeout 90 --retries 5`。
- 下载完查看 `data/shanghai/summary.json` 及每年度 manifest.csv、catalog.csv、failures.csv。下载器的覆盖判断属于启发式，不保证未链接资源已收齐。
- `--data-dir data` 可指定数据根目录；默认数据目录不进入 Git。不要同时启动多个进程写同一地区同一年份。

官方来源：[上海市统计局年鉴](https://tjj.sh.gov.cn/tjnj/index.html)，[2025版](https://tjj.sh.gov.cn/tjnj/tjnj2025.htm)。年鉴版次不等于数据所属年份。

## Project layout

```text
tjnj-analysis/
├── data/                         # 所有数据与研究输出 (gitignored)
│   └── README.md
├── src/tjnj/
│   ├── cli.py                    # 统一命令行
│   ├── download/                 # 地区适配器、协议、注册表
│   │   ├── base.py
│   │   ├── registry.py
│   │   └── shanghai.py           # 原版下载器
│   ├── extract/                  # 表格提取（预留）
│   ├── normalize/                # 标准化（预留）
│   ├── quality/                  # 质量与口径检查（预留）
│   ├── analysis/                 # 统计分析（预留）
│   ├── visualization/            # 图表（预留）
│   ├── reporting/                # 报告（预留）
│   └── pipeline/                 # 流程编排（预留）
├── tests/
├── docs/
├── AGENTS.md
├── pyproject.toml
└── requirements.txt
```

## Roadmap

| Phase | Deliverable | Status |
|---|---|---|
| 1 | 上海年鉴下载、文件校验、目录归档 | implemented |
| 2 | HTML/Excel/PDF → 结构化表格 | planned |
| 3 | 统一指标、年份、单位与修订记录 | planned |
| 4 | 上海历年指标、目录及产业人口趋势 | planned |
| 5 | 图表、洞见和可追溯报告 | planned |
| 6 | 北京、江西、全国及跨地区比较 | planned |

详见 [架构与研究路线](docs/architecture.md) 和 [数据目录协议](data/README.md)。历史独立下载器说明保留于 [V1 文档](docs/shanghai-downloader-v1.md)，其中独立脚本命令仅供参考，本项目请使用 tjnj CLI。

## Tests

```bash
python -m unittest discover -s tests -v
```

本地模拟 HTTP 测试，不访问统计局。真实官网完整下载仍需用户本地验证。

## 下载进度与慢请求排查

下载器逐文件记录 URL、HTTP 状态、缓存命中、重试及队列长度；传输中每约 5 秒（收到数据块时）记录已下载字节和平均速度。普通资源优先，光盘镜像延后至当前年度网页队列结束。仍使用串行限速请求，网络等待期间由 timeout 控制。

建议优先下载分析所需的统计表：

```bash
tjnj download --region shanghai --years 2025 2024 2023 2022 2021 --no-archive --timeout 15 --retries 1
```

之后再去掉 --no-archive 补齐镜像；已完成文件自动校验复用。若日志停在 GET attempt，请查看 URL，检查网络或等待超时重试。Ctrl+C 后重跑即可续传已完成文件（单个未完成文件重新下载）。
