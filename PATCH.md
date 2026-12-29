# 给目标电脑的 AI · 安装一键启动补丁

当用户发来这个链接并要求更新时，请在目标电脑实际完成检查、安装和启动验证。全程保留旧模型、课程库、试卷和答题记录。用户只需知道最终能双击哪个文件，以及是否验证到模型就绪。

**只给旧版加一键启动。** 支持官方 `v2026.12.29`、`v2026.12.29.1`、`v2026.12.29.2`，保留各版原功能。最早一版装完仍没有整卷模块。新版 `v2026.12.30.1` 已集成，无需再打补丁。如果电脑上没有原包，请按[完整安装说明](https://github.com/MegalovaniA1/GPU-Exam-Inkling/blob/v2026.12.30.1/README.md#install)安装。

## 1　确认旧目录

1. 从用户原启动脚本或快捷方式定位同时含 `install.py`、`install.cmd`、`install.command` 和 `portable/` 的目录。留意隐藏的 `.portable/`。不要选内层的 `.portable/GPUExam`、补丁目录或下载的 ZIP。如果同机有多份，核对实际使用的那份，无法确定时再问用户。曾使用 `--root` 的电脑要记下原参数。
2. 先确认没有正在作答或导入的任务。提醒用户保存未提交的草稿，等原服务空闲后在原终端按 Ctrl+C 退出。不关闭无关服务。锁被占用时安装器会停止，不要删除锁文件。
3. 将终端工作目录切换到上述旧目录。以下命令在此目录执行，补丁单独解压，**不要将 payload 拖到旧目录覆盖文件**。已经离线带来补丁和校验文件时，跳过下载，直接核对本地文件。

## 2　下载和安装

[补丁 ZIP](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.1/GPU-Exam-QuickStart.zip) · [SHA-256](https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.1/GPU-Exam-QuickStart.zip.sha256)

以下命令以当前旧目录为目标，在其同级新建临时目录。若无写权限，换到有权限的空目录存放下载文件。断网时把已有 ZIP 和校验文件放进下面的临时目录，跳过两条下载命令。若已解压并核过散列，直接把 `$patch` 设为解压后的 `quickstart_patch.py` 的绝对路径。**检查失败立即停止，不能强制覆盖。**

### Windows · PowerShell

直接在 PowerShell 终端执行。若从其他程序嵌套启动的旧版 PowerShell 找不到 `Get-FileHash` 或 `Expand-Archive`，请在独立的 PowerShell 窗口打开原目录重试。

~~~powershell
$ErrorActionPreference = 'Stop'
$old = (Get-Location).Path
if (!(Test-Path -LiteralPath "$old\install.py")) { throw '先进入原包目录' }
$work = Join-Path (Split-Path -Parent $old) ("GPU-patch-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$url = 'https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.1/GPU-Exam-QuickStart.zip'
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
& '.\一键启动-Windows.cmd'
~~~

### Mac · 在旧目录打开终端，先输入 bash

~~~bash
set -e
old="$PWD"
test -f "$old/install.py" || { echo '先进入原包目录'; exit 1; }
work=$(mktemp -d "$(dirname "$old")/GPU-patch.XXXXXXXX")
url='https://github.com/MegalovaniA1/GPU-Exam-Inkling/releases/download/v2026.12.30.1/GPU-Exam-QuickStart.zip'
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
bash ./一键启动-Mac.command
~~~

如系统 Python 不可用，优先取原安装器在终端打印的 Python 3.12/3.13 路径。若从未装过环境，先按原包说明完成联网准备。无需安装第三方 Python 库。自定义部署在上面最后一行追加原来的 `--root` 和路径，固定纯 CPU 的用户追加 `--backend cpu`。Mac 执行权限已由补丁处理，请勿关闭系统安全检查。

## 3　确认完成

- `COMPATIBLE` 表示版本匹配。`INSTALLED` 表示已写入并校验启动文件。`ALREADY_INSTALLED` 表示已集成，重复安装不会重置试卷。保留原版 `install.py.before-quickstart-20261230` 以备回滚。安装器不会下载权重。
- 在可保持运行的终端启动，另开一个终端检查。首次加载要校验模型，等出现「模型已就绪」并自动打开 [本机网页](http://127.0.0.1:18770/)。如果仅显示「本机已有答题服务」，先确认使用的是目标目录，不能据此认定新启动器已冷启动成功。
- 在浏览器打开 [模型状态](http://127.0.0.1:18770/api/home) 和 [内存状态](http://127.0.0.1:18770/api/memory)。确认前者的 `engine` 为 `Inkling 2 Mini`，`running`、`ready` 和 `independent_questions` 均为 true，后者 `loaded=true`。默认 `ctx=4096`、`mode=resident`。记录实际 backend。使用自定义端口的电脑要替换网址中的端口。
- 确认旧试卷仍可见。向用户报告安装目录、识别版本、可双击的本机文件路径、实际后端和模型状态。不要提交测试题、重建知识库或上传用户资料。资源不足时先退出占内存的应用，保留原有保护阈值。只看到网页或安装成功不能算模型加载通过。

## 4　出错与回滚

不支持的版本、自改文件或同名文件冲突会停止安装，请保留现场并报告具体文件。中途断电可在同一目录重新执行检查和安装。若需要撤销，先退出本应用，在上述变量仍有效时按系统运行下列一条命令。换过终端则先恢复旧目录、Python 和解压后脚本的绝对路径。回滚只恢复已备份的启动器并移除经核对的两个新增入口，保留备份及 `.portable`。

Windows 执行 `& $py -IB -X utf8 $patch $old --rollback`。Mac 执行 `"$py" -IB -X utf8 "$patch" "$old" --rollback`。确认输出 `ROLLED_BACK`，再用原来的 `install.cmd --offline` 或 `bash ./install.command --offline`。
