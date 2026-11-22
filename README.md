# 每周新闻简报 · Weekly News Brief

每周六上午 9 点（纽约时间）整理过去 7 天的重要新闻，生成中文周报，发布成网页和 Word 文件，并推送到微信。

**[阅读最新一期 · 下载 Word](https://nek0doz.github.io/weekly-news-brief/)**

## 内容

七个板块，顺序固定，每个板块最多 8 条：

世界新闻 · 美国新闻 · 宾夕法尼亚州新闻 · State College 新闻 · 中国新闻 · 深圳新闻 · CS2 游戏资讯

每期开头有 3–5 条**本周要点**。每条新闻包括：

- **标题**：一句话说明发生了什么
- **概要**：谁、做了什么、什么时候、具体数字
- **为什么重要**：会带来什么影响、影响到谁
- **接下来**：原文写明的下一个时间节点（没有就省略）
- **来源与原文链接**

只收录 7 天内能核实的报道。按重要性筛选、去重，没有重要新闻的板块会写明，不拿旧闻凑数。

## 工作流程

```
ChatGPT 定时任务（按 PROMPT.md 搜索、核实、撰写）
        │  提交 digests/YYYY-MM-DD.json
        ▼
GitHub Actions：校验 → 生成网页和 Word → 发布到 GitHub Pages → 推送微信模板消息
```

- 校验不通过（例如超出时间窗口、缺少字段、链接重复），这期**不会发布**，也不会推送微信，报错信息会写明是哪个板块、哪条链接出了问题。
- 只修改代码不会触发发布，只有 `digests/` 里的文件变动才会。

## 文件说明

| 文件 | 作用 |
|---|---|
| `PROMPT.md` | 给 ChatGPT 的生成指令，包括写作要求和 JSON 格式 |
| `digests/` | 每期周报的数据，文件名就是日期 |
| `render.py` | 校验数据，生成网页 |
| `export_word.py` | 生成 Word 版 |
| `notify.py` | 发送微信模板消息 |
| `tests/` | 自动测试 |

## 数据格式

新周报使用 `"format": 2`，字段要求见 [PROMPT.md](PROMPT.md)。此前的旧格式周报仍然可以正常校验和显示。

## 本地运行

```bash
pip install -r requirements.txt
python -m unittest discover -s tests   # 运行测试
python render.py                       # 生成到 site/ 目录
```

## 微信推送设置

在仓库 Settings 里配置：

- **Variables**：`WECHAT_ENABLED` = `true`
- **Secrets**：`WECHAT_APP_ID`、`WECHAT_APP_SECRET`、`WECHAT_OPEN_ID`、`WECHAT_TEMPLATE_ID`

推送只在周报首次发布时发送一次；手动重新运行时需要勾选 `send_wechat` 才会再次发送。
