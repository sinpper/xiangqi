# 中国象棋 · 技术设计文档

本文档描述 `D:\我的\DSH\软件开发\游戏\中国象棋` 的内部实现，包括棋盘模型、规则、搜索、机器学习、记录、配置、联机协议、UI 与测试。面向需要继续开发、调试或评估棋力的读者。

- 文档版本：1.0
- 代码版本：`xiangqi/__init__.py` 中 `__version__ = "1.0.0"`
- 运行环境：Python 3.9+、PyQt5 5.15；实测 Python 3.9.6 / PyQt5 5.15.11 / Qt 5.15.2
- 第三方依赖：仅 PyQt5；搜索、机器学习、记录和网络均为标准库实现
- 数据目录：全部位于游戏本体目录，不写系统注册表、不依赖云服务

---

## 1. 总体架构

项目采用“纯逻辑层 + Qt 展示层”的分层结构：

```text
main.py
  └─ xiangqi.app.run()
       └─ QApplication + 主题
            └─ MainWindow（ui/main_window.py）
                 ├─ BoardWidget / Dialogs / Theme / Sound
                 ├─ Game（game.py）──────── Board（board.py）
                 │                            ├─ constants.py
                 │                            └─ notation.py
                 ├─ AIWorker（QThread）──── XiangqiEngine（search.py）
                 │                            └─ evaluation.py
                 ├─ AnalysisWorker（QThread）─ performance.py
                 ├─ HistoryStore / Profile（history.py）
                 │                            └─ learning.py
                 ├─ NetworkSession（network.py）
                 └─ Config（config.py）
```

设计原则：

1. **规则与 UI 解耦**：`Board` 和 `Game` 不导入 PyQt5，可单独测试。
2. **搜索在后台线程**：AI 思考不阻塞 Qt 主线程；通过 token 防止过期结果落盘。
3. **房主权威**：联机走子由房主校验、应用、回显，客户端不自行落子。
4. **本地优先**：棋谱、档案、模型和配置只存在本地。
5. **轻量机器学习**：不引入 numpy/PyTorch，模型参数直接写入 `profile.json`。

---

## 2. 目录与模块职责

```text
中国象棋/
├─ main.py                 启动入口，调用 xiangqi.app.main()
├─ run.bat                 Windows 下用 pythonw 启动
├─ requirements.txt        PyQt5>=5.15.9,<6.0
├─ config/config.json      JSON 配置，原子写入
├─ records/
│  ├─ profile.json         评分、战绩、ML 模型、难度/开局统计
│  └─ games/*.json         单行紧凑棋谱
├─ assets/
│  ├─ sounds/*.wav         首次播放时合成
│  └─ ui/chevron-down.png  下拉箭头
├─ screenshots/            界面截图
├─ tests/                  unittest 测试
└─ xiangqi/
   ├─ constants.py         棋盘常量、坐标转换、预计算攻击表
   ├─ board.py             棋盘、FEN、走法、Zobrist、perft
   ├─ notation.py          中文记谱
   ├─ evaluation.py        局面评估
   ├─ search.py            alpha-beta 搜索
   ├─ ai.py                难度配置
   ├─ performance.py       赛后逐手分析
   ├─ learning.py          岭回归、难度 bandit、开局 bandit
   ├─ history.py           Profile、紧凑棋谱、Elo
   ├─ game.py              对局状态、规则结算、记录构建
   ├─ network.py           局域网 JSON Lines 协议
   ├─ config.py            配置读写
   ├─ app.py               QApplication 启动
   └─ ui/
      ├─ theme.py          Win11 配色/QSS
      ├─ widgets.py        标题栏、棋盘、棋子、动画、Toast
      ├─ dialogs.py        模式/新局/联机/设置/棋谱/结算
      ├─ sound.py          音效合成与播放
      └─ main_window.py    主窗口与业务流程
```

---

## 3. 棋盘与走法生成

### 3.1 坐标与编码

`xiangqi/constants.py` 定义：

- 棋盘 `10 行 × 9 列 = 90 格`。
- 索引 `index = row * 9 + col`。
- `row 0` 为黑方底线，`row 9` 为红方底线；`col 0` 在画面左侧。
- UCI 坐标：`a0` 为左下角（红方底线最左），`i9` 为右上角；`rank = 9 - row`。
- 红方棋子为正数，黑方为负数，绝对值表示兵种：帅/将 1、仕/士 2、相/象 3、马 4、车 5、炮 6、兵/卒 7。
- `RED=0`、`BLACK=1`；红方评估为正。

初始 FEN：

```text
rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1
```

### 3.2 Board 数据结构

`xiangqi/board.py`：

```python
Move = Tuple[int, int]          # (from, to)，均为 0..89
Undo = Tuple[int, int, int, int] # captured, halfmove, fullmove, hash
```

`class Board` 使用 `__slots__ = ("squares", "side", "halfmove", "fullmove", "hash")`：

- `squares: List[int]`：90 个格子，0 表示空。
- `side: int`：当前行棋方。
- `halfmove`：距离上次吃子的半回合数；达到 120 判 60 回合和棋。
- `fullmove`：回合数。
- `hash`：Zobrist 增量哈希。

关键方法：

| 方法 | 作用 |
| --- | --- |
| `set_fen(fen)` / `to_fen()` | FEN 解析/生成，校验 10 行 × 9 列 |
| `king_sq(side)` | 在九宫内查将/帅 |
| `in_check(side=None)` | 将/帅是否被攻击 |
| `is_attacked(target, by_side)` | 单格受攻击判定，含兵、士、象眼、马腿、王、车、炮、飞将 |
| `pseudo_moves(captures_only=False)` | 不检验自将的走法 |
| `legal_moves()` | 过滤走后被将军的走法 |
| `is_legal(move)` | 先检查是否在伪合法集合，再 make/unmake 测将军 |
| `make_move(move)` / `unmake_move(move, undo)` | 增量更新棋盘与 Zobrist |
| `copy()` | 用于 AI 搜索快照 |
| `result()` | 无合法着法时返回胜方（困毙同样判负） |
| `perft(depth)` | 走法生成回归测试 |

### 3.3 Zobrist 哈希

- 固定随机种子 `0x5EEDC0DE`，模块加载时生成 14 种棋子 × 90 格随机数，以及行棋方随机数。
- 初始局面/每次 `set_fen` 用 `_compute_hash()` 全量计算。
- `make_move` 增量 XOR：移动棋子、被吃棋子、行棋方；`unmake_move` 恢复。
- 三次重复局面检测依赖 `Game._position_counts[hash]`。

### 3.4 走法规则

- **兵/卒**：未过河只能向前；过河后可左右，不可后退。
- **马**：8 个目标，检查马腿；预计算 `HORSE_TARGETS` / `HORSE_ATTACKERS`。
- **象/相**：4 个斜目标，检查象眼，且不能过河；预计算 `ELEPHANT_SIDE`。
- **士/仕**：九宫内斜走。
- **将/帅**：九宫内上下左右一步。
- **车**：四方向直线，遇子停止，可吃对方子。
- **炮**：四方向直线；无炮架时只能走空位，有且仅有一个炮架时可吃对方子。
- **飞将**：将帅同列且中间无子时，视为互相攻击；`is_attacked` 的车/炮/飞将扫描中处理。
- **合法性**：伪合法走法执行后，若己方将帅仍被攻击，则非法。`is_legal` 额外先检查 `move in pseudo_moves()`，防止 UI/网络层传入几何非法着法。

### 3.5 perft 基准

初始局面：

```text
perft(1) = 44
perft(2) = 1920
perft(3) = 79666
```

与标准中国象棋 perft 值一致。

---

## 4. 对局状态与规则结算

`xiangqi/game.py`：

```python
@dataclass
class MoveRecord:
    ply, side, frm, to, piece, captured, uci, zh,
    elapsed_ms, timestamp, fen_before, fen_after, undo

@dataclass
class GameResult:
    winner: Optional[int]   # RED / BLACK / None
    reason: str             # checkmate/stalemate/resign/repetition/sixty_move/abandoned/disconnect
    text: str
```

`class Game`：

- 构造：`Game(player_side=RED, ai_level=3, auto_mode=False, player_name="棋手", ai_name="电脑", initial_fen=None, mode="ai")`。
- `id` 格式 `YYYYmmdd-HHMMSS-<4 hex>`。
- `player_side` 与 `ai_side` 互补；真人对战中 `ai_side` 表示对手。
- `apply_move(move, by_player, elapsed_ms=None)`：
  1. 未结束、轮次匹配、`board.is_legal`；
  2. 生成中文记谱、FEN 前后、耗时；
  3. `board.make_move`；
  4. 更新重复局面计数；
  5. `_check_finish`。
- 结算顺序：
  1. 无合法着法：被将军为 `checkmate`，否则 `stalemate`，均判走子方负；
  2. 当前 Zobrist 出现 3 次：`repetition` 和棋；
  3. `halfmove >= 120`：`sixty_move` 和棋。
- `resign(side)`、`abandon()`、`undo_last()`、`undo_for_player()`。
- `undo_for_player()`：若轮到 AI，撤 1 手；否则撤 2 手，回到玩家可走状态。
- `build_record(...)` 生成完整内存记录；落盘前由 `history._encode_record` 压缩。

`mode`：

- `"ai"`：人机，参与评分与 ML。
- `"human"`：局域网真人，不参与 Elo/ML，记录标记 `"md":"h"`。

---

## 5. 评估函数

`xiangqi/evaluation.py`，红方为正。

子力基准：

| 兵种 | 分值 |
| --- | --- |
| 帅/将 | 0 |
| 仕/士 | 200 |
| 相/象 | 200 |
| 马 | 400 |
| 车 | 900 |
| 炮 | 450 |
| 兵/卒 | 100 |

位置分：

- 兵：过河后 `58 + (4-r)*16 + 中心列加成`；未过河按推进程度给 0–42。
- 马：中心加成 `15 - |c-4|*3 - |r-5|*2`，前压额外加分。
- 炮：中心与推进加分。
- 车：中心与推进加分。
- 士：九宫中心略高。
- 象：固定象位略高。

将帅安全：

- 缺士每枚 `-24`，缺象每枚 `-15`。
- 将帅离开底线每行 `-7`。
- 中线 `-3`。
- 行棋方微弱先手 `+5/-5`。

`evaluate_for_side(board, side)` 将红方视角分数翻转给黑方。

---

## 6. 搜索

`xiangqi/search.py`：

```python
@dataclass(frozen=True)
class SearchLimits:
    max_depth: int = 4
    time_ms: int = 1200
    noise_cp: int = 0
    blunder_rate: float = 0.0
    full_root: bool = False

@dataclass
class SearchResult:
    move: Optional[Move]
    score: int
    depth: int
    nodes: int
    elapsed_ms: int
    scores: Dict[Move, int]
    mate_in: Optional[int]
```

`class XiangqiEngine`：

- `tt: Dict[hash, (depth, score, flag, move)]`，上限 240,000 条；超过时清空。
- `killers[64][2]`、`history[(side, from, to)]`。
- `nodes`、`_deadline`、`_stop`。
- `cancel()` 设置停止标志；`clear()` 清空 TT/历史/杀手。

### 6.1 迭代加深

从深度 1 到 `max_depth`：

- 每层调用 `_root_search`；
- 时间到抛 `_TimeUp`，丢弃未完成深度；
- 完成深度后，如果已用时间超过 `time_ms * 0.68` 且深度 ≥ 2，提前结束；
- 找到将杀（`abs(score) >= MATE_BOUND`）立即结束；
- 搜索前保存棋盘快照，结束/异常/取消后恢复，保证 UI 棋盘不被搜索污染。

### 6.2 根节点

- 取所有合法着法并排序。
- `full_root=True` 或存在噪声/漏着率时，根节点全宽搜索；否则用 alpha-beta 窗口。
- 保存每个根着法的分数，供难度扰动和提示使用。
- `_choose_move`：
  - 将杀着法优先；
  - `blunder_rate` 按概率随机选任意根着法（低难度漏着）；
  - `noise_cp > 0` 用 softmax 温度采样；
  - 同分随机，避免每局完全相同。

### 6.3 负极大值搜索

`_negamax`：

1. 节点计数、超时检查；
2. `halfmove >= 120` 返回 0；
3. `ply > 60` 返回静态评估；
4. 被将军且 `ply < 18` 时深度 +1（将军延伸）；
5. `depth <= 0` 进入静态搜索；
6. 查置换表：EXACT 直接返回；LOWER/UPPER 调整窗口；窗口交叉返回；
7. 生成伪合法着法，按 TT/吃子/杀手/历史排序；
8. 逐个 make，过滤自将，递归；
9. alpha 更新、beta 截断，记录杀手与历史；
10. 无合法着法返回 `-MATE + ply`；
11. 写入置换表，标记 EXACT/LOWER/UPPER。

将杀分数用 `_to_tt/_from_tt` 按 ply 调整，避免不同路径将杀距离错误。

### 6.4 静态搜索

`_qsearch`：

- 深度上限 `qdepth >= 6`。
- 被将军时搜索全部伪合法着法；否则只搜索吃子。
- 非将军时先做 stand-pat：`stand >= beta` 直接返回。
- 过滤自将；被将军且无合法着法返回 `-MATE + ply`。
- 减少水平线效应。

### 6.5 着法排序

优先级：

1. TT 着法；
2. 吃子：`1_000_000 + 被吃子价值*16 - 走子价值`（MVV-LVA）；
3. 杀手着法 800,000 / 700,000；
4. 历史启发分数。

### 6.6 共享搜索引擎

`MainWindow` 只创建一个 `XiangqiEngine`，AI 应手和提示共用，跨手保留置换表/历史启发；`_begin_game` 时 `clear()`。搜索线程仍使用独立的棋盘 `copy()`，不共享可变棋盘。

线程安全约定：同一时刻只允许一个搜索 worker；搜索期间 `_busy` 阻止新搜索；取消后等待旧 worker，避免共享 TT 并发写。

---

## 7. 难度系统

`xiangqi/ai.py`：

| 等级 | 名称 | 评分 | 深度 | 时间 | 噪声 | 漏着率 | 根节点全宽 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 入门 | 700 | 1 | 350ms | 260 | 0.22 | 是 |
| 2 | 初级 | 900 | 2 | 550ms | 160 | 0.12 | 是 |
| 3 | 中级 | 1150 | 3 | 900ms | 75 | 0.04 | 是 |
| 4 | 高级 | 1400 | 4 | 1500ms | 15 | 0 | 否 |
| 5 | 大师 | 1650 | 5 | 2200ms | 0 | 0 | 否 |
| 6 | 特级大师 | 1900 | 6 | 3200ms | 0 | 0 | 否 |

`difficulty(level)` 对越界值回退到 3 级；`level_for_rating(rating, offset=20)` 选择最接近 `rating+offset` 的档位。

`AIWorker(QThread)`：

- `result_ready(object, int, str)`：结果、token、模式（`ai`/`hint`）。
- `run()` 调 `engine.search(board, limits)`，异常时发 `None` + `"|error:<msg>"`。
- `MainWindow._on_search_done` 用 token 丢弃过期结果。

---

## 8. 赛后表现分析

`xiangqi/performance.py`：

`analyze_moves(initial_fen, moves, player_side, budget_ms=1200)`：

- 重放整局；只在轮到玩家时分析。
- 每步用 `depth=2`、`time_ms<=90`、`full_root=True` 搜索。
- 实际着法分数与最佳着法分数之差为 loss，封顶 600。
- 单步准确率：`100 * exp(-loss / 260)`。
- 漏着：`loss >= 200`；好棋：`loss <= 25`。
- 总准确率：单步准确率均值。
- 质量分：`2280 - 4.4*ACPL - 620*漏着率`，clamp 400–2250。
- 返回 `analyzed/acpl/accuracy/blunders/blunder_rate/good_moves/quality_rating/details/elapsed_ms`。

时间预算耗尽时提前结束，只统计已分析手数。

---

## 9. 机器学习

`xiangqi/learning.py`，纯 Python。

### 9.1 特征

```python
FEATURE_NAMES = ("acpl", "accuracy", "blunder_rate", "score", "moves")
```

`skill_features(acpl, accuracy, blunder_rate, score, moves)` 输出：

```text
[acpl, accuracy, blunder_rate, score, moves/100]
```

缺失值：

- 缺 ACPL：`(100-accuracy)*2.1`；
- 缺准确率：`100-acpl*0.13`；
- 缺漏着率：0；
- clamp：ACPL 0–900、准确率 0–100、漏着率 0–1、score 0–1、手数 3–300。

### 9.2 岭回归

`RidgeRegressor(l2=1.2, epochs=420, lr=0.06)`：

- 对特征做 z-score 标准化。
- 预测：`b + Σ w_j x_j`。
- 损失：均方误差 + L2 正则。
- 批量梯度下降 420 轮，学习率 0.06。
- `to_dict()/from_dict()` 把均值、标准差、权重、偏置写入 profile，避免每次启动重训。

冷启动：

- 固定种子 `20240517` 生成 180 条先验样本。
- 目标式：

```text
2080 - 4.6*acpl - 3.6*(100-accuracy) - 520*blunder_rate
     + 45*(score-0.5) - 0.4*(moves-60) + N(0,35)
```

- clamp 400–2250。
- 真实样本追加到 `ml.samples`，最多保留 80 条；训练时与先验样本合并。

### 9.3 评分融合

`Profile.record_result`：

1. 计算 Elo 期望：`1/(1+10^((opponent-old)/400))`。
2. K 值：`games<15` 用 32，`<40` 用 24，否则 16。
3. 基础变化 `K*(score-expected)`。
4. 质量分修正：`clamp((quality-old)*0.10, -24, 26)`。
5. 模型预测修正：`clamp((predicted-old)*0.12, -20, 20)`。
6. 总变化 clamp ±60，评分 clamp 400–2400。
7. 更新胜/负/和、连胜、准确率历史（50 条）、最近结果（30 条）。
8. 调用 `observe_game` 更新 ML、难度统计、开局统计，返回下一局推荐档。

### 9.4 难度 bandit

`recommend_level(data, rating)`：

- 前 2 局且无档位数据：回退 `level_for_rating(rating, 10)`。
- 每档统计 `[wins, losses, draws]`。
- Beta(2,2) 平滑胜率：`(wins + 0.5*draws + 2) / (n + 4)`。
- 评分上下文：`(rating - 档位rating) / 350`，经 logit 叠加后 sigmoid。
- 探索奖励：`0.12 / sqrt(n+1)`。
- 目标函数：`abs(adjusted - target) + exploration`，取最小。
- 目标胜率默认 0.5，clamp 0.2–0.8。
- 结果 clamp 1–6。

### 9.5 开局 bandit

- 仅 `level >= 4` 且是 AI 第一手。
- 红方 8 个首着：`b2e2/h2e2/b0c2/h0g2/c3c4/g3g4/c0e2/g0e2`。
- 黑方按红方首着给 3–5 个应手。
- 每个开局键 `r:<红首着或->:<uci>` / `b:<红首着>:<uci>` 记录 `[wins, losses, draws]`。
- UCB：`(wins + 0.5*draws + 1)/(n+2) + 0.18/sqrt(n+1)`；同分按候选顺序微调。
- 只影响第一手；中残局仍由搜索决定。

### 9.6 ML 数据

`profile.json` 的 `ml` 字段：

```json
{
  "version": 1,
  "samples": [{"x": [acpl, accuracy, blunder_rate, score, moves/100], "y": 1234}],
  "levels": {"3": [wins, losses, draws]},
  "openings": {"r:-:b2e2": [wins, losses, draws]},
  "target_win_rate": 0.5,
  "last_prediction": 1234,
  "skill_model": {"means": [], "stds": [], "weights": [], "bias": 0, "trained": true},
  "trained_samples": 6
}
```

- 所有数据本地保存，不上传。
- 删除 `profile.json` 即重置学习记录。

---

## 10. 棋谱与档案

`xiangqi/history.py`。

### 10.1 紧凑记录 v2

每局一个 `records/games/<id>.json`，单行 JSON：

```json
{"f":"xq2","t":1760000000,"d":420,"s":"r","r":["r","checkmate"],"lv":3,
 "rb":1000,"ra":1018,"ac":72.5,"ap":96.3,"bl":2,
 "m":"b2e2h7e7b0c2h9g7","nt":"自动强度"}
```

字段：

| 键 | 含义 |
| --- | --- |
| `f` | 固定 `"xq2"` |
| `t` | 结束 Unix 秒 |
| `d` | 时长秒 |
| `s` | 玩家执子 `r`/`b` |
| `r` | `[winner, reason]` |
| `md` | `"h"` 表示真人；缺省为 AI |
| `lv` | AI 等级（真人无） |
| `au` | 1 表示 auto |
| `rb`/`ra` | 评分前后 |
| `ac`/`ap`/`bl` | 准确率/ACPL/漏着 |
| `if` | 非标准初始 FEN |
| `m` | 连续 UCI 着法串；异常项用 `|` 分隔 |
| `pn`/`an` | 非默认玩家名/对手名 |
| `nt` | 备注 |

刻意不存：每手 FEN、中文记谱、时间戳、耗时、最终 FEN、id（文件名还原）、开始时间（结束时间减时长）、默认名称、rating_delta（前后相减）。

体积：4 手约 160 B（旧版约 2.3 KB）；20/50/100 手约 206/326/526 B。

### 10.2 编解码

- `_encode_record()`：完整记录 → 短键结构。
- `_decode_record()`：按初始 FEN 行棋方和手数奇偶重建每手 `side`；中文记谱由复盘重放还原。
- 兼容旧版：`HistoryStore._compact_legacy_records()` 启动时把 `format="xiangqi-record"` 的旧文件原地压缩，`os.utime` 保留 mtime。
- 写入：`tempfile.mkstemp` → `json.dump(... separators=(",", ":"))` → `os.replace`。
- 淘汰：按 mtime 倒序保留 `records_limit`（默认 300，最小 20）个文件。

### 10.3 Profile

`profile.json` 使用缩进 JSON，原子写入，字段：

```json
{
  "version": 1, "player_name": "棋手",
  "rating": 1000, "peak_rating": 1000,
  "games": 0, "wins": 0, "draws": 0, "losses": 0,
  "win_streak": 0, "best_win_streak": 0,
  "last_auto_level": 2,
  "accuracy_history": [], "recent_results": [],
  "ml": {}, "created_at": "...", "updated_at": "..."
}
```

`Profile` 使用 `copy.deepcopy(PROFILE_DEFAULT)`，避免多个实例共享 `ml` 列表；旧档案缺少 `ml` 时由 `ensure_ml` 补齐。

### 10.4 逐手复盘

逐手回放**不增加任何记录字段**，仍只依赖 v2 的初始 FEN、连续 UCI 着法串、玩家执子和结果：

- `_load_replay(record)` 先完整重放一遍，得到 `_review_full_game`（用于完整棋谱表、总手数、最终结果）。
- 进入复盘时定位到第 0 手（初始局面）；`_review_index` 是当前手数，`_review_total` 是总手数。
- `_show_review_ply(index)` 用 `_review_game_at(index)` 从初始局面重放到第 `index` 手，生成只读 `Game`；不存每手 FEN，也不修改记录文件。
- `_refresh_moves()` 在复盘时显示 `_review_full_game` 的完整棋谱，并高亮第 `index` 手；状态栏显示“第 N / 总手数 手”。
- 棋谱卡上的 `←` / `→` 按钮与同名键盘快捷键调用 `_review_prev/_review_next`；按钮在首手/末手自动禁用。
- `_review_game_at()` 按比例设置 `_ended_perf`，回放时钟显示该手对应的对局时间。
- “新对局”、切换模式或关闭窗口会调用 `_reset_review_ui()`，清除复盘状态、隐藏箭头并禁用快捷键；不会把复盘局面误当成未完成对局归档。

---

## 11. 配置

`xiangqi/config.py`，默认 `config/config.json`：

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `version` | 1 | 配置版本 |
| `player_name` | 棋手 | 昵称 |
| `difficulty` | 3 | 固定难度 1–6 |
| `auto_strength` | false | auto 开关 |
| `player_side` | red | red/black/random |
| `online_port` | 8765 | 上次房间端口 |
| `sound` | true | 音效 |
| `animations` | true | 动画 |
| `show_hints` | true | 合法落点 |
| `show_last_move` | true | 上一步高亮 |
| `auto_save` | true | 自动保存棋谱 |
| `records_limit` | 300 | 最多保留 |
| `window` | 1280×840 | 宽/高/x/y/maximized |

加载时 `_deep_merge` 只接受与默认值同类型的字段，防止配置注入/类型错误。损坏时备份为 `config.broken-YYYYmmdd-HHMMSS.json` 并恢复默认。

---

## 12. 局域网联机

`xiangqi/network.py`，TCP + UTF-8 JSON Lines。

### 12.1 角色与连接

- 房主：`start_host(name, port=8765)`，绑定 `0.0.0.0`，`listen(1)`，后台 accept 线程。
- 连接方：`connect_to(host, port, name)`，后台连接线程，6 秒超时，连接后发 `hello`。
- 默认端口 8765；地址格式 `IP:port`；不支持 IPv6。
- 每个房间 1 名对手；第二名连接收到 `{"type":"error","message":"房间已满"}` 后断开。
- `local_ip()` 用 UDP 8.8.8.8 探测，失败回退 hostname，再回退 `127.0.0.1`。

### 12.2 协议

| type | 方向 | 字段 | 说明 |
| --- | --- | --- | --- |
| `hello` | guest→host | `name` | 加入房间 |
| `start` | host→guest | `side`, `opponent`, `host_side`, `initial_fen` | 分配执色并开局 |
| `move` | 双向 | `uci`, `side` | 走子 |
| `resign` | 双向 | `side` | 认输 |
| `error` | 双向 | `message` | 错误 |
| `leave` | 双向 | 无 | 离开 |

每行一个 JSON 对象，`\n` 结尾，单行上限 64 KiB；非法 JSON/超长行丢弃或断开。

### 12.3 房主权威流程

1. 连接方点击棋子：本地只 `send_move`，不落子，进入等待。
2. 房主收到 `move_received`：检查轮次、UCI、`board.is_legal`，应用后广播同一条 `move`。
3. 连接方收到回显：再次校验并应用，解除等待。
4. 房主本地走子：先应用，再广播。
5. 认输：本机先结束，再发 `resign`；对方收到后结束。
6. 断线/`leave`：`peer_left` → 未结束对局标记 `disconnect`，保存棋谱。

`NetworkSession` 信号：

```python
peer_joined(str)
game_started(object)
move_received(str, str)   # uci, side
resigned(str)
peer_left(str)
error(str)
```

所有 socket 线程为 daemon；Qt 信号跨线程回主线程。发送用 `threading.Lock` 串行化。

### 12.4 限制

- 明文 TCP，无加密/身份认证，仅适合可信局域网。
- 无 NAT 穿透/中继；跨网段需端口映射。
- 房主是单点，房主退出即对局中断。
- 无观战、重连、聊天。

---

## 13. UI 与交互

### 13.1 窗口

`MainWindow(QWidget)`：

- `Qt.FramelessWindowHint` + `WA_TranslucentBackground`，自绘圆角卡片。
- 最小 1000×680，默认 1280×840；四边四角 `ResizeHandle` 拖拽缩放。
- F11 全屏；最大化时隐藏手柄、去掉外边距/阴影。
- 窗口几何保存到 `config.window`，恢复时 clamp 到可用屏幕。
- 标题栏自绘最小化/最大化/关闭。

### 13.2 模式与对局流程

1. 启动 220ms 后 `StartModeDialog`：人机/真人。
2. 人机：`NewGameDialog`（红/黑/随机 + 难度下拉，首项自动）→ `_begin_game`。
3. 真人：`OnlineSetupDialog`（创建/连接、昵称、端口/地址、房主执色）→ `RoomWaitDialog`。
4. 房主收到 `peer_joined` → `start_game(host_side)` → `_begin_human_game`。
5. 连接方收到 `game_started` → `_begin_human_game`。

`_begin_game(player_side, level, auto_mode, mode="ai", opponent=None, initial_fen=None)` 初始化 `Game`、棋盘、状态、时钟；人机 AI 先手 650ms 后启动。

### 13.3 落子与 AI 调度

- `_on_player_move(frm,to)`：校验轮次/忙碌/分析；真人客机只发送；否则 `apply_move` → 音效 → `_refresh_all` → 动画 → `_after_move`。
- `_after_move`：结束→`_finish_game`；真人→刷新交互；AI 轮次→300ms 后 `_start_ai`；否则交给玩家。
- `_start_ai`：Lv.4+ 第一手先尝试 `choose_opening`，命中则 240ms 后直接应用；否则创建 `AIWorker`。
- 搜索完成：`_on_search_done` 校验 token，至少延迟到 380ms 再落子，避免闪烁。
- 提示：`550ms`、`depth=4`、`full_root=True`，在棋盘画箭头 6.5 秒。
- 悔棋：撤销玩家+AI 两手，取消搜索/分析，重置结算标志。
- 认输：确认后结束，真人发送 `resign`。

### 13.4 棋盘绘制与动画

`BoardWidget`：

- 自绘木纹渐变、九宫、楚河汉界、炮/兵位标记、坐标。
- 红方视角：`row 0` 在上；黑方视角翻转行列。
- 选中：蓝色圆环 + 合法点；上一步：半透明方框；将军：红色脉冲环；提示：绿色箭头。
- `move_requested(int,int)` 只发坐标，规则由 `MainWindow/Game` 校验。

动画：

- `animate_move(record, duration=180, on_finished)`：
  - `QVariantAnimation` 0→1，`QEasingCurve.InOutCubic`；
  - 时长 clamp 100–300ms；
  - 默认 180ms；
  - 轨迹线 + 5 个渐隐残影 + 被吃子淡出 + 移动子轻微放大；
  - 抛物线抬升 `sin(pi*t)*cell*0.08`；
  - 动画结束 `QTimer.singleShot(0, callback)`，再推进回合。
- 动画期间忽略鼠标；`stop_move_animation` 在悔棋/认输/结束/切局时调用。
- `fade_in_widget(widget,duration=180,delay=0,start=0.0)`：QGraphicsOpacityEffect + QPropertyAnimation，结束移除 effect。
- 界面淡入：棋盘卡 190ms/0ms，侧栏 190ms/45ms；对话框 170ms；联机页切换 150ms。
- 设置项 `animations` 关闭后立即落子。

### 13.5 对话框

- `StartModeDialog`：人机/真人 ModeCard。
- `NewGameDialog`：执红/执黑/随机；难度 QComboBox（0=自动，1–6）。
- `OnlineSetupDialog`：创建/连接 QStackedWidget；房主端口/执色，连接地址；校验地址。
- `RoomWaitDialog`：地址、状态、复制、错误、取消。
- `SettingsDialog`：昵称、音效、落点、上一步、动画、自动保存、保留数量、模型摘要。
- `HistoryDialog`：时间/对手/结果/回合/评分/用时；复盘/删除/清空。
- `GameOverDialog`：胜/负/和；评分、准确率、ACPL、手数；再来一局/查看棋谱/关闭；真人对战隐藏再来一局。
- `MessageDialog.confirm()` 统一确认框。

### 13.6 音效

`ui/sound.py` 首次播放时在 `assets/sounds` 合成 22050Hz/16bit/mono WAV：move/capture/check/win/lose/select；`QSoundEffect` 播放，`sound` 配置关闭。

---

## 14. 线程模型与一致性

- 主线程：Qt 事件、棋盘、动画、配置、记录。
- `AIWorker` / `AnalysisWorker`：QThread，搜索/分析。
- `NetworkSession`：accept/connect/reader daemon 线程，信号回主线程。
- 关键防护：
  - `_ai_token`、`_analysis_token`、`_game_seq` 丢弃过期结果；
  - `_busy` 阻止重复搜索/落子；
  - 搜索前 `board.copy()`，结果回主线程再 `apply_move`；
  - `_close_session` 先 `blockSignals` 再关闭；
  - 关闭窗口时取消 worker、停动画、保存未完成对局。

---

## 15. 测试与验证

测试命令：

```powershell
$env:PYTHONIOENCODING = "utf-8"
python -X utf8 -m unittest discover -s tests -v
```

当前 **33 项测试**：

- `tests/test_board.py`：初始 perft、飞将、马腿、象眼、炮架、FEN 往返、将死。
- `tests/test_game.py`：中文记谱、黑方着法、双车前后、将死、悔棋、三次重复、认输。
- `tests/test_config_history.py`：配置默认/嵌套/损坏备份、Elo、紧凑记录往返、旧格式迁移、真人记录。
- `tests/test_learning.py`：岭回归拟合/序列化、特征 clamp、评分单调性、难度 bandit、开局合法性、学习持久化。
- `tests/test_network.py`：握手、互补执色、双向 move、地址解析。

实测：

- `compileall` 通过。
- 33/33 测试通过（约 0.44s）。
- 模拟 8 局强胜：1000→1401，auto 3→4。
- 模拟 8 局弱负：1000→698，auto 3→1。
- 初始 perft(1..3)=44/1920/79666。

---

## 16. 性能与限制

- 纯 Python 搜索约 3–5 万节点/秒；高难度实际 3–4 层，受机器与局面影响。
- 置换表上限 24 万条；共享 engine 提升中后盘复用，但会占用内存。
- 机器学习是轻量在线模型：
  - 180 条合成先验 + 最多 80 条真实样本；
  - 不是深度神经网络，不训练百万棋谱；
  - 开局 bandit 只覆盖固定候选，限于 AI 第一手。
- 赛后分析每步最多 90ms，默认总预算 1200ms；超时只分析部分手数。
- 联机为明文局域网直连，无公网穿透/重连/观战。
- 无残局库/开局库大表；棋力提升主要来自搜索、评估、共享 TT 和开局偏好。

---

## 17. 扩展建议

1. **搜索**：置换表按年龄替换、空着裁剪、Late Move Reduction、PVS、更多评估特征。
2. **机器学习**：把开局 bandit 扩展到前 6–10 手；用真实棋谱训练；加入对手风格特征。
3. **UI**：棋盘翻转动画、棋谱逐步播放、拖拽落子、音效音量。
4. **联机**：房间号/中继服务器、断线重连、观战、聊天、TLS。
5. **记录**：按开局/结果筛选，导出 PGN，统计胜率曲线。

---

## 18. 关键常量速查

```text
ROWS=10, COLS=9, CELLS=90
RED=0, BLACK=1
KING=1, ADVISOR=2, ELEPHANT=3, HORSE=4, ROOK=5, CANNON=6, PAWN=7
PIECE_VALUES: K0 A200 B200 N400 R900 C450 P100
MATE=1_000_000, MATE_BOUND=900_000, INF=2_000_000
默认端口 8765
棋谱上限 300（最小 20）
ML 样本上限 80
搜索 TT 上限 240_000
动画 180ms（100–300ms）
默认窗口 1280×840，最小 1000×680
```

---

## 19. 运行与数据位置

```powershell
cd "D:\我的\DSH\软件开发\游戏\中国象棋"
python -m pip install -r requirements.txt
python main.py
```

- 配置：`config/config.json`
- 档案：`records/profile.json`
- 棋谱：`records/games/*.json`
- 未捕获异常：`config/error.log`
- 删除 `records/profile.json` 会重置评分、难度统计、ML 模型和开局统计。
