"""
生成 update.json（发布新版本时跑一次）
用法：
    python make_update.py                 # 自动读当前版本和文件哈希
    python make_update.py 2.3 "修了登录卡顿" "商店加了深色图标"

生成的 update.json 和 main_os.py 等文件一起传到 GitHub 仓库根目录即可。
"""

import json
import os
import sys

# 脚本挪进了 tools\，要先把上一级（程序根目录）放进 sys.path 才能 import updater
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from updater import current_version, sha256_of, detect_joke_versions

# 要发布的系统模块（精确清单，避免把同目录下的作业脚本一起打包）
# 以后新增模块时，在这里加一行即可
PUBLISH_FILES = [
    "main_os.py",
    "apps_core.py",       # 基础工具 / Python 编辑器 / Defender / 更新日志 / 浏览器 / 天气 / 网络 / 积木编程
    "apps_games.py",      # 猛鬼宿舍 + 植物大战僵尸
    "dorm_tech.py",       # 猛鬼宿舍的科研中心（独立模块）
    "dorm_lan.py",        # 猛鬼宿舍的局域网联机（TCP 协议 + UDP 发现）
    "minios_ui.py",       # 配色、按钮、圆角控件、界面动画
    "icons_data.py",
    "icons_data_legacy.py",  # v3.1 之前的旧版彩色图标，给「用回旧版图标」开关用
    "wallpapers_data.py", # v3.8 内置图片壁纸（6 张 1280×720 PNG 的 base64）
    "settings_icons.py",  # 设置中心的分组线性小标（白色线稿，运行时染色）
    "app_store.py",
    "apps_webview.py",    # 网页浏览器（WebView2，独立进程，商店里可下载）
    "apps_nightwatch.py", # 《守夜人协议》规则怪谈解谜游戏
    "apps_outsider.py",   # 《门外人》山村敲门怪谈
    "apps_stalker.py",    # 《凝视者》夜班疗养院潜行恐怖
    "apps_xiaoguo.py",    # 《小国寡民》45×45 云海大世界建国经营（2.5D 等距沙盘 + 彩色图标）
    "updater.py",
    "CHANGELOG.md",       # 更新日志也下发，装完就有本地日志可看
]


def build(notes=()):
    version = None
    files = {}
    for name in PUBLISH_FILES:
        path = os.path.join(ROOT, name)
        if not os.path.isfile(path):
            print(f"跳过（不存在）：{name}")
            continue
        files[name] = {
            "sha256": sha256_of(path),
            "size": os.path.getsize(path),
        }
        if name == "main_os.py":
            version = current_version(ROOT)

    if not version:
        print("没有找到 main_os.py，无法确定版本号")
        return None

    # 整活版清单：不放进正式 files（不参与自动更新/体检），只告诉更新界面
    # 远程有哪些可选整活版，本地没有时用户也能自己选择下载或不下载。
    jokes = []
    for e in detect_joke_versions(ROOT):
        jokes.append({
            "filename": e["filename"],
            "version": e["version"],
            "tagline": e["tagline"],
            "size": e["size"],
            "sha256": sha256_of(e["path"]),
        })

    manifest = {
        "version": version,
        "notes": list(notes) or [f"更新到 v{version}"],
        "files": files,
        "jokes": jokes,
    }
    out = os.path.join(ROOT, "update.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"已写入 {out}：v{version}，{len(files)} 个文件")
    return manifest


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0][0].isdigit():
        print("提示：版本号来自 main_os.py 的 SYS_NAME，改完再跑本脚本即可。")
        notes = args[1:]
    else:
        notes = args
    build(notes)
