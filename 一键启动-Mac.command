#!/bin/bash
set -u
cd -P -- "$(/usr/bin/dirname "$0")" || exit 1
if [ ! -f ./install.command ]; then
    printf '%s\n' '请将启动脚本与 install.command 放在解压后的同一个目录中。' >&2
    rc=1
else
    /bin/bash ./install.command --offline --preload "$@"
    rc=$?
fi
if [ "$rc" -ne 0 ]; then
    printf '%s\n' '首次使用请先联网运行 install.command，准备模型和环境。' >&2
    if [ -t 0 ] && [ -z "${CI:-}" ] && [ -z "${GPU_EXAM_BATCH:-}" ]; then
        read -r -p '按回车键关闭窗口。' _
    fi
fi
exit "$rc"
