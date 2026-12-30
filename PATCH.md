# 给目标电脑的 AI · 更新至 v2026.12.30.7，推理预算、自动预警与保留首答重答

当用户发来这个链接并要求更新时，请在目标电脑实际完成检查、安装和启动验证。全程保留旧模型、课程库、试卷和答题记录。用户只需知道最终能双击哪个文件，以及是否验证到模型就绪。

**已装正式版只需下载累计补丁。** 支持 `v2026.12.29`、`v2026.12.29.1`、`v2026.12.29.2` 和 `v2026.12.30.1` 至 `v2026.12.30.6`，包括已打过正式补丁的目录。可从 .6 直接升级。`v2026.12.30.7` 完整版已集成，安装请看[完整安装说明](https://github.com/MegalovaniA1/GPU-Exam-Inkling/blob/v2026.12.30.7/README.md#install)。

**新增单题功能**　「上下文」旁增加 1024、2048、3072 三档推理预算。答题后会估计是否接近上限，用户可点「用 2048 重答」或「用 3072 重答」并对照首答。调高预算不会重载模型，重答时模型看不到首答。点「新题」保留档位并清除对比，刷新恢复 1024。整卷、自由对话和自动验算沿用原设置。[使用说明](https://github.com/MegalovaniA1/GPU-Exam-Inkling/blob/v2026.12.30.7/README.md#budget)

累计补丁也支持在「共用代码」中逐页拍摄或选择图片、手动整理后暂存。整卷版配齐独立 OCR 后，普通拍照、补拍和共用代码图片都默认先尝试增强识别。需要对照时点「看原稿」。最早的单题版继续使用系统 OCR，不增加整卷入口和独立识别组件。[纸卷拍摄与校对方法](https://github.com/MegalovaniA1/GPU-Exam-Inkling/blob/v2026.12.30.7/README.md#camera)

保留连拍择优、符号校对、停止本题、一键启动和 512 MiB 主模型预留。16 GB 电脑优先选 4K。已装过 512 MiB 补丁或使用 v2026.12.30.2 至 .6 时只更新外层程序。更早的安装会同步更新运行目录的 `portable/runtime_adapter.py` 和 `.course-install.json`。补丁不含模型。已装好的印刷识别器和文字检测器可复用，缺件才需联网补齐。

## 1　确认旧目录

1. 从用户原启动脚本或快捷方式定位同时含 `install.py`、`install.cmd`、`install.command` 和 `portable/` 的目录。留意隐藏的 `.portable/`。不要选内层的 `.portable/GPUExam`、补丁目录或下载的 ZIP。如果同机有多份，核对实际使用的那份，无法确定时再问用户。曾使用 `--root` 的电脑要记下原参数。
2. 先确认没有正在作答或导入的任务。提醒用户保存未提交的草稿，等原服务空闲后在原终端按 Ctrl+C 退出。不关闭无关服务。锁被占用时安装器会停止，不要删除锁文件。
3. 将终端工作目录切换到上述旧目录。以下命令在此目录执行，补丁单独解压，**不要将 payload 拖到旧目录覆盖文件**。已经离线带来补丁和校验文件时，跳过下载，直接核对本地文件。

**仅装过临时试用版时，先回滚试用版。** 检查旧安装外层目录中的隐藏备份。根据下表进入对应试用补丁的解压目录，使用该试用包内的脚本。只装过官方正式版可直接跳到第 2 节。

| 试用版备份 | 对应试用补丁目录 |
|---|---|
| `.gpu-before-code-pages-default-preview.json` | `GPU-Code-Pages-Default-Preview` |
| `.gpu-before-code-pages-mixed-preview.json` | `GPU-Code-Pages-Mixed-Preview` |
| `.gpu-before-code-pages-preview.json` | `GPU-Code-Pages-Preview` |
| `.gpu-before-shared-code-preview.json` | `GPU-Shared-Code-Preview` |
| `.gpu-before-code-photo-preview.json` | `GPU-Code-Photo-Preview` |

把 `PY` 换成原安装使用的 Python 3.12 或 3.13，`OLD` 换成旧安装外层目录的绝对路径，原来使用过 `--root` 时须追加原参数。Windows PowerShell 调用带引号的 Python 路径时在行首加 `&`。

~~~text
PY -IB -X utf8 quickstart_patch.py "OLD" --rollback
~~~

确认输出 `ROLLED_BACK` 后回到原安装外层目录执行第 2 节。缺少原试用脚本或回滚失败时请保留现场，不要删除备份或覆盖文件。官方 .6 及更早的正式补丁无需此步骤。

<a id="apply"></a>
## 2　下载和安装

[补丁 ZIP](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.7/GPU-Exam-QuickStart.zip) · [SHA-256](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.7/GPU-Exam-QuickStart.zip.sha256)

**使用自定义运行目录时先改命令。** 若原来用过 `--root`，在 `quickstart_patch.py`、启动器及安装器各命令末尾均追加原来的 `--root "运行目录的绝对路径"`。只在启动时加会漏掉真正的运行目录。默认路径无需追加。补丁和上次同名，请核对本次 v2026.12.30.7 的 SHA-256。解压时保留 `payload/portable/` 子目录。本次命令会在启动前单独检查并尝试补齐印刷 OCR。即使已有旧版识别组件，也要做这一步。独立 OCR 命令使用外层原包的 `.portable`，不追加 `--root`。

以下命令以当前旧目录为目标，在其同级新建临时目录。若无写权限，换到有权限的空目录存放下载文件。断网时把已有 ZIP 和校验文件放进下面的临时目录，跳过两条下载命令，并在 `ocr_setup.py --home .portable` 后追加 `--offline`。若已解压并核过散列，直接把 `$patch` 设为解压后的 `quickstart_patch.py` 的绝对路径。**检查失败立即停止，不能强制覆盖。**

### Windows · PowerShell

直接在 PowerShell 终端执行。若从其他程序嵌套启动的旧版 PowerShell 找不到 `Get-FileHash` 或 `Expand-Archive`，请在独立的 PowerShell 窗口打开原目录重试。

~~~powershell
$ErrorActionPreference = 'Stop'
$old = (Get-Location).Path
if (!(Test-Path -LiteralPath "$old\install.py")) { throw '先进入原包目录' }
$work = Join-Path (Split-Path -Parent $old) ("GPU-patch-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$url = 'https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.7/GPU-Exam-QuickStart.zip'
$zip = Join-Path $work 'GPU-Exam-QuickStart.zip'
Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
Invoke-WebRequest -UseBasicParsing -Uri "$url.sha256" -OutFile "$zip.sha256"
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne ((Get-Content -LiteralPath "$zip.sha256" -Raw) -split '\s+')[0]) { throw '补丁 SHA-256 不符' }
Expand-Archive -LiteralPath $zip -DestinationPath $work
$patch = Join-Path $work 'GPU-Exam-QuickStart\quickstart_patch.py'
$py = Get-ChildItem -Path "$old\.portable\cpython-*-win-x64\python\python.exe" -File -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (!$py) {
    $py = Get-Command python3.13.exe,python3.12.exe,python.exe -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1 -ExpandProperty Source
}
if (!$py) { throw '请使用原安装器打印的 Python 路径' }
& $py -IB -X utf8 $patch $old --check
if ($LASTEXITCODE -ne 0) { throw '原包检查未通过，停止' }
& $py -IB -X utf8 $patch $old --install
if ($LASTEXITCODE -ne 0) { throw '安装未完成，见下方回滚说明' }
if (Test-Path -LiteralPath '.\portable\ocr_setup.py') {
    & $py -IB -X utf8 .\portable\ocr_setup.py --home .portable
    if ($LASTEXITCODE -ne 0) { Write-Warning '独立 OCR 未完全就绪。请按第 3 节核对可用功能。' }
}
& '.\一键启动-Windows.cmd'
~~~

### Mac · 在旧目录打开终端，先输入 bash

~~~bash
set -e
old="$PWD"
test -f "$old/install.py" || { echo '先进入原包目录'; exit 1; }
work=$(mktemp -d "$(dirname "$old")/GPU-patch.XXXXXXXX")
url='https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.7/GPU-Exam-QuickStart.zip'
zip="$work/GPU-Exam-QuickStart.zip"
curl -fL "$url" -o "$zip"
curl -fL "$url.sha256" -o "$zip.sha256"
(cd "$work" && shasum -a 256 -c GPU-Exam-QuickStart.zip.sha256)
ditto -x -k "$zip" "$work"
patch="$work/GPU-Exam-QuickStart/quickstart_patch.py"
py=''
for candidate in "$old"/.portable/cpython-*-mac-*/python/bin/python3.13; do
  if [ -x "$candidate" ]; then py="$candidate"; break; fi
done
if [ -z "$py" ]; then py=$(command -v python3.13 || command -v python3.12 || command -v python3); fi
"$py" -IB -X utf8 "$patch" "$old" --check
"$py" -IB -X utf8 "$patch" "$old" --install
if [ -f ./portable/ocr_setup.py ]; then
  "$py" -IB -X utf8 ./portable/ocr_setup.py --home .portable || echo '独立 OCR 未完全就绪。请按第 3 节核对可用功能。'
fi
bash ./一键启动-Mac.command
~~~

如系统 Python 不可用，优先取原安装器在终端打印的 Python 3.12/3.13 路径。若从未装过环境，先按原包说明完成联网准备。无需安装第三方 Python 库。固定纯 CPU 的用户在启动命令追加 `--backend cpu`。补齐 OCR 时请核对本机安装器实际使用的 Python 路径与上面的 `py` 变量一致。Mac 执行权限已由补丁处理，请勿关闭系统安全检查。

## 3　检查和补齐独立印刷 OCR

**已执行上面的联网步骤就不用重复下载。** 如果刚才离线打补丁、非完整解压或检测器尚未就绪，先关闭服务。仅在带 `portable/ocr_setup.py` 的整卷版本执行。把 `py` 设为原安装器打印的 Python 3.12 或 3.13 路径。请在外层原包目录执行，不要进入运行目录，不要给下面的命令追加 `--root`。

| 步骤 | Windows PowerShell | Mac Bash |
|---|---|---|
| 考前联网补齐一次 | `& $py -IB -X utf8 .\portable\ocr_setup.py --home .portable` | `"$py" -IB -X utf8 ./portable/ocr_setup.py --home .portable` |
| 断网检查 | `& $py -IB -X utf8 .\portable\ocr_setup.py --home .portable --offline` | `"$py" -IB -X utf8 ./portable/ocr_setup.py --home .portable --offline` |

Windows x64 和 Apple 芯片 macOS 15 及以上系统支持独立识别。原组件只带文字识别器，困难照片还需要文字检测器。若检测器已齐，命令只做核验。只缺检测器时会复用原来的识别器和依赖，下载含检测器的官方 RapidOCR 安装文件，约 27 MB。没有原组件时会同时准备独立依赖，约 110 MB。不会重新下载 Inkling、向量模型或讲义。测试时请分别核对识别器和检测器的状态。看到「独立 OCR 组件已就绪」和「拍照文字检测器已就绪」两条输出才算补齐。返回码为 0 但检测器未就绪时，保留原识别器，按启动提示排查并在联网时重试。

没有网络时，保留原有可用识别器和无需下载模型的拍照优化。若独立识别器不可用，仍能使用 Windows 系统中文 OCR 或 Mac Vision。较早的单题版沿用系统识别。请向用户说明是否已验证检测器及实际可用的识别方式。

## 4　确认完成

- `COMPATIBLE` 表示版本匹配。请确认检查结果写出的运行目录正确。原来装过模型却显示「只更新外层程序」时应停下核实原来的 `--root`。`INSTALLED` 表示文件已写入并核验。`ALREADY_INSTALLED` 表示已集成，重复安装不会重置试卷。保留本次的隐藏备份 `.gpu-before-budget-v7.json`，之前的 `.gpu-before-pages-v6.json`、 `.gpu-before-shared-v5.json`、`.gpu-before-camera-v4.json`、`.gpu-before-ocr-stop-v3.json`、`.gpu-before-512-v1.json` 或一键启动备份也要保留。
- 想先核验文件、暂不加载模型，可把启动命令换成 Windows 的 `.\install.cmd --offline --check` 或 Mac 的 `bash ./install.command --offline --check`。确认安装清单通过且终端出现资源预检。再次运行补丁的 `--check` 应显示 `ALREADY_INSTALLED`。未安装环境时请先按原包说明完成首次准备。
- 在可保持运行的终端启动，另开一个终端检查。首次加载要校验模型，等出现「模型已就绪」并自动打开 [本机网页](http://127.0.0.1:18770/)。如果仅显示「本机已有答题服务」，先确认使用的是目标目录，不能据此认定新启动器已冷启动成功。
- 在浏览器打开 [模型状态](http://127.0.0.1:18770/api/home) 和 [内存状态](http://127.0.0.1:18770/api/memory)。确认前者的 `engine` 为 `Inkling 2 Mini`，`running`、`ready` 和 `independent_questions` 均为 true，后者 `loaded=true`。默认 `ctx=4096`、`mode=resident`。记录实际 backend。使用自定义端口的电脑要替换网址中的端口。
- **核对推理预算**　保存原标签页的草稿，用新版进程地址另开页面。在单题页确认「上下文」旁有 1024、2048 和 3072。依次切换，确认选中状态改变且模型保持就绪。点「新题」应保留当前档位，刷新后应恢复 1024。没有档位时检查是否复用了旧服务或打开了旧页面。只做安装验收时，不提交题目。
- **用户自行试答**　用户需要时，可用一道短选择题查看回答旁的预算提示。点「用 2048 重答」，应保留首答，本页顶部默认值不变。停止重答应恢复上一版。空间不足、最高档或输出未完整生成时重答按钮会隐藏。校对后再决定采用哪个答案。
- 保存旧标签的草稿，重新打开单题页。用临时示例 `int n = 4;` 试「共用代码」→「取本框全文」→「暂存」。在空白新题输入一行示例小问，确认不会自动带入。点「插入共用代码」，核对只出现一份。点「管理」→「清除暂存」后清掉试用文字。可用「x² 符号」核对上下标。
- **跨页与增强识别**　断网后点「共用代码」→「选择图片」，选一张清晰的中文和代码混排练习图。如果出现增强稿，改一处文字，点「看原稿」，首次才会运行原版识别。等待时可点「取消切换」或按 Esc，检查增强稿的手改仍在，再点「看原稿」等待识别完成。两稿都生成后各改一处，来回切换核对。只采用当前显示的稿件。点「采用本页」，再选第二张图并采用，确认分行追加。试调序、撤销、暂存、手动插入。重点核对行尾右括号、下标和运算符。只有原版可用时请记录回退情况，检查组件是否就绪，不要把回退算作增强识别通过。
- **纸卷断网试拍**　征得用户同意后用一张练习纸测试。点「拍照识题」，检查清晰度提示和拍后摄像头关闭。拍照校对框里选择「单选」或「多选」，在普通拍照与补拍中分别核实增强稿或回退状态。选中一小段文字点「补拍代码」，补拍并核对替换范围，测试「撤销补拍」。可点「只填入题干」检查题型和文字。不要点「确认并答题」。没有摄像头、权限或样张时，明确告诉用户尚未验证实拍。
- 单题作答时点「停止本题」可中断本次推理并保留输入。整卷页的「本题结束后暂停」会等这一题结束，「停止本题」会中断正在作答的题并暂停整卷。中断题可编辑并单独重答，直接继续整卷会跳过它。
- 整卷版请确认旧试卷仍可见。向用户报告安装目录、识别版本、可双击的本机文件路径、实际后端和模型状态。不要提交测试题、重建知识库或上传用户资料。资源不足时先退出占内存的应用，保留原有保护阈值。只看到网页或安装成功不能算模型加载通过。

## 5　出错与回滚

不支持的版本、自改文件或同名文件冲突会停止安装，请保留现场并报告具体文件。中途断电可在同一目录重新执行检查和安装。若需要撤销，先退出本应用，在上述变量仍有效时按系统运行下列一条命令。换过终端则先恢复旧目录、Python 和解压后脚本的绝对路径。回滚会恢复补丁前的程序、运行适配器和对应安装清单，只移除升级时新增的受管文件。原有一键启动、模型、试卷和备份保留。独立下载的 OCR 检测器也会保留，旧版程序会忽略它。

Windows 执行 `& $py -IB -X utf8 $patch $old --rollback`。Mac 执行 `"$py" -IB -X utf8 "$patch" "$old" --rollback`。确认输出 `ROLLED_BACK`，再用原来的 `install.cmd --offline` 或 `bash ./install.command --offline`。
