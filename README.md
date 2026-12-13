# MiniOS Lite EXE

MiniOS Lite 的精简单文件版，独立于原版 `D:\MiniOS`，不会修改原程序。

![预览](docs/preview.png)

## 保留的功能

- 桌面与 5 个桌面图标
- 底部任务栏、开始菜单、搜索、时钟
- 文件管理器（虚拟磁盘）
- 记事本（打开 / 保存 / 另存为）
- 计算器（安全表达式求值）
- 设置中心（壁纸颜色、语言提示、数据目录）
- 关于窗口

## 已移除

游戏（猛鬼宿舍、植物大战僵尸）、浏览器 / WebView、更新器、Defender、插件 / App Store、桌面小组件、多工作区、登录 / 开机动画、天气、Python 编辑器、进程管理器等。

## 运行

开发模式：

```powershell
python src\exe_main.py
```

打包后的 exe 直接双击运行，不需要安装 Python。

> 注意：如果 Windows 11 开启了「智能应用控制（Smart App Control）」，未签名的 exe 会被系统直接拦截（错误 4551）。这不是程序本身报错，需要关闭智能应用控制，或在另一台没有开启该功能的电脑上运行。临时本地使用也可以双击 `启动 MiniOS Lite.bat`，通过已安装的 Python 启动。

## 数据位置

- 开发模式：`D:\MiniOS_Lite_EXE\data`
- exe 运行：`%LOCALAPPDATA%\MiniOSLiteEXE`

其中 `disk\` 是虚拟磁盘，`settings.json` 保存壁纸设置。

## 构建 exe

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

输出：`dist\MiniOSLite.exe`

## GitHub 分支

源码与构建产物放在 `exe-lite` 分支：

https://github.com/pandajunjie/MiniOSLite/tree/exe-lite

原版 `main` 分支不受影响。
