# 发现层 provider 契约

素材层分成两层：发现层负责“这件事有哪些线索”，采集层负责顺着线索抓原文与媒体。换搜索引擎只换发现层，采集层不动。

## 内置 provider

| provider | 输入 | 产出 |
| --- | --- | --- |
| `aihot` | 日报链接、事件链接 `/story/<id>`、条目链接 `/items/<id>`、热点页、关键词 | 种子列表，含 `original_url`、`aihot_url`、事件 `reports` 与 `related` |
| `agent_reach` | 关键词（默认查询抖音/微博/小红书/B站/X/Reddit/YouTube/Web） | 种子列表；结果里的图片/视频直链放 `media_urls`，由采集层直接下载 |
| `seeds` | `--seeds <file.json>` | 直接读取外部 provider 写出的种子文件 |
| `direct` | 任意 `http(s)` 链接 | 单条种子，直接抓这个页面 |

`aihot` 的接口约定来自内置的 `skills/aihot/SKILL.md` 与 `https://aihot.news/openapi-v1.json`。它只负责发现，不负责下载原文媒体。

## 种子 JSON 格式

外部搜索引擎（last30days、agent-reach、deep-research 等）只要产出下面结构，就能直接喂给采集层：

```json
{
  "seeds": [
    {
      "id": "可选，唯一 id；缺省用序号加链接哈希",
      "title": "标题",
      "summary": "摘要或事实要点",
      "source_name": "来源名",
      "original_url": "原文或官网链接，必填",
      "aihot_url": "可选，AIHOT 条目页",
      "published_at": "ISO 时间",
      "provider": "last30days",
      "extra_links": ["同事件的其他信源链接，会作为二级页面抓取"]
    }
  ]
}
```

用法：

```bash
python scripts/material/material.py collect --provider seeds --seeds seeds.json --workdir <wd> --batch my-topic
```

## 新增一个 provider

在 `scripts/material/providers/` 下加一个模块，文件名就是 provider 名，例如 `last30days.py`：

```python
NAME = "last30days"

def seeds(source, limit=0):
    # source 是用户给的链接或关键词
    # 返回上面的种子字典列表
    return [...]
```

模块只做三件事：调外部工具或接口、把结果映射成种子字段、失败时抛异常。不要在这里下载图片或视频。写完后 `python scripts/material/material.py providers` 能看到新名字，`collect <source> --provider last30days` 即可使用。

## 外部 provider 的接入方式

- **last30days**：用它的多平台检索拿近 30 天讨论，把每条讨论的原文链接映射为 `original_url`，社交平台链接会走截图兜底。
- **agent-reach（已内置 `agent_reach` provider）**：用项目内 `scripts/agent_reach.py` 搜索社交平台与网页，把结果映射成种子；图片/视频直链放 `media_urls`，采集层直接下载并抽视频帧。可用 `AGENT_REACH_CHANNELS=douyin,weibo,xiaohongshu,bilibili,twitter,reddit,youtube,web` 覆盖默认渠道。
- **deep-research / 行业研究插件**：产出研究报告后，把报告里引用的原文链接整理成种子文件，再用 `--provider seeds` 采集。

## 权限与边界

- AIHOT 数据仅用于个人非商业或组织内部创作；对外商业产品、公开镜像或批量再分发需要另行取得 AIHOT 授权，见 `https://aihot.news/terms`。
- 采集只抓公开可访问页面；遇到登录墙、反爬或 403 时退回截图或标记失败，不绕过登录和验证码。
- 素材版权归原出处，归档只作创作参考与评论引用，交付时标注来源。
