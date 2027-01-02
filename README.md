# 大战略 非官方高清重制版

**Advanced Daisenryaku HD CN** · [English](#english)

1991 年 Mega Drive 游戏《大战略：德意志闪电战》（Advanced Daisenryaku: Deutsch Dengeki Sakusen）的
非官方 Windows 重制版，带高清画面、简体中文译文和可选的规则改进。

- **这是独立维护的修改版。** 它基于 hexporter 的
  [advanced-daisenryaku](https://github.com/hexporter/advanced-daisenryaku)（原生移植和英、德、法、西译文）
  和 Matthew Stanley 的 [segagenesisrecomp](https://github.com/mstan/segagenesisrecomp)（静态重编译框架）。
- **原版游戏的版权和商标归 SEGA、SystemSoft 所有。**
- **不跟随上游更新。** 本版以上游 0.1.2 为基础，之后单独开发，版本号也单独计算；上游的新版本不会自动合并进来。
- **不含游戏 ROM。** 需要你自备日版卡带的 ROM。
- **免费发布，禁止商用**，许可证为 PolyForm Noncommercial 1.0.0。转载请保留作者署名；如果你是花钱买的，请退款。
- **问题请报到[本仓库的 Issues](https://github.com/saintzou86-code/advanced-daisenryaku-hd-cn/issues)**，不要报到上游。

![地图和小地图](docs/images/map.jpg)

| | |
|---|---|
| ![战斗](docs/images/battle.jpg) | ![任务简报](docs/images/briefing.jpg) |
| ![功能开关](docs/images/menu.jpg) | ![主菜单](docs/images/title.jpg) |

## 关于游戏

二战题材的六角格回合制战略游戏。你指挥德军，从 1939 年入侵波兰打起。战役模式有 43 张地图，胜利的快慢决定
下一张地图；部队跨地图保留并积累经验。另有可以单独选择剧本的标准模式。原作只在日本发售。

## 本版的新内容

**画面**
- 全彩高清地图、战斗背景和战略地图，全部 690 个单位都有高清图；F10 随时切回原版画面。
- 战斗里的 180 种装甲车辆按战场的透视绘制：近处看得到车顶，远处接近平视，左右两方分开画，履带会转动；车辆和飞机带使用痕迹；牵引火炮旁有炮组操作。爆炸、硝烟、炮弹、炸弹和喷火按武器口径和单位区分，远程炮击时镜头跟着炮弹飞。
- 小地图和 16:9 画面；地图有近、远、原版三档（F9）；“功能开关”里的“地图细节”可以在柔和（低，默认）和鲜艳（高）之间切换。
- 状态栏显示已出击部队数和上限。

**中文**
- 简体中文译文由 **Claude Opus 5.6** 根据日文原文翻译并校对，包括菜单、名称、任务简报、战果和片头，没有使用其他汉化版的内容。
- 游戏内可以切换中、英、德、法、西、日文。Esc 菜单始终是中文。
- 切到原版画面时，部队、武器、地形等名称显示英文。

**操作**
- 鼠标、键盘和手柄，按键可以在 Esc 菜单里修改。
- 10 个快速存档位置、可调速度、敌方回合加速、一键全自动执行、超出移动范围时直接设定行军目标。

**音乐**
- 片头曲和各国的曲子由军乐队重新演奏：旋律取自游戏自己的数据，乐器是真实采样，英国的《Highland Laddie》用风笛。可以随时换回原版音色。
- 片尾曲保持原版。标题菜单里有“BGM 试听”；总音量、音乐和音效可以分开调，最高 200%。

**规则开关**（Esc →“功能开关”，可以随时切换）

| 开关 | 默认 | 作用 |
|---|---|---|
| 战役过关奖励 | **开** | 战役获胜得到一个缴获的单位（少数地图没有） |
| 飞机不阻挡地面部队 | **开** | 敌方飞机不再挡住地面部队和舰船 |
| 格纳库 | 关 | 单位可以收起（移动后也可以）并在以后出击，最多 250 个，不占名额 |
| 名额只限出击部队 | 关 | 没有出击的单位不占名额 |
| 机场周围补给 | 关 | 飞机在机场旁边一格也能补充燃料和弹药 |
| 回合开始时自动补给 | 关 | 能补给的单位自动补给，价格和条件不变 |
| 载具和反坦克炮全部可生产 | 关 | 已研发的运输载具和牵引反坦克炮都能生产 |
| 单位载具 | 关 | 步兵和牵引火炮可以买一辆载具，随时上车、下车 |
| 步兵配反坦克炮 | 关 | 步兵可以多带一门牵引反坦克炮 |
| 进化后保留经验 | 关 | 步兵保留 200，其他单位 150（原版清零） |
| 自走炮移动后攻击 | 关 | 坦克歼击车移动后也能攻击，先手降低 |
| 侦察单位分段移动 | 关 | 装甲车和侦察 5 以上的飞机可以分几次移动，用完移动力为止 |

全部关闭就是原版规则。

## 安装

需要 64 位 Windows 10（1903 或更高版本）或 Windows 11。目前只提供 Windows 版。

1. 从[本仓库的 Releases](https://github.com/saintzou86-code/advanced-daisenryaku-hd-cn/releases)下载
   `AD-HD-CN-v0.9.4-windows-x64.zip`，解压到任意文件夹。
2. 准备日版 Rev A 的 ROM：1,048,576 字节，CRC32 `E0D5E18A`，未压缩的 `.md` 或 `.bin`。
3. 启动 `Advanced Daisenryaku HD CN.exe`，选择 ROM。只问一次；补丁打在副本上，不修改你的文件。

程序没有数字签名，SmartScreen 可能拦截。请先核对下载文件的 SHA-256，再选“更多信息”→“仍要运行”。
如果杀毒软件报警，请不要关闭它，到 Issues 反馈。

它和上游版本的程序名、数据文件夹都不同，可以同时安装。

## 操作

| 键盘 | 手柄（Xbox） | 作用 |
|---|---|---|
| 方向键 | 十字键、左摇杆 | 移动光标 |
| Z / X / C / 回车 | A / B / X / START | 确定 / 取消 / 地图菜单 / 开始 |
| Esc | SELECT | 菜单 |
| F3 | Y | 全自动执行 |
| F4 | RB | 切换快速存档位置 |
| F5 / F7 | 按下左 / 右摇杆 | 快速存档 / 读档 |
| F6 | LT | 切换速度 |
| Tab | RT | 按住加速 |
| F9 | LB | 地图大小 |
| F10 | – | 高清 / 原版画面 |
| F11 | – | 全屏 |

鼠标：左键确定，右键取消，中键打开地图菜单，点小地图跳到该处。

## 存档

存档和设置在 `%APPDATA%\Advanced Daisenryaku HD CN`。备份时退出游戏，复制整个文件夹。
`ad-tr.srm` 是游戏内的存档；快速存档（`quick*.state`）换版本后可能不能用。

导入存档：退出游戏，把日版原版在模拟器里的电池存档（`.srm`、`.sav`）或别处的 `ad-tr.srm` 拖到
`Advanced Daisenryaku HD CN.exe` 上。3 个存档位置会一起换掉，原来的会先备份。模拟器的即时存档不能导入。

用其他汉化、英化 ROM 或旧版本做的存档，势力和剧本名称可能显示错误，可以用
[`tools/srm_convert.py names`](docs/notes/saving.md#a-save-from-another-build) 转换。

## 编译

需要 Visual Studio 2022 生成工具、Git、Python 3.11 以上（Pillow、NumPy）和日版 ROM。
segagenesisrecomp 会自动下载到同级目录并打上本项目的补丁：

```powershell
powershell -ExecutionPolicy Bypass -File tools\build.ps1 -Rom "日版 ROM 的路径.md"
```

完成后运行 `play-hd.bat`。准备工作和打包见 [`DEVELOPMENT.md`](DEVELOPMENT.md) 和
[`docs/notes/windows.md`](docs/notes/windows.md)（英文）。Mac 的脚本来自上游，本版没有在 Mac 上编译或测试。

## 美术的来源

- 战斗背景、地形，以及部分单位和人物，先由**图像生成模型**画出草稿，再经过多次手工调整，最后用程序处理。
- 其余单位由**代码绘制**（`tools/hd/drawn*.py`），参照历史照片和侧视图；有些型号没有找到侧视图，细节可能不准确。
- 中文字形来自 Noto Sans SC，西文字形来自 Nunito Sans。声音和音乐来自你自己的 ROM。

## 许可和致谢

代码、译文和美术按 [PolyForm Noncommercial 1.0.0](LICENSE) 发布：可以免费使用、修改和分享，不得出售。
第三方组件和字体见 [`NOTICE.md`](NOTICE.md)。

- **hexporter**：原生移植、HD 文字、16:9 画面，以及英、德、法、西译文。
- **Matthew Stanley**：segagenesisrecomp。
- **Nebelwurfer HQ**：2002 年的英文菜单补丁，上游英文译文的参考。

原版游戏的版权和商标归 SEGA、SystemSoft 所有。本仓库和发布包不含 ROM。发布的程序含有由游戏代码翻译成的机器码，补丁含有改动过的数据；
上述许可不授予原游戏的任何权利。

---

## English

**大战略 非官方高清重制版** (Advanced Daisenryaku HD CN) is an unofficial, independently maintained modified version of hexporter's
[advanced-daisenryaku](https://github.com/hexporter/advanced-daisenryaku), the native port of the 1991 Mega Drive strategy game,
built with Matthew Stanley's [segagenesisrecomp](https://github.com/mstan/segagenesisrecomp). The original
game is copyright and trademark of SEGA and SystemSoft. Free and non-commercial (PolyForm Noncommercial 1.0.0).

It is based on upstream 0.1.2 and developed separately since, with version numbers of its own; it does not follow upstream's releases.

**No ROM included:** you need your own dump of the Japanese cartridge, Rev A (1,048,576 bytes, CRC32 `E0D5E18A`).

What this version adds:

- full-colour HD art for the map, battles and all 690 units (F10 shows the original pixels), and a minimap;
- a Simplified Chinese translation of our own, translated and proofread by Claude Opus 5.6 from the Japanese original;
- mouse control, an Esc menu (in Chinese only) with key settings, save states and speed;
- optional rules. On by default: captured units as campaign rewards, and aircraft that do not block ground units. Off by default:
  a hangar for 250 units, vehicles and anti-tank guns for infantry, automatic supply and more.

The game starts in Chinese. To change the language, press C three times on the map, choose 系统 and go to the last row
(English, Deutsch, Français, Español, 日本語); the choice is kept.

Part of the art (backdrops, terrain, some units and figures) was drafted with an image model and then adjusted by hand many times. The other units are drawn by code after
historical photographs and side views.

Windows x64 only; the Mac scripts come from upstream and are untested here. Building: [`DEVELOPMENT.md`](DEVELOPMENT.md). Please report
problems in [this repository's issues](https://github.com/saintzou86-code/advanced-daisenryaku-hd-cn/issues), not upstream.
