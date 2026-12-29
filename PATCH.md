# 给目标电脑的 AI · 原地更新连拍择优和符号校对

当用户发来这个链接并要求更新时，请在目标电脑实际完成检查、安装和启动验证。全程保留旧模型、课程库、试卷和答题记录。用户只需知道最终能双击哪个文件，以及是否验证到模型就绪。

**只需下面的小补丁，不用重新下载完整版或已有的模型。** 支持官方 `v2026.12.29`、`v2026.12.29.1`、`v2026.12.29.2`、`v2026.12.30.1`、`v2026.12.30.2`、`v2026.12.30.3`，包括已经装过一键启动、512 MiB 或拍照增强补丁的目录。无需先装旧补丁。最早的单题版获得拍照页面更新和停止本题，仍使用系统 OCR，不新增整卷模块或独立的印刷识别组件。`v2026.12.30.4` 已集成，无需再打补丁。没有原包时请按[完整安装说明](https://github.com/MegalovaniA1/GPU-Exam-Inkling/blob/v2026.12.30.4/README.md#install)安装。

本次更新前置摄像头清晰度提示、连拍择优、屏幕补光、自动拍照、暗光小字处理和「x² 符号」校对。累计包含单题和整卷「停止本题」、一键启动和 512 MiB 主模型预留。预计加载后剩余 512 MiB 至不足 1 GiB 时显示「极限可试」。模型实际内存用量不变，显存、Windows 提交额度和向量检索仍独立检查。16 GB 电脑优先选 4K。已装过 512 MiB 补丁或使用 v2026.12.30.2、v2026.12.30.3 时只更新外层程序。更早的安装会同步更新运行目录的 `portable/runtime_adapter.py` 和 `.course-install.json`。补丁 ZIP 不含模型。若已装好 .3 版的两个 OCR 组件，本次复用它们，无需再下载。只有缺少相关组件时才需要考前联网补齐。已安装的主模型、课程库和试卷都保留。

## 1　确认旧目录

1. 从用户原启动脚本或快捷方式定位同时含 `install.py`、`install.cmd`、`install.command` 和 `portable/` 的目录。留意隐藏的 `.portable/`。不要选内层的 `.portable/GPUExam`、补丁目录或下载的 ZIP。如果同机有多份，核对实际使用的那份，无法确定时再问用户。曾使用 `--root` 的电脑要记下原参数。
2. 先确认没有正在作答或导入的任务。提醒用户保存未提交的草稿，等原服务空闲后在原终端按 Ctrl+C 退出。不关闭无关服务。锁被占用时安装器会停止，不要删除锁文件。
3. 将终端工作目录切换到上述旧目录。以下命令在此目录执行，补丁单独解压，**不要将 payload 拖到旧目录覆盖文件**。已经离线带来补丁和校验文件时，跳过下载，直接核对本地文件。

## 2　下载和安装

[补丁 ZIP](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.4/GPU-Exam-QuickStart.zip) · [SHA-256](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.4/GPU-Exam-QuickStart.zip.sha256)

**使用自定义运行目录时先改命令。** 若原来用过 `--root`，在 `quickstart_patch.py`、启动器及安装器各命令末尾均追加原来的 `--root "运行目录的绝对路径"`。只在启动时加会漏掉真正的运行目录。默认路径无需追加。补丁和上次同名，请核对本次 v2026.12.30.4 的 SHA-256。解压时保留 `payload/portable/` 子目录。本次命令会在启动前单独检查并尝试补齐印刷 OCR。即使已有旧版识别组件，也要做这一步。独立 OCR 命令使用外层原包的 `.portable`，不追加 `--root`。

以下命令以当前旧目录为目标，在其同级新建临时目录。若无写权限，换到有权限的空目录存放下载文件。断网时把已有 ZIP 和校验文件放进下面的临时目录，跳过两条下载命令，并在 `ocr_setup.py --home .portable` 后追加 `--offline`。若已解压并核过散列，直接把 `$patch` 设为解压后的 `quickstart_patch.py` 的绝对路径。**检查失败立即停止，不能强制覆盖。**

### Windows · PowerShell

直接在 PowerShell 终端执行。若从其他程序嵌套启动的旧版 PowerShell 找不到 `Get-FileHash` 或 `Expand-Archive`，请在独立的 PowerShell 窗口打开原目录重试。

~~~powershell
$ErrorActionPreference = 'Stop'
$old = (Get-Location).Path
if (!(Test-Path -LiteralPath "$old\install.py")) { throw '先进入原包目录' }
$work = Join-Path (Split-Path -Parent $old) ("GPU-patch-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$url = 'https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.4/GPU-Exam-QuickStart.zip'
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
url='https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.4/GPU-Exam-QuickStart.zip'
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

- `COMPATIBLE` 表示版本匹配。请确认检查结果写出的运行目录正确。原来装过模型却显示「只更新外层程序」时应停下核实原来的 `--root`。`INSTALLED` 表示文件已写入并核验。`ALREADY_INSTALLED` 表示已集成，重复安装不会重置试卷。保留本次的隐藏备份 `.gpu-before-camera-v4.json`，之前的 `.gpu-before-ocr-stop-v3.json`、 `.gpu-before-512-v1.json` 或一键启动备份也要保留。
- 想先核验文件、暂不加载模型，可把启动命令换成 Windows 的 `.\install.cmd --offline --check` 或 Mac 的 `bash ./install.command --offline --check`。确认安装清单通过且终端出现资源预检。再次运行补丁的 `--check` 应显示 `ALREADY_INSTALLED`。未安装环境时请先按原包说明完成首次准备。
- 在可保持运行的终端启动，另开一个终端检查。首次加载要校验模型，等出现「模型已就绪」并自动打开 [本机网页](http://127.0.0.1:18770/)。如果仅显示「本机已有答题服务」，先确认使用的是目标目录，不能据此认定新启动器已冷启动成功。
- 在浏览器打开 [模型状态](http://127.0.0.1:18770/api/home) 和 [内存状态](http://127.0.0.1:18770/api/memory)。确认前者的 `engine` 为 `Inkling 2 Mini`，`running`、`ready` 和 `independent_questions` 均为 true，后者 `loaded=true`。默认 `ctx=4096`、`mode=resident`。记录实际 backend。使用自定义端口的电脑要替换网址中的端口。
- 重新打开页面，旧标签先保存草稿再刷新。核对单题页出现「x² 符号」，用 `210` 选择末尾两位测试「上标」和「还原」。如可使用摄像头和示例纸张，断网点「拍照识题」，确认可见清晰度提示、屏幕补光、镜像和自动拍照。检查拍完自动关闭摄像头，核对原图与文字，只选「只填入题干」。没有真实摄像头要明确报告未验证。验收时不要点击「确认并答题」。
- 单题作答时点「停止本题」可中断本次推理并保留输入。整卷页的「本题结束后暂停」会等这一题结束，「停止本题」会中断正在作答的题并暂停整卷。中断题可编辑并单独重答，直接继续整卷会跳过它。
- 整卷版请确认旧试卷仍可见。向用户报告安装目录、识别版本、可双击的本机文件路径、实际后端和模型状态。不要提交测试题、重建知识库或上传用户资料。资源不足时先退出占内存的应用，保留原有保护阈值。只看到网页或安装成功不能算模型加载通过。

## 5　出错与回滚

不支持的版本、自改文件或同名文件冲突会停止安装，请保留现场并报告具体文件。中途断电可在同一目录重新执行检查和安装。若需要撤销，先退出本应用，在上述变量仍有效时按系统运行下列一条命令。换过终端则先恢复旧目录、Python 和解压后脚本的绝对路径。回滚会恢复补丁前的程序、运行适配器和对应安装清单，只移除升级时新增的受管文件。原有一键启动、模型、试卷和备份保留。独立下载的 OCR 检测器也会保留，旧版程序会忽略它。

Windows 执行 `& $py -IB -X utf8 $patch $old --rollback`。Mac 执行 `"$py" -IB -X utf8 "$patch" "$old" --rollback`。确认输出 `ROLLED_BACK`，再用原来的 `install.cmd --offline` 或 `bash ./install.command --offline`。
