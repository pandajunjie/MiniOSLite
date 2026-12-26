# MiniOS Lite

[![Stars](https://img.shields.io/github/stars/pandajunjie/MiniOSLite?style=social)](https://github.com/pandajunjie/MiniOSLite/stargazers)
![Python](https://img.shields.io/badge/python-3.14-blue)
![GUI](https://img.shields.io/badge/GUI-tkinter-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

一个用 **Python + tkinter** 手写的桌面环境模拟器。有开机动画、登录卡、桌面、任务栏、开始菜单、应用商店和系统更新，全部是代码画出来的。

> **先说清楚**：这不是操作系统。它跑在 Windows 上，是一个 Python 程序模拟出的桌面交互层——没有内核、没有进程管理、不接管硬件。把它当成"一个人写的桌面玩具"看，一切都对；当成 Windows 的替代品看，处处不对。

![登录卡](screenshots/login.png)
![积木编程](screenshots/blockly.png)

---

## 里面有什么

**系统层**

- 开机动画 → 登录卡 → 桌面三屏连成一条线：同一张 520×372 的卡片换内容，交叉淡入淡出，中途不闪黑
- 任务栏最左是 `⬢ MiniOS` 徽标，它本身就是开始按钮（跟 Windows 一样只有一个入口）
- 开始菜单支持三级搜索：名字直接命中 > 别名/拼音首字母/功能词 > 散字模糊（搜"算数"能出计算器，搜"好玩"能出小游戏）
- 四套主题（暗夜蓝 / 浅色 / 高对比 / 赛博霓虹），换完新开窗口立即生效
- 界面字体可换：11 种推荐字体 + 系统里装的全部字体，字号四档（×0.9 / ×1.0 / ×1.15 / ×1.3），点一下桌面和已开窗口一起变
- 界面整体缩放：85% / 100% / 115% / 130%，窗口、桌面图标、任务栏、开始菜单按比例重排
- 高 DPI 清晰渲染开关：125% 缩放下不再被 Windows 整块位图放大，字边变锐利
- 桌面小组件：时钟、便签、磁盘占用、天气，可拖动、位置记进配置
- 桌面/开始菜单图标统一为深色圆角牌 + 线性图形，按 4 倍画布绘制后重采样；开始菜单改为带图标的列表，不再用 emoji 前缀
- 三块工作区：`Ctrl+1/2/3` 直接切、`Ctrl+←/→` 轮换，任务栏 1 2 3 方块亮着的是当前区，切区时窗口自动收起/恢复

**内置应用**（二十多个）

文件管理器、记事本、计算器、任务管理器（带最近 60 秒 CPU/内存曲线，ctypes 直读系统接口，不依赖 psutil）、设置中心、天气、网络状态、Python 编辑器、浏览器、文字解谜《写》、《守夜人协议》、《门外人》、《凝视者》、《小国寡民》……

**应用商店**

- 内置应用商店，可安装 / 卸载 / 决定是否显示在桌面
- 货架上已经有：植物大战僵尸、俄罗斯方块、像素鸟、贪吃蛇、记忆翻牌、井字棋、番茄钟、待办清单、系统信息、世界时钟
- **🧩 积木编程**：九种积木（前进 / 转向 / 说话 / 等待 / 循环 / 变量……），海龟在舞台上画轨迹，还能一键把积木翻译成 Python + turtle 代码。解释器是自写的，**不使用 `eval` / `exec`**

**系统维护**

- 内置更新器：读仓库里的 `update.json`，下载 → 替换 → 立刻体检（语法、import、版本号），不过就自动回滚
- Defender：对编辑器里写的 Python 代码做静态扫描（15 条规则 + 路径穿越解析）。**它是"先看一眼"，不是隔离，也不是杀软**
- 设置中心「一键体检」：自查所有模块能否编译、import 是否齐全、版本号与清单是否一致

---

## 怎么跑

需要 **Python 3.10+**（开发环境是 3.14），只用标准库，没有第三方依赖。

```bash
git clone https://github.com/pandajunjie/MiniOSLite.git
cd MiniOSLite
python main_os.py
```

Windows 上也可以直接双击 `main_os.py`。

第一次启动会走开机动画 → 登录卡（本地账户，随便输或直接回车）→ 桌面。

---

## 目录结构

```
main_os.py        主系统：开机、登录、桌面、任务栏、开始菜单、设置中心
minios_ui.py      主题配色、悬停按钮、淡入淡出、全局 ttk 样式
apps_core.py      基础应用：记事本/计算器/任务管理器/文件管理器/Python 编辑器/
                  Defender/更新日志/浏览器/天气/网络状态/积木编程
apps_games.py     游戏：猛鬼宿舍（含局域网联机）、植物大战僵尸
dorm_lan.py       猛鬼宿舍局域网联机：房主建房间 / 客人加入（TCP + UDP 发现）
apps_nightwatch.py 《守夜人协议》规则怪谈 / 解谜
apps_outsider.py  《门外人》山村敲门怪谈 / 心理恐怖
apps_stalker.py   《凝视者》望山村 / 2.5D 斜 45° 潜行恐怖（实时）
apps_xiaoguo.py   《小国寡民》45×45 云海大世界建国经营（2.5D 等距沙盘 + 彩色图标，从零开始 / 旧村残骸双开局）
app_store.py      应用商店 + 货架应用
apps_webview.py   网页浏览器（WebView2，独立子进程，商店里可下载）
icons_data.py     图标数据（Base64 PNG）
updater.py        更新、快照、回滚、体检
update.json       自更新清单

data/             运行期数据（用户设置、已装应用、天气缓存、待办）
tools/            开发工具，不随程序一起发布
  make_icons.py     图标生成旧入口（转交 make_icons_v2.py）
  make_icons_v2.py  绘制统一风格的桌面/开始菜单图标
  make_update.py    生成 update.json
  make_snapshot.py  打版本快照
  publish_github.py 发布到仓库
  recover.py        回滚工具
  上传GitHub.bat / 一键回滚.bat
archive/          历史归档：versions/ 版本快照、merged_*/ 已合并的旧模块
```

---

## 版本

当前 **v3.7**。历史快照在 `archive/versions/`，可以用 `tools/recover.py` 回滚。

更新走 `update.json` + GitHub raw 直链，不需要 token；只有在下载失败时才会退回本地缓存并提示。

### 旧版本升级（v2.8.3 及更早）

v2.8.3 及更早版本自带的更新器只允许下发 `.py` 文件，一遇到清单里的 `CHANGELOG.md`
就整次中止，所以这些版本用「系统更新」升不上来。改用通用补丁：

**方式一：双击 `upgrade.bat`（推荐，不需要装 Python）**

下载 <https://raw.githubusercontent.com/pandajunjie/MiniOSLite/main/tools/upgrade.bat>
放进 MiniOS 源码目录，双击即可。它只用 Windows 自带的 PowerShell 和 .NET，
不依赖 Python，也不依赖旧更新器。

**方式二：`legacy_update.py`（有 Python 时用，输出更详细）**

```bash
# 1) 下载 tools/legacy_update.py 放进 MiniOS 目录（根目录或 tools/ 里都能识别）
# 2) 在该目录执行
python legacy_update.py          # 升级到最新版
python legacy_update.py --check  # 只看有没有新版本
```

两种方式流程一样：下载（jsDelivr / 代理 / raw 三条通道）→ SHA256 校验 → 备份到
`updates\backup\<时间戳>` → 替换 → 体检，体检不过自动回滚。v2.4、v2.8.3、v2.8.6
实测都能直接升到最新版；没装 Python 时只核对版本号，跳过语法体检。

---

## 开发历程

2026 年 8 月，第一版是**一个文件 1300 行**，八个应用全塞在同一个 `MiniOS` 类里，计算器用 `eval`、图形编程用 `exec`，卡片点击因为 `tag_bind` 绑了不存在的 tag 而根本点不动。

四个月后：8 个模块、Mixin 拆分、`eval`/`exec` 全部拆掉换成自写解释器、有更新器、有回滚、有体检、有应用商店、有主题引擎。

从"能跑"到"能修、能更新、能回滚"，是这四个月真正的变化。功能列表只是副产品。

---

## 已知限制（写在这里，省得你踩）

- tkinter 画的界面，125% 缩放的高分屏上个别窗口需要按工作区自适应（已处理大部分，仍可能有边缘被切）
- Defender 是静态字符串扫描，同级权限下**做不到真隔离**；防君子不防小人
- 不是真操作系统：没有进程调度、没有文件系统抽象层，所有"磁盘""内存"都是真实 Windows 的数字换个界面读出来
- 内置浏览器不是渲染引擎，是把网页转成文本预览
- 内置更新依赖 `raw.githubusercontent.com` 可达；网络受限时请手动放文件

---

## 如果你觉得它有点意思

这是我从零手写的第一个桌面系统，四个月里改了一百多个版本，没有一行界面是拖控件拖出来的。

如果它让你停下滑了两眼，麻烦点一下右上角的 ⭐ **Star**。一个 star 对我来说是"真的有人看到了"，也能让更多刷到它的人不至于错过。

不需要提 issue，不需要监督，点个星就够了。

---

## License

MIT
