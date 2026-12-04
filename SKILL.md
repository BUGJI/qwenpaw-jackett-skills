---
description: 'Use this skill when the user wants to search torrents via Jackett: search
  by keyword/category/imdb across all configured trackers, list configured indexers,
  view categories, or get magnet links to hand off to qBittorrent. 用户需要搜索种子（关键词/分类/IMDb 聚合搜索、列出索引器、查看分类、拿磁力链接丢给 qBittorrent）时使用。'
name: jackett
---

# jackett — Jackett 种子聚合搜索

通过 Jackett 的 Web API（`/api/v2.0/...`）聚合搜索所有已配置的 BT 索引器：按关键词/分类/IMDb 搜索，列出索引器，查看分类，输出磁力/下载链接供 qBittorrent 添加。核心脚本 `scripts/jackett.py`，仅用 Python 标准库（urllib + xml），无第三方依赖。

## 前提

- 配置与敏感信息在 skill 目录下的 **`.env`**（被 .gitignore 忽略，勿提交），脚本自动读取，**不要**在命令行传 API key：
  ```
  JACKETT_URL=http://127.0.0.1:9117
  JACKETT_API_KEY=<Jackett WebUI 右上角「API」页的密钥>
  JACKETT_TIMEOUT=90
  ```
  首次使用可复制 `.env.example` 为 `.env` 填写。
- Jackett 服务需在运行，且 WebUI 端口与 `.env` 一致。

## 执行方式

所有操作通过 `execute_shell_command` 调用：

```bash
python3 <skill_dir>/scripts/jackett.py <子命令> [参数]
```

`<skill_dir>` 是当前 skill 目录的绝对路径（系统提示里可见）。

## 命令参考

### 搜索

| 命令 | 说明 | 示例 |
| --- | --- | --- |
| `search <关键词>` | 聚合搜索全部已配置索引器（默认按做种数降序，输出前 20 条） | `jackett.py search "沙丘"` |
| `search <关键词> --indexer <id>` | 只搜指定索引器（id 用 `indexers` 命令查） | `jackett.py search dune --indexer yts` |
| `search <关键词> --category <id>` | 按 Newznab 分类过滤，逗号分隔多个；常用：`2000` 电影 / `5000` TV / `5060` 动漫 / `5070` 纪录片 / `7000` 书 / `4000` 软件 / `4020` 游戏 | `jackett.py search "进击的巨人" --category 5000,5060` |
| `search <关键词> --imdb <ttid>` | 按 IMDb ID 搜索 | `jackett.py search "" --imdb tt1160419` |
| `search <关键词> --limit N` | 最多输出 N 条 | `jackett.py search dune --limit 5` |
| `search <关键词> --min-seeders N` | 只保留做种数 ≥ N 的结果 | `jackett.py search dune --min-seeders 10` |
| `search <关键词> --sort <字段>` | 排序：`seeders`(默认)/`size`/`date`/`grabs`，加 `--reverse` 倒序 | `jackett.py search dune --sort size --reverse` |
| `search <关键词> --magnet` | 每条结果同时输出磁力链接 | `jackett.py search dune --magnet` |
| `search <关键词> --json` | 输出完整原始 JSON（含 Link/Guid/InfoHash 等全部字段） | `jackett.py search dune --json` |
| `search <关键词> --timeout N` | 覆盖请求超时（秒）；all 索引器搜索多站点可能较慢 | `jackett.py search dune --timeout 120` |

### 查询

| 命令 | 说明 | 示例 |
| --- | --- | --- |
| `indexers` | 列出**已配置**的索引器（id/名称/语言/类型/分类） | `jackett.py indexers` |
| `indexers --all` | 同时显示未配置的索引器 | `jackett.py indexers --all` |
| `categories` | 列出常用分类 ID | `jackett.py categories` |

## 与 qBittorrent 联动

搜索结果里 `--json` 模式输出的 `Link` 字段是 Jackett 的下载链接（`http://<jackett>/dl/...`），可直接交给 qbittorrent skill 添加：

```bash
# 1. 搜索并取第一条的 Link
python3 <jackett_dir>/scripts/jackett.py search "dune 2021" --json | ...提取 Link...
# 2. 交给 qBittorrent 下载
python3 <qbittorrent_dir>/scripts/qbt.py add --urls "<上面拿到的 Link>" --category 影视
```

`--magnet` 输出的磁力链接也可直接 `qbt.py add --urls "<magnet:...>"`。

## 已知坑（实测）

- **鉴权错误是 HTTP 200 + XML `<error>`，不是 4xx**：Jackett 对错误 API key 的 `t=indexers` 请求返回
  `<?xml ...?><error code="100" description="Invalid API Key" />`，状态码照样 200。
  早期版本没检查这个体，脚本会把错误当成“空结果”——打印「没有索引器」/「无结果」并退出码 0，
  看起来像 Jackett 真的没配索引器。现在 `http_get` 会统一拦截 `<error>` 并以退出码 1 报错，
  错误信息里带修复提示。**以后看到空列表，先确认不是这个坑复发。**
- **torznab 端点返回 XML**：`indexers`/`caps` 用内置 XML 解析；`search` 走 JSON 端点，正常。
- **all 搜索偶尔超时**：聚合几十个 tracker 时单个站点无响应会拖慢整体，遇超时先重试一次，或用 `--timeout` 调大。
- **Size 可能异常**：个别 tracker（如 HDRTorrent）返回的 Size 字段是坏数据（显示成千万 TB），属数据源问题，以 Seeders 为准。
- 有的索引器不返回磁力链接（`MagnetUri` 为空），但 `Link` 一定可用。
- 搜索关键词为空时部分索引器会报错或返回空，`--imdb` 单独搜索时关键词传空串即可。
- 写文件优先用宿主提供的写文件工具；若用 bash heredoc，某些宿主/终端会写出空文件，写完务必回读校验。

## 故障排查

- `.env 不存在` → 复制 `.env.example` 为 `.env` 并填写。
- `缺少 JACKETT_API_KEY` → WebUI 右上角「API」页复制密钥。
- `连接失败` → 检查 Jackett 是否运行、`JACKETT_URL` 端口是否正确。
- `HTTP 401/403` → API key 错误或已轮换，去 WebUI 重新复制。
- `响应不是合法 JSON` → 一般是 URL 被反代/网关拦截（如加了额外鉴权），检查 `JACKETT_URL` 是否直达 Jackett 而非经过反代。
