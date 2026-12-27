# GPU 架构与编程｜Inkling 2 Mini 离线答题

**接收机 AI 从这里开始。** 本仓库用 Git LFS 分 13 片存放完整的 Windows 交付包，含 711 页讲义、课程知识库、历年题、CANN、CUDA 读码与核算工具、离线速查和 580 道独立测试题。主模型和向量模型在目标机另行下载，准备好后可以断网。

[查看 13 个下载分片](parts/) · [安装与排障](docs/deploy.md) · [模型下载与核验](docs/models.md) · [测试与阅卷](docs/tests.md) · [开发机验证记录](docs/verification.md)

> 把仓库链接交给接收机 AI 时，可以直接说「按 README 在这台电脑上下载、校验并安装。保留原有模型配置和题库，按顺序测试 4K、8K，汇报实际窗口、检索来源、得分、耗时、内存和显存。完成后告诉我怎么启动。遇到登录请让我自己操作。」
>
> 这是私有仓库。若显示 404，请使用拥有仓库读取权限的账号登录 GitHub，并确认当前 AI 或终端也有访问权限。不要把密码或令牌发到对话里。没有访问权限时，可以让仓库所有者直接传完整 ZIP 和校验值，再用下方的完整 ZIP 方式安装。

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

`prepare.py` 会自动合并 13 片、核对每一片与完整 ZIP 的 SHA-256、解压并调用包内文件自检。合并时用临时文件，完成后自动释放。它不下载模型、不覆盖旧目录、不修改系统设置。仅核验时运行 `python -IB -X utf8 prepare.py --check`。如果电脑使用 Python 启动器，可将示例中的 `python` 换成 `py -3.13` 或 `py -3.12`。

**如果网络中断**　克隆时可能已创建 `D:\GPUExam-download`，但部分 LFS 文件尚未下载。先检查该目录是否有 `prepare.py` 和 `PARTS.sha256`。如果有，进入该目录重试 `git -c lfs.concurrenttransfers=2 lfs pull`，通过 `python -IB -X utf8 prepare.py --check` 后再执行 `--dest`。已完整下载的分片可以复用。不要手工拼接或逐个解压。

**只用浏览器时**　登录后下载仓库首页的 **Code → Download ZIP** 并解压，保留 `prepare.py`、`PARTS.sha256` 和 `parts` 的相对位置。在 [parts 目录](parts/) 逐个打开 `.part01` 至 `.part13`，使用各文件页的下载按钮保存完整分片。仓库源码压缩包里可能只有 [Git LFS 指针](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage)。分片若只有几百字节，请用实际下载的同名文件替换。前 12 片每片 128 MiB，最后一片约 116.6 MiB。进入含 `prepare.py` 的目录执行 `python -IB -X utf8 prepare.py --dest 'D:\GPUExam'`。

**已持有单个完整 ZIP 时**　可以跳过分片。下表是原始交付包的数据，与分片合并结果完全相同。仓库源码 ZIP 的哈希不适用。

| 检查项 | 应有值 |
|---|---|
| 文件名 | `GPUExam-20261227.zip` |
| 文件大小 | 1,732,880,207 字节，约 1.61 GiB |
| SHA-256 | `411d00eef6a48c5a98faf385d57260d2154b83b1b1d7d8e072d265f4b6c83195` |

手上已有原始 ZIP 时，在文件所在目录执行以下命令。文件名不同请替换第一行中的文件名。ZIP 已含一层 `GPUExam`，解压到 D 盘根目录即可。如果用 `prepare.py` 已成功解压，直接进入第 2 步。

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

## 3　离线自检与实测

在目标机保留考试时会开的浏览器和讲义 PDF。由使用者断开外网，保留本机回环。每次只运行一项，等它退出后再启动下一项。先退出正在运行的 21、22、23。仅通过文件校验不能证明模型能答题。

| 顺序 | 双击入口 | 接收机 AI 从程序目录执行 | 检查结果 |
|---|---|---|---|
| 1 | 02 离线自检 4K | `python -IB -X utf8 tools/selfcheck.py --ctx 4096` | 讲义实际使用向量，CANN 检索有结果，4096 首答 B 并引用讲义 |
| 2 | 03 长题自动升 8K | `python -IB -X utf8 tools/selfcheck.py --switch` | 从 4096 升至 8192，长代码完整输入，首答 14 |
| 3 | 05 五题实测 4K | `python -IB -X utf8 tools/sample.py --ctx 4096` | 查看五题首答、引用、计分和用时 |
| 4 | 06 五题实测 8K | `python -IB -X utf8 tools/sample.py --ctx 8192` | 核对实际 8192，与 4K 对照 |

先确认 4K 通过。8K 失败或回退时，保留现象并排查其他程序占用，不能把回退后的 4K 成绩计入 8K。自检记录在 `temp\preflight_*.json`，答题报告在 `temp\bench\<运行名>\report.html` 和 `summary.json`。开发机使用 RTX 4070 Ti SUPER，对照预算完成了验证。3060 笔记本的实际表现请以本机实测为准。

### 全卷复测与离线练习

双击 `bench\离线题册.html`，可按卷看题、复制题面和查看解析。考纲 A、B、C 卷各 50 题，简单卷 100 题、困难卷 300 题、CUDA 附加卷 30 题，共 **580 题**。测试题、标准答案和批测日志请始终与正式检索库隔离。

五题抽测用于检查部署。需要完整成绩时，按顺序运行下面两组命令。每次独立重测应更换 `--name`，同名用于续跑或查看已有结果。请按 [原评分与人工复核说明](docs/tests.md) 处理待阅项。

~~~powershell
Set-Location -LiteralPath 'D:\GPUExam'
python -IB -X utf8 bench/run.py --paper C --ctx 4096 --name laptop_c4
if ($LASTEXITCODE) { throw '4K 未完整运行，请保留记录' }
python -IB -X utf8 bench/grade.py --name laptop_c4
if ($LASTEXITCODE) { throw '4K 评分失败' }
python -IB -X utf8 bench/run.py --paper C --ctx 8192 --name laptop_c8
if ($LASTEXITCODE) { throw '8K 未完整运行，请保留记录' }
python -IB -X utf8 bench/grade.py --name laptop_c8
~~~

请分别报告机器与驱动、是否断网、实际窗口、模型及向量检索状态、完成数、正确率、得分、平均用时、工作集与专用显存峰值、私有提交峰值、回退和待阅情况。历史成绩与这次复测分开记录。

## 4　平时和考试时怎么用

1. 双击 **21_Inkling主答_自动4K到8K.cmd**。若浏览器未自动打开，进入 [本机答题页](http://127.0.0.1:18762/)。首次答题会加载权重，请保留命令窗口。
2. 要复现实测设置，手动勾选 **附讲义与课程精选**，保持「仅讲义」和扩大范围关闭，CANN 设为自动。默认直接答题时没有勾选这一项。
3. 粘贴完整题干与选项，保留题型和代码。按 **Ctrl+Enter** 提交。只查术语和原文时点「查资料」。长 CUDA 代码可单独放入代码框，昇腾题用普通输入框。
4. 21 从 4K 起步，长题按需尝试 8K。22 用于直接启动 8K，23 用于兼容排查。只开一个入口。回到原命令窗口按 **Ctrl+C** 停止服务，关闭网页不会卸载模型。
5. 没有模型时仍可打开 **00_先看这里.html**、**00_免安装速查.html** 和 `course_data\book.pdf`。答题有不确定性，遇到正文和选项矛盾、边界条件或计算题请核对讲义与手动核算结果。

---

包内也有 `00_给部署AI的安装调试说明.md`、`setup\模型下载与核验.md`、`bench\测试说明.md` 和 `本机封包验证.md`，断网后可随时查阅。材料限获授权的课程学习使用，请遵守课程的考试与资料使用规定。
