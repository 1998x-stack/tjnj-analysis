# Shanghai Statistical Yearbook Downloader

上海统计年鉴批量归档程序（Python 3.10+）。默认尝试 2026、2025、2024、2023、2022、2021 六个版本。下载对象是公开网页目录所链接的文件及其依赖，而非网站服务器的完整磁盘目录。只访问上海市统计局同源公开资源，默认串行请求并间隔 0.5 秒。

## 安装与运行

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python download_yearbooks.py --years 2025 --limit 30 --no-archive
python download_yearbooks.py --output ./shanghai_yearbooks
```

Windows PowerShell 的虚拟环境激活命令：`.venv\Scripts\Activate.ps1`。

```bash
# 仅下载 2021–2025
python download_yearbooks.py --years 2025 2024 2023 2022 2021
# 跳过大体积光盘镜像
python download_yearbooks.py --no-archive
# 重新获取已下载文件，以反映官网数据修订
python download_yearbooks.py --years 2025 --refresh
# 更慢的请求频率及更长超时
python download_yearbooks.py --delay 1 --timeout 90 --retries 4
# 本地自动化测试
python -m unittest -v
```

## 输出目录

```text
shanghai_yearbooks/
  summary.json
  2025/
    raw/
      tjnj/
        tjnj2025.htm
        nj25.htm
        2025tjnj/
          C0105.htm
          C01/
            C0105B.htm
          ...
      image/tjnj/...
    state.sqlite3
    manifest.csv
    catalog.csv
    failures.csv
    excluded_links.csv
    summary.json
  2024/...
```

`raw/` 保留服务器路径和原始响应字节，不覆盖其他年鉴年份。同名但查询字符串不同的资源使用哈希后缀；特殊导航页 `d1` 参数单独解析。HTML 的绝对链接和动态 JavaScript 未全部重写，因此归档不是保证完全离线可交互的网站镜像。对数据研究而言，建议优先使用 catalog.csv 的 data_url 和 manifest.csv 的本地 path 对应查找原始文件。

- `manifest.csv`：每个请求 URL、本地路径、HTTP 结果、字节数、SHA-256、内容类型、最终 URL、错误、更新时间。
- `catalog.csv`：年鉴目录中的统计表名、入口、发现的数据页及启发式覆盖状态（`html_table_found`、`data_file_found`、`unresolved`）。覆盖状态不能代替人工核对表名、表头与数据内容。
- `failures.csv`：本轮必要资源下载失败；可选 A/B 探测失败保留在 manifest.csv 中。`excluded_links.csv` 记录超出允许范围的链接。
- `state.sqlite3`：成功文件的哈希与状态，每个文件结束后立即写入；重跑时核验并跳过成功文件，损坏文件重新下载。单个中断文件重新开始，不承诺 HTTP Range 字节级续传。
- `summary.json`：每年及汇总状态；`LINKED_CRAWL_OK` 指本轮已发现且需要下载的资源成功、目录表覆盖检查通过；`PARTIAL` 指未覆盖、失败或使用了限制；`ENTRY_UNAVAILABLE` 指年度入口无法取得。退出码 0 表示所有所选年份均为 LINKED_CRAWL_OK，2 表示存在未完成年份。

## 官方站点结构与限制

2025 目录：https://tjj.sh.gov.cn/tjnj/tjnj2025.htm

已核验的导航示例：`nj25.htm?d1=2025tjnj/C0105.htm`，真实数据页 `https://tjj.sh.gov.cn/tjnj/2025tjnj/C01/C0105B.htm`。程序解析 HTML 链接、frame、iframe、对象、图像、脚本、CSS url、静态 JS 字符串及 d1 参数，并在根级统计表壳页没有真实表格时尝试常见 A/B 数据页。该惯例不是所有年份、所有表的保证；JS 运行时动态生成且未能静态识别的地址可能遗漏。镜像压缩包仅在发现可访问的官方文件链接时下载，保留原件，不自动解包。未链接的文件无法枚举。程序不绕过登录、访问限制或验证码。

截至本次核验（2026-12-05），官网索引列出 2021–2025，2026 入口尚未确认可用。当前生成环境无法解析官网 DNS，未实际完成全站下载；提供的自动化测试用本地 HTTP 模拟站点覆盖目录参数、数据页探测、静态依赖、文件校验、重复运行、损坏恢复、缺失年份及跳过归档。正式下载后请检查每年 summary.json、catalog.csv 和 failures.csv。
