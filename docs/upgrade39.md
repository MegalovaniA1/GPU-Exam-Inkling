# 保留已安装的课程目录，只取增量

适用于已经完整安装基础包、只想更新组件的 Windows 电脑。下载目录使用新位置，程序目录指向原来含 run.cmd 的文件夹。请先退出旧服务。

~~~powershell
$repo = 'D:\GPUExam-tools39'
$app = 'D:\GPUExam'
if (Test-Path -LiteralPath $repo) { throw '保留现有目录，换一个新的下载路径' }
if (!(Test-Path -LiteralPath (Join-Path $app 'run.cmd'))) { throw '请检查已有的基础包目录' }
git lfs version
if ($LASTEXITCODE) { throw '需要 Git LFS' }
$prior = $env:GIT_LFS_SKIP_SMUDGE
try {
    $env:GIT_LFS_SKIP_SMUDGE = '1'
    git clone --depth 1 https://github.com/MegalovaniA1/GPU-Exam-Inkling.git $repo
    if ($LASTEXITCODE) { throw '克隆失败' }
} finally {
    $env:GIT_LFS_SKIP_SMUDGE = $prior
}
Set-Location -LiteralPath $repo
git lfs pull --include="parts/CANN39.zip.part*" --exclude=""
if ($LASTEXITCODE) { throw 'CANN 离线图片分片未下载完整' }
python -IB -X utf8 .\ExamDF\retest.py check
if ($LASTEXITCODE) { throw 'D/F 文件自检失败' }
~~~

接着从 [Windows 39 版第 2 节](windows39.md#install) 开始，沿用刚设置的两个目录。基础包未安装时不能使用这条捷径。首次安装请按[首页说明](../README.md)下载完整包。旧版 25、26 和原有模型仍留在安装目录里。若下载目录里只有指针，先检查网络和 LFS 配额。不要将模型或输出提交到仓库。
