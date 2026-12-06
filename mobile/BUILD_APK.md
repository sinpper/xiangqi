# 构建中国象棋 Android APK

移动端代码在 `mobile/`，APK 由 Kivy + Buildozer 构建。仓库只保留源码与构建配置；按当前要求，预编译 APK 和 Release 已删除。

## 当前状态

| 项目 | 状态 |
|---|---|
| Kivy 移动端工程 | 已完成 |
| 本地 Windows 调试 | 已完成 |
| `buildozer.spec` | 已配置 |
| 核心回归测试 | 4 项通过 |
| APK 实际编译 | 已由 GitHub Actions 验证；当前仓库不保留产物 |
| 真机安装 | 尚未执行（当前无 Android 设备） |

需要安装包时，按下方 GitHub Actions 或 Linux/WSL 步骤重新构建；本文不再提供预编译下载地址。

## 路径 A：GitHub Actions（推荐）

仓库自带 [`.github/workflows/build-android.yml`](../.github/workflows/build-android.yml)。

1. 打开 **Actions → Build Android APK**。
2. 点击 **Run workflow**。
3. 等待测试和 APK 构建完成。
4. 在该次运行页面底部 **Artifacts** 下载 `xiangqi-debug-apk`。

产物：

```text
xiangqi-1.0.0-arm64-v8a-debug.apk
```

## 路径 B：WSL2 / Ubuntu 本地构建

前置：Ubuntu 22.04、JDK 17、Python 3、Android SDK/NDK（Buildozer 会自动下载 SDK/NDK）。

```bash
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip \
    autoconf libtool pkg-config zlib1g-dev \
    libncurses5-dev libncursesw5-dev cmake libffi-dev libssl-dev

cd mobile
python3 -m pip install --user buildozer cython
./build_apk.sh
```

或者：

```bash
buildozer -v android debug
```

## 验证 APK

```bash
# 查看包信息（需要 build-tools）
aapt dump badging bin/xiangqi-1.0.0-arm64-v8a-debug.apk

# 校验签名
apksigner verify --verbose bin/xiangqi-1.0.0-arm64-v8a-debug.apk

# 安装到已开启 USB 调试的设备
adb install -r bin/xiangqi-1.0.0-arm64-v8a-debug.apk
```

## 鸿蒙 4.0 安装

1. 把 APK 传到手机。
2. 设置 → 安全 → 安装未知来源应用，允许文件管理器安装。
3. 若开启“纯净模式”，先关闭或选择“仍要安装”。

鸿蒙 4.0 保留 Android 兼容层，可以安装 APK；**HarmonyOS NEXT 不支持 APK**，只能使用 HAP 原生应用。

## 常见构建问题

- `buildozer: command not found`：确认 `~/.local/bin` 在 `PATH` 中，或使用 `python3 -m buildozer`。
- 首次构建很慢：需要下载 Android SDK、NDK、Python-for-Android 和 Kivy 依赖，通常 20–60 分钟。
- 磁盘不足：至少预留 15 GB。
- 网络问题：Buildozer 需要访问 GitHub、Google 的 SDK/NDK 下载地址。
- 只构建 arm64：`android.archs = arm64-v8a` 已写入 spec；如需 32 位模拟器，可改为 `arm64-v8a, armeabi-v7a`。

## 说明

APK 已由 CI 验证可构建；按当前“只保留源代码、不重新打包”的要求，本地 `artifacts/`、`bin/` 与 GitHub Release 均已删除。需要安装包时使用 GitHub Actions artifact 或重新运行 Linux/WSL 构建。
