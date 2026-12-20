<p align="center"><img src="app/static/logo.svg" width="88" alt="logo"></p>

<h1 align="center">口播工作台</h1>

<p align="center">从选题到发布，一条龙的口播视频工作台</p>

<p align="center">
<a href="https://github.com/yuanshengbo8-sketch/koubo-studio/releases/latest"><img alt="version" src="https://img.shields.io/github/v/release/yuanshengbo8-sketch/koubo-studio?label=version&color=0071e3"></a>
<img alt="platform" src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-555">
</p>

<p align="center">
<a href="https://github.com/yuanshengbo8-sketch/koubo-studio/releases/latest"><img alt="下载 Windows 安装包" src="https://img.shields.io/badge/%E4%B8%8B%E8%BD%BD%20Windows%20%E5%AE%89%E8%A3%85%E5%8C%85-%E5%8F%8C%E5%87%BB%E5%AE%89%E8%A3%85%EF%BC%8C%E4%B8%8D%E7%94%A8%E8%A3%85%20Python-0071e3?style=for-the-badge&logo=windows&logoColor=white"></a>
<br>
<sub>Mac 或想用脚本安装：看下面的 <a href="#快速开始">快速开始</a></sub>
</p>

<!-- 写清楚三件事：它做什么、数据在哪、要不要钱。然后才是截图和功能表。 -->

- 一切都在你自己的电脑上运行，数据只保存在本机
- **选题仓库 + 五关流水线**：选题 → 拍剪脚本 → 录制 → ChatCut 剪辑 → 分发（抖音、小红书、视频号、X），每一关你确认了才往下走
- **发之前可以请审核员看一遍**：一个没参与剪辑的审核员像观众一样看成片，一条一条提意见；改不改、改哪条由你勾
- **发完还有复盘**：Claude 去抖音、小红书后台读数据，告诉你下一条改什么；评论它先起草回复，你打勾确认了才发
- **工作台派单，Claude 干活**：写脚本、剪辑、写文案、发布都由 Claude 完成并交回工作台；卡住了会告诉你需要做什么
- **数据都在你自己的电脑上**：选题和脚本在程序的 data 文件夹，视频在你指定的文件夹（默认 `D:\视频工作台`）

![首页](docs/screenshots/home.png)

## 快速开始

**先知道这三件事**

1. 要用电脑（Windows 或 Mac）。
2. 不用写代码。Windows 下载安装包双击就装好；Mac 跑一个安装脚本。
3. 工作台本身免费。需要一个能用 ChatCut 插件的 Claude（桌面版或 Claude Code）来接单；ChatCut 的剪辑和数字分身按它自己的积分计费。

**安装**

- **Windows：** 到 [最新版本](https://github.com/yuanshengbo8-sketch/koubo-studio/releases/latest) 下载 `KouboStudio-Setup-版本号.exe`，双击安装。桌面会出现「口播工作台」。不用装 Python。
  第一次运行时 Windows 可能提示「Windows 已保护你的电脑」，点「更多信息 → 仍要运行」。
- **Mac：** 先装 [Python 3.12](https://www.python.org/downloads/)，再下载本仓库（右上角 **Code → Download ZIP**）并解压，右键 `install_mac.command` → 打开。

**打开**

双击桌面上的「口播工作台」（Mac 双击 `start_mac.command`）。会先出现一个黑色窗口，**别关它**，关了程序就退出了。浏览器会自动打开。

## 常见问题

**升级会丢数据吗？**
不会。Windows 再装一次新版安装包就行；脚本版覆盖程序文件，保留 `data` 文件夹。程序里有新版本时会提示。

**想换一台电脑？**
旧电脑上「设置 → 备份与恢复 → 下载备份」，新电脑装好后在同一个地方「从备份恢复」。

**出问题了怎么办？**
「设置 → 遇到问题 → 复制诊断信息」，然后到 [Issues](https://github.com/yuanshengbo8-sketch/koubo-studio/issues/new/choose) 贴上来。里面没有密钥，也没有你写的内容。

**怎么彻底删除？**
- 安装包版：在 Windows「设置 → 应用」里卸载「口播工作台」，卸载时会问要不要一起删掉数据
- 脚本版：直接删除整个文件夹

## 隐私

- 服务只监听本机 `127.0.0.1`，不对局域网和外网开放
- 所有数据在 `data/` 文件夹里（安装包版在 `%LOCALAPPDATA%\Programs\KouboStudio\data`）
- 启动时会向 GitHub 问一次最新版本号，用来提醒你升级，不上传任何内容；可以在「设置 → 版本与更新」关掉

## 自己打包安装包

装好 [Inno Setup 6](https://jrsoftware.org/isdl.php)，在仓库根目录运行

```
powershell -ExecutionPolicy Bypass -File installer\build_windows.ps1
```

更新记录见 [CHANGELOG.md](CHANGELOG.md)。
