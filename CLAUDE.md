# 口播工作台：给 Claude 的项目说明

从选题到发布，一条龙的口播视频工作台。本机运行的小程序：Python 后端只监听 127.0.0.1，界面是浏览器里的网页，数据全部存在用户自己的电脑上。

## 结构

- `app/` 程序本身。`server.py` 接口，`db.py` 数据库，`config.py` 路径和设置，`update.py` 新版本提醒，`backup.py` 备份与恢复，`diag.py` 日志和诊断信息，`static/` 网页（原生 JS，不用编译）
- `data/` 用户数据，首次运行自动创建，已写进 `.gitignore`。**里面可能有密钥和个人内容，绝不提交、不上传、不截图**
- `installer/` Windows 安装包（内置 Python，用户不用自己装）。`.github/workflows/windows-installer.yml` 在发布 Release 时自动打包上传；`test.yml` 在每次推送和 PR 时在 Windows、Mac 上跑冒烟测试
- `tools/` 开发用：`seed_demo.py` 演示数据，`screenshots.py` 截图，`smoke_test.py` 冒烟测试，`release.py` 发版

## 这个应用怎么运转

- 选题（`topics` 表）有关卡 `stage`（idea → script → record → edit → publish → done）和状态 `status`（todo 等用户 / claude 等 Claude 接单 / review 等用户确认 / problem 卡住）。规则全在 `app/workflow.py`：`act()` 是用户点的按钮，`claude()` 是 Claude 交回来的东西，`task_text()` 是给 Claude 读的派单说明
- **AI 的活都不在程序里做**：程序只「派单」。用户把一句指令粘贴给 Claude，Claude 读 `GET /api/claude/task/<id>`（纯文本说明），做完 `POST /api/claude/<id>/<动作>` 交回。改了流程，记得同时改 `task_text()` 里的说明，Claude 只看得到那段话
- **写稿前先访谈**：选题关里 Claude 先交 `questions`（存在 `topics.interview`，`[{q, why, a}]`），用户在工作台里回答，答案会带进写脚本的单子。这是用户明确要的流程：不了解他为什么做这件事，稿子就只是说明书。不要把「先问」改回默认跳过
- **脚本是逐段选择题**：Claude 交 `parts`（存在 `topics.script_parts`，每段 2–4 个写法），用户一段一段改字、选定，`workflow.assemble()` 把选中的拼成 `topics.script` 给后面的关卡用。这是用户明确要的交稿形式，不要改回一整篇。改了它跑 `python tools/check_script.py`
- **选完还有一步定稿**：用户选完（`pick` 为 -1 表示这段不要）点确认，`script_parts.phase` 变 `proof`，Claude 通读后交 `final`（定稿口播稿 + 改了哪些地方 + 剪辑方案），`phase` 变 `final`，用户再确认才进录制。用户要求的两道确认，不要合并
- **每条脚本必须有「互动引导」一段**：点赞、收藏、评论、进群四个动作，每个都带给观众的好处（title 带这四个字，`workflow.claude()` 按 `CTA_WORDS` 逐个写法检查）。用户明确要求，不要去掉这道检查
- **成片出来后可以请审核员提意见**（`topics.critique`，`workflow.is_critic()`）：还在剪辑关，用户点「请审核员提意见」，派给 Claude 的单变成「审核成片」，要求由没参与剪辑的新子代理来看，**只提意见、不动片子**，交 `critique`（总评 + 最多 10 条，每条有哪一秒、问题、怎么改、轻重）。用户勾选想改的，只有勾上的会进下一张剪辑单；Claude 交了新一版成片，旧意见就清空。用户明确要的：改不改由他定，不要做成「审完自动改」
- **成片可以换版本**：登记的成片是 `topics.edit_result.final_file`。用户在「视频文件 → 成片」里点「换成这版」（`act()` 的 `set_final`，只收成片文件夹里的视频）就改成发那一版；文件夹里有比它更新的视频时，发布单会让 Claude 先问用户（`workflow.newer_finals()`）
- **发布习惯**（设置项 `publish_prefs`，一段大白话）：带进发布单，写了的 Claude 照做不再问。**它不能代替点发布前的那次确认**：发布单里明写了「习惯里写了不用问也要问」，不要删
- 每一关都必须用户确认才往下走；发布要确认两次（文案一次，Claude 点发布前在对话里再问一次）。不要加「自动跳过确认」的捷径
- **发完之后是复盘**（`workflow.py` 里 recap 开头的那几个函数，数据存在 `topics.recap`，派给 Claude 的活记在 `topics.recap_job`）：选题停在 `done` 不动，用户在选题页点按钮派单，Claude 去后台把数据读回来写结论（`stats`）、把评论读回来起草回复（`comments`）、把用户勾选的回复发出去（`replied`）。只看抖音和小红书（用户说的）。**回复是用用户的名义说话：只发他打了勾的，字不能改**，不要加「自动回复」。发出去满 1 天、满 7 天，首页提醒看数据（`recap_due`）；定时发布的按 `publish[平台].live_at` 算
- 每个选题的文件夹下有三个子文件夹（`workflow.SUBS`）：素材（录下来的）、初剪（剪到一半的）、成片（最终成品）。选题页右上角的「视频文件」框（`app.js` 的 `filesBox`）列出它们，点文件走 `POST /api/topics/<id>/open {rel}` 用系统默认程序打开。测试时设 `KOUBO_STUDIO_NO_OPEN=1`，不真的弹窗口
- 视频不在 `data/` 里，在 `config.media_root()`（默认 `D:\视频工作台`，设置里可改）。测试用环境变量 `KOUBO_STUDIO_MEDIA` 指到临时文件夹；备份不含视频

## 运行和测试

- 运行：`python -m app`（默认端口 8770，被占用会自动往后找）
- **测试、截图、演示一律用临时数据**：设环境变量 `KOUBO_STUDIO_DATA=<临时文件夹>`，或直接用 `tools/` 里的脚本（它们自己会设）。不要对着用户真实的 `data/` 或已安装的那份程序做实验
- 语音输入在 Windows 上是后台替用户按 Win + H（`app/winvoice.py`，`POST /api/voice-typing`），弹出系统自带的面板：用户用 Chrome，浏览器识别在国内连不上，他明确要求直接弹这个。Mac 上或弹不出来时才用浏览器识别（`app.js` 里的 `winVoice` / `startVoice` / `addMics`）。程序本身不录音、不传音频。测试时设 `KOUBO_STUDIO_NO_OPEN=1`，不真的按键。改了它跑 `python tools/check_voice.py`（用假的识别器顶替，查写入、保存、出错提示）；真的麦克风只能人来试
- 发版前：`python tools/smoke_test.py`。加了功能就在里面加一两行检查
- 改了界面：`python tools/screenshots.py`，然后**打开图片看一眼**。布局问题通常只有放了十几条像样的数据才看得出来

## 写代码的习惯

- 后端只用 Python 标准库能做的就不加依赖。每加一个第三方组件，安装包就变大、安装失败的可能就变多；确实要加时写进 `requirements.txt`，并把它加进 `installer/build_windows.ps1` 里那句 `import` 检查
- 设置项先在 `config.DEFAULTS` 里登记（不登记的存不进去）；密钥类写进 `SECRET_FIELDS`，不会发给网页
- 数据库加字段写进 `db.EXTRA_COLUMNS`，老用户启动时自动补上
- 新加的用户文件夹要写进 `backup.EXTRA_DIRS`，否则换电脑时会丢
- 重要的事用 `diag.log(...)` 记一笔（任务开始、外部服务失败和原因）。不要记密钥和用户写的内容；用户点「复制诊断信息」发来的就是这些
- 耗时超过一两秒的事放后台线程，网页靠每 5 秒一次的 `/api/state` 看进度，不要让一个请求卡几十秒
- 接口出错返回 `{"error": "给用户看的一句话"}`，说清原因和下一步，不要把报错原文丢给用户

## 界面和文案

- 风格是「苹果·纯净浅色」：浅灰底、白卡片、无描边无阴影、蓝色胶囊按钮，自动跟随系统深色模式。颜色、圆角、字体都用 `style.css` 顶部的变量，不要写死颜色
- 小字也要达到 4.5:1 的对比度（辅助文字用 `--ink-3`，不用 `--ink-4`）；键盘操作要看得见焦点；一页只有一个蓝色主按钮
- 文案写给不懂技术的人：大白话，说「怎么办」而不只是「出错了」。界面中文为主
- 开关类设置一动就保存，不要让人再去找「保存」按钮
- 空状态要告诉人下一步做什么
- 新手引导（`app.js` 里的 `GUIDE`）要跟着功能走：上手路径变了就改步骤；每一步是否完成读真实状态，不靠用户点「下一步」

## 发版

1. 改 `app/__init__.py` 的版本号；在 `CHANGELOG.md` 顶部写这一版（给用户看的话，不是提交记录）
2. 提交并推送，看自动测试在 Windows 和 Mac 上都过了（`gh run list --limit 3`），然后 `python tools/release.py check`（会跑冒烟测试，并列出还没处理的 issue 和 PR）
3. `python tools/release.py publish`：打 tag、推送、创建 Release。发布说明自动取 CHANGELOG 这一版的内容加上「怎么升级」，标题固定是「口播工作台 vX.Y.Z」
4. 等几分钟，`gh release view vX.Y.Z` 确认安装包挂上了
5. **用 Release 上的安装包在自己电脑上覆盖安装一次**，打开，核对数据条数和设置都还在。不要用本地打的包代替，要测的是用户真正会下载的那个文件
6. 更新 `docs/CHECKLIST.md`，标清哪些实测过、哪些还要人工在别的系统上试

## 这台电脑和这类项目踩过的坑

- 带中文的 `.ps1` 和 `.iss` 必须存成**带 BOM 的 UTF-8**，否则 Windows PowerShell 5.1 和 Inno Setup 会读成乱码
- 安装路径只用英文（`%LOCALAPPDATA%\Programs\KouboStudio`）：不少组件在中文路径下出错
- 安装包里的 Python 是嵌入版，它的 `._pth` 把搜索路径写死了，会**无视当前文件夹**。用它跑别处的代码，实际加载的还是已安装的那份程序和真实数据。测试副本要用普通的 Python
- Windows 上工作目录路径太长时启动不了 Python：测试副本放在 `build/` 这类短路径里
- 用 sed 改含反斜杠的行会把反斜杠吃掉；用 heredoc 写含引号的内容会失败。这两种情况直接用编辑工具
- Inno Setup 编译器是 32 位的，压缩大文件要 `LZMAUseSeparateProcess=yes`，不要用 `ultra64`
- 推送 `.github/workflows/` 下的文件需要 `workflow` 权限：`gh auth refresh -s workflow`
- 安装包没有签名，第一次运行会弹「Windows 已保护你的电脑」。README 里要写「更多信息 → 仍要运行」
- GitHub 上的 PR 删不掉；发错了就改标题

## 协作习惯

- 小改动直接提交到 main；较大的功能开分支走 PR
- 提交信息和发布说明用中文，写用户能感受到的变化
- 每轮开发结束，给出一份可以逐项打勾的核对清单（见 `docs/CHECKLIST.md`）
