# 中国象棋 · Win11 风格人机 / 联机对弈

一个纯 Python + PyQt5 实现的中国象棋桌面游戏。启动时可选择 **人机对战** 或 **真人对战**；人机支持红/黑/随机执子、6 档强度与基于轻量机器学习的 auto 自动匹配；真人支持局域网创建房间或连接好友，房主可随机或指定执色。默认窗口启动，支持全屏、最大化与自由缩放，界面采用 Win11 浅色云母卡片风格，并带 0.18 秒左右的棋子移动轨迹、残影与面板淡入过渡。

![真人联机对局](screenshots/15-online-game.png)

技术设计、算法、协议和数据格式详见：[TECHNICAL.md](TECHNICAL.md)。

## 功能

| 需求 | 实现 |
| --- | --- |
| 启动选择模式 | 启动弹出「开始对局」：人机对战 / 真人对战，两张模式卡片；取消则退出 |
| 窗口 / 全屏 / 任意缩放 | 默认 1280×840，自绘 Win11 标题栏；F11 或侧栏“全屏”；四边四角拖拽缩放；恢复上次窗口位置与大小 |
| 人机对战 | 执红 / 执黑 / 随机分配；电脑强度改为下拉栏，**“自动”固定第一项**，后接 1–6 档 |
| auto 自动强度 | 每局用轻量岭回归从 ACPL、准确率、漏着率估算表现评分，再由难度 bandit 自动挑档；下拉栏选“自动”即启用 |
| 真人对战 | 局域网 TCP 直连：一台电脑“创建房间”，另一台“连接服务器”；房主可随机分配、指定自己执红或执黑 |
| 本地对局记录 | `records/games/*.json` 单行紧凑格式，只保存元数据、评分与 UCI 着法串；`records/profile.json` 保存评分与战绩 |
| config 配置 | `config/config.json`（JSON，UTF-8），原子写入；损坏时备份并恢复默认 |
| Win11 风格 | 浅色云母质感、圆角卡片、Segoe UI / 微软雅黑、蓝色强调色、下拉框 / 开关 / 棋子木纹 |
| 动画过渡 | 棋子移动轨迹、残影与被吃棋子淡出（0.18s）；启动面板、棋盘/侧栏、对话框与联机页切换淡入（0.12–0.19s）；可在设置中关闭 |

## 运行

要求 **Python 3.9+**，依赖只有 PyQt5。

```powershell
cd "D:\我的\DSH\软件开发\游戏\中国象棋"
python -m pip install -r requirements.txt
python main.py
```

Windows 下也可以直接双击 `run.bat`（无控制台窗口，使用 `pythonw` 启动）。

> 如果双击后没有反应，请先在终端运行 `python main.py` 查看错误；未捕获异常会追加写入 `config/error.log`。

## 移动端（Android / 鸿蒙 4.0）

移动端在 `mobile/` 目录单独重构，使用 Kivy，复用同一套规则、AI、机器学习、紧凑棋谱和局域网协议。它不依赖 PyQt5。

```powershell
cd mobile
python -m pip install kivy==2.3.2
python main.py
```

构建 APK 需要 Linux/WSL + Android SDK/NDK + Buildozer：

```bash
cd mobile
pip install buildozer cython
buildozer -v android debug
```

详细步骤、鸿蒙 4.0 安装说明和已知限制见 [mobile/README.md](mobile/README.md)。

## 对战模式

### 人机对战

1. 启动后选择“人机对战”，点击“继续”。
2. 在新对局弹窗中选择执红、执黑或随机分配。
3. 在“电脑强度”下拉栏选择“自动 · 按近期表现匹配”，或固定 1–6 档。
4. 点击“开始对局”。

侧栏的强度下拉与弹窗一致：第一项为自动，选择后锁定为动态匹配；选择固定档位后立即生效。

### 真人对战（局域网）

1. 两台电脑需在同一局域网，且本机防火墙允许 Python 访问专用网络。
2. **房主**选择“创建房间”，填写昵称、端口（默认 `8765`）和执色分配：
   - 随机分配（推荐）：连接成功时随机决定房主执红或执黑；
   - 我执红 / 我执黑：房主指定自己的颜色，连接方自动获得另一色。
3. 房主把窗口中显示的 `本机IP:端口` 发给好友。
4. **好友**选择“连接服务器”，填写该地址与昵称，点击“连接服务器”。
5. 房主窗口显示“等待对手加入”，连接成功后双方自动进入棋局。

说明：

- 这是点对点联机，不需要额外服务器进程；“连接服务器”即连接房主创建的房间。
- 当前每个房间支持 **一名对手**。
- 房主是权威端：连接方走子先发送给房主，房主校验并落子后回显，双方棋盘保持同步。
- 联机对局不支持悔棋、提示和电脑强度；断线会结束对局并按“对局中断”保存棋谱。
- 若连接失败，请确认地址、端口、两台电脑在同一网段，并检查 Windows 防火墙。

## 操作

- **走棋**：点击己方棋子，蓝色圆点表示可走位置；再点击目标格。点击空白处或按 Esc 取消选择。
- **快捷键**：`Ctrl+N` 新对局 / 退出房间，`Ctrl+Z` 悔棋，`Ctrl+H` 提示，`F11` 全屏，`Esc` 退出全屏 / 取消选择；复盘时 `←` / `→` 上一步 / 下一步。
- **人机悔棋**：撤销玩家上一手及电脑的应手；AI 先手时也会回到玩家可走的状态。
- **提示**：人机模式调用引擎搜索 550ms，在棋盘上画出推荐着法。
- **认输**：确认后结束本局；人机局计入评分，联机局不计入人机评分。
- **棋谱**：完成对局自动保存；在“棋谱”中可复盘、删除单局或清空记录。
- **逐手复盘**：从棋谱打开对局后进入初始局面，按 `←` / `→` 或棋谱卡上的箭头逐手回放；完整棋谱始终显示，当前手高亮，步数显示为“第 N / 总手数 手”。
- **自动强度**：人机局结束后按最新评分选择下一局等级。

## 动画效果

- **棋子移动**：约 0.18 秒的平滑位移，带轻微抛物线抬升、虚线轨迹和渐隐残影；被吃棋子会缩小淡出，落点有柔和阴影。
- **界面过渡**：启动对局、棋盘与侧栏、通用对话框、联机“创建房间 / 连接服务器”切换均使用 0.12–0.19 秒淡入。
- 动画统一收在 `BoardWidget` 与 `fade_in_widget()` 内；落子逻辑会在动画结束后才推进回合，AI 连续走子也不会重叠。
- 设置 → “界面动画” 可随时关闭；关闭后立即落子，不影响任何规则或联机同步。

## 棋谱文件格式

- 每局一个 `.json` 文件，采用**单行紧凑 JSON**：短键名、无缩进、无多余空白。
- 不再逐手保存中文记谱、FEN、时间戳和用时；只保留 UCI 着法串，例如 `"m":"b2e2h7e7b0c2h9g7"`。复盘时按初始局面重放，中文记谱和局面自动还原。
- 逐手回放不额外写入每手局面或快照，仍复用同一条 UCI 串，因此记录文件体积不变。
- 评分、准确率、ACPL、AI 等级、结果、初始 FEN（仅非标准局面）等必要信息保留；起始时间由结束时间与时长推算。
- 联机记录用 `"md":"h"` 标记 `mode=human`，不写入 AI 等级，也不参与 Elo 更新。
- 旧版完整记录在打开记录库时自动原地压缩，并保留原文件修改时间，不影响棋谱淘汰顺序。
- 同一局 4 手记录：旧版约 2.3 KB，新格式约 160 B；着法越多，差距越大。

## 对局规则

- 完整实现帅/将、仕/士、相/象、马、车、炮、兵/卒的走法与限制（马腿、象眼、炮架、九宫、过河兵、飞将）。
- 将死、困毙判负；三次重复局面、连续 60 回合无吃子判和；支持认输与未完成对局归档。
- 中文记谱：红方中文数字、黑方阿拉伯数字，支持同线双车的“前/后”区分。

## 强度与机器学习

### 评分与表现模型

- 本地评分初始 **1000**，使用 Elo（K=32/24/16），并叠加表现分修正，单局变化限制在 ±60。
- 每局结束把五项特征送给**纯 Python 岭回归**（`xiangqi/learning.py`，无需 numpy / PyTorch）：
  `ACPL`、`准确率`、`漏着率`、`本局得分`、`手数`。
- 模型用 180 条可解释先验样本冷启动，之后每局增量追加样本（最多保留 80 局）并重新拟合；预测值只对 Elo 做 ±20 的小幅校正，避免少量对局导致评分剧烈跳动。
- 设置页会显示“AI 学习模型 · 样本 N 局 · 表现评分 X · 目标胜率 50%”。

### auto 难度 bandit

- 每个难度档记录玩家在该档的 `[胜, 负, 和]`，用 Beta(2,2) 平滑胜率，再叠加玩家评分相对该档 rating 的 logistic 上下文。
- auto 目标胜率默认 50%，同时给未充分探索的档位一点 UCB 奖励，避免长期卡在同一档。
- 首两局没有档位数据时回退到 `level_for_rating()`；有对局后完全由“模型评估 + 实际胜负”共同决定。
- 示例（本地模拟）：连续 8 局战胜 Lv.3，auto 从 Lv.3 升到 Lv.4；连续 8 局负于 Lv.3，auto 降到 Lv.1。

### 开局 bandit 与棋力

- 高难度（Lv.4–6）只在 AI 的第一手启用**开局偏好学习**：从常见合法开局中按 UCB 选择，记录该开局的胜负，后续偏向对当前玩家更有效的选择。
- 开局库只影响第一手，中残局仍由 alpha-beta 搜索决定，保证不会为了“学习”牺牲战术强度。
- 搜索为纯 Python alpha-beta：迭代加深、置换表、杀手/历史启发、静态搜索、将军延伸；高等级在普通机器上通常达到 3–4 层。
- 所有模型数据只保存在本地 `records/profile.json` 的 `ml` 字段，不上传网络；删除该文件即可重置学习记录。

## 配置说明

`config/config.json` 首次运行自动创建。常用字段：

| 字段 | 说明 |
| --- | --- |
| `player_name` | 玩家昵称 |
| `difficulty` | 固定强度 1–6 |
| `auto_strength` | 是否启用自动强度 |
| `player_side` | `red` / `black` / `random`，人机新对局默认执子 |
| `online_port` | 上次创建房间使用的端口 |
| `sound` | 音效开关 |
| `show_hints` | 选中棋子时显示合法落点 |
| `show_last_move` | 高亮上一步 |
| `animations` | 是否启用棋子移动轨迹、残影与界面淡入动画 |
| `auto_save` | 对局结束自动保存棋谱 |
| `records_limit` | 本地最多保留棋谱数，超出删除最旧 |
| `window` | 宽、高、x、y、是否最大化 |

配置文件采用临时文件 + `os.replace` 原子写入；若 JSON 损坏，会生成 `config.broken-时间戳.json` 备份并恢复默认配置。

## 目录结构

```text
中国象棋/
├─ main.py                 启动入口
├─ run.bat                 Windows 双击启动
├─ requirements.txt
├─ config/config.json      运行配置（自动生成）
├─ records/                本地棋谱与棋力档案（自动生成）
│  ├─ profile.json
│  └─ games/*.json
├─ assets/sounds/          首次播放时合成的音效
├─ assets/ui/              下拉箭头等界面小图标
├─ screenshots/            界面截图
├─ tests/                  规则、对局、配置、档案与网络测试
└─ xiangqi/
   ├─ board.py             棋盘、走法、FEN、Zobrist
   ├─ constants.py         常量、坐标、预计算表
   ├─ evaluation.py        局面评估
   ├─ search.py            alpha-beta 搜索
   ├─ ai.py                难度与等级映射
   ├─ notation.py          中文记谱
   ├─ game.py              对局状态、悔棋、结果、人机/真人模式
   ├─ performance.py       赛后逐手分析
   ├─ learning.py         岭回归表现评分、难度 bandit、开局 bandit
   ├─ history.py           棋谱与 Elo 档案
   ├─ network.py           局域网房间、TCP JSON Lines 协议
   ├─ config.py            JSON 配置
   ├─ app.py               QApplication 入口
   └─ ui/
      ├─ theme.py          Win11 配色、QSS、字体、图标
      ├─ widgets.py        标题栏、开关、棋盘、棋子、Toast
      ├─ dialogs.py        模式选择 / 新对局 / 联机 / 设置 / 棋谱 / 结算
      ├─ sound.py          音效合成与播放
      └─ main_window.py    主窗口与对局流程
```

## 测试

```powershell
$env:PYTHONIOENCODING = "utf-8"
python -X utf8 -m unittest discover -s tests -v
```

当前共 **33 个测试**，覆盖初始局面 perft、马腿/象眼/炮架/飞将、将死、困毙、重复和棋、中文记谱、悔棋、认输、配置读写与损坏恢复、紧凑棋谱保存/读取/旧格式迁移、真人记录往返、Elo 更新、岭回归拟合、表现评分单调性、难度 bandit、开局合法性与学习状态持久化，以及局域网主机/客户端握手、互补执色与着法同步。

## 界面截图

| 启动模式 | 人机新对局 |
| --- | --- |
| ![启动模式](screenshots/12-start-mode.png) | ![人机新对局](screenshots/13-new-game.png) |

| 创建房间 | 真人联机对局 |
| --- | --- |
| ![创建房间](screenshots/14-online-host.png) | ![联机对局](screenshots/15-online-game.png) |

| 棋谱记录 | 对局结算 |
| --- | --- |
| ![棋谱](screenshots/05-history.png) | ![结算](screenshots/06-game-over.png) |

小窗口（1000×700）下右侧自动出现滚动条，棋盘按可用高度等比缩放：

![小窗口](screenshots/07-small.png)

棋子移动中的轨迹与残影：

![棋子移动动画](screenshots/19-move-animation.png)

设置中的“界面动画”开关：

![动画设置](screenshots/20-settings-animation.png)

机器学习表现模型与难度建议（设置页摘要）：

![机器学习设置](screenshots/22-ml-settings.png)

auto 模式下模型评估与自动选档：

![机器学习 auto](screenshots/23-ml-auto-game.png)

逐手复盘：完整棋谱保留，当前手高亮，箭头控制上一步/下一步：

![逐手复盘](screenshots/24-replay-step.png)

移动端（独立 `mobile/` Kivy 工程，详见 [mobile/README.md](mobile/README.md)）：

| 移动端首页 | 触屏对局 |
| --- | --- |
| ![移动端首页](screenshots/30-mobile-home.png) | ![触屏对局](screenshots/31-mobile-game.png) |

| 移动端结算 | 逐手回放 |
| --- | --- |
| ![移动端结算](screenshots/33-mobile-result.png) | ![移动端回放](screenshots/34-mobile-replay-step.png) |


## Android APK

Kivy 移动端位于 [mobile/](mobile/)，已由 GitHub Actions 成功构建 arm64-v8a debug APK：

- 下载：[xiangqi-1.0.0-arm64-v8a-debug.apk](https://github.com/sinpper/xiangqi/releases/download/v1.0.0-debug/xiangqi-1.0.0-arm64-v8a-debug.apk)
- Release：[v1.0.0-debug](https://github.com/sinpper/xiangqi/releases/tag/v1.0.0-debug)
- SHA-256：`92B0A5DE5225D1023951DBD02B01B74F53C75669628A8CDAE6AFB6E6F9C0E36E`
- 适用：Android 7.0+ / arm64-v8a；鸿蒙 4.0 的安卓兼容层可安装，HarmonyOS NEXT 不支持 APK。

构建说明见 [mobile/BUILD_APK.md](mobile/BUILD_APK.md)。


## Windows 单文件 EXE（免安装）

已生成**单文件**版本，目标电脑不需要安装 Python/PyQt5：

- 下载：[Xiangqi.exe](https://github.com/sinpper/xiangqi/releases/download/v1.0.0-win64/Xiangqi.exe)
- Release：[v1.0.0-win64](https://github.com/sinpper/xiangqi/releases/tag/v1.0.0-win64)
- 构建产物：`dist/Xiangqi.exe`（39,208,448 B，本仓库不提交二进制，运行 `build_exe.bat` 生成）
- SHA-256：`647ACCD8F1E27966669971760E033A14DBFED62EB76E24A31D46CC7CE9372958`
- 要求：Windows 10/11 x64；系统自带 .NET Framework 4.8
- 分发时**只拷贝这一个 `Xiangqi.exe` 即可**。

首次运行会在 EXE 同目录自动创建 `Xiangqi_runtime/`，把内置运行环境解压到其中；配置与棋谱位于：

```text
Xiangqi_runtime/app/config/config.json
Xiangqi_runtime/app/records/
```

之后再次启动会复用已解压的运行环境，不会重复解压。删除 `Xiangqi_runtime/` 即可恢复首次运行状态（会丢失本地配置/棋谱）。如果 EXE 所在目录不可写，启动器会回退到 `%LOCALAPPDATA%\Xiangqi\1.0.0`。

重新打包运行：

```bat
build_exe.bat
```

脚本会先构建 onedir 载荷，再将其嵌入 C# 启动器，生成 `dist\Xiangqi.exe`。启动器源码在 `launcher/Launcher.cs`。

