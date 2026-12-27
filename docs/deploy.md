# GPU 架构与编程｜Inkling 2 Mini 离线部署交接

> 这份记录适用于原始课程包。增强版使用独立的 25、26 入口，请同时查看[截图组件安装和断网自测](../README.md#ocr)及[开发机截图对照](ocr.md)。

目标机是 Windows x64 的 Y9000P 2021，RTX 3060 Laptop 6 GB、物理内存 16 GB。按答题进程组工作集 13 GiB、专用显存 6 GiB 的现有预算运行。请先完成有网准备，再到实际用机环境断网验收。模型和课程索引需要配套，不能用另一个同名量化或向量版本代替。请保留原电脑上的旧文件，解压到独立目录。

**正常考试只开 21，一个本地网页就能作答。要复现实测，进入答题页后手动勾选“附讲义与课程精选”。** 首次启动默认保持原来的直接答题配置。22 用于长题，23 用于排查兼容性。三个入口只开一个。

开发机两档同题结果、资源峰值、回退方式和九题复测命令见 [本机封包验证](verification.md)。

## 1　准备环境和文件

1. 检查本机 NVIDIA 驱动，插电，确认独显可用。打开 PowerShell 执行下方命令。如没有可用的 Python，请从 [Python 官方 Windows 下载页](https://www.python.org/downloads/windows/) 选择 64 位 Python 3.12 或 3.13 完整安装程序，勾选 Tcl/Tk、Python Launcher 和加入 PATH。安装后新开 PowerShell。无需安装 pip 包、系统 Ollama、CUDA Toolkit 或 CANN。包内有 llama.cpp、CUDA 12 所需运行库和 Ollama CPU 运行时，NVIDIA 驱动由目标机提供。这里的 CUDA 题走读码与核算，页面不执行任意输入的 CUDA 程序。
2. 找到收到的 ZIP，在接收机核对 SHA-256 与交接值。建议用空的 NTFS 目录，例如 D:\GPUExam。未解压前建议本地盘至少有 20 GiB 可用，并给系统盘的分页文件留空间。完整解压，不能直接在压缩包里启动。以实际能看到 run.cmd、exam8、tools、bench 的文件夹为根目录。下文命令均在此处运行。部署目录需可写，尽量用短路径。模型、运行状态、测试记录默认在本目录内。
3. 如果 python 选中的解释器不同，改用同一套可用解释器，例如 py -3.13。双击入口使用 run.cmd，依次探测 3.12、3.13、3.14，最后看 PATH 的 python。遇到解释器差异，先直接用下方命令，记录实际版本和路径。

~~~powershell
Set-Location -LiteralPath 'D:\GPUExam'
python -IB -X utf8 -c "import sys,struct,tkinter; print(sys.executable,sys.version,8*struct.calcsize('P'),tkinter.TkVersion)"
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
python -IB -X utf8 tools/selfcheck.py --files
~~~

文件检查不需要权重，会核对解压文件、1422 张讲义图、题库和索引。完整性清单为 files.sha256.json。整个 ZIP 的外部哈希应另行核实。出现缺失、旧版残留、哈希冲突或不认识的版本时请停在该步，换干净目录恢复原包，不要就地生成新哈希来放行。

## 2　有网时只下载一次模型

双击 **01_联网准备模型.cmd**，或顺序执行下列命令。probe 用少量流量试连实际下载端点，网络不支持 Range 时参照备用办法。download 可续传，成功后会校验文件再转正。已有文件会先校验，不符时停止且不覆盖。临时下载中断时重新执行同一命令，不要删除分片。

~~~powershell
python -IB -X utf8 setup/models.py probe
python -IB -X utf8 setup/models.py download
python -IB -X utf8 setup/models.py verify
~~~

- 主答权重为 [unsloth / Inkling-2-Mini-GGUF](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/tree/8078d149286eec7193795413b9e0643da6d11fa1) 的 Inkling-2-Mini-UD-IQ3_XXS.gguf，位置为 exam8\cudaStudy\trio\Inkling-2-Mini-UD-IQ3_XXS.gguf。11,663,310,784 字节，SHA-256 为 fd9ccedae17c1bb89744612fbb46730b5275f2a342133d0419776bd1ae311657。
- 检索使用 [qwen3-embedding:0.6b](https://ollama.com/library/qwen3-embedding:0.6b)，由包内 Ollama 在 CPU 上运行，检索向量为 1024 维。保留 models 下 blobs、manifests、manifests-v2 三类内容。运行时模型摘要须为 ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d。只复制旧式标签可能显示不同摘要并退回关键词检索。
- 两模型合计约 11.46 GiB，共核对 6 个文件。不使用旧版 Qwen 主答，不需要启动 11434 端口的服务。详见 [手动下载、断点与核验](models.md)。如果网络不通，可以在另一台联网 Windows 电脑用相同包准备，再完整复制上述 GGUF 和 models 文件夹，目标机再跑 verify。不把开发机的 state、temp 或旧版上下文配置搬过来。

## 3　断网验收，先保住 4K

先关闭重复运行的本包进程和占用显存较多的程序，保留考试时实际会打开的浏览器与讲义 PDF。关掉 Wi-Fi、拔网线或使用飞行模式，保留本机回环。不要为了测试改防火墙、全局代理、驱动参数或禁用分页文件。确认 18762 端口空闲。先跑 02，再跑 03。自检和批测自带服务，请勿同时运行 21、22 或 23。

~~~powershell
python -IB -X utf8 tools/selfcheck.py --ctx 4096
python -IB -X utf8 tools/selfcheck.py --switch
~~~

- **02_离线自检4K.cmd** 对应第一条。需确认 6 个文件匹配，页面、讲义 PDF 和图片可读，手动图工具可用，讲义出现向量检索，CANN 专查有结果，实际 4096 首答 B 且有讲义引用，资源采样完整。记录在 temp\preflight_*.json，程序会退出并释放模型。只看到网页、只有关键词结果或只通过文件哈希，均不能说明模型正常。
- **03_长题自动升8K自检.cmd** 对应第二条。重复基础检查后送入完整长代码，记录升档前后窗口、分词数与回答。应实际进入 8192 并回答 14。也可以另跑 python -IB -X utf8 tools/selfcheck.py --ctx 8192 检查直接启动。8K 加载失败、窗口回退或未答完须如实标明，保留通过的 4K 记录，优先排查内存和显存余量。
- 预算以进程组工作集与专用显存的采样峰值为准，并非系统硬分区。私有提交量单独记录，可能超过 13 GiB。启动时程序还检查可用物理内存和剩余提交额度，后者至少需 12300 MiB。可用显存不同会调整 CPU 上的专家层数。如果目标机频繁换页或系统提交额度不足，关闭无关大程序，检查系统管理的分页文件和磁盘空间。不要篡改预算、删除模型校验或把回退测量标成 8K 成功。
- 运行中若超过预算，当前回答可能被中止，系统不会替你续写或悄悄修改题面。8K 启动时不足会尝试回到 4K。重开 21 回到 4K 起步，长代码按同一题的调用、常量和相关函数分段。8K 如果没在目标机通过，就不要依赖它。

## 4　真实做题，记录能否复现

双击 **05_五题实测4K.cmd**，再单独跑 **06_五题实测8K.cmd**。每次独立建立带时间的目录，包含 C01、C17、C18、C20、C23。用浏览器打开命令末尾给出的 report.html，逐题检查题面、首答、实际档位、用时、参考来源和提示。重点检查 C18 核算表包含新增 R→K、K 的直接支配为 H。C20 若正文判 B 错而末行选 BD，应该出现矛盾提醒。C23 历史有误，正确项是 A，A 矩阵只读 16 个值，B 读 32 个值。

时间允许再跑 C 卷 50 题。下例每档分别做题和评分，同名运行会核查并续接旧记录，要独立重测请换名称。只做短测不能按整卷报告。全部 580 题的卷名、抽测、评分和暂停步骤见 [测试说明](tests.md)。模型只接收 questions 中的题干与选项。不要把答案、解析、评测页面、运行日志或测试题文件导入正式知识库。

~~~powershell
python -IB -X utf8 bench/run.py --paper C --ctx 4096 --name c_full4
python -IB -X utf8 bench/grade.py --name c_full4
python -IB -X utf8 bench/run.py --paper C --ctx 8192 --name c_full8
python -IB -X utf8 bench/grade.py --name c_full8
~~~

交接时请报告机器型号与驱动、两个模型校验、实际窗口、向量检索与引用、是否断网、每档完成数和正确数、均时和较慢题、进程组工作集/显存/私有提交峰值、任何回退或未达成项，以及相应记录位置。区分首次结果与诊断重测。换机成绩可能因算力、专家层分配、驱动与可用资源而变化。

## 5　给使用者的操作

1. 双击 21 开头的启动器，保持黑色窗口打开。浏览器若未自动打开，访问 [本地答题页](http://127.0.0.1:18762/)。右上角先显示按需加载，首次答题会校验并加载 11 GB 以上权重。若要无浏览器启动，在根目录运行 python -B -X utf8 exam8/cudaStudy/ink_main/ink_app.py --ctx 4096 --no-browser。
2. 勾选 **附讲义与课程精选**，取消“仅讲义”和扩大范围，CANN 选自动。粘贴完整题面，保留【单选】或【多选】，选项每行一项。没有题型就手选。Ctrl+回车答题，普通回车换行。只查资料点“查资料”，需要依据就在题面明确要求解释、末行给字母。切换题目前先保存重要答案。
3. 普通 CUDA 小题可以连同代码和选项直接粘贴。长题可勾选 CUDA 代码题，单独放代码，把条件和问题放题目框。昇腾题放在普通题目框，避免 CUDA 专用模式关闭 CANN。识图依赖系统可选 OCR 语言组件，优先使用原文，识别后的比较符、下标、括号需要手工检查。
4. 需要复查时展开“手动核算”。控制流增删边要核对工具实际使用的边集，合并访存要检查字节和地址单位。系统只会对部分明确的正向选择题提示正文与末行矛盾，保留首答。遇到提醒请重读选项。模型并非保证正确。
5. 长代码可直接用 22 从 8K 开始。23 用相同模型和库，回到原专家布局和较小输入批次。关闭服务请在命令窗口按 Ctrl+C，关闭网页不等于卸载模型。两个启动器不要并开。遇到故障先打开 00_免安装速查.html 或 course_data\book.pdf，讲义、往年题、代码词典与概念速查均可离线使用。

## 6　故障定位顺序

| 现象 | 先做什么 |
|---|---|
| 窗口闪退、找不到 Python | 在已有 PowerShell 内运行自检命令，核对 64 位解释器和 tkinter。不要在 ZIP 预览窗口启动。 |
| 找不到 DLL 或主模型加载失败 | 先运行 --files 和 verify，检查安全软件是否隔离文件、显卡驱动是否可用。请从原包恢复，勿从第三方 DLL 站单独补文件。 |
| 出现关键词检索，缺少向量 | 退出包内服务，执行 python -IB -X utf8 setup/models.py download --only embedding，复核两类标签和三份 blobs。运行 02 观察实际模式。 |
| 端口被占用 | 在原命令窗口 Ctrl+C。用 Get-NetTCPConnection -LocalPort 18762 查看所属进程，先确认归属，别结束其他项目的进程。 |
| 时间突然拉长 | 查看任务管理器的系统提交量、磁盘、专用显存，关闭高占用的其他应用。保持电源接入。先用 4K 连续试几题，再对照兼容模式。不要按第一次冷启动判断全卷速度。 |
| 输入超出窗口或生成中断 | 保留题面，核对实际窗口和资源提示。缩短无关内容，保留完整条件、相关代码和所有小问。 |
| Windows 上没有 OCR 组件 | 用文本粘贴继续答题。OCR 和外部参考网页都不是模型离线推理的依赖。 |
