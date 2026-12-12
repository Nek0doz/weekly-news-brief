# 每周新闻简报 · Weekly News Brief

每周六上午 9 点（纽约时间）整理过去 7 天的重要新闻，生成中文周报，发布成网页和 Word 文件，并推送到微信。

**[阅读最新一期 · 下载 Word](https://nek0doz.github.io/weekly-news-brief/)**

网页版可以按板块跳转。点「只看标题」快速浏览，再点感兴趣的标题展开正文。「往期简报」支持按关键词或期刊日期搜索，例如 `CATA` 或 `2026-11`，点搜索结果可直达报道。搜索在浏览器内完成。

Word 周报首页可以跳到各板块，也可以在 Word 的导航窗格里按标题查找新闻。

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
- 发往 `main` 的 PR 会跑测试并试生成网站。合并代码不会单独发布。向 `main` 推送 `digests/*.json` 的改动才会自动部署。

## 文件说明

| 文件 | 作用 |
|---|---|
| `PROMPT.md` | 给 ChatGPT 的生成指令，包括写作要求和 JSON 格式 |
| `digests/` | 每期周报的数据，文件名就是日期 |
| `render.py` | 校验数据，生成网页 |
| `assets/` | 网页样式、标题折叠和往期搜索 |
| `export_word.py` | 生成 Word 版 |
| `notify.py` | 发送微信模板消息 |
| `tests/` | 自动测试 |

## 数据格式

新周报使用 `"format": 2` 和 `"period": "weekly"`。文件名、`date` 与 `generated_at` 对应的纽约日期必须一致。链接去重时忽略片段和常见跟踪参数，网页和 Word 保留原始链接。字段要求见 [PROMPT.md](PROMPT.md)。旧版日报和周报仍可阅读。

## 本地运行

建议使用 Python 3.12。运行以下命令不会发布网站或发送微信。

```bash
python -m pip install -r requirements.txt
python render.py --check               # 只校验，不写入文件
python -m unittest discover -s tests   # 运行测试
python render.py                       # 生成到 site/ 目录
```

直接打开 `site/index.html` 阅读最新一期，打开 `site/archive.html` 查看往期。禁用 JavaScript 时仍可阅读、切换期数和下载 Word。

## 微信推送设置

在仓库 Settings 里配置：

- **Variables**：`WECHAT_ENABLED` = `true`
- **Secrets**：`WECHAT_APP_ID`、`WECHAT_APP_SECRET`、`WECHAT_OPEN_ID`、`WECHAT_TEMPLATE_ID`

自动推送仅针对首次新增的最新一期。修订、补录往期和重新运行旧任务都不会自动补发。首次构建失败后，修正稿会照常发布，需要推送时请手动补发。发送时须为纽约当天，且距生成不超过 6 小时。

发布后会检查当期网页和 Word 文件。网页暂未就绪时只重试读取文件。微信发送请求超时后，请先核对手机和 Actions 记录。确需补发时，在发布工作流中选择 **Run workflow** 并勾选 `send_wechat`。接口接受请求后，仍需在手机上确认是否收到。
