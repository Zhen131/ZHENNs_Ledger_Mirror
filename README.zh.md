# ZHENN Ledger Mirror（账本镜子）

> 英文版 [`README.md`](README.md) 是主文件（仓库已公开）；本文是中文版，内容以英文版为准。

一面给自己用的镜子。它读 [ZHENNs_Ledger](https://github.com/Zhen131/ZHENNs_Ledger) 导出的备份 JSON，把每一笔交易的三样东西摆在一起：**我说的**（下单时写的那句话）、**我做的**（交易本身）、**后来的**（7、30、90 天后价格怎么走），然后闭嘴——它永远不告诉你该买还是该卖。

全部在本机跑：语言模型走 [Ollama](https://ollama.com)，唯一的联网是一次性下载公开 K 线并缓存成 CSV，账本里的任何内容都不会离开这台电脑。

## 三层

| 层 | 名字 | 产出 | 要不要模型 |
| --- | --- | --- | --- |
| 1 | 照镜子 | 每笔交易：原话拆成格子、交易、N 天后的成绩 | 只有「拆格子」要 |
| 2 | 体检 | 对整张表算六个有论文出处的行为指标（处置效应、过度交易、追高、亏后加码、排名效应、回购效应） | 不要 |
| 3 | 下单前照一下 | 现在写一句 → 在过去找相似时刻 → 摆数字 → 一段只陈述事实的话 | 拆格子 + 写总结 |

设计说明（agent 怎么分工、参数怎么选、为什么不会给建议）见 `docs/design.md`（英文）。

## 现状（2026-09-24）

- 01 批「数据地基」与 02 批「三层最小版」（人话识别、非决策过滤、回忆清单解析、六个指标、演示账本生成器与严格校验器、格子 v2、评测、镜子与找相似、离线开关）已合入 `main`。
- 03 批「演示数据」：演示账本只在仓库外的私人目录里，一个字都不进 Git。
- 04 批「演示界面」（`ledger-mirror ui`）已于 2026-09-21 经 04D 验收并合入 `main`；页 2 情绪四格图的分组方式与「另露两句非决策交易上的话」两件事待产品负责人拍板。
- 05 批「中英文切换」（`--lang`、侧栏开关、中文表与守卫、页 3 模型用中文写）已于 2026-09-22 经 05D 验收、打一个补丁后合入 `main`。已知局限：六张指标卡状态点的悬浮提示仍是英文诊断句。
- 第十八周（9-23、9-24）：参照类预测——两本模拟账本、和「你平时」比的结论灯、只写没下单的日记、TradingView 风格 K 线页、人群情绪（恐惧贪婪指数）；三页改成大白话、页 3 期限可切（1/7/30/90/120 天）、模型那段话不写数字。均经独立验收合入 `main`。
- 用途：德布勒森大学 DEIK.AI Challenge 2026 Demo 赛，以及 *Introduction to NLP* 课程项目。

## 数据边界（最重要的一节）

- **真实导出永远不进这个仓库**，也不放进仓库目录。它在电脑的私人目录里，跑命令时用 `--data-dir` 指过去。
- `data/` 在 `.gitignore` 里，只放公开 K 线缓存和虚构样例算出来的东西。
- `samples/` 里是一份**虚构**的备份（51 笔、4 个币、39 句中英原话），形状和真导出完全一致。所有测试和开发只用它。
- 演示用的账本是「真实交易 × 一个只有本人知道的常数 k + 本人自己补写的话」，打码不造假：六个指标在原件和演示账本上算出来完全一样，`make-demo` 每次都核对这一点。k 不写进任何文件。
- `samples/simulated/books/` 里的两本**模拟账本**是例外：它们是按作者真实交易的**整体习惯**（各币占比、每月笔数、一天里什么时候下单、单笔相对大小）**生成**的，不抄任何一笔真实交易，2026-09-24 起有意公开。生成它们用的习惯摘要仍只在私人目录。
- 本项目**不改账本的代码**，只读它导出的文件。
- 一道保险：输入文件名形如 `*-backup-*.json`（账本导出的命名），或旁注文件（notes、gold、排除名单）在仓库外，而 `--data-dir` 或输出路径落在仓库目录内时，程序拒绝运行。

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

`samples/simulated/books/` 里有两本模拟账本。**它们是生成的，不是导出的：里面每一笔交易、每一句话都是模拟的。** 它们只参照作者真实交易的整体习惯，不抄任何一笔，这样不用公开任何人的真实数据也能看到镜子怎么工作。期初存入 1 万 USDT；1314 笔交易、1665 条只写没下单的日记，2024-12-25 至 2026-09-22；每笔成交价都落在那一小时真实 K 线的最高价与最低价之间。

| 本 | 是什么 |
| --- | --- |
| `habits/`（有习惯的一本） | 在镜子看到任何东西之前，先安排好五个习惯：追高、恐慌抛售、跟博主喊单安排成后来比平时差；冷静逢低分批买安排成比平时好；按计划定投不安排。`answer_key.json` 记着这份安排，镜子从来不读它 |
| `control/`（对照本） | 交易、价格、时刻和上一本完全一样，只是话随便配。里面没有规律可找，镜子也应该什么都找不出来 |

同一句话在两本上各照一次：一句追高的话，在 `habits` 上亮「比平时差」，在 `control` 上是「看不出差别」——这就是镜子没有「看什么都像有规律」的证据。

```bash
S=~/ledger-mirror-simulated   # 仓库外随便一个目录，放下载的 K 线
ledger-mirror --data-dir $S candles samples/simulated/books/habits/simulated-ledger-backup-v3.json   # 一次性下载公开的小时 K 线
ledger-mirror --data-dir $S crowd                    # 可选：恐惧贪婪指数，一次请求
ollama pull qwen2.5:7b                               # 页 3 用它读你那句话
ledger-mirror --data-dir $S --offline ui --demo-dir samples/simulated/books/habits --lang zh-CN
ledger-mirror --data-dir $S --offline ui --demo-dir samples/simulated/books/control --lang zh-CN --port 8502   # 对照本，并排开
```

两本交易相同，下载一次两本都能用。K 线故意放在仓库外：程序有一道保险，拿「名字像账本备份的文件」算出来的东西不许写进仓库。这份备份文件也能导进账本软件（通过账本自己的导入校验）；要导进一本**新建的空账本**，因为导入会整本覆盖。

页 3 可以试的句子：

| 句子 | `habits` | `control` |
| --- | --- | --- |
| ETH 一天拉了一成多，看得我心跳加速，感觉还要继续冲，忍不住追了一把。 | 比平时差 | 看不出差别 |
| ETH 回调了一截，我还是看好它，心里很稳，照计划分批加一点仓，觉得还会涨回来。 | 比平时好 | 看不出差别 |
| 今天是每月固定买 BTC 的日子，照定投计划买一份，涨跌都不管。 | 看不出差别 | 看不出差别 |

镜子读中文比读英文细：英文要把情绪、打算、理由都说明白才读得全。页 3 最上面列着它读成了哪几格，读错了一眼看得见。

## 命令

所有命令只读一份备份文件，只写 `--data-dir`（默认 `data/`）、各命令的 `--out` 和标准输出。全局参数：`--data-dir <目录>`、`--offline`（K 线缓存有就用、不补拉，缺的时段按未到期处理并在输出里说明）。

```bash
ledger-mirror coverage    samples/sample_backup.json   # 多少笔有人话（只出笔数和比例）+ 非决策交易各原因计数
ledger-mirror candles     samples/sample_backup.json   # 下载并缓存小时 K 线
ledger-mirror outcomes    samples/sample_backup.json   # 每笔 1/7/30/60/90/120 天成绩
ledger-mirror disposition samples/sample_backup.json   # 处置效应（Odean 1998）
ledger-mirror checkup     samples/sample_backup.json   # 体检：六个指标（A2、A6 两个口径都算），只出比例和笔数；--json 另存
ledger-mirror strict-check samples/sample_backup.json  # 按账本自己的导入规则复检一份备份文件
ledger-mirror crowd                                     # 人群情绪：拉一次 alternative.me 的恐惧贪婪指数，存 <data-dir>/crowd/fng_daily.csv，打印最近 7 天；--offline 只读缓存；请求里不带账本的任何东西，页面只读缓存、不联网

# 回忆清单 → 三份文件（来源旁注、排除名单、考卷）；清单改了就重跑，会覆盖
ledger-mirror ingest-recall <清单.md> --backup <导出.json> --out <目录>

# 演示账本：数量、手续费、金额同乘 k，现金换成一笔期初存入；生成后自动严格校验、读回、核对六个指标原件 vs 演示
ledger-mirror make-demo <导出.json> --k <k> --cash 10000 --notes <notes_sources.json> --exclude <excluded_trade_ids.json> --gold <gold.json> --out <目录> [--show-max-k]

# 下面三个要 Ollama 在跑
ledger-mirror extract samples/sample_backup.json --gold samples/sample_note_labels.json --baseline   # 拆格子 + 对考卷打分（39 句虚构样例是回归测试）
ledger-mirror extract <导出.json> --notes <notes_sources.json> --gold <gold.json> --baseline          # 真实评测：--notes 里每一句都评
ledger-mirror mirror  samples/sample_backup.json [--notes …] [--exclude …]   # 镜子表（8 格 + 来源列）、分组成绩、四格图、时间散点图
ledger-mirror look    samples/sample_backup.json "市场莫名其妙地涨，看不懂，先不动。"   # 找相似（不足 3 笔只列日期）→ 事实单 → 一段话
```

各命令都接受 `--exclude <excluded_trade_ids.json>`（`coverage`、`disposition`、`checkup`、`mirror`、`look`、`ui`）：这些交易和程序自己认出的非决策交易（做任务的一买一卖、空投币的卖出）照样参与持仓和现金，但不当样本。

真实数据示例（文件在私人目录，输出也写去私人目录；k 只在命令行传，不写进任何文件）：

```bash
P=<private-dir>
ledger-mirror --data-dir $P coverage <真实导出>.json --exclude $P/excluded_trade_ids.json
ledger-mirror --data-dir $P ingest-recall $P/<清单>.md --backup <真实导出>.json --out $P
ledger-mirror --data-dir $P --offline checkup <真实导出>.json --exclude $P/excluded_trade_ids.json
ledger-mirror --data-dir $P make-demo <真实导出>.json --k <k> --cash 10000 --notes $P/notes_sources.json --exclude $P/excluded_trade_ids.json --gold $P/gold.json --out $P/demo
```

## 演示界面

三个页面，长得像账本本身（同一套配色、卡片、左侧栏），用 Streamlit 做。装好 `[ui]` 之后：

```bash
ledger-mirror --offline ui samples/sample_backup.json                       # 虚构样例
ledger-mirror --data-dir $P --offline ui --demo-dir $P/demo                   # make-demo 生成的演示账本
```

`--demo-dir` 按标准名推断文件：该目录下唯一的 `*-backup-*.json`、`notes_sources_demo.json`、`excluded_trade_ids_demo.json`、`notes_fields.jsonl`；`--notes`、`--exclude`、`--fields` 可以覆盖推断，缺文件一句话报错。真实数据的保险照样生效：演示目录在仓库外，`--data-dir` 也必须在仓库外。服务只监听 `localhost`（`--port`，默认 8501），会自动开一个浏览器标签（`--no-browser` 不开），不写任何文件。备份文件名以 `simulated-` 开头（或加 `--simulated`）时，三个页面顶上都有一条「模拟账本」横幅。

| 页 | 内容 | 要模型吗 |
| --- | --- | --- |
| Check-up（体检） | 笔数、六个指标卡（读数、n、出处、状态点：样本够 / 样本小 / 算不出）、Details 卡（逐月换手率、A6 清仓口径、A1 四格计数） | 不要 |
| Mirror（镜子） | 每笔有话的决策交易一行：日期、币、Buy/Sell、来源、原话、格子、7/30/90 天成绩；开关「Show all eight fields」；情绪四格条形图。有人群情绪缓存（`ledger-mirror crowd`）时再多两张卡：恐惧贪婪指数五档 × 你的买入、× 你的卖出——几笔、30 天到期几笔、对的比例、平均成绩；只报数，不下结论 | 不要 |
| Look before you leap（下单前照一下） | 输入一句话 → 拆成格子 → 在记录里找相似 → 一段只陈述事实、末尾带免责声明的话；输入不存盘。一张 K 线图把相似时刻标在一个币的蜡烛上（▲ 买入、▼ 卖出、● 日记；绿对、红错、灰没到期），下面列出这些时刻，点一行图就跳到那一笔前后 30 天。有人群情绪缓存时，主灯旁一个小标签写今天（或缓存最后一天）的人群情绪，列表多一列「那天人群」，「那一笔前后」图下多一句；人群情绪只摆在旁边，不进事实单、不参与找相似和判灯 | 要；Ollama 没开时本页提示，另两页照常 |

页 3 的 K 线图用的是 [TradingView Lightweight Charts™](https://www.tradingview.com/)（Apache-2.0）；库文件和它的许可证、NOTICE 放在 `src/ledger_mirror/ui/static/lightweight-charts/`，页面不联网取任何东西。

页面只读命令行算好的东西（`compute_checkup`、`mirror_table`），不为屏幕单独算数；页面上没有数量和金额，唯一的价格在页 3（每个相似时刻的价格，好让 K 线图标出你当时在哪）。样例上的截图在 `docs/img/`（`ui_checkup.png`、`ui_mirror.png`、`ui_look.png`；中文的页 1 是 `ui_checkup_zh.png`）。

### 语言

默认英文。`ledger-mirror ui --lang zh-CN` 一开就是中文；左侧栏底部的开关（`English | 中文`）随时切换。选过的语言记在网址里（`?lang=zh-CN`），换页、刷新、把网址复制到新标签页都不丢，不写进任何文件。

切到中文后，程序写的每一个字都是中文：标题、卡片、表头、八个格子的名字和取值、事实单、页 3 那段话（要求本机模型用中文写；兜底模板和免责声明也是中文）。四样东西永远不翻：你自己写的原话、币名、数字和日期、文献出处（`Odean 1998`）。英文页面与加开关之前逐字节相同（`tests/golden/`）。Streamlit 自己的英文（右上角 `Running…`、输入框下的 `Press ⌘+Enter to apply`）和六张指标卡状态点的悬浮说明（与命令行共用的英文诊断句）本批不翻。

给改代码的人：加一种语言 = 在 `src/ledger_mirror/i18n.py` 里加一张表、在 `LANGUAGES` 登记一行；`pytest tests/test_i18n.py` 会列出缺哪些键、哪个占位符不一致、哪句英文会漏到新语言的页面上。

## 仓库结构

```
src/ledger_mirror/
  backup.py       读备份 JSON
  words.py        哪些 note/rawText 是人写的（模板句、JSON 一律不算）
  coverage.py     人话覆盖率
  decisions.py    非决策交易（做任务往返、空投币卖出、无成本卖出、清单排除）：参与持仓、不当样本
  recall.py       回忆清单 → notes_sources.json / excluded_trade_ids.json / gold.json
  prices.py       K 线下载与缓存（Binance 为主，OKX 回退；--offline 只读缓存）
  outcomes.py     N 天后成绩
  holdings.py     持仓与均价回放（所有交易都算）
  disposition.py  处置效应
  checkup.py      六个指标 A1～A6
  demo_ledger.py  演示账本生成器（× k、期初存入、换 id、写入原话）
  strict_check.py 按账本校验器复刻的严格校验
  guard.py        真实导出不许指向仓库内目录
  schema.py       格子 v2 的定义与词表
  keywords.py     关键词读的两格：certainty、self_control
  agents/         抽取员、核对员、总结员、baseline、Ollama 封装、来回循环
  evaluate.py     对考卷打分（准确率、说错数）
  mirror.py       镜子表、来源列、四格图、时间散点图
  look.py         找相似与事实单（不足 3 笔只列日期）
  ui/             演示界面：data.py（纯函数、有测试）、kline.py（K 线的算术）、state.py（页 3 两次点击之间记住什么）、
                  theme.py、components.py、charts.py、chartlib.py + static/（放进仓库的画图库）、pages.py、app.py
  cli.py          命令行入口
samples/          虚构样例与标准答案（v2 格子）
tests/            离线测试（不联网、不用模型、不依赖 Streamlit）
docs/design.md    设计说明；docs/img/ 样例截图
```

## 定义

- **人话**：`note` 或 `rawText` 里不是模板句（含「完全成交现货」「按该委托的账单余额变动合并」「按委托合并」「Structured ledger entry」「替代原手工录入」）、也不是 JSON 的文字；两栏都是人话时取 `note`。
- **非决策交易**：同一资产买入后 15 分钟内卖出且卖出量 ≤ 买入量 × 1.1（两笔都算）；卖出前没买过、但有空投/利息/赠送划转的资产；卖出前既没买过也没划转的；回忆清单里标「排除」的。持仓、均价、现金照算，只是不进任何指标、镜子表、找相似的样本。
- **成绩**：N 天后那一小时 K 线收盘价相对成交价的涨跌幅，买入涨为正、卖出跌为正，不扣手续费。
- **六个指标**（只用交易表和小时 K 线，不读原话；每个都带 n 和出处）：
  - A1 处置效应 PGR − PLR（Odean 1998）；卖出日 < 10 标样本小。
  - A2 月换手率，两个口径：当月（买＋卖金额）÷ 月末持仓市值（02A）；当月（买＋卖）÷ 2 ÷ 月初持仓市值（Barber & Odean 2000）。
  - A3 追高：每笔买入的 24 小时涨幅（买入所在小时之前最后一根已收盘的线，对比再往前 24 小时那根）在该币自身全期分布里的百分位，落在前 10% 的占比 vs 基准 10%，并比较这些买入与其余买入的 30 天平均成绩（Barber & Odean 2008）。
  - A4 亏了之后加码：卖出后 7 天内的第一笔买入金额 ÷ 当时持仓市值，亏后 vs 赚后各给平均，任一侧 < 5 笔不显示（Coval & Shumway 2005）。
  - A5 排名效应：卖出时持仓 ≥ 3 个资产，被卖的是不是收益最高或最低的；占比 vs 基准 2 ÷ 持仓数（Hartzmark 2015）。
  - A6 回购效应：卖出后 90 天内买回同一资产的比例，赚着卖 vs 亏着卖；两个口径：任意卖出、清仓卖出（Strahilevitz, Odean & Barber 2011）。
- **演示账本**：交易全部保留，`quantity`、`fee`、`totalValue`、划转数量同乘 k；价格、时间、币名不动；现金换成最早一笔前一天的一笔存入；`rawText` 全删、`note` 只保留本人写的话。
