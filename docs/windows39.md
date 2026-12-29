> 本页保留原 Windows 39 版操作说明。全新部署优先使用[双平台入口](../README.md)。

# GPU 架构与编程 · 离线学习助手

在 Windows 上使用 Inkling 2 Mini 逐题答题，支持课程讲义、离线截图校对、CUDA 代码阅读与计算验算。默认运行 **39_独立答题.cmd**，在浏览器里切换 4K / 8K 和常驻 / 省内存。主模型和向量模型由接收机下载。

> 课程材料及第三方组件的用途与许可见[仓库首页](../README.md)。若需要完整分片，请优先下载同一仓库 [Releases 中的完整包](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/latest)。

## 给接收机 AI 的任务

**全新 Windows 电脑先做 [第 1 节](#get)，再执行 [第 2 节的一条命令](#install)。** 先把仓库连同实际分片取到本机。已有配套迁移 ZIP 时可以直接解压，跳过 Git 下载。安装目录、下载目录和试卷输出目录要分别存放。

先查已有目录和剩余空间，再按下面的顺序操作。保留已有安装和本地改动。先验证基础版、设备稳定性和截图功能，再验证 39 的独立页面和 D/F 卷。逐项说明实际通过、失败、未测和降档的情况。不能用开发机成绩代替接收机测试，也不要把测试卷导入知识库。

| 我在哪一步 | 下一步 |
|---|---|
| 还没有装过 | 在一台联网的 Windows 电脑上完成 [1](#get) 到 [3](#models) |
| 已有 21、25 或 26 和模型 | 在 [1](#get) 更新下载目录，跳过基础包解压，按 [2](#install) 安装 39，按 [3](#models) 核对已有模型 |
| 准备离线使用 | 先完成 [4](#test) 测试，再按 [5](#use) 打开 39 |
| 查看试卷 | [D 卷](../ExamDF/papers/D.md) · [F 卷](../ExamDF/papers/F.md) · [答案、评分及复测](../ExamDF/README.md) |

<a id="get"></a>

## 1　下载或更新

目标环境为 Windows x64、RTX 3060 Laptop 6 GB、16 GB 物理内存，按进程树 13 GiB 工作集和 6 GiB 专用显存预算运行。插电，保留系统管理的分页文件，建议准备至少 22 GiB 可用空间。安装 Git、Git LFS、64 位 Python 3.12 或 3.13（含 Tk）和可用的 NVIDIA 驱动。无需另装 CUDA Toolkit，也无需全局 Ollama 服务。以下命令使用 PowerShell，路径可以换成自己的可写数据盘。

~~~powershell
$repo = 'D:\GPUExam-download'
$app = 'D:\GPUExam'
git --version
git lfs version
python -IB -X utf8 -c "import sys,struct,tkinter; print(sys.version,8*struct.calcsize('P'),tkinter.TkVersion)"
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
~~~

首次使用，在空位置克隆。已经有干净的完整克隆时，核对远端、分支后只做快进更新。有本地改动先保留，另选新的下载目录。网页的 Download ZIP 可能只有 LFS 指针。

~~~powershell
if (!(Test-Path -LiteralPath $repo)) {
    git -c lfs.concurrenttransfers=3 clone --depth 1 https://github.com/MegalovaniA1/GPU-Exam-Inkling.git $repo
    if ($LASTEXITCODE) { throw '克隆失败，请先核对仓库地址、网络和磁盘空间' }
} else {
    if ((git -C $repo remote get-url origin) -notin @('https://github.com/MegalovaniA1/GPU-Exam-Inkling.git','git@github.com:MegalovaniA1/GPU-Exam-Inkling.git')) { throw '请核对仓库来源' }
    if ((git -C $repo branch --show-current) -ne 'main' -or (git -C $repo status --porcelain)) { throw '保留本地改动，另选新目录' }
    git -C $repo pull --ff-only
    if ($LASTEXITCODE) { throw '更新失败，保留原目录' }
}
Set-Location -LiteralPath $repo
git -c lfs.concurrenttransfers=3 lfs pull
if ($LASTEXITCODE) { throw '分片未取全，请检查 Git LFS 和账号权限' }
python -IB -X utf8 .\ExamDF\retest.py check
if ($LASTEXITCODE) { throw 'D/F 试卷校验失败' }
~~~

只有旧版安装而没有完整克隆时，可以用 [增量下载方法](../docs/upgrade39.md) 只取工具和两个 CANN 图片分片，跳过 13 个基础分片。不要把下载目录与安装目录混用。

<a id="install"></a>

## 2　安装独立答题版

先关闭旧答题服务与批测，确认当前 PowerShell 仍有上一步的两个路径变量。推荐直接执行以下命令，安装器会依次调用下面第 2、3 节的原始程序。已有正确权重不重下。返回成功后直接做第 4 节。

~~~powershell
Set-Location -LiteralPath $repo
python -IB -X utf8 .\first_start.py --root $app --download
if ($LASTEXITCODE) { throw '准备未完成。先排查具体报错，保留现有文件和分片。' }
~~~

去掉 `--download` 可全程使用本地已有模型，缺少文件时会明确停止。安装完成仅表示文件就绪，也要看中文 OCR 语言检查的提示和后续真机测试。

如果主模型下载长期没有进度，先按 Ctrl+C 停止本次下载，等命令退出后再用下面这条命令续传。保留原路径和 .part 文件，不要同时开两份。小分片模式只改变主模型的传输方式，每次最多并行下载 4 段，每段 8 MiB。仍由原安装器核对完整文件的大小与 SHA-256，校验通过才会生成正式模型文件。

~~~powershell
Set-Location -LiteralPath $repo
python -IB -X utf8 .\first_start.py --root $app --download --small-parts
if ($LASTEXITCODE) { throw '续传未完成，请保留已有分片并查阅 docs/models.md' }
~~~

### 需要分步安装时

**只运行 prepare.py 得到的是基础包和 OCR，还要运行 install_39.py。**

~~~powershell
Set-Location -LiteralPath $repo
if (!(Test-Path -LiteralPath $app)) {
    python -IB -X utf8 .\prepare.py --dest $app
    if ($LASTEXITCODE) { throw '基础包准备失败，请检查 13 个分片和目标路径' }
}
if (!(Test-Path -LiteralPath (Join-Path $app 'run.cmd'))) { throw '安装目录应直接包含 run.cmd' }
python -IB -X utf8 .\install_39.py --root $app
if ($LASTEXITCODE) { throw '独立答题组件未装好，保留旧目录并查看错误提示' }
python -IB -X utf8 .\install_39.py --root $app --check
if ($LASTEXITCODE) { throw '新组件复核未通过' }
~~~

安装器验证原版 1,836 项、OCR、独立答题组件和 CANN 配图，保留原始入口。相同版本可重复核对，目录冲突或内容不一致会停止。D/F 卷和复测工具只留在下载目录。

<a id="models"></a>

## 3　联网准备模型

已装好两种模型时直接执行 verify。首次安装或缺文件时先执行 download，可重跑续传。主模型为 Inkling-2-Mini-UD-IQ3_XXS.gguf，向量模型为 qwen3-embedding:0.6b，合计约 11.46 GiB。使用项目锁定的版本和哈希，文件明细见[模型说明](../docs/models.md)。

~~~powershell
Set-Location -LiteralPath $app
# 首次安装时先执行下面两行，已有模型可直接跳到 verify
python -IB -X utf8 setup/models.py download
if ($LASTEXITCODE) { throw '未完成下载，保留已有文件。用 setup/models.py probe 排查联网问题' }
python -IB -X utf8 setup/models.py verify
if ($LASTEXITCODE) { throw '模型文件不符，停止后续测试' }
~~~

<a id="test"></a>

## 4　断网测试

每次新测准备一个独立的输出目录。两卷四档均使用同一轮目录，只有继续原来中断的那轮才复用。先关掉所有旧服务并确认 18766 端口已释放，防止新启动器连到旧目录。不要关闭其他应用的进程。

1. 关闭其他答题服务，按[原稳定性测试流程](../BASE.md#stability)顺序执行 quick 和 full，检查实际窗口、检索、长代码、资源与 C 卷成绩。已有完整记录时先核对记录对应的电脑、基础版本和模型。按[截图测试](../BASE.md#ocr)完成 OCR 校对后退出原服务。这两项验证基础功能。
2. 从安装目录启动 **39_独立答题.cmd**。访问 [127.0.0.1:18766](http://127.0.0.1:18766/)，确认页面显示“独立答题”和“新题”。用一道卷外选择题预热，按“新题”确认旧代码、题干和答案被清空。测试一次截图识别，校对并确认可以手动修改。
3. 在下载目录按 [D/F 双档复测](../ExamDF/README.md) 完成 D 4K、D 8K、F 4K、F 8K。每档核对常驻和实际窗口，先关掉参考讲义，保留自动验算，再用卷外题预热。若刚用过讲义检索，退出并重开 39 以释放向量服务。运行中不并行聊天、答题或切档。结果在本轮输出目录的 D、F 子目录。只做自检或只跑了一档须如实标注。未收回的请求不自动重发。
4. 汇报两档的得分、答对数、平均和中位用时、与开发机不同的题号，以及异常、降档、冷启动和布局差异。只在该机实测稳定后使用 8K。接口采样不能代替全程资源监控。

| 开发机参考 | 4K | 8K |
|---|---|---|
| D 卷复测 | 50/50，12.09 秒/题 | 50/50，12.18 秒/题 |
| F 卷新题 | 50/50，15.00 秒/题 | 50/50，14.97 秒/题 |

两套各 50 道选择题，每题 2 分。两档重复相同题面，D 卷有两题经自动验算改对。开发机使用 RTX 4070 Ti SUPER，工作集峰值 8.70 GiB，专用显存峰值 4.45 GiB，私有提交峰值 13.65 GiB。模型已预热，未计 OCR。接收机的内存、速度和长代码效果须另测。这两套题现已收录为回归测试。

<a id="use"></a>

## 5　离线使用

- 双击 **39_独立答题.cmd**，保留启动窗口。默认 4K 常驻，鼠标悬停可看各模式说明。省内存模式空闲约 3 分钟后卸载主模型。长代码可切换 8K，资源不足时留意降档提示。
- 每道题先点“新题”，一次粘贴完整题干、代码和选项，按 Ctrl+Enter。截图可粘贴到识题区，先检查运算符、括号、下标和选项，再填入题干。需要沿用上题的程序时显式带入。
- 需要课程依据时打开“参考讲义”。只查资料可翻讲义或查看往年题，输入“图1993”可核对原图。需要上下文时另用“自由对话”。考试入口不带上题历史。
- 在原启动窗口按 Ctrl+C 停止服务。不要同时开 39 和 25、26。没有模型时仍可直接打开课程 PDF 或本地速查页。

[基础版完整部署文档](../BASE.md) · [模型与下载排错](../docs/models.md) · [故障与核验说明](../docs/deploy.md) · [D/F 卷复测](../ExamDF/README.md)
