#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jackett API 客户端：搜索种子、列出索引器、查看分类。

配置与敏感信息从 skill 目录的 .env 读取（JACKETT_URL / JACKETT_API_KEY /
JACKETT_TIMEOUT），不要在任何命令行里传 API key。
仅用 Python 标准库（urllib），无第三方依赖。
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(SKILL_DIR, '.env')

DEFAULTS = {
    'JACKETT_URL': 'http://127.0.0.1:9117',
    'JACKETT_TIMEOUT': '90',
}

# 标准 Newznab 分类（Jackett t=caps 返回的顶层分类）
CATEGORY_NAMES = {
    '1000': 'Console 游戏机',
    '2000': 'Movies 电影',
    '2030': 'Movies/BluRay',
    '2040': 'Movies/DVD',
    '2050': 'Movies/HD',
    '2060': 'Movies/3D',
    '3000': 'Audio 音频',
    '3010': 'Audio/MP3',
    '3030': 'Audio/Lossless',
    '3040': 'Audio/Book',
    '4000': 'PC 软件',
    '4010': 'PC/0day',
    '4020': 'PC/Games',
    '4030': 'PC/Mobile',
    '4050': 'PC/Mac',
    '5000': 'TV 剧集',
    '5010': 'TV/HD',
    '5020': 'TV/SD',
    '5030': 'TV/Other',
    '5040': 'TV/Sport',
    '5060': 'TV/Anime',
    '5070': 'TV/Documentary',
    '6000': 'XXX',
    '7000': 'Books 书籍',
    '7010': 'Books/EBook',
    '7020': 'Books/Comics',
    '7030': 'Books/Magazines',
    '8000': 'Other 其他',
}


class JackettError(Exception):
    pass


# ---------- 配置 ----------

def load_config():
    cfg = {}
    try:
        with open(ENV_FILE, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        raise JackettError(f'.env 不存在: {ENV_FILE}（可复制 .env.example 为 .env 填写）')
    for k, default in DEFAULTS.items():
        cfg.setdefault(k, default)
    if not cfg.get('JACKETT_API_KEY'):
        raise JackettError('.env 缺少 JACKETT_API_KEY')
    return cfg


def raise_on_torznab_error(xml_text):
    """Jackett 用 HTTP 200 + <error> 体报告鉴权/参数错误，必须显式检查。

    不检查就会静默变成“空结果”：实测错误 API key 时，`indexers` 打印
    “没有索引器”、`search` 打印“无结果”，两者都退出码 0，看起来像 Jackett
    真的没有配置索引器，而不是 key 错了。
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return
    if root.tag != 'error':
        return
    code = (root.get('code') or '').strip()
    desc = (root.get('description') or '').strip()
    low = desc.lower()
    hint = ''
    if code in ('100', '101', '102') or 'api key' in low or 'apikey' in low:
        hint = ('（检查 .env 里的 JACKETT_API_KEY：Jackett WebUI 右上角“API”页获取；'
                '改完不用重启本脚本）')
    elif 'configured' in low or 'no indexer' in low:
        hint = '（Jackett 里没有启用任何索引器，先在 WebUI 添加并启用，再重试）'
    raise JackettError(f'Jackett 返回错误 {code}: {desc}{hint}')


def http_get(cfg, path, params=None, timeout=None, raw=False):
    """GET Jackett API。raw=False 时按 JSON 解析；raw=True 返回 body 文本
    （torznab 端点返回 XML，由调用方解析）。"""
    base = cfg['JACKETT_URL'].rstrip('/') + '/api/v2.0' + path
    q = {'apikey': cfg['JACKETT_API_KEY']}
    if params:
        q.update(params)
    url = base + '?' + urllib.parse.urlencode(q)
    t = timeout if timeout is not None else int(cfg.get('JACKETT_TIMEOUT', 90))
    req = urllib.request.Request(url, headers={'User-Agent': 'qwenpaw-jackett-skill/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=t) as resp:
            body = resp.read().decode('utf-8', 'replace')
            if raw:
                raise_on_torznab_error(body)
                return body
            return json.loads(body)
    except urllib.error.HTTPError as e:
        raise JackettError(f'HTTP {e.code}: {e.read().decode("utf-8", "replace")[:300]}')
    except urllib.error.URLError as e:
        raise JackettError(f'连接失败: {e.reason}（检查 JACKETT_URL 与 Jackett 是否运行）')
    except json.JSONDecodeError:
        raise JackettError('响应不是合法 JSON，接口可能被网关/认证拦截')


# ---------- 输出辅助 ----------

def human_size(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return '?'
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.1f}{unit}' if unit != 'B' else f'{int(n)}B'
        n /= 1024


def human_time(s):
    if not s:
        return ''
    try:
        dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
        # 转本地时区显示
        return dt.astimezone().strftime('%Y-%m-%d %H:%M')
    except (ValueError, TypeError):
        return str(s)[:16]


def cat_desc(cats):
    if not cats:
        return ''
    parts = []
    for c in cats:
        c = str(c)
        parts.append(CATEGORY_NAMES.get(c, c))
    return '/'.join(dict.fromkeys(parts))  # 去重保序


def print_results(results, limit, sort_key, reverse, show_magnet, json_out):
    if json_out:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    if not results:
        print('无结果')
        return

    if sort_key == 'seeders':
        results = sorted(results, key=lambda r: r.get('Seeders') or 0, reverse=not reverse)
    elif sort_key == 'size':
        results = sorted(results, key=lambda r: r.get('Size') or 0, reverse=not reverse)
    elif sort_key == 'date':
        results = sorted(results, key=lambda r: r.get('PublishDate') or '', reverse=not reverse)
    elif sort_key == 'grabs':
        results = sorted(results, key=lambda r: r.get('Grabs') or 0, reverse=not reverse)

    if limit:
        results = results[:limit]

    for i, r in enumerate(results, 1):
        title = r.get('Title') or '(无标题)'
        tracker = r.get('Tracker') or r.get('TrackerId') or '?'
        size = human_size(r.get('Size'))
        seed = r.get('Seeders') or 0
        peer = r.get('Peers') or 0
        date = human_time(r.get('PublishDate'))
        cat = cat_desc(r.get('Category'))
        line = (f'[{i}] {title}\n'
                f'    站点: {tracker} | 分类: {cat} | 大小: {size} | '
                f'做种: {seed} | 下载: {peer} | 时间: {date}')
        if show_magnet:
            mg = r.get('MagnetUri') or ''
            if mg:
                line += f'\n    磁力: {mg}'
        print(line)
    print(f'\n共 {len(results)} 条')


# ---------- 子命令 ----------

def cmd_search(cfg, args):
    params = {'Query': args.query}
    if args.category:
        params['Category'] = ','.join(str(c) for c in args.category.split(','))
    if args.imdb:
        params['ImdbId'] = args.imdb
    path = f'/indexers/{urllib.parse.quote(args.indexer, safe="")}/results'
    data = http_get(cfg, path, params, timeout=args.timeout)
    results = data.get('Results') if isinstance(data, dict) else []
    if args.min_seeders:
        results = [r for r in results if (r.get('Seeders') or 0) >= args.min_seeders]
    print_results(results, args.limit, args.sort, args.reverse, args.magnet, args.json)


def parse_torznab_indexers(xml_text):
    """解析 t=indexers 的 XML 响应为 dict 列表。"""
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        raise JackettError('torznab 响应 XML 解析失败')
    for el in root.findall('indexer'):
        caps_el = el.find('caps')
        cats = []
        if caps_el is not None:
            for c in caps_el.findall('.//category'):
                cats.append({'id': c.get('id'), 'name': c.get('name')})
        out.append({
            'id': el.get('id'),
            'configured': el.get('configured') == 'true',
            'title': (el.findtext('title') or '').strip(),
            'description': (el.findtext('description') or '').strip(),
            'link': (el.findtext('link') or '').strip(),
            'language': (el.findtext('language') or '').strip(),
            'type': (el.findtext('type') or '').strip(),
            'categories': cats,
        })
    return out


def cmd_indexers(cfg, args):
    params = {'t': 'indexers'}
    if args.configured_only:
        params['configured'] = 'true'
    xml_text = http_get(cfg, '/indexers/all/results/torznab/api', params, raw=True)
    idxs = parse_torznab_indexers(xml_text)
    if args.json:
        print(json.dumps(idxs, ensure_ascii=False, indent=2))
        return
    if not idxs:
        print('没有索引器')
        return
    for i in idxs:
        lang = i['language'] or '?'
        typ = i['type'] or '?'
        state = '已配置' if i['configured'] else '未配置'
        cats = ', '.join(c['name'] for c in i['categories'][:4])
        print(f"{i['id']}  [{state}] {i['title']} ({lang}/{typ}) 分类: {cats}")


def cmd_categories(cfg, args):
    if args.json:
        xml_text = http_get(cfg, '/indexers/all/results/torznab/api', {'t': 'caps'}, raw=True)
        print(xml_text)
        return
    print('常用 Newznab 分类（搜索时用 --category 指定，可逗号分隔多个）:')
    print(f'{"ID":<8} 名称')
    print('-' * 40)
    for cid in ('1000', '2000', '2050', '3000', '4000', '4020', '5000', '5010',
                '5040', '5060', '5070', '6000', '7000', '7010', '7020', '8000'):
        if cid in CATEGORY_NAMES:
            print(f'{cid:<8} {CATEGORY_NAMES[cid]}')


def cmd_caps(cfg, args):
    xml_text = http_get(cfg, '/indexers/all/results/torznab/api', {'t': 'caps'}, raw=True)
    print(xml_text)


# ---------- 主入口 ----------

def main():
    p = argparse.ArgumentParser(prog='jackett.py', description='Jackett 种子搜索工具')
    sub = p.add_subparsers(dest='cmd', required=True)

    ps = sub.add_parser('search', help='搜索种子（默认全部已配置索引器）')
    ps.add_argument('query', help='搜索关键词')
    ps.add_argument('--indexer', default='all', help='指定索引器 id（默认 all = 全部已配置）')
    ps.add_argument('--category', '-c', help='分类 ID，逗号分隔，如 2000 电影 / 5000 TV / 5060 动漫')
    ps.add_argument('--imdb', help='按 IMDb ID 搜索（如 tt1234567）')
    ps.add_argument('--limit', '-n', type=int, default=20, help='最多输出条数（默认 20）')
    ps.add_argument('--min-seeders', type=int, default=0, help='只保留做种数 >= N 的结果')
    ps.add_argument('--sort', choices=('seeders', 'size', 'date', 'grabs'), default='seeders',
                    help='排序字段（默认 seeders）')
    ps.add_argument('--reverse', action='store_true', help='倒序排列')
    ps.add_argument('--magnet', action='store_true', help='同时输出磁力链接')
    ps.add_argument('--json', action='store_true', help='输出完整原始 JSON')
    ps.add_argument('--timeout', type=int, default=None, help='请求超时秒数（覆盖 .env）')
    ps.set_defaults(func=cmd_search)

    pi = sub.add_parser('indexers', help='列出已配置的索引器')
    pi.add_argument('--all', dest='configured_only', action='store_false', default=True,
                    help='同时显示未配置的索引器')
    pi.add_argument('--json', action='store_true', help='输出原始 JSON')
    pi.set_defaults(func=cmd_indexers)

    pc = sub.add_parser('categories', help='列出常用分类 ID')
    pc.add_argument('--json', action='store_true', help='输出 caps 原始 JSON')
    pc.set_defaults(func=cmd_categories)

    pcap = sub.add_parser('caps', help='查看聚合能力/分类（原始 XML）')
    pcap.set_defaults(func=cmd_caps)

    args = p.parse_args()
    try:
        cfg = load_config()
        args.func(cfg, args)
    except JackettError as e:
        print(f'错误: {e}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
