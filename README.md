# 四步法 · Think, Copy, Paste, Review

**真正思考 → 复制 → 粘贴 → 验收**

李丰一（[@elidlicom](https://x.com/elidlicom)） · [English](#english)

[下载双语工作页](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/four-steps.html) · [复制通用提示词](skills/elidli-think-copy-paste-review/references/method.md#复制给-ai) · [下载技能包](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/elidli-think-copy-paste-review.skill)

明天你休假，打算给接班同事留一条消息。你希望它读起来像平常说话，对方看一遍就知道明早第一件事做什么，遇到问题找谁。

上次交接单里最有用的是把第一步和备用方案写在一起。这次就借用这点，省掉已经结束的工作，语气随意些。

> 小夏，明早九点试一下西厅投影。连不上就换备用线，仍有问题找前台小林。

把消息给接班人看，请他说说第一步和两次失败后该怎么办。他还要追问的地方，就是这次要补的内容。

## 拿一件自己的事来试

- **真正思考**　我到底想要什么？它是什么，能干什么？
- **复制**　我要留什么、舍什么？哪里可以自由发挥？
- **粘贴**　先做哪一版？这轮最值得改什么？
- **验收**　我满意吗？用起来怎样？下一轮改哪里？

复制的本质是选择。想借用的可以是一种语气、一段代码，也可以是上次做对的一小步。挑出来，改到适合这次的需要，先试一版。用 AI 时，让它先检查，发现一处问题就查找同类问题。你亲自试过，把想保留的部分和下一处想改的地方告诉它。

## 选一种顺手的方式

- 纸笔或团队讨论。照上面四行来写。团队可以先各写一条成功标准，把分歧说清，再试一次。
- 浏览器。下载[四步法工作页](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/four-steps.html)，用浏览器打开。文件能离线使用，支持中英文、切换示例、保存笔记与打印。离开前点“保存笔记”下载文本。
- 普通聊天工具。打开[方法和可复制指令](skills/elidli-think-copy-paste-review/references/method.md)，或在工作页点“生成 AI 指令”，复制到对话里再发送。指令只带入你填写的内容。
- 支持 Agent Skills 的助手。可选用 [elidli-think-copy-paste-review](skills/elidli-think-copy-paste-review/SKILL.md)。它会按任务选择做法，先利用现有材料和工具。

工作页里有六个例子，涵盖出门准备、工作交接、学习折扣、程序排错、选场地和设计海报。换成自己的问题时，直接替换目标、条件、做法和检验方法就行。

## 安装技能

**Codex 用户级安装**　把[技能包](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/elidli-think-copy-paste-review.skill)按 ZIP 解压，或从仓库的 [skills 目录](skills/elidli-think-copy-paste-review)取出 `elidli-think-copy-paste-review` 文件夹。将整个文件夹放进用户主目录下的 `.agents/skills/`。安装后的文件位置应为 `~/.agents/skills/elidli-think-copy-paste-review/SKILL.md`，旁边有 `references/` 与 `scripts/` 两个目录。

在任意项目的新对话中试试这条请求。

> $elidli-think-copy-paste-review 把这条交接消息改得让新人看完就能动手。保留“明早九点”，别补写我没提供的电话和人名。原文是“明早九点试投影，失败就换备用线，还不行找前台”。

**其他助手**　支持 `.skill` 文件的助手可以直接导入下载包。普通聊天工具可以复制[中英文指令](skills/elidli-think-copy-paste-review/references/method.md#复制给-ai)，把自己的材料、目标和限制附在后面。

## 可选的创作工具

创作项目按需查阅[创作流程](skills/elidli-think-copy-paste-review/references/creative-work.md)、[领域参考](skills/elidli-think-copy-paste-review/references/domains.md)、[模板](skills/elidli-think-copy-paste-review/references/templates.md)和 [3D 动画案例](skills/elidli-think-copy-paste-review/references/example-3d-animation.md)。下列命令从技能目录运行，Windows 可按本机环境把 `python3` 换成 `py` 或 `python`。

### media_qa.py：拆解和验收

使用 Python 3.8+、FFmpeg 和 ffprobe。标注文字时会探测 `drawtext`。可以用环境变量 `MEDIA_QA_TEXT_FFMPEG` 指定带此滤镜的可执行文件。没有合适字体或滤镜时，对比图仍能显示编号。

| 命令 | 用途 |
|---|---|
| `shots` | 拆参考视频：找镜头切点、截代表帧，生成联系表和拆解表 |
| `sheet` | 视频联系表：均匀抽帧拼成一张图，一眼看完整片 |
| `frame` | 给视频某一帧或一张图片画框写字，用来确认"你说的是不是这里" |
| `grid` | 几个版本拼成一张带标签的对比图，交给你挑 |
| `compare` | 两版左右并排（图片或视频），并提示亮度和饱和度差 |
| `ab` | 两版声音先对齐响度再比，避开"响的那版听起来更好" |
| `check` | 技术验收报告：视频查规格、黑场、冻帧、重复帧、静音、响度；图片查尺寸和格式 |

`check` 检查重复帧的示例输出如下。

```
| ⚠️ | 重复帧 | 约 22% 的帧是上一帧的重复（不算黑场和定格），集中在 0:06.0–0:09.0（约 10 fps），动作会一顿一顿 |
```

### asset_search.py：素材侦察

联网检索使用 Python 3.8+ 标准库。没有 FFmpeg 时，打开候选表也能逐张查看已取得的缩略图。只有本地资料时，沿用同样的挑选标准。

| 命令 | 用途 |
|---|---|
| `search` | 去开放素材库搜候选，按授权过滤（默认只留 CC0、公有领域、CC BY），出编号对比图和候选表；声音会下载试听文件 |
| `get` | 下载选中的编号，出处和授权自动记进素材清单，要署名的另存署名文字 |
| `links` | 列出各素材站的搜索链接，不联网也能用 |

| 种类 | 自动搜的素材库 |
|---|---|
| `hdri` `texture` | Poly Haven、ambientCG（都是 CC0） |
| `model` | Poly Haven、ambientCG、Sketchfab（Sketchfab 下载要设环境变量 `SKETCHFAB_API_TOKEN`） |
| `image` `sfx` `music` | Openverse（收录 Wikimedia、Flickr、Freesound、Jamendo 等） |
| `mocap` `font` `video` | 这些网站多数要登录，只出搜索链接（Mixamo、Google Fonts、Pexels 等） |

```bash
python3 scripts/asset_search.py search "misty mountain" "foggy peaks" --kind hdri -o brief/素材候选/远山
python3 scripts/asset_search.py get brief/素材候选/远山 2 --to work/素材 --use "镜头 3 的远景"
```

如果运行环境限制外网访问，可以先运行 `python3 scripts/asset_search.py links "misty mountain" --kind hdri` 获取检索链接。自动搜索涉及的域名包括 `api.polyhaven.com`、`cdn.polyhaven.com`、`dl.polyhaven.org`、`ambientcg.com`、`acg-media.struffelproductions.com`、`api.openverse.org`、`api.sketchfab.com`、`media.sketchfab.com`。Openverse 的原图和试听文件来自各自的提供方。

## 来源与使用许可

李丰一在《毫无保留：一夜做出3D动画之后，我总结了一套通用方法，适用于制造一切》里，把这套方法叫作“CV 大法”。上面的四个问题和工作页都由这篇文章整理而来。

本仓库使用 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)（禁止 Anthropic 及其旗下模型使用）。直接使用第三方素材时，保留各自的来源和授权记录。

## 更新记录

- **1.4.0** 技能改名为 `elidli-think-copy-paste-review`。按作者原文补全表现与功能、参考取舍和人的验收。每轮改动都要检查同类问题和已认可的细节。
- **1.3.0** 四步法可用纸笔、浏览器、对话或技能来实践。新增双语离线工作页、可复制的指令和跨领域示例。创作流程和媒体脚本按需使用。
- **1.2.1** 修复候选图漏号。macOS 会自动寻找支持 `drawtext` 的 FFmpeg，缺少文字滤镜或字体时用图形绘制编号。部分缩略图缺失时，图中编号仍与候选表一致。Openverse 音效分类查无结果时，按原授权条件补搜 Freesound，标出分类待核的录音。
- **1.2.0**：素材侦察（新增 `asset_search.py`：自动去 Poly Haven、ambientCG、Openverse、Sketchfab 搜贴图、HDRI、模型、图片、音效、音乐，按授权过滤，出编号对比图让你挑，选中的自动下载并记进素材清单）；自动打磨循环（每轮自检打分、修最要紧的 1–3 个问题、回归检查，说清什么时候自己接着改、什么时候停下来问你）；新增素材候选和打磨记分卡模板。
- **1.1.0**：能复用就别从零做（角色动作先套现成动捕，各领域附开源素材来源，新增素材清单）；查资料核实原型背景；概念图 → 三视图 → 建模的一致性链；主次分明；接住模糊的问题；卡住就换工具或换做法；出图工具按喜好选。
- **1.0.0**：首个版本。

## English

**Think → Copy → Paste → Review** is a way to turn a goal into a result you can check. Use it on paper, with a team or with an AI assistant.

What should it feel like? What should it do? Choose what to keep, what to leave out and where to experiment. Adapt those choices to your situation and try a first version. Let an assistant check for recurring mistakes and protect what you have approved. Try it yourself and decide what to change next.

[Download the offline worksheet](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/four-steps.html) and select **English**, or [read the English guide and copy the prompt](skills/elidli-think-copy-paste-review/references/method.md#the-four-steps). The worksheet can print a blank or completed page and save your notes to a text file.

For Codex, extract the [skill package](https://github.com/litany-lty/elidli-think-copy-paste-review/releases/latest/download/elidli-think-copy-paste-review.skill) as a ZIP archive. Copy the enclosed folder to `~/.agents/skills/` so that `~/.agents/skills/elidli-think-copy-paste-review/SKILL.md` exists. In a new conversation, type `$elidli-think-copy-paste-review` followed by your task.

By Li Fengyi (@elidlicom). [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)
