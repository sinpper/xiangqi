# 中国象棋 · 移动端（Kivy）

这是桌面版 `PyQt5` 之外独立重构的移动端，目标是把现有规则、AI、棋谱和联机能力复用到 Android APK，并通过鸿蒙 4.0 的安卓兼容层安装。桌面版文件不受影响。

## 当前功能

- 人机对战：执红 / 执黑 / 随机，Auto 首位 + 6 档固定难度。
- 真人对战：局域网创建房间 / 连接服务器，房主随机或指定执色。
- 完整中国象棋规则：马腿、象眼、炮架、飞将、将死/困毙、三次重复、60 回合自然限着。
- 悔棋、提示、认输、计时。
- 本地棋谱：单行紧凑 JSON，逐手回放（← / →）。
- Win11 风格移动界面：卡片、圆角、开关、淡入动画。
- 轻量机器学习强度：赛后表现评分、档位 bandit、开局 bandit。

## 本地运行（Windows / Linux 桌面调试）

```bash
cd mobile
python -m pip install -r requirements.txt
python main.py
```

Windows 也可以直接双击 `run.bat`。

首次运行会创建本机配置与棋谱目录。开发时可指定独立目录，避免写系统目录：

```bash
# Windows PowerShell
$env:XIANGQI_HOME="$PWD\dev-home"
$env:KIVY_HOME="$PWD\.kivy"
python main.py
```

## 构建 APK

### 已构建产物

GitHub Actions 已成功构建 debug APK：

```text
xiangqi-1.0.0-arm64-v8a-debug.apk
大小：30,470,448 字节
SHA-256：8B6B29461F62831A1FF72026184031B241C3D3BE9DCC518B1A47D7E843AA315D
```

公开下载（无需 GitHub 登录）：

```text
https://github.com/sinpper/xiangqi/releases/download/v1.0.0-debug/xiangqi-1.0.0-arm64-v8a-debug.apk
```

Release 页面：<https://github.com/sinpper/xiangqi/releases/tag/v1.0.0-debug>。

### 前置条件

Buildozer 需要 **Linux**（推荐 Ubuntu 22.04 WSL2）、Python 3、JDK 17、Android SDK/NDK。Windows 原生环境无法直接构建；仓库同时提供已配置的 `buildozer.spec` 和 GitHub Actions 工作流。

### WSL2 / Ubuntu 示例

```bash
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
    pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
pip3 install --user buildozer cython
cd mobile
buildozer -v android debug
```

产物：

```text
bin/xiangqi-1.0.0-arm64-v8a-debug.apk
```

安装到已开启“USB 调试”的安卓/鸿蒙 4.0 设备：

```bash
adb install -r bin/xiangqi-1.0.0-arm64-v8a-debug.apk
```

也可以把 APK 传到手机，在“设置 → 安全 → 安装未知来源应用”中允许文件管理器安装。

### GitHub Actions 云端构建

仓库已带 `.github/workflows/build-android.yml`。在 **Actions → Build Android APK → Run workflow** 运行，成功后在该次运行的 **Artifacts** 下载 `xiangqi-debug-apk`。这条路径不需要本机安装 WSL 或 Android SDK。

更完整的构建、签名校验、adb 安装和故障排查见 [BUILD_APK.md](BUILD_APK.md)。

### 鸿蒙 4.0 说明

- 鸿蒙 4.0 仍保留 Android 兼容层，可安装 APK。
- **HarmonyOS NEXT 不再支持 APK**，只能使用 HAP，需 ArkTS 原生重写。
- 若手机提示“纯净模式/外部来源应用”，需在系统设置中允许安装。

## 目录

```text
mobile/
├─ main.py
├─ run.bat
├─ build_apk.sh
├─ buildozer.spec
├─ BUILD_APK.md
├─ requirements.txt
├─ tests/             # 移动端核心回归测试
├─ assets/
│  ├─ fonts/NotoSansSC.ttf
│  └─ icons/app.png
├─ xiangqi/          # 规则、AI、棋谱、ML、联机协议
└─ ui/               # Kivy 页面与控件
   ├─ app.py
   ├─ home.py
   ├─ game.py
   ├─ board.py
   ├─ records.py
   ├─ settings.py
   ├─ newgame.py
   └─ online.py
```

## 测试

移动端核心回归（不依赖图形环境）：

```bash
python -m unittest discover -s tests -v
```

当前 4 项：真人记录往返、紧凑记录体积、输棋不涨分、赢棋不降分。桌面版另有 33 项测试。

## 已知限制

- 当前电脑没有 Android SDK/NDK，**未实际产出 APK**；`buildozer.spec` 已准备，需在 Linux/WSL/CI 中执行构建。
- 移动端联机协议已接入，但双真机联机仍需在局域网环境实测。
- 字体 `NotoSansSC.ttf` 约 17.7 MB，后续可按实际汉字做 subset 减小 APK。
- 音效开关已保留，移动端音效资源尚未接入。

## 截图

| 首页 | 人机对局 |
|---|---|
| ![首页](../screenshots/30-mobile-home.png) | ![对局](../screenshots/31-mobile-game.png) |

| 结算 | 新对局 |
|---|---|
| ![结算](../screenshots/33-mobile-result.png) | ![新对局](../screenshots/35-mobile-newgame.png) |

| 棋谱记录 | 逐手回放 |
|---|---|
| ![棋谱](../screenshots/37-mobile-records.png) | ![回放](../screenshots/34-mobile-replay-step.png) |

| 设置 | 联机 |
|---|---|
| ![设置](../screenshots/36-mobile-settings.png) | ![联机](../screenshots/38-mobile-online.png) |
