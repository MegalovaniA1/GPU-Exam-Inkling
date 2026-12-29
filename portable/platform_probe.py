"""CI: isolate native toolchain tests from large course and model downloads."""
from pathlib import Path
import os
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import engines

if __name__=='__main__':
    system=engines.identify()
    assert system in (engines.ARM,engines.INTEL)
    root=HERE.parent/'.portable'/'cpu-probe'
    root.mkdir(parents=True,exist_ok=True)
    os.environ['TMPDIR']=str(root)
    for offline in (False,True):
        engines.ensure(root,system,root/'downloads',offline)
        assert engines.select(root,system,'cpu')=='cpu'
    print('本机 CPU 引擎准备与离线复用检查通过，未加载权重。')
