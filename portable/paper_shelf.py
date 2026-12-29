"""One atomic JSON checkpoint per paper, plus the last-opened ID."""
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

_UID = re.compile(r'[0-9a-f]{24}')
_BAD = (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError)


def write_json(path, obj):
    data = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile('wb', dir=path.parent, delete=False, prefix='.paper-') as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


class Shelf:
    def __init__(self, pointer, restore):
        self.pointer = pointer
        self.folder = pointer.parent/'papers'
        self.restore = restore
        self.catalog = {}
        self.unreadable = 0
        self.damaged = False

    def path(self, uid):
        if not isinstance(uid, str) or not _UID.fullmatch(uid):
            raise ValueError('找不到这份试卷，请刷新列表。')
        return self.folder/(uid+'.json')

    def _remember(self, doc):
        rows = doc['items']
        self.catalog[doc['uid']] = dict(uid=doc['uid'], title=doc['title'],
            total=len(rows), done=sum(q['status'] in ('done','review') for q in rows),
            selected=sum(q['selected'] for q in rows), updated=doc.get('updated',0))

    def list(self):
        return sorted(self.catalog.values(),key=lambda e:e['updated'],reverse=True)

    def read(self, uid):
        path = self.path(uid)
        if path.is_symlink():
            raise ValueError
        doc = self.restore(json.loads(path.read_bytes()))
        if doc.get('uid') != uid or not isinstance(doc.get('updated'),int):
            raise ValueError
        return doc

    def load(self):
        # Keep summaries in memory only. Never trust filenames supplied by a page.
        for path in self.folder.glob('*.json'):
            if not _UID.fullmatch(path.stem):
                continue
            try:
                self._remember(self.read(path.stem))
            except _BAD:
                self.unreadable += 1
        if self.pointer.exists():
            try:
                p = json.loads(self.pointer.read_bytes())
                if 'items' in p:
                    # Single-paper build. Write the full document before replacing the pointer.
                    doc = self.restore(p)
                    doc['uid'] = secrets.token_hex(12)
                    self.save(doc, True)
                    return doc
                if p['current'] in self.catalog:
                    return self.read(p['current'])
                if p['current'] and not self.path(p['current']).exists():
                    self.unreadable += 1
            except _BAD:
                self.damaged = True
                return None
        return self.read(self.list()[0]['uid']) if self.catalog else None

    def save(self, doc, switch):
        doc['updated'] = time.time_ns() // 1_000_000
        doc['rev'] = secrets.token_hex(12)
        write_json(self.path(doc['uid']), doc)
        self._remember(doc)
        if switch:
            write_json(self.pointer, {'current':doc['uid']})

    def open(self, uid):
        if not isinstance(uid, str) or uid not in self.catalog:
            raise ValueError('试卷不存在，请刷新列表。')
        try:
            doc = self.read(uid)
        except _BAD:
            raise ValueError('这份试卷无法读取，原文件已保留。') from None
        # Rotate revision on every reopen so a stale tab cannot overwrite it.
        self.save(doc,True)
        return doc

    def remove(self, uid):
        if uid:
            if uid not in self.catalog:
                raise ValueError('没有可删除的试卷。')
            self.path(uid).unlink(missing_ok=True)
            self.catalog.pop(uid)
        self.pointer.unlink(missing_ok=True)
        self.damaged = False
        return self.open(self.list()[0]['uid']) if self.catalog else None
