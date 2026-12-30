"""Cumulative offline update for the nine previous Windows and macOS releases."""
import argparse
import base64
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile

PAYLOAD = Path(__file__).resolve().parent / 'payload'
BACKUP = '.gpu-before-budget-v7.json'
PAGES_BACKUP = '.gpu-before-pages-v6.json'
SHARED_BACKUP = '.gpu-before-shared-v5.json'
CAMERA_BACKUP = '.gpu-before-camera-v4.json'
PREVIEWS = {
    '.gpu-before-code-pages-default-preview.json': 'GPU-Code-Pages-Default-Preview',
    '.gpu-before-code-pages-mixed-preview.json': 'GPU-Code-Pages-Mixed-Preview',
    '.gpu-before-code-pages-preview.json': 'GPU-Code-Pages-Preview',
    '.gpu-before-shared-code-preview.json': 'GPU-Shared-Code-Preview',
    '.gpu-before-code-photo-preview.json': 'GPU-Code-Photo-Preview',
}
OCR_BACKUP = '.gpu-before-ocr-stop-v3.json'
PREVIOUS_BACKUP = '.gpu-before-512-v1.json'
ADAPTER = 'portable/runtime_adapter.py'
TESTS = 'portable/runtime_tests.py'
STAMP = '.course-install.json'
OLD = 'd86d1872a4e9fd6e0bf2c8e0ab5d30e98daea987d6911570f53158447c6417ab'
PREVIOUS = 'f87fad2f6a1fc78f7014cb12190d0fbd2dd0cb2ed3a582a5819f1529c1a42a12'
CURRENT = '16010c15abbf3ce9a0a9f125290bf309808bc18bc16d524c7365b950b99c528d'
# Pinned deploy.version(system) values. Other files in the deployment are unchanged.
VERSIONS = {
    OLD: {
        'win-x64': '599c9826bd9eec426645d44f1feb1b7d9853606b5b8ed2236ac41670514dd177',
        'mac-arm64': '4a6270da828854f3c9c27235f0e3b4bc0ae1aef1b9d87d47d4b708fb7825f5a9',
        'mac-x64': '84630f7cefc12b1bd7109e5e6b77efb382d82c0fb0e547fa429b1b17c7168e8f'},
    PREVIOUS: {
        'win-x64': '58a1e35e10e04961df3459ff1e5f00ab767ec446ee3bd29aa26868e584617741',
        'mac-arm64': 'a3d686d5e58ca5c3b7d5fef5766910ff4d0bd7e8292af6181c4eaec8962889ea',
        'mac-x64': '67dc833a1455a61b68586acd3ae2c8e7ba48907db3dbaaf32cea16e5532d840d'},
    CURRENT: {
        'win-x64': '42beab3871b8a96260c7d2513d4ab6df7af08d534f94387f9b70fc1be0d8d2a6',
        'mac-arm64': '6412b6fcf3e61ea4ff1dc552aa0f79d7e39fa0cb94912da84d82fea637b52a7b',
        'mac-x64': 'b919e42104fccf56f5d313d232d1151e6a355097a055cc9fe646def2035b9ca2'},
}
TEST_HASH = {
    OLD: 'd7160cc582b95f85ce892116c59ddfe4919ed815cc4f396e0e21ab2b3fd52690',
    PREVIOUS: '34d727a10264b4624f0738a159b4529438f85f8e87f26c751bfaeae48f32e8ff',
    CURRENT: 'b946e860f003e8129e1d46030fea64cc221c1360d5928a29bf0362a6b897ced5',
}
OLD_SINGLE = '6de1c0491368a7ca6066526cd0b94a010a689754cc4ee4f829beabd7ad8bfe2c'
OLD_PAPER = '01992e156d08686aedc9eb6b2269be1d51332c1f81902dc33f3a1cf4fa301c01'
SINGLE = '6f606fefa0f04c02a98199ff4c4f180dc8a63d54676aafeeb6b0d25669882f14'
PAPER = '01f8313d32cabebe27038ed2461b7a3d7fa4cd196bb2c99df9d8da9f25ecd5e9'
# Original installers and those produced by the previous one-click patch.
ENTRIES = {
    '167ec7fd31586bcfa3319e4394e0d95060db227f6038ded14df67d49e12a5b86': ('v2026.12.29', OLD, SINGLE),
    '077bc111b83a186e08e3d30d86263106a9b36e20fd5fd615a819a613a6e378cc': ('v2026.12.29 + 一键启动', OLD, SINGLE),
    '8d632fff8173d36879a286b4a01787dd6a64b844cfd985828cb25e6cf2f2d843': ('v2026.12.29.1', OLD, PAPER),
    '2194bcb2ad6ad76a028a027bc9864019aa553a580985aad1450de6448cd40df4': ('v2026.12.29.1 + 一键启动', OLD, PAPER),
    'd7adc0b742005ae934582cfb20afcc684986469aaf3ac91454e70415424ca02a': ('v2026.12.29.2', PREVIOUS, PAPER),
    OLD_PAPER: ('v2026.12.30.1 或已安装一键启动的 v2026.12.29.2', PREVIOUS, PAPER),
    OLD_SINGLE: ('单题版 512 MiB', CURRENT, SINGLE),
    SINGLE: ('v2026.12.30.7 单题版', CURRENT, SINGLE),
    PAPER: ('v2026.12.30.7 整卷版', CURRENT, PAPER),
}
LAUNCHERS = {
    '一键启动-Windows.cmd': '52d58db62f794f71618647b4213890590339ae097b5910d4e103d35a8efff52d',
    '一键启动-Mac.command': '63c8301eee9c83cb6cbc90e51aceb09d656c030a6bbf891e50513009b739e055',
}
BASE = {
    'install.cmd': '06100726557867496a83900d813c3459adf0c8a5de742ad6893dbf092a20297a',
    'install.ps1': 'c9b8e33a78296ba163e847963f1be239fe96f0a8b2298882f930210f3d14e146',
    'install.command': '9dd5266a3efaa2fadb77125f9133cd56fe72357ab85abfde221954021d147454',
    'portable/deploy.py': '92f36719d400c3412d5ec9b28dba7148e93a0568679fecd1542ee388e5970a4c',
}

# Published source hashes from the previous releases. None denotes a new file.
# The names below are also the entire allowlist for portable/ file replacements.
COMMON_UPDATES = {
    'reasoning_budget.py': None,
    'reasoning_budget.js': None,
    'reasoning_budget_test.py': None,
    'budget_review.js': None,
    'budget_review.css': None,
    'answer_stream.js': 'ea14c0137c7a5d82475416464a1e64434e3b657be665a4658f2c77424e010673',
    'answer_stream.py': 'f87aaa30748a3c1f5b30f08f9c20068b121ea679f859d412f73f52f8f0686f8d',
    'answer_stream_test.py': '4e4b14296d14406f78ce8b41ca923ee978bdd8e6463b9e7b9f58b455255720cc',
    'photo_capture.js': None,
    'camera_tools.js': None,
    'camera_closeup.js': None,
}
PAPER_UPDATES = {
    'code_photo.js': None,
    'code_photo.py': None,
    'paper_shared.py': None,
    'paper_shared_test.py': None,
    'paper.css': '249a0b37a5e4bd9e8f3778376996fd6ff05f7a044a675a0314b360ac81e2b308',
    'paper_files.py': '0f230133788c20e2f6511197e04beb3e8563a06ff06cda76bf9d7745c208d959',
    'paper_split.py': '26e167396c4aad0a85890bb8710ec4d326568239d3d807c618e71a818a9cb46a',
    'ocr_setup_test.py': 'e052cee35a7d1d4e6773ff430a442d72f84836007548fa0748d91756def13f77',
    'ocr_setup.py': '515e38461927406f133f771669c1116b41583aca9d5b9b289a5334282367e768',
    'paper.html': '5f7c683696af0b5088b2e93880c11e0a6aeefc28eb018b3783a8c3e50f3243d8',
    'paper.js': '6e195848ef1415cfeb71fe0658e2c206064808fb452d4accc09c79cf3307a6e2',
    'paper_queue.py': '76d1d650a09a9def4794137bf99c0c8bb70e6795cebace2e3bc006b8343f6cb4',
    'paper_queue_test.py': '40df56df5a69ce68756c5d86ffc986fdb2c2de97744cfa3d66cd00270b8518a4',
    'paper_web.py': '61b50fe77f261e8f85a7e949bede5ad44ae6eacf3ed11c81755970aa7ab37e19',
    'paper_web_test.py': '2d193666ce0d9eb09bf041b658a793cebe41e6c07a542aa1bc608b0c421f19d6',
    'print_reader.py': 'a2213a5330cd5cd3b27cbf8f3a5941dee4913a2c3882fc8712a76fccee82e68b',
    'printed_exam.py': '191fc0332ab2ebba5e436171b4673fbde23a849e87e2117ce919ac35675ff3b3',
    'printed_exam_test.py': 'dd5395ee906f3c1be93e297853d7e8616b37521199a96ede5e1d342fa626a9e9',
    'print_pass.js': 'e750061dd029c226fc60b5e8012ca2cdc058922765c90b3e5cd218a4334aee71',
    'raised_digits.py': None,
}
UPDATE_INDEX = 'portable-sha256.json'
# Published .3 / .4 / .5 payloads not covered by the base and current hashes.
OCR_V3 = {
    'paper.html': 'a287610a4647fc2dfcc5b44793ff8c2e8facacf8108c7a59d91495b6db908f30',
    'paper.js': '5a26362e6e52e90abdc1b9eadeac9e4baeb288361f808f21b5c066d8783c6dce',
    'paper_queue.py': '2fe3fa70b8b7d56a37eab48ec621b6cf2d79a2c771e0e055a4dfb31bfb423529',
    'paper_web.py': '6db6ad0a7c4e11e18e8684a0a78a8b0679dc1cbcf1b316ce66a07a3f673077ed',
    'answer_stream.py': '2ee594c1a271f79194cf6bba2dca7004a478c0ea30137bcb1def65f86d9aaf1e',
    'answer_stream_test.py': '1b4bb149a20430fe51d94bc0227572ff9259e8995a166a6570c658d48139fcc4',
    'photo_capture.js': 'b604572b2ff20be594f51454546660e7af0602bc6784f4cbe78271ec79b29ed8',
    'print_reader.py': '855db52dc852f15028bb86e9daf300be88b8d7e202a356edab591e41206729fd',
    'printed_exam.py': '3109a25d80e9487e7d5f7810a5731d417cacd2238e14e2206fabb02e05c80886',
    'printed_exam_test.py': 'aa1348cd3a6690982612b1379440e46d247100494f798a30b19b58c13e4aa1ac',
}
CAMERA_V4 = {
    'answer_stream.py': '4a66b6f5431fecd398062f2232c9c9aa0f5f2f73d851fa3c8029b556d822c25f',
    'camera_tools.js': 'd453002f9289574e57fff758f0948896d3dffe3de4ef9268950afb0a56994185',
    'photo_capture.js': 'a4e3229dd2127d1bf1f79db15f5f4c37d8b11c832e7f8db153489723e0c93987',
    'print_reader.py': 'aaf545d337339b6cf6edcc2d3f4e296093bf029faeacc5a535fca6f0e5d75b55',
    'printed_exam.py': '49edbf993e685daee74066e7e3c913f8c324a21b394da44434b4a747366d88cd',
}
SHARED_V5 = {
    'answer_stream.py': '924d86890baaab2fa1417e737c3bfd39cde6bfe649db860d4e33bf0fc5e5cd26',
    'camera_closeup.js': '72a524ce16e26bc28c6a790a0735da53f8612df5bb200c1ef4af046338394b36',
    'camera_tools.js': '71b1d83bc69c4ee9071dcb548e1968c4274dcf2805b58fb2b67db49f08ac6935',
    'paper_web.py': 'cea30fb38c61c3a5a3459ac3f3a70ea47616eb3c5fbdb277860a947a7362f0ec',
    'printed_exam.py': '97553f02ccc2073749323a09da03617f9cbeb2527d8a54f81bc9eca74792fa45',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected, label):
    if data is None or sha(data.replace(b'\r\n', b'\n')) != expected:
        raise ValueError(f'文件缺失、已修改或版本不符：{label}')
    return data


def read(path):
    if path.resolve() != path or path.is_symlink() or path.is_junction():
        raise ValueError(f'不替换链接或重定向路径：{path}')
    if not os.path.lexists(path):
        return None
    if not path.is_file() or path.stat().st_size > 2*1024**2:
        raise ValueError(f'文件异常：{path}')
    return path.read_bytes()


@contextmanager
def idle(lock):
    if lock.resolve() != lock or lock.is_symlink():
        raise ValueError('锁路径异常。')
    if not lock.parent.exists():
        yield
        return
    with lock.open('a+b') as f:
        if f.tell() == 0:
            f.write(b'0')
            f.flush()
        f.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('请先退出本目录或对应运行目录的答题服务和安装程序。') from exc
        yield


def write(path, data):
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    if path.suffix == '.command':
        mode |= 0o100
    if path.name == BACKUP:
        mode = 0o600
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.chmod(mode)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def convert_stamp(data, source, dest):
    # Preserve the exact names, order, hashes and whitespace of all other entries.
    doc = json.loads(data)
    system, files = doc['system'], doc['files']
    version = VERSIONS[source][system]
    if (doc['version'] != version or not isinstance(files, dict) or len(files) < 2600
            or files.get(ADAPTER) != source or data.count(version.encode()) != 1
            or data.count(source.encode()) != 1):
        raise ValueError('安装清单和原运行版本不匹配，请核对 --root。')
    return data.replace(version.encode(), VERSIONS[dest][system].encode()).replace(
        source.encode(), dest.encode())


def original_files(backup, snapshot, runtime):
    if backup is None:
        return snapshot.copy()
    doc = json.loads(backup)
    if not isinstance(doc, dict) or not isinstance(doc.get('files'), dict):
        raise ValueError('原文件备份异常。')
    if doc['runtime'] != str(runtime):
        raise ValueError('已有备份对应其他运行目录，请核对 --root。')
    originals = {k: base64.b64decode(v, validate=True) if v is not None else None
                 for k, v in doc['files'].items()}
    if set(originals) != set(snapshot):
        raise ValueError('备份文件清单异常。')
    return originals


def portable_updates(original, updates):
    # The published ZIP hash covers this index. Check each extracted file as
    # well, so an incomplete extraction or stale payload cannot be installed.
    index = json.loads(read(PAYLOAD/UPDATE_INDEX) or b'{}')
    if not isinstance(index, dict) or set(index) != (set(COMMON_UPDATES) | set(PAPER_UPDATES)):
        raise ValueError('补丁程序清单不完整，请重新解压本次补丁。')
    result = {}
    for name, previous in updates.items():
        item = index[name]
        key = 'portable/' + name
        data = checked(read(PAYLOAD/key), item['sha256'], key)
        if len(data) != item['size'] or sha(data) != item['sha256']:
            raise ValueError(f'补丁内容校验失败：{key}')
        old = original[key]
        actual = None if old is None else sha(old.replace(b'\r\n', b'\n'))
        if actual not in (previous, OCR_V3.get(name, previous), CAMERA_V4.get(name, previous),
                           SHARED_V5.get(name, previous), item['sha256']):
            raise ValueError(f'文件缺失、已修改或版本不符：{key}')
        result[key] = (key, item['sha256'])
    return result


def upgrade(folder, runtime, action):
    for filename, preview in PREVIEWS.items():
        if os.path.lexists(folder/filename):
            raise ValueError(f'检测到试用版备份。请先在原 {preview} 目录中用该试用版的 quickstart_patch.py '
                             '对同一安装目录执行 --rollback，确认 ROLLED_BACK 后再升级。请勿手动删除备份。')
    for name, expected in BASE.items():
        checked(read(folder/name), expected, name)
    paper = (folder/'portable/paper_web.py').is_file()
    updates = COMMON_UPDATES | PAPER_UPDATES if paper else COMMON_UPDATES
    paths = {name: folder/name for name in ('install.py', ADAPTER, TESTS, *LAUNCHERS)}
    paths.update({'portable/'+name: folder/'portable'/name for name in updates})
    snapshot = {k: read(p) for k, p in paths.items()}
    backup = folder/BACKUP
    saved = read(backup)
    original = original_files(saved, snapshot, runtime)
    entry = sha((original['install.py'] or b'').replace(b'\r\n', b'\n'))
    if entry not in ENTRIES:
        raise ValueError('无法识别 install.py，请核对原包目录，不要强行覆盖。')
    label, source, target = ENTRIES[entry]
    if entry == OLD_PAPER and sha(original[ADAPTER] or b'') == CURRENT:
        label, source = '已含 512 MiB 预留的整卷版', CURRENT
    if (target == PAPER) != paper:
        raise ValueError('整卷组件与程序不匹配，请检查原包是否完整。')
    if sha(original[ADAPTER] or b'') != source:
        raise ValueError('原运行适配器已更改，未覆盖。')
    checked(original[TESTS], TEST_HASH[source], TESTS)
    for name, expected in LAUNCHERS.items():
        if original[name] is not None:
            checked(original[name], expected, name)
    payload = {'install.py': ('single.py' if target == SINGLE else 'paper.py', target),
               ADAPTER: ('runtime_adapter.py', CURRENT), TESTS: ('runtime_tests.py', TEST_HASH[CURRENT])}
    payload.update({name: (name, digest) for name, digest in LAUNCHERS.items()})
    payload.update(portable_updates(original, updates))
    new = {}
    for key, (filename, expected) in payload.items():
        data = checked(read(PAYLOAD/filename), expected, filename)
        if filename.endswith('.py'):
            compile(data, filename, 'exec')
        # Keep the existing bytes of a matching file, including CRLF checkout files.
        old = original[key]
        new[key] = old if old is not None and sha(old.replace(b'\r\n', b'\n')) == expected else data
    if sha(new[ADAPTER]) != CURRENT:
        raise ValueError('运行适配器换行格式异常。')
    installed = os.path.lexists(runtime)
    if not installed:
        for filename in (PAGES_BACKUP, SHARED_BACKUP, CAMERA_BACKUP, OCR_BACKUP, PREVIOUS_BACKUP):
            if (folder/filename).is_file():
                prior = json.loads(read(folder/filename))
                if prior['runtime'] != str(runtime):
                    raise ValueError('旧版备份指向其他运行目录，请核对原来的 --root。')
    if installed:
        if runtime.resolve() != runtime or not runtime.is_dir() or runtime.is_symlink() or runtime.is_junction():
            raise ValueError('运行目录必须是普通目录。')
        paths.update(worker=runtime/ADAPTER, stamp=runtime/STAMP)
        for k in ('worker', 'stamp'):
            snapshot[k] = read(paths[k])
            if snapshot[k] is None:
                raise ValueError('缺少运行文件或安装清单，请核对 --root。')
        original['worker'], new['worker'] = original[ADAPTER], new[ADAPTER]
        # Validate both the old and new manifests. A new installation may have
        # been created after a source-only patch, including on another OS.
        raw = snapshot['stamp']
        actual = json.loads(raw)['files'][ADAPTER]
        if actual not in (source, CURRENT) or (not saved and actual != source):
            raise ValueError('安装目录与源码不对应，请核对 --root。')
        original['stamp'] = convert_stamp(raw, actual, source)
        new['stamp'] = convert_stamp(raw, actual, CURRENT)
    print(f'原版本 {label}。目标目录 {folder}。')
    print(f'运行目录 {runtime}。' if installed else '原目录尚未安装运行文件，本次只更新外层程序。')
    for k in paths:
        if snapshot[k] not in (original[k], new[k]) or (not saved and snapshot[k] != original[k]):
            raise ValueError(f'存在本地改动，未覆盖：{paths[k]}')
    ready = snapshot == new
    features = 'v2026.12.30.7 推理预算切换、预警与重答对比、跨页拍照、共用代码、补拍代码、题型选择、停止本题、512 MiB 预留和一键启动'
    if paper:
        features += '，配齐离线 OCR 后默认增强识别'
    if action != 'rollback' and not paper:
        print('原版仅支持单题，保留系统 OCR，不新增整卷和独立印刷识别组件。')
    elif action != 'rollback':
        print('整卷版请按 PATCH.md 单独检查并补齐印刷 OCR 检测器，主模型无需重下。')
    if action == 'check':
        print('ALREADY_INSTALLED  已有'+features+'。' if ready else 'COMPATIBLE  可升级，未修改程序。')
        return
    if action == 'rollback':
        if not saved:
            raise ValueError('未找到本次补丁备份，未改动文件。')
        desired = original
    else:
        if not saved and not ready:
            records = {k: None if v is None else base64.b64encode(v).decode('ascii')
                       for k, v in original.items() if k not in ('stamp', 'worker')}
            write(backup, json.dumps(dict(runtime=str(runtime), files=records)).encode('utf8'))
        desired = new
    # Only fixed paths are write targets. The deployment manifest is committed last.
    for k, path in paths.items():
        if read(path) != snapshot[k]:
            raise ValueError(f'文件在更新过程中发生变化，停止写入：{path}')
        if snapshot[k] != desired[k]:
            if desired[k] is None:
                if k not in LAUNCHERS and k not in {'portable/'+n for n,h in updates.items() if h is None}:
                    raise ValueError('不能移除必需组件。')
                path.unlink()
            else:
                write(path, desired[k])
        if read(path) != desired[k]:
            raise ValueError(f'写入后校验失败：{path}')
    if action == 'rollback':
        print('ROLLED_BACK  已恢复到应用本补丁前的状态。')
    else:
        if os.name != 'nt':
            mac = folder/'一键启动-Mac.command'
            mac.chmod((mac.stat().st_mode & 0o777) | 0o100)
        print('ALREADY_INSTALLED' if ready else 'INSTALLED', features+'已校验，尚未启动模型。')


def main():
    parser = argparse.ArgumentParser(description='GPU 考试助手离线补丁，保留本机模型与试卷。')
    parser.add_argument('target', type=Path, help='含 install.py 的原包目录')
    parser.add_argument('--root', type=Path, help='仅在原程序使用自定义 --root 时填写')
    group = parser.add_mutually_exclusive_group(required=True)
    for action in ('check', 'install', 'rollback'):
        group.add_argument('--'+action, dest='action', action='store_const', const=action)
    args = parser.parse_args()
    folder = args.target.expanduser().resolve(strict=True)
    home = folder/'.portable'
    runtime = home/'GPUExam' if args.root is None else args.root.expanduser().resolve(strict=True)
    if not (folder/'install.py').is_file() or folder == runtime:
        raise ValueError('请指定外层原包目录，--root 只用于指定实际运行目录。')
    with idle(home/'install.lock'), idle(runtime.parent/('.'+runtime.name+'.gpu.lock')):
        upgrade(folder, runtime, args.action)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as exc:
        sys.exit('未完成。'+str(exc))
