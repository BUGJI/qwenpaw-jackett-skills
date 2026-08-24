# qwenpaw-jackett-skills

QwenPaw agent 的 **Jackett 种子聚合搜索** skill。通过 Jackett Web API 聚合搜索所有已配置的 BT 索引器：按关键词/分类/IMDb 搜索，列出索引器/分类，输出磁力/下载链接（可直接交给 qBittorrent 下载）。

纯 Python 标准库（urllib + xml）实现，**零第三方依赖**，输出 JSON。

## 能力

- **搜索**：`search <关键词>`（支持 `--indexer` / `--category` / `--imdb` / `--limit` / `--min-seeders` / `--sort` / `--magnet` / `--json` / `--timeout`）
- **查询**：`indexers` / `categories`

## 安装

把仓库根目录复制到 QwenPaw 工作区的 `skills/` 下：

```bash
cp -r qwenpaw-jackett-skills /path/to/qwenpaw/workspaces/default/skills/jackett
```

QwenPaw 自动发现并注册（agent 配置里启用 jackett skill 即可）。

## 配置

```bash
cp .env.example .env && chmod 600 .env
```

编辑 `.env`（凭据已被 .gitignore 忽略，不会提交）：

```
JACKETT_URL=http://127.0.0.1:9117
JACKETT_API_KEY=<Jackett WebUI 右上角「API」页的密钥>
JACKETT_TIMEOUT=90
```

## 用法

```bash
python3 scripts/jackett.py <子命令> [参数]

# 聚合搜索（默认按做种数降序，输出前 20 条）
python3 scripts/jackett.py search "dune 2021"

# 按分类 / IMDb / 指定索引器
python3 scripts/jackett.py search "进击的巨人" --category 5060
python3 scripts/jackett.py search "" --imdb tt1160419 --indexer yts

# 输出磁力链接 → 交给 qbittorrent skill 下载
python3 scripts/jackett.py search dune --magnet --limit 5
python3 /path/to/qbittorrent/scripts/qbt.py add --urls "<magnet:...>" --category 影视

# 列出已配置索引器
python3 scripts/jackett.py indexers
```

完整命令参考见 `SKILL.md`。

## 已知坑（实测）

- torznab 端点返回 XML（`indexers`/`caps` 已内置 XML 解析）；`search` 走 JSON 端点。
- all 搜索聚合几十个 tracker，单站无响应会拖慢整体；遇超时重试或调大 `--timeout`。
- 个别 tracker（如 HDRTorrent）Size 字段是坏数据（显示成千万 TB），以 Seeders 为准。
- 有的索引器不返回磁力链接（`MagnetUri` 为空），但 `Link`（Jackett 下载链接）一定可用。

## License

MIT
