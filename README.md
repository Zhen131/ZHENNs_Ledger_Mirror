# ZHENN Ledger Mirror（账本镜子）

> 英文版见 `README.en.md`（公开前以英文版为准；目前中文版是开发期主文档）。

一面给自己用的镜子。它读 [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger) 导出的备份 JSON，把每一笔交易的三样东西摆在一起：**我说的**（下单时写的那句话）、**我做的**（交易本身）、**后来的**（7、30、90 天后价格怎么走），然后闭嘴——它永远不告诉你该买还是该卖。

全部在本机跑：语言模型走 [Ollama](https://ollama.com)，唯一的联网是一次性下载公开 K 线并缓存成 CSV，账本里的任何内容都不会离开这台电脑。

## 三层

| 层 | 名字 | 产出 | 要不要模型 |
| --- | --- | --- | --- |
| 1 | 照镜子 | 每笔交易：原话拆成格子、交易、N 天后的成绩 | 只有「拆格子」要 |
| 2 | 体检 | 对整张表算六个有论文出处的行为指标（处置效应、过度交易、追高、亏后加码、排名效应、回购效应） | 不要 |
| 3 | 下单前照一下 | 现在写一句 → 在过去找相似时刻 → 摆数字 → 一段只陈述事实的话 | 拆格子 + 写总结 |

设计说明（agent 怎么分工、参数怎么选、为什么不会给建议）见 `docs/design.md`（英文）。

## 现状（2026-09-19）

- 01 批「数据地基」完成：读导出、数原话覆盖率、拉 K 线、算成绩、处置效应。
- 02 批「三层最小版」执行中，合同在日志仓库 `01一些进度/日志/week17_260915/02B_…`。
- 用途：德布勒森大学 DEIK.AI Challenge 2026 Demo 赛，以及 *Introduction to NLP* 课程项目。

## 数据边界（最重要的一节）

- **真实导出永远不进这个仓库**，也不放进仓库目录。它在电脑的私人目录里，跑命令时用 `--data-dir` 指过去。
- `data/` 在 `.gitignore` 里，只放公开 K 线缓存和虚构样例算出来的东西。
- `samples/` 里是一份**虚构**的备份（51 笔、4 个币、39 句中英原话），形状和真导出完全一致。所有测试和开发只用它。
- 演示用的账本是「真实交易 × 一个只有本人知道的常数 + 本人自己补写的话」，打码不造假。
- 本项目**不改账本的代码**，只读它导出的文件。

## 安装

虚拟环境要放在 **iCloud 之外**（iCloud 会把 `.venv` 里的文件标成 hidden，Python 3.12 因此读不到 `.pth`，编辑安装会失效）。

```bash
python3.12 -m venv ~/.venvs/zhenn-ledger-mirror
source ~/.venvs/zhenn-ledger-mirror/bin/activate
pip install -e ".[dev]"
pytest
```

需要 Ollama 桌面版（开机自启）和一个 7～8B 模型：`ollama pull qwen2.5:7b`。

## 命令

所有命令只读一份备份文件，只写 `--data-dir`（默认 `data/`）和标准输出。

```bash
ledger-mirror coverage    samples/sample_backup.json   # 多少笔有原话（只出笔数和比例）
ledger-mirror candles     samples/sample_backup.json   # 下载并缓存小时 K 线
ledger-mirror outcomes    samples/sample_backup.json   # 每笔 1/7/30/60/90/120 天成绩
ledger-mirror disposition samples/sample_backup.json   # 处置效应（Odean 1998）

# 下面三个要 Ollama 在跑
ledger-mirror extract samples/sample_backup.json --gold samples/sample_note_labels.json --baseline
ledger-mirror mirror  samples/sample_backup.json       # 镜子表、分组成绩、沉默统计、两张图
ledger-mirror look    samples/sample_backup.json "市场莫名其妙地涨，看不懂，先不动。"
```

真实数据示例（文件在私人目录，输出也写去私人目录）：

```bash
ledger-mirror --data-dir ~/Downloads/ledger-mirror-private coverage ~/Downloads/<真实导出>.json
```

## 仓库结构

```
src/ledger_mirror/
  backup.py       读备份 JSON
  coverage.py     原话覆盖率
  prices.py       K 线下载与缓存（Binance 为主，OKX 回退）
  outcomes.py     N 天后成绩
  disposition.py  处置效应
  schema.py       格子的定义与词表
  agents/         抽取员、核对员、总结员、baseline、Ollama 封装、来回循环
  mirror.py       镜子表、分组、图
  look.py         找相似与事实单
  cli.py          命令行入口
samples/          虚构样例与标准答案
tests/            离线测试（不联网、不用模型）
docs/design.md    设计说明
```

## 定义

- **成绩**：N 天后那一小时 K 线收盘价相对成交价的涨跌幅，买入涨为正、卖出跌为正，不扣手续费。
- **处置效应**：PGR − PLR，按 Odean (1998) 的数法。
