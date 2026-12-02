"""Earlier versions of a home's statements, from its git history (2026-12-02).

A review pass stores the hash of the statement it read (``statement_hash``), not its
text. Where the text is needed -- the reword diff's base (``author/scripts/
reword_marks.py``), or whether a hash stored before the hash ignored notes, comments,
labels and the environment's name is the current statement's (``core.stale``) -- it is
recovered from the history: every commit that touched the folder on the checked-out
branch (``HEAD``) and on ``origin/main`` when there is one -- not side branches, whose
texts never were the paper's --, newest first, read through one ``git cat-file --batch``
(trees included, so a long history costs one process). Without git, or outside a
repository, there is no history: nothing is recovered and nothing fails. A version **matches** a stored hash when the hash is one of its forms
(``model.statement_hash_forms``).

:func:`recover` finds, for each wanted ``(label, hash)``, the newest version that matches;
:func:`presented` the version in the last commit at or before a pass's run time, or the
end of its day when no run time is known (the text a pass was given on when none matches
exactly: the presented-text fallback). Results are memoised per
process for a home whose refs have not moved.
"""
from __future__ import annotations

import calendar
import datetime
import os
import re
import subprocess

from .model import statement_hash_forms

_MEMO = {}


class GitTexts(object):
    """The versions of ``<subdir>/*<ext>`` in a home's history, read through one ``git
    cat-file --batch``. ``commits()`` is ``[(sha, committer unix time)]``, newest first."""

    def __init__(self, home, subdir="sections", ext=".tex"):
        self.home, self.subdir, self.ext = str(home), subdir.strip("/"), ext
        self.blobs = {}
        self.proc = None
        self._commits = None

    def _git(self, *args):
        try:
            res = subprocess.run(["git", "-C", self.home] + list(args), capture_output=True)
        except OSError:                 # no git on this machine: no history
            return None
        if res.returncode != 0:
            return None
        return res.stdout.decode("utf-8", "replace")

    def revs(self):
        """What is searched: ``HEAD`` and ``origin/main`` when it exists."""
        revs = ["HEAD"]
        if self._git("rev-parse", "--verify", "-q", "refs/remotes/origin/main") is not None:
            revs.append("refs/remotes/origin/main")
        return revs

    def commits(self):
        if self._commits is None:
            # --full-history: without it, git drops the commits of a merged branch whose
            # merge left the folder as it was (the paper: 63 of 508 commits listed)
            out = self._git("log", "--full-history", "--format=%H %ct", *self.revs(), "--",
                            self.subdir) or ""
            rows = []
            for ln in out.splitlines():
                parts = ln.split()
                if len(parts) == 2 and parts[1].isdigit():
                    rows.append((parts[0], int(parts[1])))
            self._commits = rows
        return self._commits

    def _object(self, spec):
        """``(type, sha, bytes)`` of ``spec`` (an object name), or None when missing."""
        if self.proc is None:
            try:
                self.proc = subprocess.Popen(["git", "-C", self.home, "cat-file", "--batch"],
                                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            except OSError:             # no git on this machine: no history
                return None
        try:
            self.proc.stdin.write((spec + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError:                 # the process died (not a repository)
            return None
        head = self.proc.stdout.readline().decode("utf-8", "replace").split()
        if len(head) != 3:
            return None                     # "<spec> missing"
        data = self.proc.stdout.read(int(head[2]))
        self.proc.stdout.read(1)
        return head[1], head[0], data

    def tree(self, commit):
        """``(tree sha, [(path, blob sha)])`` of the folder's ``*<ext>`` files at
        ``commit``, by name; ``(None, [])`` when the folder is not there."""
        obj = self._object("%s:./%s" % (commit, self.subdir))     # from the home
        if obj is None or obj[0] != "tree":
            return None, []
        _typ, tsha, data = obj
        rows, i = [], 0
        while i < len(data):
            sp = data.index(b" ", i)
            nul = data.index(b"\0", sp)
            mode, name = data[i:sp], data[sp + 1:nul].decode("utf-8", "replace")
            sha = data[nul + 1:nul + 21].hex()
            i = nul + 21
            if not mode.startswith(b"4") and name.endswith(self.ext):
                rows.append(("%s/%s" % (self.subdir, name), sha))
        return tsha, sorted(rows)

    def blob(self, sha):
        if sha not in self.blobs:
            obj = self._object(sha)
            self.blobs[sha] = obj[2].decode("utf-8", "replace") if obj else ""
        return self.blobs[sha]

    def close(self):
        if self.proc is not None:
            for pipe in (self.proc.stdin, self.proc.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            self.proc.wait()
            self.proc = None


def _refs_key(home):
    """What the memo is keyed on: the home and the tips of all its refs (None without
    git: nothing is memoised)."""
    try:
        res = subprocess.run(["git", "-C", str(home), "show-ref", "--head"],
                             capture_output=True)
    except OSError:
        return None
    return (os.path.realpath(str(home)), res.stdout)


RE_LABEL = re.compile(r"\\label\{([^{}]*)\}")


def _labels(git, sha, memo):
    """The labels a blob carries (read once per blob)."""
    key = ("labels", sha)
    if key not in memo:
        memo[key] = set(RE_LABEL.findall(git.blob(sha)))
    return memo[key]


def _env_in(git, tree, label, extract, memo):
    """``(path, env text)`` of ``label`` in ``tree`` (the first file carrying its label,
    as the engine reads the sections), or None."""
    for path, sha in tree:
        if label in _labels(git, sha, memo):
            key = ("env", label, sha)
            if key not in memo:
                memo[key] = extract(label, git.blob(sha))
            env = memo[key]
            return (path, env) if env else None
    return None


def recover(home, wanted, extract, subdir="sections", ext=".tex"):
    """``{label: {stored hash: {"text", "commit", "file", "time"}}}``: for each
    ``wanted`` label (label -> set of stored hashes) and hash, the newest version of the
    label's environment (``extract(label, file text)``) in the history whose forms
    (``model.statement_hash_forms``) hold the hash. Hashes never matched are absent."""
    wanted = {lab: {h for h in hs if h} for lab, hs in (wanted or {}).items()}
    wanted = {lab: hs for lab, hs in wanted.items() if hs}
    if not wanted:
        return {}
    rk = _refs_key(home)
    key = (rk, "recover", subdir, ext, tuple(sorted((k, tuple(sorted(v)))
                                                     for k, v in wanted.items())))
    if rk is not None and key in _MEMO:
        return _MEMO[key]
    found = {}
    pending = {lab: set(hs) for lab, hs in wanted.items()}
    git = GitTexts(home, subdir, ext)
    seen, memo, forms = set(), {}, {}
    try:
        for commit, ctime in git.commits():
            if not pending:
                break
            tsha, tree = git.tree(commit)
            if tsha is None or tsha in seen:
                continue
            seen.add(tsha)
            for label in list(pending):
                hit = _env_in(git, tree, label, extract, memo)
                if hit is None:
                    continue
                path, env = hit
                if env not in forms:
                    forms[env] = set(statement_hash_forms(env))
                for h in list(pending[label] & forms[env]):
                    found.setdefault(label, {})[h] = {"text": env, "commit": commit,
                                                      "file": path, "time": ctime}
                    pending[label].discard(h)
                if not pending[label]:
                    del pending[label]
    finally:
        git.close()
    if rk is not None:
        _MEMO[key] = found
    return found


RE_RUN_TIME = re.compile(r"^(\d{8})-?(\d{6})$")


def day_end(date):
    """The unix time just after ``date``: a run time (``YYYYMMDDHHMMSS``, a run id's
    stamp, read as UTC) or, for a day (``YYYY-MM-DD``), the end of that UTC day; or None."""
    m = RE_RUN_TIME.match(str(date or "").strip())
    if m:
        try:
            t = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
        except ValueError:
            return None
        return calendar.timegm(t.timetuple()) + 1
    try:
        d = datetime.datetime.strptime(str(date)[:10], "%Y-%m-%d")
    except ValueError:
        return None
    return calendar.timegm((d + datetime.timedelta(days=1)).timetuple())


def presented(home, label, date, extract, subdir="sections", ext=".tex"):
    """``{"text", "commit", "file", "time"}``: the label's environment in the last commit
    (by committer time, on the searched branches: :meth:`GitTexts.revs`) at or before
    ``date`` (:func:`day_end`: a run time, else the end of a UTC day) that holds the
    label, or None. The text a review pass dated ``date`` was presented with, when no
    version hashes exactly as it recorded."""
    until = day_end(date)
    if until is None:
        return None
    rk = _refs_key(home)
    key = (rk, "presented", subdir, ext, label, until)
    if rk is not None and key in _MEMO:
        return _MEMO[key]
    git = GitTexts(home, subdir, ext)
    out, memo = None, {}
    try:
        for commit, ctime in sorted(git.commits(), key=lambda c: -c[1]):
            if ctime >= until:
                continue
            _tsha, tree = git.tree(commit)
            hit = _env_in(git, tree, label, extract, memo)
            if hit is not None:
                out = {"text": hit[1], "commit": commit, "file": hit[0], "time": ctime}
                break
    finally:
        git.close()
    if rk is not None:
        _MEMO[key] = out
    return out


def clear():
    _MEMO.clear()
