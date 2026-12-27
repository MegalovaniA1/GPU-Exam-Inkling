# GPU 架构与编程｜Inkling 2 Mini 离线答题

**接收机 AI 请按以下顺序执行。** 目标是在 Windows 笔记本上装好本地答题系统，断网后跑完 4K、8K 两档测试和 CUDA 截图实测，最后根据本机报告说明适合用哪个入口。保留原模型版本、量化、提示词、题库、资源预算和评分规则。用户已安装的文件不要覆盖。

| 当前情况 | 从哪里开始 |
|---|---|
| 首次安装 | 按第 1、2 节下载程序、核验模型，运行[第 3 节一键测试](#stability)，再做[第 4 节截图自测](#ocr)。 |
| 已装好程序和模型 | 按 [3.1](#stability) 更新仓库或只取工具，先按[第 4.1 节](#ocr)补装截图组件。无需重下课程包或模型。 |
| 已做过测试 | 读取这次的两份 `stability_*.txt` 和逐题报告，按[结果清单](#results)汇报。若只剩五题记录，请说明缺少整卷结果。已完成整卷、只补 OCR 的电脑可直接做第 4 节。 |

> 可以对接收机 AI 说「请按这份 README 安装并完成一键考前测试。已安装的部分保留，先跑快速检查，再跑两档整卷，然后打开 25 做离线 OCR 自测和代码截图题。请报告实际窗口、识别原文、是否人工校对、模型答案和启动建议。」
>
> 仓库为私有。遇到 404，请先由使用者登录有读取权限的 GitHub 账号，并确认终端也能访问仓库。不要把密码或令牌发到对话里。如果 AI 依赖网络，请在断网前准备好本地入口和下面的说明。测试本身不需要联网。

**默认入口**　要用截图就开 **25**（4K 起步，按需升档）或 **26**（8K 起步）。原入口 21、22 仍然保留。一次只开一个，21、22 的图片按钮仍是原版 Windows OCR。

**两个目录不要混用。** 下文默认仓库目录为 `D:\GPUExam-download`，存放 `prepare.py`、`install_ocr.py`、[CUDA-OCR](CUDA-OCR/) 和 [GPUExam-Check](GPUExam-Check/)。安装目录为 `D:\GPUExam`，存放 `run.cmd`、`bench`、`tools` 和模型。实际路径不同时请同步调整。测试工具和约 6.8 MiB 的截图组件随仓库提供。原始 13 个分片和大模型不变。

[截图增强指南](#ocr) · [识别对比](docs/ocr.md) · [课程包分片](parts/) · [安装与排障](docs/deploy.md) · [模型核验](docs/models.md) · [测试与阅卷](docs/tests.md) · [开发机验证记录](docs/verification.md)

## 1　下载到接收机

目标环境为 Windows x64、RTX 3060 Laptop 6 GB、16 GB 物理内存，答题进程组按 13 GiB 工作集和 6 GiB 专用显存预算运行。建议插电，留出至少 22 GiB 磁盘空间，保留系统管理的分页文件。准备 [64 位 Python 3.12 或 3.13](https://www.python.org/downloads/windows/)（含 Tcl/Tk，加入 PATH）和可用的 NVIDIA 驱动。程序包自带 llama.cpp、CUDA 运行库及 Ollama CPU 运行时，无需另装 CUDA Toolkit、Ollama 或 pip 依赖。

**推荐方法 · 让 AI 下载并安装**　打开 PowerShell。下例假设 D 盘可写，下载目录和安装目录均为新目录。盘符不同请同步替换。先确认 Git、[Git LFS](https://git-lfs.com/) 和 Python 可用。

~~~powershell
git --version
git lfs version
python -IB -X utf8 -c "import sys,struct,tkinter; print(sys.executable,sys.version,8*struct.calcsize('P'),tkinter.TkVersion)"
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
~~~

首次访问私有仓库时，按 Git 的登录提示在浏览器里授权。若使用 GitHub CLI，可先执行 `gh auth status`，未登录时用 `gh auth login --web` 完成登录。下面每一步成功后再继续。已克隆过的目录可以直接进入后重试 `git lfs pull`。

~~~powershell
git -c lfs.concurrenttransfers=3 clone --depth 1 https://github.com/MegalovaniA1/GPU-Exam-Inkling.git D:\GPUExam-download
if ($LASTEXITCODE) { throw '克隆失败，请检查身份、网络和目标路径' }
Set-Location -LiteralPath 'D:\GPUExam-download'
git -c lfs.concurrenttransfers=3 lfs pull
if ($LASTEXITCODE) { throw '未拿到完整 ZIP，请检查 Git LFS 和访问权限' }
python -IB -X utf8 prepare.py --dest 'D:\GPUExam'
if ($LASTEXITCODE) { throw '校验或解压失败，先查看上方信息' }
~~~

`prepare.py` 会自动合并 13 片、核对每一片与完整 ZIP 的 SHA-256、解压、调用包内文件自检，再单独安装 25、26 和离线 OCR 组件。合并时用临时文件，完成后自动释放。它不下载模型、不覆盖旧目录、不修改系统设置。仅核验时运行 `python -IB -X utf8 prepare.py --check`。如果电脑使用 Python 启动器，可将示例中的 `python` 换成 `py -3.13` 或 `py -3.12`。

**如果网络中断**　克隆时可能已创建 `D:\GPUExam-download`，但部分 LFS 文件尚未下载。先检查该目录是否有 `prepare.py` 和 `PARTS.sha256`。如果有，进入该目录重试 `git -c lfs.concurrenttransfers=2 lfs pull`，通过 `python -IB -X utf8 prepare.py --check` 后再执行 `--dest`。已完整下载的分片可以复用。不要手工拼接或逐个解压。

**只用浏览器时**　登录后下载仓库首页的 **Code → Download ZIP** 并解压，保留 `prepare.py`、`PARTS.sha256`、`parts`、`install_ocr.py`、`CUDA-OCR` 和 `GPUExam-Check` 的相对位置。在 [parts 目录](parts/) 逐个打开 `.part01` 至 `.part13`，使用各文件页的下载按钮保存完整分片。仓库源码压缩包里可能只有 [Git LFS 指针](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage)。分片若只有几百字节，请用实际下载的同名文件替换。前 12 片每片 128 MiB，最后一片约 116.6 MiB。进入含 `prepare.py` 的目录执行 `python -IB -X utf8 prepare.py --dest 'D:\GPUExam'`。

**已持有单个完整 ZIP 时**　可以跳过分片。下表是原始交付包的数据，与分片合并结果完全相同。仓库源码 ZIP 的哈希不适用。

| 检查项 | 应有值 |
|---|---|
| 文件名 | `GPUExam-20261227.zip` |
| 文件大小 | 1,732,880,207 字节，约 1.61 GiB |
| SHA-256 | `411d00eef6a48c5a98faf385d57260d2154b83b1b1d7d8e072d265f4b6c83195` |

手上已有原始 ZIP 时，在文件所在目录执行以下命令。文件名不同请替换第一行中的文件名。ZIP 已含一层 `GPUExam`，解压到 D 盘根目录即可。手动解压后请按 3.1 和 4.1 补装截图工具。如果用 `prepare.py` 已成功解压，直接进入第 2 步。

~~~powershell
$zip = Get-Item -LiteralPath '.\GPUExam-20261227.zip' -ErrorAction Stop
if ($zip.Length -ne 1732880207 -or (Get-FileHash -LiteralPath $zip.FullName -Algorithm SHA256).Hash -ne '411d00eef6a48c5a98faf385d57260d2154b83b1b1d7d8e072d265f4b6c83195') { throw '压缩包不完整或版本不符' }
if (Test-Path -LiteralPath 'D:\GPUExam') { throw '请先选择一个空的安装位置，保留原有版本' }
python -IB -X utf8 -m zipfile -e $zip.FullName 'D:\'
if ($LASTEXITCODE) { throw '解压失败' }
Set-Location -LiteralPath 'D:\GPUExam'
python -IB -X utf8 tools/selfcheck.py --files
if ($LASTEXITCODE) { throw '文件自检失败，请重新核对 ZIP' }
~~~

## 2　联网准备模型，只做一次

此后的工作目录是 **`D:\GPUExam`**，里面应同时看到 `run.cmd`、`exam8`、`tools`、`bench`。进入后双击 **01_联网准备模型.cmd**。AI 建议直接用下列命令，避免双击脚本末尾的暂停。

~~~powershell
Set-Location -LiteralPath 'D:\GPUExam'
python -IB -X utf8 setup/models.py download
if ($LASTEXITCODE) { throw '模型下载未完成，请查看 docs/models.md 并保留分片' }
python -IB -X utf8 setup/models.py verify
if ($LASTEXITCODE) { throw '模型不匹配，请勿跳过校验' }
~~~

下载约 **11.46 GiB**，共核验 6 个文件。主答使用 `Inkling-2-Mini-UD-IQ3_XXS.gguf`，向量检索使用 `qwen3-embedding:0.6b`（CPU，1024 维）。下载中断可重跑同一命令续传。遇到连接困难时执行 `python -IB -X utf8 setup/models.py probe`，并参考 [模型排障](docs/models.md)。保持量化、向量版本和索引一致。

<a id="stability"></a>

## 3　离线稳定性测试

### 3.1　联网时先拿到工具

新克隆的仓库包含 [GPUExam-Check](GPUExam-Check/)。运行过新版 `prepare.py --dest` 的用户直接进入 3.2。稳定性工具保留在仓库中，OCR 组件另装入程序目录。若是旧版克隆，先确认下载目录是本仓库的 `main` 分支、没有本地改动，再执行以下命令。若有本地改动请保留，改用下面的独立下载方式。

~~~powershell
git -C 'D:\GPUExam-download' pull --ff-only
if ($LASTEXITCODE) { throw '更新未完成，请检查访问权限和本地修改，不要强制重置' }
~~~

如果已有完整安装，手头只有原 ZIP 或没有仓库目录，可以只下载工具。在空的新路径运行下面两条，然后将下文 `$repo` 换成 `D:\GPUExam-tools`。此方式只用于已装好程序的电脑。

~~~powershell
git clone --depth 1 --sparse https://github.com/MegalovaniA1/GPU-Exam-Inkling.git D:\GPUExam-tools
if ($LASTEXITCODE) { throw '请检查 GitHub 权限和目标目录' }
git -C 'D:\GPUExam-tools' sparse-checkout set GPUExam-Check CUDA-OCR
if ($LASTEXITCODE) { throw '未取得测试工具' }
~~~

如果已有程序但没有 25、26 入口，请先在联网时按[第 4.1 节](#ocr)完成补装。断网前将截图测试步骤保存在本机。

### 3.2　只启动一次

1. 电脑插电，打开考试时会使用的浏览器和讲义 PDF。回到已打开的 21、22、23、25 或 26 命令窗口，按 **Ctrl+C** 退出，确认没有其他批测运行。
2. **先把命令保存到本机。** 如果断网后 AI 会下线，先由 AI 将整个 `GPUExam-Check` 文件夹复制到含 `run.cmd` 的安装目录，保留已有文件。让使用者断网后双击 `D:\GPUExam\GPUExam-Check\一键考前测试.cmd`。不要只复制一个 CMD 文件。也可直接用下面的 PowerShell 命令，无需复制。
3. 由使用者断开外网，保留本机回环。工具不会改网络设置。只选双击或命令行其中一种，等整个过程退出。中途不要休眠、并行启动模型或重复派发试题。若实际未断网，请将离线情况记为“未验证”。

~~~powershell
$repo = 'D:\GPUExam-download'
$app = 'D:\GPUExam'
$check = Join-Path $repo 'GPUExam-Check\一键考前测试.cmd'
if (!(Test-Path -LiteralPath $check -PathType Leaf)) { throw '检查仓库路径及第 3.1 节' }
if (!(Test-Path -LiteralPath (Join-Path $app 'run.cmd') -PathType Leaf)) { throw '安装路径应直接包含 run.cmd' }
& $check "$app"
$rc = $LASTEXITCODE
if ($rc -ne 0) { throw "本次检查未完整通过，退出码 $rc。保留记录，按第 3.3 节排查" }
~~~

| 执行顺序 | 工具自动完成的工作 | 应查看的结果 |
|---|---|---|
| 第一轮 `quick` | 先执行原 02、03 自检，再用与 05、06 相同的五题，固定 4096 和 8192 分别实答并评分 | 讲义实际使用向量检索，CANN 有命中，4K 首答 B 并引用讲义。长代码完整进入 8192 并回答 14。两档各 5 题。 |
| 第二轮 `full` | 第一轮正常退出后重新自检，固定 4096 跑 C 卷 50 题，再固定 8192 跑同一套 50 题 | 两档各有自己的完整输出数、耗时、资源、成绩和报告。一次连续运行只代表本次条件。 |

两轮一共 **110 次计分作答**，五题取自 C 卷，另外还有自检题。两轮分开统计。自检再次加载属于正常现象。正常跑完后无需再单独启动 02、03、05、06 或重复跑 C 卷。退出码为 0 说明脚本正常完成，答题正确率要看原评分报告。

<a id="results"></a>

### 3.3　AI 如何核实与汇报

以安装目录的 `temp` 为准。只读取本次控制台打印的路径。之前的试跑和中断记录要保留，不能拿来补齐本轮。

- **总览**　`temp\stability_日期_时间_进程号.txt`。两轮各一份，首行有 `quick` 或 `full`。核对报告末尾、实际档位与完整输出数。只搜索“检查结束”会误读开头的提示。
- **自检**　`temp\preflight_*.json` 可查设备、实际窗口、检索、长代码和资源采样。**逐题**　`temp\bench\<运行名>\report.html` 和 `summary.json` 可查首答、来源、提示、计分和待阅项。
- **中断**　保留终端错误、`progress.json`、`partial.txt`、`events.jsonl` 和已完成的报告。不要把未完成、回退到 4K 或只通过文件检查的结果写作 8K 成功。若升档自检失败，后面的固定窗口批测可能还没开始。
- **答题与稳定性分别汇报。** 错题按原规则扣分，不当作崩溃。检查有没有掉档、卡住、漏答、输出截断或资源越界。进程组工作集上限为 13312 MiB（13 GiB），专用显存为 6144 MiB（6 GiB）。私有提交单列。其他程序和系统仍需空间。
- **速度**　对照累计用时、最慢三题和前后十题中位数。P90 表示约九成题在该时长内完成。题目难度不同，仅凭后十题变慢无法判定机器降频。

请按下表给使用者汇报整卷。先说明机器、驱动、是否断网、讲义及 CANN 检索、自检和五题结果。未知项写“未测”或“未完成”，不要代填开发机成绩。

| 实际窗口 | 完整输出 | 正确率与得分 | 均时 / P90 / 最慢题 | 总耗时 | 工作集 / 专用显存 / 私有提交峰值 | 中断、回退与待阅 |
|---|---|---|---|---|---|---|
| 4096 | … / 50 | … | … | … | … | … |
| 8192 | … / 50 | … | … | … | … | … |

**给出使用建议和报告位置。** 两档都能完整运行且速度合适时，截图优先开 25，长代码多可开 26。若 8K 有异常，先单独验证 4K。21 和 25 从 4K 起步，遇到长题仍会尝试升档，必要时按函数拆分。最后退出批测，打开 25，按第 4 节核实截图识别，并按第 5 节检查答题与讲义引用。

### 3.4　仅在需要排查时单独运行

在仓库目录打开 PowerShell，以下示例单独核实 4K。安装路径不同请调整。其他可选模式为 `8k`、`quick`、`full` 和 `files`。`files` 只查文件及题面。每次诊断单独留存，不能替换最初的结果。

~~~powershell
& '.\GPUExam-Check\开始稳定性测试.cmd' 4k 'D:\GPUExam'
if ($LASTEXITCODE) { throw '4K 独立复测未通过，请保留控制台与原始记录' }
~~~

考纲 A、B、C 卷各 50 题，简单卷 100 题、困难卷 300 题、CUDA 附加卷 30 题，共 **580 题**。双击安装目录下的 `bench\离线题册.html` 可自行练习。其他卷、单独抽测、暂停和人工阅卷见[测试与阅卷](docs/tests.md)。测试题、答案与批测记录请始终和正式检索库分开。

<a id="ocr"></a>

## 4　用截图分析 CUDA 代码

**尽量截未缩小的等宽代码。** 开发机用 14 段新代码的 28 张截图做同图对照，忽略空白后整图一致从 0/28 提高到 22/28。清晰等宽原图为 21/22，缩小后的 3 张都有误读。这里比较的是截图转写准确性，原版使用本机中文 Windows OCR。详见[实测与误读例子](docs/ocr.md)。

### 4.1　首次安装与旧版补装

**新用户**　从本仓库最新版运行 `prepare.py --dest` 时会自动安装。程序目录已有 **25** 和 **26** 两个入口时，只需核验和浏览器自测。**已安装用户**　不用重下原始 13 个分片或主模型。按第 3.1 节更新仓库或只取工具。旧的稀疏克隆可执行 `git -C D:\GPUExam-tools sparse-checkout add CUDA-OCR`。若下载后只手动解压了原始课程 ZIP，也需要补装。

下列命令以完整克隆为例。仅下载工具时，把 `$repo` 换成 `D:\GPUExam-tools`。脚本会先核对原版及增强组件的独立清单，已有且一致的文件会跳过，遇到不同的同名文件就停止。保留旧版 21、22 和原题库。

~~~powershell
$repo = 'D:\GPUExam-download'
$app = 'D:\GPUExam'
Set-Location -LiteralPath $repo -ErrorAction Stop
python -IB -X utf8 .\install_ocr.py --root "$app"
if ($LASTEXITCODE) { throw '请核对下载目录里的 CUDA-OCR 和安装目录里的 run.cmd，不要覆盖原文件' }
python -IB -X utf8 .\install_ocr.py --root "$app" --check
if ($LASTEXITCODE) { throw '截图组件核验失败，保留原 21 入口并排查' }
~~~

### 4.2　离线自测与实际操作

1. 退出所有批测和已经运行的答题服务。断开外网，双击安装目录的 **25_CUDA截图增强_4K.cmd**。默认 4K，长题按原规则自动尝试升至 8K。已验证 8K 且常做长题时，也可用 **26_CUDA截图增强_8K.cmd**。同时只开一个服务。
2. 使用本机 Edge 或 Chrome 打开 [答题页](http://127.0.0.1:18762/)，点击 **图片识题 · CUDA 增强 → 离线自测**，等待“等宽代码 通过”和“本地英文 通过”。这是浏览器实测。命令行的文件核验和第 3 节模型测试各自独立，不能代替这一步。
3. 勾选 **CUDA 代码题**，点进代码框，按 **Win+Shift+S** 框选原尺寸代码，然后 **Ctrl+V**。不要把图片粘到聊天框里。也可用“选择图片”，切换到“代码片段”后点“重新识别”。中文问题和代码在同一图时，分别框选，使用“中文题干”和“代码片段”各识别一次。
4. **自动 · 等宽优先** 适合屏幕原图。有些非等宽图会自动转入本地英文 OCR。可以手动改为“本地英文 OCR”或“Windows 原版”，再点“重新识别”。中文题干和 Windows 原版需要系统 OCR 语言组件。增强代码路径的英文字库随仓库提供，离线使用，不需要额外安装 Node.js 或 Python 库。
5. 对照原图看标色处，点击行号定位。特别注意 `i/1/l`、`O/0`、`< / <=`、`*`、括号、线程坐标和数组下标。高亮只能标出已读到的内容，遗漏整项需要看原图。有疑问可展开“查看引擎原文”。校对后点 **填入代码**，再输入问题，按 **Ctrl+Enter**。识别不会自动提问，也不会执行截图中的代码。
6. 若只见旧版按钮，先确认打开的是 25 或 26 且旧服务已退出，再刷新页面。若英文字库或字形自测未通过，请保留原始提示，检查安装与浏览器。能复制源码时优先直接粘贴。

**建议让接收机 AI 再核实一道真实截图。** 在本机编辑器用 Consolas 等宽字体显示以下代码，放大到字迹清晰，截取代码区域并按上面步骤识别。先记录未经人工校正的文本，再核对是否保留 `2 * i + 1` 和 `i < n`。如果需要修改，分别记录识别结果和修改后的答题结果。

~~~cuda
__global__ void fill(int *out, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) {
        out[i] = 2 * i + 1;
    }
}
~~~

题目为“一维启动，blockDim.x=8，blockIdx.x=1，threadIdx.x=3，n=12。此线程的 i 是多少，是否写入，写入哪一项以及值？写出算式。”只把题目和代码送给模型。复核时应得到 `i = 11`、`11 < 12`、`out[11] = 23`。这道题用于排查安装和识别，不能用来估计整卷成绩。

[查看新旧 OCR 对照和已知问题](docs/ocr.md) · [下载逐图报告，保存到本地浏览器打开](docs/ocr-comparison.html)

## 5　平时和考试时怎么用

1. 双击 **25_CUDA截图增强_4K.cmd**。需要原始界面时可用 **21_Inkling主答_自动4K到8K.cmd**。若浏览器未自动打开，进入 [本机答题页](http://127.0.0.1:18762/)。首次答题会加载权重，请保留命令窗口。
2. 要复现实测设置，手动勾选 **附讲义与课程精选**，保持「仅讲义」和扩大范围关闭，CANN 设为自动。默认直接答题时没有勾选这一项。
3. 粘贴完整题干与选项，保留题型和代码。按 **Ctrl+Enter** 提交。只查术语和原文时点「查资料」。长 CUDA 代码可单独放入代码框，昇腾题用普通输入框。
4. 25 与 21 都从 4K 起步，长题按需尝试 8K。26 或 22 用于直接启动 8K，23 用于兼容排查。只开一个入口。回到原命令窗口按 **Ctrl+C** 停止服务，关闭网页不会卸载模型。
5. 没有模型时仍可打开 **00_先看这里.html**、**00_免安装速查.html** 和 `course_data\book.pdf`。答题有不确定性，遇到正文和选项矛盾、边界条件或计算题请核对讲义与手动核算结果。

---

包内也有 `00_给部署AI的安装调试说明.md`、`setup\模型下载与核验.md`、`bench\测试说明.md` 和 `本机封包验证.md`，断网后可随时查阅。原包文档描述 21、22 的用法，截图增强以本页第 4 节为准。材料限获授权的课程学习使用，请遵守课程的考试与资料使用规定。
