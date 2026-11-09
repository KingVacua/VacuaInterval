"""Linux/POSIX descriptor-relative storage; no implicit Git commits or pushes.
Trusted single-owner root required. Not a sandbox against a hostile same-UID
process renaming directory trees. Symlink traversal is rejected at each open.
"""
from contextlib import contextmanager
import errno
import os
import stat
import subprocess
import uuid

DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
MAX_READ_BYTES = 4194304

class LocalFS:
    def __init__(self, root='.'):
        self.root = os.path.abspath(root)
        if not all(hasattr(os, k) for k in ('O_NOFOLLOW', 'O_DIRECTORY')):
            raise RuntimeError('POSIX no-follow storage support required')

    def _parts(self, path):
        if type(path) is not str or not path or path.startswith('/') or '\\' in path or '\x00' in path:
            raise ValueError('invalid relative path')
        parts = path.split('/')
        if len(parts)>64 or any(p in ('', '.', '..') or len(p.encode())>255 for p in parts):
            raise ValueError('unsafe path components')
        return parts

    def _path(self, path):
        return os.path.join(self.root, *self._parts(path))

    @contextmanager
    def _parent(self, path, create=False):
        parts = self._parts(path)
        fd = os.open('/', DIRECTORY)
        try:
            for name in [p for p in self.root.split('/') if p] + parts[:-1]:
                if create:
                    try:
                        os.mkdir(name, mode=0o700, dir_fd=fd)
                    except FileExistsError:
                        pass
                child = os.open(name, DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd, parts[-1]
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise ValueError('symlink or non-directory path denied') from exc
            raise
        finally:
            os.close(fd)

    def _stat(self, fd, name):
        value = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISLNK(value.st_mode):
            raise ValueError('symlink denied')
        return value

    def exists(self, path):
        try:
            with self._parent(path) as (fd, name):
                self._stat(fd, name)
                return True
        except FileNotFoundError:
            return False

    def read(self, path):
        with self._parent(path) as (fd, name):
            try:
                file_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise ValueError('symlink denied') from exc
                raise
            with os.fdopen(file_fd, 'r', encoding='utf-8') as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                    raise ValueError('nonregular file denied')
                if os.fstat(source.fileno()).st_size > MAX_READ_BYTES:
                    raise ValueError('file exceeds read bound')
                raw = source.read(MAX_READ_BYTES + 1)
                if len(raw.encode('utf-8')) > MAX_READ_BYTES:
                    raise ValueError('file exceeds read bound')
                return raw

    def list_dir(self, path):
        try:
            with self._parent(path) as (fd, name):
                child = os.open(name, DIRECTORY, dir_fd=fd)
                try:
                    return sorted(n for n in os.listdir(child) if not n.startswith('.'))
                finally:
                    os.close(child)
        except FileNotFoundError:
            return []

    def mtime(self, path):
        with self._parent(path) as (fd, name):
            return self._stat(fd, name).st_mtime

    def _write(self, path, content, exclusive):
        if type(content) is not str:
            raise ValueError('text required')
        with self._parent(path, create=True) as (fd, name):
            try:
                old = self._stat(fd, name)
                if not stat.S_ISREG(old.st_mode):
                    raise ValueError('nonregular destination denied')
            except FileNotFoundError:
                pass
            temp = '.tmp-' + uuid.uuid4().hex
            try:
                raw_fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                with os.fdopen(raw_fd, 'w', encoding='utf-8') as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
                if exclusive:
                    os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                else:
                    os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
                os.fsync(fd)
            finally:
                try:
                    os.unlink(temp, dir_fd=fd)
                except FileNotFoundError:
                    pass

    def write_atomic(self, path, content):
        self._write(path, content, False)

    def write_once(self, path, content):
        self._write(path, content, True)

class GitFS(LocalFS):
    def __init__(self, root):
        super().__init__(root)
        if not self.exists('.git'):
            raise ValueError('not a git checkout')

    def git(self, *args):
        result = subprocess.run(['git', *args], cwd=self.root, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        return result.stdout
