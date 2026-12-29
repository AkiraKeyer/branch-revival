# 执行、审片和恢复

## 准备

命令从本 Skill 根目录执行。把 `WORK`、`VIDEO` 等替换成真实路径。使用一个新建且独立的工作目录。生成物和临时缓存不要写进安装目录。Windows 上可以将下文的 `python` 换为虚拟环境中 `python.exe` 的绝对路径。若 PowerShell 管道显示中文乱码，在当前进程设置 `[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)` 和 `$env:PYTHONUTF8="1"`。

- Python 3.10+ 负责选帧、跟踪、合成和调度。优先复用已满足依赖的环境；需要时在工作区外部或工作目录中新建虚拟环境，按授权安装 `python -m pip install -r requirements.txt`。不要改 Blender 内置 Python。
- 要有 ffmpeg、ffprobe、PNG 和 libx264。HLG 或 PQ 输入还需要 zscale 和 tonemap。`doctor` 会试读写 OpenEXR。未标或标错色彩的素材要先核实。HDR 在拆帧前统一映射到 BT.709 SDR，先验肤色和纸白，避免二次转换。
- 预估磁盘空间时保留底片、双通道和合成帧。可先用 5 帧估算实际消耗。1080p 也会先解出 4K 中间底片。输入片长至少 283 帧，拍足 10 秒以上更易选择动作。
- 渲染端采用 Blender **4.5 LTS**。脚本使用此版合成器接口。其他版本即使网格检查通过，也不代表投影渲染可用。`BLENDER` 可指向可执行文件。也可给 `doctor`、`check`、`proof`、`preview`、`render` 加 `--blender "完整路径"`。
- 默认寻找 NVIDIA OptiX，其次 CUDA。没有就停下来报告。已同意 CPU 长任务时在渲染命令加 `--device cpu`，不会自动切换 CPU。当前脚本不选择 Metal、HIP 或 oneAPI 设备。
- 第一次收到实拍时按 [定位与手势](calibration.md) 生成并核对 `capture.json`。如中途退出但 `raw/000.png` 到 `raw/282.png` 已经齐备，运行 `python scripts/revive.py inspect "WORK"` 重建总览。切换片源或时间段时另开工作目录。

## 在已授权的渲染端制作

默认 `--profile hd` 使用 1920×1080，自适应采样上限 48。明确要求原生 4K 时使用 `--profile uhd --passes take4k`，3840×2160，采样上限 256。每步使用一致的档位和通道名。先打小样测实际帧耗时，向用户说明剩余时间范围、取决于植物密度和传输的偏差。

```sh
python scripts/revive.py check "WORK"
python scripts/revive.py proof "WORK"
python scripts/revive.py preview "WORK"
python scripts/revive.py status "WORK"
python scripts/revive.py render "WORK"
```

| 阶段 | 实际动作和输出 |
| --- | --- |
| check | 启动后台 Blender，在六个时间点构建网格并打印顶点数。无渲染。 |
| proof | 根据本片节奏选落枝、躲闪、探身、到达远端和停稳五张图，写 `edit/take01/`。 |
| preview | 除上述图外，生成靠近至探身附近的连续原速片，默认输出 `results/take01-preview.mp4`。 |
| status | 对照标定、场景脚本、采样、分辨率、两个 EXR 的文件头和字节数，报告有效帧、连续帧和缺口。 |
| render | 仅补出缺失的 Cycles 帧。入画前用同一批底片，合成 0～282 全部帧，输出 `results/take01-render.mp4`。 |

先审 `proof`，再审 `preview`，通过后执行 `render`。用户要求阶段确认时不要一次性全部提交。`--output "新的路径.mp4"` 可自定视频路径。已有成片不会被覆盖。合成帧可重建，若需做 A/B 比较先另存审核图。

## 已授权的远程渲染

`--plan` **只列命令**，不会连接服务或申请卡。先检查实际授权、卡型和费用限制，尊重用户指定的后端及现有会话。没有明确授权时不提交计费任务，不转移数据，不主动释放会话。

```sh
python scripts/revive.py proof "WORK" --plan
```

1. 使用用户已授权的后端，在远端空目录里按二进制放置 `scripts/tree.py`、`WORK/capture.json`。前者是场景代码，后者只有本次解算的数值数据和设置。无需上传原视频、音轨、私有密钥或其他项目文件。两份文件的字节必须与本地一致。
2. 将远端命令中的 `WORK` 换成远端实际目录。先执行 `blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "WORK/tree.py" -- "WORK" check`。确认环境后执行 `--plan` 打印的真实缺帧命令。若路径有空格，两处路径都要加引号。不同机器仅分配互不重叠的区间。
3. 将每帧的 `NNN.exr`、`NNN.paper.exr` 和 `NNN.json` 取回本地 `WORK/take01/`，不要改名或编辑。只处理可信来源的二进制文件。运行 `status`，再运行 `python scripts/revive.py proof "WORK" --compose-only`。
4. 按审片结果，对 `preview` 和 `render` 分别重复 `--plan`、执行、取回和 `--compose-only`。只有全部需要的通道齐备才会合成。完整成片不依赖实拍机上的 Blender。

## 常见返修

- 指尖穿模或手挡住时枝叶穿帮，优先补正确的手部遮罩。画面漂移时回到定位环节核对纸角和镜头。若落纸太急或躲闪过快，修改 `marks.json` 中的动作时刻，重新运行 `register`。标定变更必换新通道名，例如 `--passes take02`。
- 比较同一张实拍的手部和枝条阴影方向、色温、边缘厚度。场景默认是右上大面积柔光。需要换灯位或改几何时，将整个 Skill 复制到本次项目的独立工具目录再改 `scripts/tree.py`，工作目录保持分开。以新代码开新通道，不能在同一通道混用不同镜头、灯光、快门或采样参数。`capture.json` 和 `tree.py` 的字节摘要用于匹配，不能识别手动修改的环境变量。
- 只改合成时可小幅调整环境变量 `SC_GAIN`（亮度，默认 2.02）、`SC_SHADE`（投影强度，0.922）、`SC_FOOTPRINT`（柔化，0.302）、`SC_GRAIN`（颗粒，1.54）。先比较同一张图，再以 `--compose-only --output "新的路径.mp4"` 输出。切换项目时恢复默认。
- 想先检查任意已完成帧，可运行 `python scripts/compose.py "WORK" take01 42 93-95 247`。替换为实际帧号。指定 `--movie "局部.mp4"` 时帧号必须连续，4K 用 `--profile uhd`。只取静态工程可用 `blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/tree.py -- "WORK" save 247 "新文件.blend"`。这是指定帧的网格快照，保存前确认目标不存在。逐帧生长由场景脚本计算。
- 可在**渲染机**的通道目录放空文件 `PAUSE`，当前帧完成后停止。复核需求后再移除自己的暂停文件，重跑原命令会跳过匹配的已完成帧。文件损坏优先重新取回，或切新通道重渲。不要伪造元数据，不要用相同静帧补洞。
- 原速查看首尾、入画、指缝、着地、滑移、折返、叶梢安定。视频编码后会执行 ffprobe 规格检查和完整解码。通过解码只能说明文件可读，真实感和剪接连续性仍需看图与试放确认。
