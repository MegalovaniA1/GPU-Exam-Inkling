# GPU 架构与编程 · 随包测试

## 给接手机器的 AI

在安装说明指导下先准备 Inkling 2 Mini 权重与向量模型。请使用解压后的包根目录作为当前目录，确保能看到 run.cmd、bench、exam8。使用 Windows 64 位 Python 3.12 或更高版本。以下命令以 PowerShell 为例，若已指定可用的 Python 绝对路径，可替换命令中的 python。无需 pip 安装测评工具。

考试机是 Y9000P 2021 RTX 3060 Laptop 6 GB。按实际考试环境打开浏览器和课件。批量测评会自行加载本机模型、启动私有向量服务并在结束时释放。先在原答题终端按 Ctrl+C 正常退出 21、22、23，避免重复加载。不要同时运行两个批测。测试时可断开互联网，保留本机回环通信。

1. 先做不加载模型的题面校验。
2. 运行 4K 小样并评分，查看生成的 report.html。它会显示每题首答、正确答案、解析、检索资料和核算提示。
3. 另起一个名称做 8K 对照。若窗口没有成功加载，保留错误和诊断文件，先回到 4K。不得把回退的 4K 测量计作 8K。
4. 时间允许再跑一套完整考纲卷。小样包含易错题，不能用小样正确率代替整卷成绩。
5. 运行结束后再启动正常答题入口。考场不必打开批测程序。

~~~powershell
python -IB -X utf8 bench/run.py --paper C --ctx 4096 --ids C01,C17,C18,C20,C23 --name smoke4 --check
python -IB -X utf8 bench/run.py --paper C --ctx 4096 --ids C01,C17,C18,C20,C23 --name smoke4
python -IB -X utf8 bench/grade.py --name smoke4
Start-Process -FilePath (Resolve-Path -LiteralPath .\temp\bench\smoke4\report.html).Path
~~~

8K 使用同样五题，另存独立记录。

~~~powershell
python -IB -X utf8 bench/run.py --paper C --ctx 8192 --ids C01,C17,C18,C20,C23 --name smoke8
python -IB -X utf8 bench/grade.py --name smoke8
~~~

省略 --ids 就按原始试卷顺序跑全卷。若使用 8K，把 --ctx 4096 和 --name c4 同时换成 --ctx 8192 和 --name c8。

~~~powershell
python -IB -X utf8 bench/run.py --paper C --ctx 4096 --name c4
python -IB -X utf8 bench/grade.py --name c4
~~~

小样 C01 检查坐标，C17 检查回边，C18 检查新增边是否纳入计算，C20 检查多选结论与解释，C23 检查条件加载次数。不要针对样题修改题目、录入解析或硬编码答案。正确率需要结合机型、实际窗口、模型版本和完整卷判断，分数低于开发机历史成绩不等于安装失败。

## 题库与手测

直接双击 解压后程序目录中的 `bench/离线题册.html`。先选卷和题号，点击「复制题面」，把完整题目粘贴进答题页的题目框，保持原题型标签、选项和代码。浏览器禁止自动复制时，按提示手动 Ctrl+C。保留首次回复再展开答案。需要严格复现固定窗口或自动统计时请使用命令行。正常答题界面可以自动调窗，批量工具使用指定窗口。

| --paper | 原始题号 | 题数 | 满分 | 评分方式 |
|---|---|---:|---:|---|
| A | A01 至 A50 | 50 | 100 | 考纲卷，45 道单选和 5 道多选 |
| B | B01 至 B50 | 50 | 100 | 同上 |
| C | C01 至 C50 | 50 | 100 | 同上，含 20 道读码和 6 道改错 |
| simple | 1 至 100 | 100 | 100 | 60 道单选、39 道多选、1 道 CANN 代码填空 |
| hard | T001 至 T300 | 300 | 460 | 140 道单选、80 道不定项、60 道填空、20 道大题 |
| cuda | X001 至 X030 | 30 | 150 | 30 道 CUDA 附加大题，每题五个评分点 |

另一个抽测例子可用于核对选择、填空和大题的显示及待阅流程。

~~~powershell
python -IB -X utf8 bench/run.py --paper hard --ctx 4096 --ids T001,T141,T221,T281 --name mix4
python -IB -X utf8 bench/grade.py --name mix4
~~~

每套试卷独立评分，满分不同。--ids 按逗号分隔，题号保留大小写和前导零。--name 使用英文、数字、短横线或下划线。每个窗口和独立实验用不同的名称。曾用于开发、回归或验证的卷不应称为新的盲测。

## 看懂结果

以 smoke4 为例，所有运行结果位于包根下的 temp/bench/smoke4/。

| 文件 | 应检查的内容 |
|---|---|
| fixed.json | 运行的试卷、题号顺序、窗口、权重和代码指纹 |
| events.jsonl | 启动、停止、完成标记，启动参数和峰值。offload 为 CPU 专家层数，随可用显存变化 |
| progress.json、partial.txt | 当前或最近一题的派发状态、可见答复 |
| answers.jsonl | 每道题的原始首答、实际窗口、耗时、生成是否完整、资料编号与辅助信息 |
| report.html | 便于人查看的逐题分数、失分项与待阅项 |
| summary.json | 给 AI 和脚本的统计结果，含平均耗时、中位耗时、原始分与满分、正确率、待阅题号和资源峰值 |
| review-template.json | 本次尚待复核的题目及其指纹。每次运行 grade.py 会重新生成 |
| manual.json | 需要人工复核时由阅卷者另存的记录，评分器不会替你生成或覆盖 |

- 测试程序按原题面调用 ReaderEngine，启用原文检索和 CANN 自动选择，预热向量服务，禁用自动升档。每次只把该题正文传给模型。启动时向量服务不可用会停止，请查模型文件、向量模型和内存余量。运行中若检索降级，检查 answers.jsonl 中 warning 和 ink.sources。
- 正式完整记录应有 finished 标记，题号与所选清单相符，每条 ink.calls 为 1，核对 complete、实际 ctx 和警告。命令行退出不表示每一道题都答对。没有 finished 时不要把诊断输出当成完整测评。
- 按原口径，计时包括检索及推理，排除模型冷启动、预热和阅卷。first 为首个可见输出。百分制为得分除以本次满分再乘 100，正确率只统计满分题。未决题仍保留，待阅或未完成时最终分数和正确率留空。
- 检查 peak_mib.rss（进程组工作集）和 peak_mib.gpu（专用显存），目标分别是 13312 MiB、6144 MiB 以内。private_commit 是私有提交，可能高于工作集。另查系统提交余量、分页文件和桌面占用。不要把预算内的开发机数据直接当作考试机结果。
- 提交给使用者的记录应列出机型、日期、实际窗口、样本清单、完成题数、整题正确率、得分、平均和中位耗时、内存和显存峰值、警告、待阅题、错题与解释冲突。分开报告首测和诊断复测。

## 评分与人工复核

测试输入在 questions/*.jsonl，每条仅含卷名、题号和题面。answers/*.jsonl 保存正确答案、解析或评分点。两部分按题号关联。run.py 不导入答案和评分器，grade.py 只读首答并离线判分。不要把 bench、评分结果或答题记录导入课程检索库。rules 下保留原评分函数及原件指纹。不得为提高成绩修改评分器。

- A、B、C 保留考纲卷末行判分。完整输出中末行选项集合完全相符才得 2 分，其他情况 0 分。若解释和末行冲突，原分照记，另列异常。多选漏选、多选均无部分分。
- 简单卷和困难卷按 简单卷评分原则（bench/rules/simple.json） 和 困难卷评分原则（bench/rules/hard.json） 评阅。明确选项、填空原文或别名能自动匹配的先判。其余项目和大题留给阅卷者处理。不能从参考答案替考生补出未写内容。
- CUDA 附加卷按随卷五个独立评分点作答，逐点评阅。试卷中出现的代码仅作为题面和参考，工具不会执行模型输出的代码。

如需补齐待阅项目，先将 review-template.json **复制**成同目录的 manual.json，保留 id 和 uid。对照首答、解析和原评分原则填写每个对象，输入中文理由 reason，按 UTF-8 保存，再运行相同 grade.py 命令。只填写实际核阅完的对象，尚未核对的可从人工文件中暂时去掉。已有 manual.json 时合并新核阅项，勿覆盖已存判断。不要编辑原始首答或直接在模板上打分。

| 题型 | 人工字段 |
|---|---|
| simple、hard 选择 | observed 写明确选项字母，例如 AC，无法确定写短横线。units 只填一个整数，完全正确填 [2]，否则 [0] |
| hard 填空 | observed 抄录首答的值，units 按完整匹配或等价值填 [2]，不符填 [0] |
| simple 的第 100 题 | observed 记录五个实际方法名。units 依次填五个整数，每空 2 表示给分、0 表示不给分，每空满分 5 分 |
| hard 大题 | observed 概述实际答复。units 依次填写五个整数，每点 0、1、2 分别代表 0、0.5、1 分 |
| cuda 附加题 | bits 填五位字符串，每位按顺序写 1 或 0，例如 "10110" 表示仅第 1、3、4 点成立 |

## 暂停与故障

需要暂停时，等待正在答的题完成。在另一个处于包根目录的 PowerShell 中创建暂停文件，脚本在下一题前停止并关闭本次服务。下例使用 smoke4 这个运行名称。

~~~powershell
New-Item -ItemType File -Path .\temp\bench\smoke4\pause
~~~

恢复时只删除自己创建的该文件，然后再次使用**原命令和原名称**。已正常写入的首答不会再次调用模型。完整跑过的同一名称将直接提示收齐。

~~~powershell
Remove-Item -LiteralPath .\temp\bench\smoke4\pause
~~~

如进程意外中断、窗口回退或资源保护触发，且存在已派发未落盘的题，程序会拒绝重复派发。保留整个运行目录，核对 partial.txt、progress.json 和 events.jsonl。另行诊断应创建新名称并标明独立复测，不要拼接或覆盖首答。题间主动暂停比直接关闭终端更便于恢复。若只需查看已落盘部分，可运行 grade.py，结果会清楚标注未完成。
