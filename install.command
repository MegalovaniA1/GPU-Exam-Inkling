#!/bin/bash
# Compatible with the Bash shipped with macOS. Run with bash ./install.command.
set -euo pipefail
umask 077
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(/usr/bin/uname -s)" = Darwin ] || fail '请在 macOS 上运行此脚本。Windows 用户请运行 install.cmd。'
root=$(cd -P -- "$(/usr/bin/dirname "$0")" && pwd)
[ -f "$root/install.py" ] || fail '缺少 install.py，请先解压完整仓库。'

# A translated shell can report x86_64 even when the hardware is Apple Silicon.
machine=$(/usr/bin/uname -m)
if [ "$machine" = arm64 ] || [ "$(/usr/sbin/sysctl -in sysctl.proc_translated 2>/dev/null || true)" = 1 ] ||
        [ "$(/usr/sbin/sysctl -in hw.optional.arm64 2>/dev/null || true)" = 1 ]; then
    machine=arm64
    triple=aarch64-apple-darwin
    sha256=d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8
elif [ "$machine" = x86_64 ]; then
    triple=x86_64-apple-darwin
    sha256=f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0
else
    fail '仅支持 Apple Silicon 与 Intel 64 位 Mac。'
fi

# Pinned to Astral's release SHA256SUMS. No Homebrew or sudo required.
name="cpython-3.13.18+20261215-$triple-install_only_stripped.tar.gz"
url="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${name/+/%2B}"
cache="$root/.portable"
target="$cache/cpython-3.13.18-20261215-mac-$machine"
portable="$target/python/bin/python3.13"
archive="$cache/downloads/$name"
mkdir -p "$cache/tmp"
export TMPDIR="$cache/tmp" TMP="$cache/tmp" TEMP="$cache/tmp"
if [ -z "${SSL_CERT_FILE:-}" ] && [ -r /etc/ssl/cert.pem ]; then
    export SSL_CERT_FILE=/etc/ssl/cert.pem
fi
offline=0
for arg in "$@"; do if [ "$arg" = --offline ] || [ "$arg" = --check ]; then offline=1; fi; done

use_local_tk() {
    export TCL_LIBRARY="$1/python/lib/tcl9.0" TK_LIBRARY="$1/python/lib/tk9.0"
}
check_python() (
    [ -x "$1" ] || return 1
    case "$1" in "$cache"/*/python/bin/python3.13) use_local_tk "${1%/python/bin/python3.13}" ;; esac
    /usr/bin/arch "-$machine" "$1" -IB -X utf8 -c \
        'import sys, platform, ssl, tkinter; assert sys.version_info[:2] in [(3,12),(3,13)] and sys.maxsize > 2**32 and platform.machine() == sys.argv[1] and sys.prefix == sys.base_prefix; tkinter.Tcl()' \
        "$machine" >/dev/null 2>&1
)
# Opening /usr/bin/python3 may launch the macOS developer tools installer.
find_python() {
    if check_python "$portable"; then printf '%s\n' "$portable"; return; fi
    if [ "${GPU_EXAM_LOCAL_PYTHON:-}" != 1 ]; then
        local candidate cmd
        for cmd in python3.13 python3.12 python3; do
            candidate=$(type -P "$cmd" || true)
            case "$candidate" in ''|/usr/bin/*) continue ;; esac
            if check_python "$candidate"; then printf '%s\n' "$candidate"; return; fi
        done
    fi
    return 1
}
check_hash() {
    local actual
    actual=$(/usr/bin/openssl dgst -sha256 < "$1") || return 1
    [ "${actual##* }" = "$sha256" ]
}

if ! python=$(find_python); then
    [ ! -e "$target" ] || fail "项目 Python 无法运行。请先移走此目录再重试：$target"
    mkdir -p "$cache/downloads"
    if [ ! -f "$archive" ]; then
        [ "$offline" = 0 ] || fail '本机缺少可用的 Python。请先联网运行一次，或准备包含 Tk 的 Python 3.13。'
        tmp=$(/usr/bin/mktemp "$TMPDIR/python.XXXXXXXX")
        trap '/bin/rm -f "$tmp"' EXIT
        printf '正在下载项目专用的 Python 3.13.18（%s）…\n' "$machine"
        /usr/bin/curl -q -fSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 20 \
            --max-time 600 -o "$tmp" "$url" || fail 'Python 下载失败，请检查 GitHub 网络连接后重试。'
        check_hash "$tmp" || fail 'Python 下载文件 SHA256 校验失败，已停止。'
        /bin/mv "$tmp" "$archive"
        trap - EXIT
    fi
    check_hash "$archive" || fail "Python 缓存 SHA256 校验失败。请移走此文件后重试：$archive"
    stage=$(/usr/bin/mktemp -d "$TMPDIR/python.XXXXXXXX")
    /usr/bin/tar -xzf "$archive" -C "$stage"
    check_python "$stage/python/bin/python3.13" || fail "Python 或 Tk 自检失败。请检查系统版本和可用空间。临时目录：$stage"
    /bin/mv "$stage" "$target"
    python=$portable
fi

if [ "$python" = "$portable" ]; then use_local_tk "$target"; fi
printf 'Python: %s\n' "$python"
exec /usr/bin/arch "-$machine" "$python" -IB -X utf8 "$root/install.py" "$@"
