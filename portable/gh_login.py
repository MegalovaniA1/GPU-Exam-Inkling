"""Explicit, user-initiated GitHub sign-in for a private ZIP containing LFS pointers."""
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

import engines

PINS={
    engines.WIN:('windows_amd64','fbf16c540c4c167fd0b55da15e52cd62ee47a36bdb54e3092583699eff301ef7'),
    engines.ARM:('macOS_arm64','1d64e18a3b08c9c22109179b4c7e71efee59851afdcf36a67f0dbedbb77dc509'),
    engines.INTEL:('macOS_amd64','6cbee34b495083414c5d24539741b1cd0628ac96f8ee1007ca205f1a4a3f50c4')
}

def cli_package(system,cache,offline=False):
    platform,sha=PINS[system]
    name='gh_2.108.0_'+platform
    key='gh-'+system
    engines.PACKS[key]=('https://github.com/cli/cli/releases/download/v2.108.0/'+name+'.zip',sha)
    package=engines.asset(key,cache,offline)
    entry='bin/gh.exe' if system==engines.WIN else name+'/bin/gh'
    return package,entry

def sign_in(repo):
    # Use only the pinned official CLI, never a binary found inside an untrusted ZIP.
    cache=repo/'.portable'
    package,entry=cli_package(engines.identify(),cache/'downloads')
    with tempfile.TemporaryDirectory(dir=cache/'tmp') as d:
        with zipfile.ZipFile(package) as z:
            exe=Path(z.extract(entry,d))
        if os.name!='nt':
            exe.chmod(0o755)
        env={**os.environ,'GH_HOST':'github.com','GH_NO_UPDATE_NOTIFIER':'1'}
        print('请在此电脑的浏览器确认 GitHub 官方授权。请勿向他人发送登录码或令牌。',flush=True)
        subprocess.run([str(exe),'auth','login','--hostname','github.com','--web',
                        '--git-protocol','https','--skip-ssh-key'],env=env,cwd=d,check=True)
        result=subprocess.run([str(exe),'auth','token','--hostname','github.com'],cwd=d,env=env,
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=15,check=True)
        return result.stdout.strip()
