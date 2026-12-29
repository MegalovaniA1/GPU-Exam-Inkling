# GPU 架构与编程 · 离线学习助手

**Windows 和 Mac 共用一个安装包，支持纯 CPU 答题，无需独立显卡。** 首次联网安装，之后在本机浏览器使用。主模型为 Inkling 2 Mini，向量模型为 Qwen3 Embedding 0.6B。默认 4K、常驻、每题独立作答，保留 8K、省内存、原课件、可选检索、自由对话、计算验算、截图与拍照校对。

**[下载完整安装包（约 1.93 GB）](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/latest/download/GPU-Exam-Inkling.zip)** · [发布记录与 SHA-256](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/latest) · [安装和自测](#install) · [纯 CPU 运行](#cpu) · [考场设置](#exam)

一个仓库提供全部功能。完整包包含 15 个课程分片、讲义及原图、往年题、CUDA 和 CANN 资料、OCR、计算工具与测试卷。解压后首次运行由安装器联网准备环境和模型（两份权重共约 12.30 GB）。使用完整包无需 Git、Git LFS 或 GitHub 登录。

请遵守课程和考试对本地模型、拍照及资料使用的规定。课程讲义、试题与图片保留原作者权利。使用 [CANN 资料](https://gitcode.com/cann/cann-learning-hub) 前请阅读[随附许可](docs/CANN-LICENSE.txt)，尤其是第 2、3 节对华为 AI 处理器及相关软件开发用途的限定。完整许可、第三方声明及各子目录的来源声明随资料保留在安装目录的 `cann/` 下。请勿在公开反馈中附上考卷、照片、运行目录或登录凭据。

## 致谢

感谢 **明同辉** 同学和 **王中凯** 同学分享《GPU 架构与编程》课程的复习资料和项目设计。我们在两位同学的成果基础上，进一步改进了离线检索、独立答题和计算验算。

- [GPU-Course-Lab](https://github.com/STEAVETM/GPU-Course-Lab) 提供了课程题库、往年试题修订和带标注的测试卷。我们参考修订说明核对了部分往年题，筛选题目作为讲义的补充，并借鉴了将测试卷与检索库分开的做法。
- [UCAS-Gpu-Arch-Kb-2026](https://github.com/Wzhongkai/UCAS-Gpu-Arch-Kb-2026) 对本项目的解题分工很有启发。我们让模型理解题意、提取参数，再由 Python 工具检查计算条件并验算，条件不足时保留模型首答，供读者复核。

来自 GPU-Course-Lab 的题目、解析和编排沿用[上游使用说明](https://github.com/STEAVETM/GPU-Course-Lab#使用许可)，仅供非商业学习和研究，使用时请保留来源。往年试题修订及参考答案由同学整理，未经课程组确认的内容请对照原讲义核实。

## 给负责安装的 AI

先确认操作系统、芯片架构和磁盘空间。保留已有部署，优先下载上方完整包并核对 SHA-256，解压到新目录。进入含 `install.py` 的目录，**用系统对应的启动器执行 `--prepare-only`，再执行 `--offline --smoke`**。如需固定用 CPU，请按[纯 CPU 步骤](#cpu)在每次运行时指定后端。涉及系统权限或 Apple 许可时交给用户本人。测试通过后执行 `--offline`，提供终端打印的本机网址。无需预装 Python、pip 包、全局 Ollama 或 CUDA Toolkit。

| 系统 | 启动器 | 自动选择 |
|---|---|---|
| Windows 10/11 x64 | `.\install.cmd` | 先查实际 CUDA 设备与可用显存。没有合适的 NVIDIA 设备就用 CPU |
| macOS 14 及以上，Apple 芯片 | `bash ./install.command` | 原生 arm64，优先 Metal，可退回 CPU |
| macOS 14 及以上，Intel | `bash ./install.command` | x86_64 CPU。首次从固定源码编译，需要 Apple 命令行工具 |

建议在本机 SSD 上预留 **25 GiB**，Windows 使用 NTFS，Mac 使用 APFS。避免 exFAT、同步盘和受保护的系统目录。Windows 推荐短路径，如 `D:\GPUExam`。目标笔记本为 RTX 3060 Laptop 6 GB、16 GB 内存。纯 CPU 或 Mac 统一内存模式下，建议整机内存 24 GB 及以上。16 GB 机器能否运行取决于[加载前的可用内存](#cpu)。

## 1　获取仓库

- **推荐使用 Releases 中的 `GPU-Exam-Inkling.zip`**。Windows 用 `Get-FileHash .\GPU-Exam-Inkling.zip -Algorithm SHA256`，Mac 用 `shasum -a 256 GPU-Exam-Inkling.zip`，与同一发布页的校验值比较。一致后完整解压，进入含 `install.py` 的目录，直接做第 2 节。
- 通过 **Code → Download ZIP** 或 **Source code** 下载的是源码。若 `parts/` 中只有很小的指针文件，安装器会在联网准备时尝试匿名下载并校验缺失分片。遇到 Git LFS 配额限制时，请改用上面的完整包。
- 已配置 Git 和 Git LFS 的设备也可在新目录执行以下命令。若已有仓库，先核对远端和本地改动。有改动就换目录，勿强制覆盖。

~~~sh
git clone --depth 1 https://github.com/MegalovaniA1/GPU-Exam-Inkling.git
cd GPU-Exam-Inkling
~~~

<a id="install"></a>

## 2　首次安装、断网实测和启动

以下命令自动选择推理后端。如果想固定使用 CPU，请直接按[纯 CPU 运行](#cpu)的步骤操作。

**Windows** 在 PowerShell 里按顺序执行。每条成功后再执行下一条。

~~~powershell
.\install.cmd --prepare-only
.\install.cmd --offline --smoke
.\install.cmd --offline
~~~

**Mac** 在终端中执行。路径有空格时用引号包住路径。

~~~bash
bash ./install.command --prepare-only
bash ./install.command --offline --smoke
bash ./install.command --offline
~~~

仅当源码安装提示匿名访问受限且希望继续使用该目录时，才需考虑 `.\install.cmd --login --prepare-only` 或 `bash ./install.command --login --prepare-only`。安装器会按需准备 GitHub 官方 CLI，登录由本人在浏览器完成。登录无法解决仓库配额耗尽。Intel Mac 若缺少编译工具，按系统提示运行 `xcode-select --install`，安装完成后重试。Windows 若系统拦截来源不明的脚本，请先核实下载来源与本机管理要求。

也可直接双击 Windows 的 `install.cmd`，或在 Mac 上执行 `bash ./install.command`，按需补齐文件并打开网页。默认地址为 [http://127.0.0.1:18770/](http://127.0.0.1:18770/)。终端保持打开，按 Ctrl+C 停止。启动器会优先使用兼容的本地 64 位 Python 3.12/3.13，缺少时自动安装仓库专用 Python。无需修改 PATH。

安装器验证 15 个课程分片、1422 张讲义图和答题组件，安装匹配的引擎，再按文件大小与 SHA-256 校验两个模型。模型约 12.30 GB，首次安装请留足下载时间。中断后重跑原命令，可继续下载权重。程序与缓存默认放在本仓库的 `.portable/` 内。请保留仓库与这个目录，不要将已安装的运行环境直接复制到另一种操作系统。

**复用旧模型**时，`--reuse` 传原来的 GPUExam 安装根目录，不能传单个模型文件。首次部署可把下列命令换到第 1 步。

~~~powershell
.\install.cmd --reuse "D:\旧版\GPUExam" --prepare-only
~~~

Mac 同样接受 `--reuse "/Volumes/资料/GPUExam"`。同一卷的大文件可能共用硬链接，不能原地修改模型。首次用 `--root` 更换安装位置时，指定一个**尚不存在的目录路径**，由安装器创建。预先建好的空文件夹也会被拒绝。之后每次运行都传入同一路径。升级遇到版本不一致时保留旧安装，用新路径加 `--reuse`。旧版安装步骤见 [Windows 39 版说明](docs/windows39.md)。

<a id="cpu"></a>

### 纯 CPU 运行

没有独显也能用同一份 Inkling 2 Mini 权重答题。`--backend cpu` 只指定主模型用 CPU 推理，查资料、自动验算和 OCR 仍可用。OCR 需要系统识别组件。

**先看可用内存。** 加载主模型前，4K 至少需要 **11 GiB 可用内存**，8K 至少需要 **11.5 GiB**。16 GB 电脑建议先关闭占用较大的程序，从 4K 试起。省内存模式会在空闲时卸载模型，加载门槛不变。

进入含 `install.py` 的目录，按顺序执行。第一行联网准备，第二行离线自测，第三行启动网页。已经完成安装的电脑可从第二行开始。若答题服务还在运行，先在原终端按 Ctrl+C 退出。

**Windows · PowerShell**

~~~powershell
.\install.cmd --backend cpu --ctx 4096 --lean --prepare-only
.\install.cmd --backend cpu --ctx 4096 --lean --offline --smoke
.\install.cmd --backend cpu --ctx 4096 --lean --offline
~~~

**Mac · 终端**

~~~bash
bash ./install.command --backend cpu --ctx 4096 --lean --prepare-only
bash ./install.command --backend cpu --ctx 4096 --lean --offline --smoke
bash ./install.command --backend cpu --ctx 4096 --lean --offline
~~~

自测应显示 **1024 维向量**，并在「独立答题实测」一行看到 **cpu、窗口 4096、选项 B**。以后启动直接用第三行。去掉 `--lean` 可改用常驻，省略 `--backend cpu` 则恢复自动选择。已有 [Windows CPU 4K 单题实测记录](docs/portable-tests.md)，Mac 仍需在目标机上验证完整主模型答题。

## 3　怎样判定能在本机使用

先看[双平台实测记录及到机验收](docs/portable-tests.md)。Windows 已实际调用 Inkling 答题，Mac 的平台检查通过后仍要在目标电脑运行 `--offline --smoke`。网页能打开只代表服务已启动。

| 参数 | 作用 |
|---|---|
| `--platform-check` | 安装并检查课程、运行库、OCR 和本地网页。跳过模型，不能据此判定能答题 |
| `--check` | 离线检查课程、程序、两个模型的完整性、OCR 和网页 |
| `--offline --smoke` | 启动本机向量服务并产生 1024 维向量，再实际运行独立答题，要求选出 B |
| `--offline --smoke --ctx 8192` | 试测 8K。注意打印的实际窗口，降到 4K 只算通过 4K |
| `--backend cpu` | 强制主模型在 CPU 上运行，每次启动都要指定。也可传 `cuda`、`metal` 或默认的 `auto` |
| `--lean` | 以省内存模式启动，空闲约 3 分钟后释放模型 |
| `--port 18771` | 默认端口已占用时换本地端口，勿停止其他程序 |

验收时记录操作系统、实际选择的后端、实际窗口、向量是否成功、答题选项和冷启动耗时。4K 是默认起始窗口，长题或长对话可能自动尝试 8K。8K 加载失败时可回到 4K，4K 仍不足时会报告原因。以答题后的实际后端和窗口为准。Windows NVIDIA 沿用 13 GiB 工作集和 6 GiB 专用显存预算。Mac 的统一内存与 Windows 显存口径不同。程序的资源保护不能替代目标机实测。

**网页也要单独测试。** `--smoke` 直接测试本机接口。启动网页后，请在部署这套程序的电脑上，用浏览器打开终端显示的完整地址，提交一道题并等到页面显示“已完成”。点“新题”再答另一道题。手机浏览器里的 `127.0.0.1` 指向手机自身，远程桌面则应在被控电脑的浏览器里操作。

本版已加入单题答题流修复。更新后先保存旧标签页中的题目，停止旧服务，再用新版启动器启动并新开答题页。若仍看到旧提示“未收到 Inkling 答题流”，先检查是否打开了旧页面或旧端口。新版可处理浏览器隐藏来源及部分响应类型异常的情况，遇到空响应或中断会保留输入，不会自动重复提交。排查时只需提供页面错误说明和终端里的 `[单题]` 状态行，无需提供题目、照片或完整请求头。

如果**只有 OCR 自检失败**，`--prepare-only` 和 `--offline --smoke` 可能以非零状态退出。确认课程、模型和页面都校验成功后，可先用 `--offline` 启动，单独验证文字答题。Windows 检查系统中文 OCR 组件，Mac 检查 Vision 自检。修复后重新运行离线自测并试拍，再确认 OCR 可用。若模型或课程校验也报错，请先处理对应错误。

断开外网，在网页上依次试单选、读码、计算、多选和查讲义。用 [D 卷](ExamDF/papers/D.md) 和 [F 卷](ExamDF/papers/F.md) 练习，按 [答案及评分规则](ExamDF/README.md) 对照。旧批测工具面向 Windows 39 版，双平台先用本页自测和网页。不要把测试题导入资料库。再试 4K/8K 与两种内存模式，检查点「新题」后是否清空题面并正常回答。考试前优先使用在目标机连续稳定通过的组合。

<a id="exam"></a>

## 4　考试时怎么操作

**建议先用 4K 常驻模式独立答题，开启「自动验算」，关闭「参考讲义」。** 在目标电脑上先试几道题。带 NVIDIA 独显的 Windows 笔记本可用默认的自动选择，确认页面显示 CUDA。内存紧张或间歇使用时选「省内存」。长代码或需要多段原文时，再试已通过自测的 8K。

**常驻只保留加载好的模型。** 在「独立答题」页，常驻和省内存两种模式都不会把上一题的内容传给下一题。常驻能省去反复加载的等待。省内存会在空闲约 3 分钟后卸载主模型，下次答题时重新加载。需要结合上文追问时，切到「自由对话」。

| 想做什么 | 在网页上怎么操作 |
|---|---|
| 答单选、多选、计算或读码题 | 粘贴完整题干、代码和选项，点「开始答题」。在「更多选项」里保持「自动验算」开启，题型默认自动，题面未标明时可手选。验算只覆盖能识别且条件足够的题目 |
| 只想翻原文核对 | 点「查资料」，单独查看检索结果，不生成新答案。只看老师课件时，在「更多选项」勾选「仅课件」 |
| 需要模型参考课程资料再答 | 课件特定定义、Replay 机制、生僻 API 等问题可先记下首答，勾选「参考讲义」后再点「开始答题」 |
| 查昇腾资料 | 在「更多选项」取消「仅课件」，按需选择「CANN 专查」。只看原文时点「查 CANN」，希望模型使用资料时再勾选「参考讲义」并答题 |
| 换一道题 | 点「新题」清空题面、代码、截图和回答。部分设置会保留，临时开启的「参考讲义」和「仅课件」用完后记得取消，CANN 范围恢复「自动识别」 |

**为什么默认关闭「参考讲义」？** 直接答题时，检索片段不会占用上下文，能减少相似例题中的不同参数干扰。自动验算独立工作。勾选后，系统会尝试把相关摘录加入本题（RAG）。若两次答案不同，先对照原页核实题设、单位和适用条件。

### 拍照与截图

点 **拍照识题 → 拍照并识别**，同一画面保留题干、代码和全部选项。允许浏览器使用摄像头后，拍下照片即关闭取景。也可以直接粘贴截图或手动输入。对照照片检查否定词、数字、比较符号、数组下标和选项完整性，再点 **确认并答题**。选 **只填入题干** 时不会调用模型。

Windows 文字识别依赖系统中文 OCR 语言组件，Mac 使用 Apple Vision。两边均保留离线代码识别与可编辑预览。OCR 自检不包含真实摄像头权限和纸张清晰度，需在目标设备上试拍。缺少 OCR 时仍可用文字问答。

## 5　版本和来源

- 主模型及向量模型沿用 [课程版模型说明](docs/models.md) 中的校验值。下载清单在已校验基础包的 `setup/models.py`。
- [llama.cpp b13681](https://github.com/ggml-org/llama.cpp/releases/tag/b13681) 和 [Ollama 0.40.25](https://github.com/ollama/ollama/releases/tag/v0.40.25) 由本程序独立启动。Intel Mac 从同一提交构建，自动准备 [CMake 3.31.10](https://github.com/Kitware/CMake/releases/tag/v3.31.10)。
- [Python 独立发行包](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) 及按需使用的 [GitHub CLI](https://github.com/cli/cli/releases/tag/v2.108.0) 均固定版本并校验 SHA-256。
- 原 [Windows 基础包与稳定性记录](BASE.md) 和 [部署资料](docs/deploy.md) 保留。旧设备的测试成绩不能代表新设备。
