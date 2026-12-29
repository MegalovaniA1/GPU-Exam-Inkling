# Windows PowerShell 5.1 or newer. All installation files stay in this checkout.
$ErrorActionPreference = 'Stop'
$cliArgs = @($args)
if (-not [Environment]::Is64BitOperatingSystem -or
    ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') -or
    $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {
    throw 'Windows x64 is required. Windows ARM64 is not supported.'
}
$entry = Join-Path $PSScriptRoot 'install.py'
if (-not [IO.File]::Exists($entry)) { throw 'Missing install.py. Extract the complete repository first.' }

# Pinned to the SHA256SUMS published in this exact Astral release.
$archiveName = 'cpython-3.13.18+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
$sha256 = '8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932'
$baseUrl = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/'
$cache = Join-Path $PSScriptRoot '.portable'
$homeDir = Join-Path $cache 'cpython-3.13.18-20261215-win-x64'
$portable = Join-Path $homeDir 'python\python.exe'
$downloads = Join-Path $cache 'downloads'
$tempDir = Join-Path $cache 'tmp'
[IO.Directory]::CreateDirectory($tempDir) | Out-Null

function Test-ExamPython([string] $File) {
    if (-not [IO.File]::Exists($File)) { return $false }
    $probe = "import sys, platform, ssl, tkinter; assert sys.version_info[:2] in [(3,12),(3,13)] and sys.maxsize > 2**32 and platform.machine().upper() == 'AMD64' and sys.prefix == sys.base_prefix; tkinter.Tcl()"
    try {
        & $File -IB -X utf8 -c $probe *> $null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Find-ExamPython {
    if (Test-ExamPython $portable) { return $portable }
    if ($env:GPU_EXAM_LOCAL_PYTHON -eq '1') { return }
    foreach ($version in @('3.13','3.12')) {
        foreach ($hive in @('HKCU:', 'HKLM:')) {
            $key = "$hive\SOFTWARE\Python\PythonCore\$version\InstallPath"
            $item = Get-Item -LiteralPath $key -ErrorAction SilentlyContinue
            if ($item) {
                $file = $item.GetValue('ExecutablePath')
                if (-not $file -and $item.GetValue('')) { $file = Join-Path $item.GetValue('') 'python.exe' }
                if ($file -and (Test-ExamPython $file)) { return $file }
            }
        }
    }
    # Do not invoke Store aliases. They may open an installer instead of Python.
    foreach ($name in @('python3.13.exe','python3.12.exe','python.exe','python3.exe')) {
        $commands = Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue
        foreach ($command in $commands) {
            if ($command.Source -notmatch '\\WindowsApps\\' -and (Test-ExamPython $command.Source)) {
                return $command.Source
            }
        }
    }
}

function Test-ExamArchive([string] $File) {
    $stream = [IO.File]::OpenRead($File)
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { return ([BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') -eq $sha256) }
        finally { $sha.Dispose() }
    } finally { $stream.Dispose() }
}

function Install-ExamPython {
    if (Test-Path -LiteralPath $homeDir) {
        throw "The local Python runtime is unusable. Move it aside and retry: $homeDir"
    }
    [IO.Directory]::CreateDirectory($downloads) | Out-Null
    $archive = Join-Path $downloads $archiveName
    $bin = Join-Path $env:SystemRoot 'System32'
    if (-not [Environment]::Is64BitProcess) { $bin = Join-Path $env:SystemRoot 'Sysnative' }
    $tar = Join-Path $bin 'tar.exe'
    $curl = Join-Path $bin 'curl.exe'
    if (-not [IO.File]::Exists($tar)) { throw 'Missing Windows tar.exe. Install 64-bit Python 3.13 with Tk, or update Windows.' }
    if (-not [IO.File]::Exists($archive)) {
        if ($cliArgs -contains '--offline' -or $cliArgs -contains '--check') { throw 'Python missing. Run online first or install 64-bit Python 3.13 with Tk.' }
        if (-not [IO.File]::Exists($curl)) { throw 'Missing Windows curl.exe. Install 64-bit Python 3.13 with Tk, or update Windows.' }
        $tmp = Join-Path $tempDir ([guid]::NewGuid().ToString('N') + '.part')
        Write-Host 'Downloading project-local Python 3.13.18 for Windows x64...'
        try {
            & $curl -q -fSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 20 --max-time 600 -o $tmp ($baseUrl + $archiveName.Replace('+','%2B'))
            if ($LASTEXITCODE -ne 0) { throw "Python download failed. Check your connection to GitHub and retry. curl exit $LASTEXITCODE" }
            if (-not (Test-ExamArchive $tmp)) { throw 'Downloaded Python SHA256 mismatch. Stopped.' }
            [IO.File]::Move($tmp,$archive)
        } finally {
            if ([IO.File]::Exists($tmp)) { Remove-Item -LiteralPath $tmp -Force }
        }
    }
    if (-not (Test-ExamArchive $archive)) {
        throw "Cached Python SHA256 mismatch. Move this file aside and retry: $archive"
    }
    $stage = Join-Path $tempDir ('python-' + [guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    & $tar -xzf $archive -C $stage
    if ($LASTEXITCODE -ne 0 -or -not (Test-ExamPython (Join-Path $stage 'python\python.exe'))) {
        throw "Python extraction or Tk check failed. Check disk space and path length. Staging directory: $stage"
    }
    [IO.Directory]::Move($stage,$homeDir)
    return $portable
}

$previousTemp = @($env:TEMP, $env:TMP, $env:TMPDIR)
try {
    $env:TEMP = $env:TMP = $env:TMPDIR = $tempDir
    $python = Find-ExamPython
    if (-not $python) { $python = Install-ExamPython }
    Write-Host "Python: $python"
    & $python -IB -X utf8 $entry @cliArgs
    $status = $LASTEXITCODE
} finally {
    $env:TEMP, $env:TMP, $env:TMPDIR = $previousTemp
}
exit $status
