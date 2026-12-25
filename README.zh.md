# ZHENN Ledger Mirror（账本镜子）

> 英文版 [`README.md`](README.md) 是主文件（仓库已公开）；本文是中文版，内容以英文版为准。

当时说了什么，做了什么，后来发生了什么。每笔交易的理由，和 7、30、90 天后的价格摆在一起。

![Mirror 页](docs/img/ui_mirror.png)

*Mirror 页，用的是 `samples/` 里的样例。买卖和原话是虚构的，后来 7、30、90 天的价格是真实的公开行情。*

一面给自己用的镜子。它读 [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger) 导出的备份 JSON，把每一笔交易的三样东西摆在一起：**我说的**（下单时写的那句话）、**我做的**（交易本身）、**后来的**（7、30、90 天后价格怎么走），然后闭嘴——它永远不告诉你该买还是该卖。

全部在本机跑：语言模型走 [Ollama](https://ollama.com)，唯一的联网是一次性下载公开 K 线并缓存成 CSV，账本里的任何内容都不会离开这台电脑。

## 三层

| 层 | 名字 | 产出 | 要不要模型 |
| --- | --- | --- | --- |
| 1 | 照镜子 | 每笔交易：原话拆成格子、交易、N 天后的成绩 | 只有「拆格子」要 |
| 2 | 体检 | 对整张表算六个有论文出处的行为指标（处置效应、过度交易、追高、亏后加码、排名效应、回购效应） | 不要 |
| 3 | 下单前照一下 | 现在写一句 → 在过去找相似时刻 → 摆数字 → 一段只陈述事实的话 | 拆格子 + 写总结 |

设计说明（agent 怎么分工、参数怎么选、为什么不会给建议）见 `docs/design.md`（英文）。

## 安装

虚拟环境要放在 **iCloud 之外**（iCloud 会把 `.venv` 里的文件标成 hidden，Python 3.12 因此读不到 `.pth`，编辑安装会失效）。

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev,ui]"
pytest
```

需要 Ollama 和一个 7～8B 模型：`ollama pull qwen2.5:7b`；只有 `extract`、`look` 和界面第三页用得到。

## 在模拟账本上试一试

`docs/simulated-ledgers/` 里有两本模拟账本。**它们是生成的，不是导出的：里面每一笔交易、每一句话都是模拟的。** 它们只参照作者真实交易的整体习惯，不抄任何一笔，这样不用公开任何人的真实数据也能看到镜子怎么工作。期初存入 1 万 USDT；1314 笔交易、1665 条只写没下单的日记，2024-12-25 至 2026-09-22；每笔成交价都落在那一小时真实 K 线的最高价与最低价之间。

```bash
S=~/ledger-mirror-simulated   # 仓库外随便一个目录，放下载的 K 线
ledger-mirror --data-dir $S candles docs/simulated-ledgers/habits/simulated-ledger-backup-v3.json   # 一次性下载公开的小时 K 线
ledger-mirror --data-dir $S crowd                    # 可选：恐惧贪婪指数，一次请求
ollama pull qwen2.5:7b                               # 页 3 用它读你那句话
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/habits --lang zh-CN
ledger-mirror --data-dir $S --offline ui --demo-dir docs/simulated-ledgers/control --lang zh-CN --port 8502   # 对照本，并排开
```

两本交易相同，下载一次两本都能用。K 线故意放在仓库外：程序有一道保险，拿「名字像账本备份的文件」算出来的东西不许写进仓库。这份备份文件也能导进账本软件（通过账本自己的导入校验）；要导进一本**新建的空账本**，因为导入会整本覆盖。

两本账里有什么、页 3 可以试的句子：见 [说明](docs/guide.zh.md#在模拟账本上试一试)。

## 数据边界（最重要的一节）

- **真实导出永远不进这个仓库**，也不放进仓库目录。它在电脑的私人目录里，跑命令时用 `--data-dir` 指过去。
- `data/` 在 `.gitignore` 里，只放公开 K 线缓存和虚构样例算出来的东西。
- `samples/` 里是一份**虚构**的备份（51 笔、4 个币、39 句中英原话；另有 4 笔的备注只写了「定投」，所以首图上有话的是 43 笔），形状和真导出完全一致。所有测试和开发只用它。
- 演示用的账本是「真实交易 × 一个只有本人知道的常数 k + 本人自己补写的话」，打码不造假：六个指标在原件和演示账本上算出来完全一样，`make-demo` 每次都核对这一点。k 不写进任何文件。
- `docs/simulated-ledgers/` 里的两本**模拟账本**是例外：它们是按作者真实交易的**整体习惯**（各币占比、每月笔数、一天里什么时候下单、单笔相对大小）**生成**的，不抄任何一笔真实交易，2026-09-24 起有意公开。生成它们用的习惯摘要仍只在私人目录。
- 本项目**不改账本的代码**，只读它导出的文件。
- 一道保险：输入文件名形如 `*-backup-*.json`（账本导出的命名），或旁注文件（notes、gold、排除名单）在仓库外，而 `--data-dir` 或输出路径落在仓库目录内时，程序拒绝运行。

## 现状

开发已暂停，2026 年 9 月以后代码没有再改过。

- 用途：德布勒森大学 DEIK.AI Challenge 2026 Demo 赛，以及 *Introduction to NLP* 课程项目。

## 文档

- [`docs/guide.zh.md`](docs/guide.zh.md)：命令、演示界面、语言、仓库结构、定义。
- [`docs/design.md`](docs/design.md)：设计说明（英文）。

## 画图库

页 3 的 K 线图用的是 [TradingView Lightweight Charts™](https://www.tradingview.com/)（Apache-2.0）；库文件和它的许可证、NOTICE 放在 `src/ledger_mirror/ui/static/lightweight-charts/`，页面不联网取任何东西。
