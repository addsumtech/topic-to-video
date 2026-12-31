# topic-to-video

<p align="center"><img src="docs/assets/banner-cn.jpg" alt="topic-to-video：一句话进去，一部成片出来。调研、解说、设计、事实核查一条龙，每一帧都用代码搭出来。旁边是它做过的片子的真实画面，其中一部连着它最初的那句话：钻石为什么会闪？"></p>

<p align="center">
  <a href="README.md"><strong>English</strong></a> ·
  <a href="https://video.addsumtech.com/cn/"><strong>看成片</strong></a> ·
  <a href="#快速开始"><strong>快速开始</strong></a>
</p>

<p align="center">
  <a href="https://github.com/addsumtech/topic-to-video/releases"><img alt="Release" src="https://img.shields.io/github/v/release/addsumtech/topic-to-video?color=5b5bd6"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg"></a>
  <img alt="Claude Code" src="https://img.shields.io/badge/Claude_Code-supported-5b5bd6">
  <img alt="Codex" src="https://img.shields.io/badge/Codex-supported-111827">
  <img alt="Output: MP4 + SRT" src="https://img.shields.io/badge/output-MP4_%2B_SRT-0f766e">
  <img alt="Free by default" src="https://img.shields.io/badge/voice-free_by_default-2f6feb">
</p>

> **你当导演，它就是整个摄制组。** 说一句话，拿回一部查过资料、配好解说、设计过、检查过的成片：在你自己的电脑上做，默认免费。

这是一个 Claude Code / Codex 技能，把你的智能体变成一间小型影视工作室：调研、编剧、配音、设计、3D 美术、声音和质检一应俱全。没有一帧是视频大模型"画"出来的：**每一帧都用代码搭建、再渲染出来**，文字、3D、数据和应用界面都是真的。所以事实准确、物理过程是算出来的，每一帧都能被检查。

## 用它做的片子

下面每一部都起于聊天里的一句话。点击即可观看，全部二十六部在 **[video.addsumtech.com](https://video.addsumtech.com/cn/)**。

<table>
  <tr>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#costco-hundred-dollars"><img src="docs/assets/films/costco-hundred-dollars.jpg" alt="开市客的两块钱"></a><br/><sub><strong>开市客的两块钱（new）</strong> · 中文 · 1:16<br/>按年报把平均每一百美元的销售额铺成仓库地上的一百块地砖，用 Blender 制作</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#ai-adds-like-a-clock"><img src="docs/assets/films/ai-adds-like-a-clock.jpg" alt="像时钟一样做加法的 AI"></a><br/><sub><strong>像时钟一样做加法的 AI</strong> · 英文 · 2:12<br/>在笔记本电脑上真实运行 GPT-J：转动复制的表盘，答案的个位跟着变</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#heartbeat-sound"><img src="docs/assets/films/heartbeat-sound.jpg" alt="你的心跳声到底是什么声音"></a><br/><sub><strong>你的心跳声到底是什么声音</strong> · 英文 · 1:37<br/>把一次心跳放慢约一百倍，穿过心脏看一遍，全程 Blender</sub></td>
  </tr>
  <tr>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#claude-getting-started"><img src="docs/assets/films/claude-getting-started.jpg" alt="Claude 与 Claude Code 上手讲解"></a><br/><sub><strong>Claude 与 Claude Code 上手讲解</strong> · 英文 · 2:34<br/>真实的 App 界面和真实的 Claude Code 会话，录自一个演示项目</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#titanic-sinking"><img src="docs/assets/films/titanic-sinking.jpg" alt="泰坦尼克号为什么用了 2 小时 40 分钟才沉没"></a><br/><sub><strong>泰坦尼克号为什么用了 2 小时 40 分钟才沉没</strong> · 英文 · 1:49<br/>船按 1911 年图纸在 Blender 里建模；进水过程依据 1912 年的调查报告</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#sky-blue-sunset"><img src="docs/assets/films/sky-blue-sunset.jpg" alt="天空为什么是蓝的，晚霞为什么是红的"></a><br/><sub><strong>天空为什么是蓝的，晚霞为什么是红的</strong> · 中文 · 1:38<br/>每一片天空都按片中讲的瑞利散射算出来</sub></td>
  </tr>
  <tr>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#diamond-sparkle-3d"><img src="docs/assets/films/diamond-sparkle-3d.jpg" alt="钻石为什么会闪闪发光"></a><br/><sub><strong>钻石为什么会闪闪发光</strong> · 中文 · 1:44<br/>每颗钻石都用 Blender 渲染，火彩是真实的色散</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#mri-explainer"><img src="docs/assets/films/mri-explainer.jpg" alt="MRI 是怎么拍出身体内部的"></a><br/><sub><strong>MRI 是怎么拍出身体内部的</strong> · 英文 · 2:07<br/>一张真实脑切片由它自己的和弦重建；扫描仪用 Blender 渲染</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#shenzhen-border-town"><img src="docs/assets/films/shenzhen-border-town.jpg" alt="深圳是怎么变成超大城市的"></a><br/><sub><strong>深圳是怎么变成超大城市的</strong> · 中文 · 2:10<br/>用 1979 到 2025 年真实的 Landsat 卫星影像讲述</sub></td>
  </tr>
  <tr>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#qr-torn-corner"><img src="docs/assets/films/qr-torn-corner.jpg" alt="二维码撕掉一角为什么还能扫"></a><br/><sub><strong>二维码撕掉一角为什么还能扫</strong> · 中文 · 1:45<br/>一张真实的二维码，每一种撕法都用真实解码器验证</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#gemini-4-models"><img src="docs/assets/films/gemini-4-models.jpg" alt="Gemini 4：哪一款适合你？"></a><br/><sub><strong>Gemini 4：哪一款适合你？</strong> · 英文 · 1:55<br/>带旁白的产品讲解片，全程是真实的 Google AI Studio 界面；真实问题按真实速度作答</sub></td>
    <td width="33%"><a href="https://video.addsumtech.com/cn/#slide-maker-promo-45s"><img src="docs/assets/films/slide-maker-promo-45s.jpg" alt="slide-maker 46 秒宣传片"></a><br/><sub><strong>slide-maker 46 秒宣传片</strong> · 英文 · 0:46<br/>取材于真实的 PPT 和真实运行：一句请求、四种设计、八页成品，再到 PowerPoint 里修改</sub></td>
  </tr>
</table>

## 它怎么做片

<p align="center"><img src="docs/assets/how-it-works-cn.jpg" alt="一句话进去，调研、理解确认、逐句核查的脚本、配音、设计、粗剪、制作、声音、检查依次完成；你拍板五次；成片出来"></p>

你只需要拍板五次：做什么、它对题目的理解对不对（写稿前看一屏）、用哪个声音（先听过讲稿）、选哪个设计、粗剪行不行。其余它自己跑完，成片 MP4 和字幕直接放到你的桌面。

## 有什么不同

| | 视频生成大模型 | **topic-to-video** |
| --- | --- | --- |
| **画面** | 模型猜出来的像素，文字和数字经常是乱码 | 用代码搭建再渲染：准确的文字、真 3D、真数据、真实的应用界面 |
| **事实** | 听起来对就行 | 每个数字都追溯到原文出处；找不到出处的只做定性描述。配音之前，由独立的事实核查以该领域最懂行的人的眼光逐句检查，不只核数字，也核「它是怎么运作的」这类说法 |
| **物理** | 看起来像 | 算出来的：钻石的火彩来自真实色散，泰坦尼克号的进水依据 1912 年的调查报告 |
| **时长** | 几秒的片段 | 1–3 分钟带解说的完整影片，字幕逐词同步，任何语言 |
| **改一处** | 重新抽卡碰运气 | 用大白话说要改哪里，只重做受影响的镜头 |
| **花费** | 按片段计费 | 默认免费：本地渲染，免费配音 |

而且每部片都有一个只有这个题材才有的**招牌创意**：会唱出自己和弦的脑切片、在片子自己的画面上被解码的二维码、海水依次漫过泰坦尼克号的每一道隔墙。

## 里面有什么

| 角色 | 做什么 |
| --- | --- |
| **调研** | 读你给的材料或上网查，每个日期和数字都钉在它抓到的原文页面上 |
| **事实核查** | 把每句旁白、每个屏幕标签和发帖文案对照一手来源核查：除了数字，也查表述框架、因果和「每个／全部」这类概括。没通过核查的句子不能交付 |
| **编剧和配音** | 为耳朵写稿，先让你试听，再配音（默认免费的 edge-tts，可选 MiniMax 或 OpenAI），逐词计时，并把配音转写回来，查出漏读或读错的句子 |
| **设计** | 三个方向、一个招牌创意和完成度很高的关键帧；再按真实配音把整部片做成粗剪 |
| **制作** | 物件用 Blender 和带光影的 3D 舞台，文字用排版动效，真实的照片、地图和卫星影像，没人拍过的故事由手绘火柴人来演，应用、网页应用和终端取自真实程序 |
| **声音** | 音效只配在真实发生的动作上；只有发布片才配乐，并压在人声之下 |
| **质检** | 对渲染出来的成片跑最多 26 项自动检查（闪帧、画面发虚、运镜一顿一顿、色带、文字被截断或重叠、物体穿模、点击没落在按钮上），再把每个镜头放到原尺寸逐一查看 |

## 两条路径

| | **导演式**（默认） | **幻灯片原样配音** |
| --- | --- | --- |
| 做出来的是 | 作为整体设计的一部片：一种风格、一个招牌创意，一段一段地搭出来 | 你的幻灯片一页不改，配上解说和字幕 |
| 最适合 | 讲解片、发布片和产品片，任何需要"做出来"质感的片子 | 给做好的幻灯片配解说（包括 slide-maker 做的） |
| 需要 | Chrome；真 3D 需要 Blender；镜头库部件和动态公式需要 Node.js | ffmpeg；输入 .pptx 需要 LibreOffice |

说一个主题或产品，走的就是导演式；说"把我的幻灯片原样配音"，幻灯片就保持原样。旧的逐段分镜模式（每段一张 HTML 页面、用 227 种镜头拼片）冻结在 `v4.0.0` 版本里。

## 快速开始

**1. 装好工具：** Python 3.9+、ffmpeg、Google Chrome。真 3D 镜头可选装 Blender，输入 .pptx 需要 LibreOffice，Remotion 运行时（镜头库部件、动态公式）需要 Node.js。

```bash
# macOS（Linux：apt install ffmpeg libreoffice）
brew install ffmpeg && brew install --cask libreoffice
```

**2. 安装技能：**

```bash
# Claude Code
git clone --depth 1 https://github.com/addsumtech/topic-to-video.git ~/.claude/skills/topic-to-video
# Codex
git clone --depth 1 https://github.com/addsumtech/topic-to-video.git ~/.agents/skills/topic-to-video

python3 -m pip install numpy scipy pillow pymupdf python-pptx edge-tts pyte faster-whisper pypinyin
cd ~/.claude/skills/topic-to-video/remotion && npm install   # Remotion 运行时，只需一次
```

<details>
<summary>其他安装方式：Claude Code 插件、npx skills</summary>

- **Claude Code 插件：** `/plugin marketplace add addsumtech/topic-to-video`，然后 `/plugin install topic-to-video@topic-to-video`。先删掉 `~/.claude/skills/` 里已有的副本，否则会出现两个同名技能。更新用 `/plugin marketplace update topic-to-video`。
- **npx skills：** `npx skills add addsumtech/topic-to-video`。

不管用哪种方式安装，第 1 步的工具都需要；Remotion 运行时需要在技能的 `remotion/` 文件夹里运行一次 `npm install`。
</details>

**3. 直接说你要什么视频**，不用提"技能"两个字：

```text
做一个讲解视频：深圳是怎么从边境小镇变成超大城市的，竖屏，中文配音。
用 ./press-kit 里的截图，给我们的应用做一支发布短片。
Make a 2-minute video explaining how an espresso machine pulls a shot.
把 slides/q3-review.pptx 做成带中文配音的讲解视频。
```

它会先问几个问题，让你试听讲稿，给你看设计和动态分镜，最后把 MP4 和 SRT 复制到你的桌面。

## 需要知道的

- **本地文件，不是云服务。** 产出是 MP4 加 SRT 字幕，没有账号，也没有分享链接。
- **好片子需要时间。** 在 MacBook Air 上实测，从第一份资料到成片：46 秒宣传片约 8 小时，浏览器 3D 做的 2 分钟讲解片约 16 小时，全程用 Blender 做的 97 秒片子约 23 小时（都含等人答复的时间）。大部分花在设计、制作和检查上；最后渲染从几分钟到 6 小时不等。
- **缺了什么工具？** 运行 `python3 scripts/doctor.py`，它会列出每个工具和对应的安装命令。
- **没有声音？** edge-tts 需要联网。macOS 离线时会改用系统自带的 `say` 语音。
- **和 [slide-maker](https://github.com/addsumtech/slides_maker) 搭配：** 在那边做幻灯片，在这里配成视频。

## 许可证

[MIT](LICENSE)。`assets/html/moments.js` 中部分动效时值改编自
[video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft)（Apache-2.0），详见 [NOTICE](NOTICE)。
