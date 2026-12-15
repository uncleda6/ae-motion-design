# AE Motion Design

把一句旁白拆成可执行的动作节拍，在 After Effects 里用可编辑的表达式实现，再用渲染画面检查节奏。

An agent skill for After Effects motion design. Plan beats, generate editable expressions, and review rendered shots. The guides are in Chinese. The scripts run locally.

## 从一次清单切换看动感

[下载 6 秒对比样片](https://raw.githubusercontent.com/uncleda6/ae-motion-design/main/references/feel-study.mp4) · [逐帧拆解](references/feel.md) · [技能入口](SKILL.md)

暂停在第 62 帧。左边的线、圆点和底色一起移动。右边的线已经接近下一项，圆点正在下落拉长，底色还留在上一项。三个部件共享同一个进度，分别按时间差、速度和距离响应。

## 安装

以 Codex 为例，克隆到技能目录，重启客户端或开一个新会话。已有同名文件夹时，请先保留本地改动，避免覆盖。

**Windows PowerShell**

```powershell
git clone https://github.com/uncleda6/ae-motion-design.git "$HOME/.codex/skills/ae-motion-design"
Set-Location "$HOME/.codex/skills/ae-motion-design"
```

**macOS / Linux**

```sh
git clone https://github.com/uncleda6/ae-motion-design.git ~/.codex/skills/ae-motion-design
cd ~/.codex/skills/ae-motion-design
```

也可以下载仓库 ZIP，解压后把直接包含 `SKILL.md` 的目录改名为 `ae-motion-design`，放入客户端的技能目录。自定义了 `CODEX_HOME` 时使用其下的 `skills` 文件夹。

### 按任务选择依赖

| 任务 | 所需环境 |
|---|---|
| 给旁白排节拍、诊断分镜 | 能读取 SKILL.md 的智能体，或直接阅读[设计指南](references/direction.md) |
| 在 AE 中构建、审计和改时 | Adobe After Effects 与可运行 JSX 的环境。三个 JSXINC 库通过 `#include` 加载 |
| 检查 JSX 的缓动占比 | Python 3.9+，只用标准库 |
| 查找画面停顿 | Python 3.9+、FFmpeg 和 ffprobe。恒定帧率视频可用 `--fps` 代替 ffprobe |
| 截帧、拼联系表、筛查重复镜头 | Python 3.9+、Pillow 9.1+、FFmpeg 和 ffprobe |

FFmpeg 需支持 `-fps_mode`。把可执行文件放入 PATH，或在命令末尾传入 `--ffmpeg` 和 `--ffprobe` 路径。安装 Pillow 可在虚拟环境中运行 `python -m pip install -r scripts/requirements.txt`。如果系统使用 `python3`，请相应替换命令。

本仓库不捆绑 AE、剪辑软件、MCP 服务或云端 API。可以从 AE 的脚本菜单手动执行 JSX。希望智能体直接操作 AE 时，另行配置可用的本地执行方式。仅运行审片脚本无需安装 AE。

## 试一遍

在新会话中输入以下请求。

> 使用 $ae-motion-design。给“包裹到达，扫码核验，确认后放行”设计一段 6 秒、30 fps 的动画。先给节拍表，标明主动作、接触帧和次级反应，暂时不要改工程。

在仓库根目录运行以下命令，检查样片并生成两组对照图。

```sh
python scripts/feel_check.py --video references/feel-study.mp4
python scripts/review_motion.py references/feel-study.mp4 --out inspect-beat --only --beats 56,60,63,66,70,76 --radius 0 --cols 3
python scripts/review_motion.py --shots references/shots.json --out inspect-cuts --compare
```

第一条会识别 180 帧，并提示结尾有约 1.6 秒静止。教学样片特意留出了观察时间。第二条输出六帧联系表，第三条读取[镜头清单](references/shots.json)并生成图像相似候选。每次使用新的输出目录。报告 `review.json` 含本机路径，分享前请检查。

- **时间基准**　首帧为 F0。镜头清单的 end 不含末帧。`--hold 131-179` 按含首尾的区间跳过停顿检查。活动量用相邻帧之差估算，F62 表示 F62 到 F63。可变帧率视频按平均帧率估时，需另核对时间戳。
- **脚本分析**　用 `python scripts/feel_check.py --jsx build.jsx` 检查自己的构建脚本。名称匹配会漏掉默认值和别名，也可能统计注释。35% 是复看片段时的提示。脚本执行成功不表示画面已通过审查。
- **AE 接入**　从[表达式与控制层示例](references/after-effects.md)开始。单独加载库只定义函数。改时测试会临时移动控制层并调整滑块，仅在可编辑副本上运行。
- **审片**　[抽帧和查重说明](references/review.md)解释剪点采样、源片重叠和相似镜头的局限。最后还要按正常速度连播，核对旁白重音。

## License

[MIT](LICENSE) © 2026 uncleda6
