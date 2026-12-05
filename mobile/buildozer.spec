[app]
title = 中国象棋
package.name = xiangqi
package.domain = com.example

source.dir = .
source.include_exts = py,png,jpg,jpeg,ttf,json,atlas
source.exclude_dirs = tests,__pycache__,screenshots,.kivy,.buildozer
source.exclude_patterns = smoke_*.py,*.err,README.md

version = 1.0.0

requirements = python3,kivy==2.3.2

# 固定 python-for-android 版本，避免 master 分支选择未发布的
# build-tools;38.0.0rc1（SDK 中实际名称是 38.0.0-rc1）。
p4a.branch = v2024.01.21

orientation = portrait
fullscreen = 0
presplash.color = #F3F3F3
icon.filename = %(source.dir)s/assets/icons/app.png

android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.build_tools = 34.0.0
android.ndk = 25b
android.archs = arm64-v8a
android.allow_backup = False
android.accept_sdk_license = True

# 签名（正式发布时取消注释并填入自己的 keystore）
# android.release_artifact = aab
# android.debug_artifact = apk
# android.keystore = %(source.dir)s/../xiangqi.keystore
# android.keyalias = xiangqi

[buildozer]
log_level = 2
warn_on_root = 1
