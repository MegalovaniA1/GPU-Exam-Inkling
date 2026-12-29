"""Run on either target OS. Add --online to test a real isolated Python download."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[1]
PROBE = """import json, os, platform, ssl, sys, tkinter
from pathlib import Path
assert sys.flags.isolated and sys.flags.utf8_mode and sys.dont_write_bytecode
assert sys.argv[1:3] == ['--root', '课程 考试']
assert Path(os.environ['TMPDIR']).resolve() == Path(__file__).parent / '.portable/tmp'
assert len(ssl.create_default_context().get_ca_certs()) > 0
Path(__file__).with_name('probe.json').write_text(json.dumps({
    'exe':sys.executable, 'arch':platform.machine(), 'tcl':tkinter.Tcl().eval('info patchlevel')
}), encoding='utf8')
if '--fail' in sys.argv: sys.exit(7)
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--online', action='store_true')
    args = p.parse_args()
    if sys.platform not in ('win32', 'darwin'):
        p.error('Run this check on Windows x64 or macOS.')
    is_win = sys.platform == 'win32'
    work = Path(os.environ['TEMP' if is_win else 'TMPDIR']).resolve(strict=True)
    with TemporaryDirectory(prefix='bootstrap-模拟 空格-', dir=work) as dst:
        root = Path(dst)
        for filename in ('install.cmd', 'install.ps1', 'install.command'):
            shutil.copyfile(REPO / filename, root / filename)
        (root / 'install.py').write_text(PROBE, encoding='utf8')
        receipt = root / 'probe.json'
        env = dict(os.environ, GPU_EXAM_LOCAL_PYTHON='1', GPU_EXAM_BATCH='1')
        launch = [str(root / 'install.cmd')] if is_win else ['/bin/bash', str(root / 'install.command')]

        def call(*flags, expected=0):
            receipt.unlink(missing_ok=True)
            r = subprocess.run([*launch, '--root', '课程 考试', *flags], cwd=root, env=env)
            if r.returncode != expected:
                raise RuntimeError(f'Expected exit {expected}, got {r.returncode} for {flags}')
            if expected == 1:
                assert not receipt.exists()
                return
            result = json.loads(receipt.read_text(encoding='utf8'))
            assert Path(result['exe']).resolve().is_relative_to(root / '.portable')
            print(result, flush=True)
            return result

        call('--offline', expected=1)
        if args.online:
            first = call()
            assert first == call('--offline')
            call('--offline', '--fail', expected=7)
        print('Bootstrap checks passed.', flush=True)


if __name__ == '__main__':
    main()
