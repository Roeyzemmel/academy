"""board_templates.py -- the GitHub board's repository files, rendered for one workspace.

    py board_templates.py ticket-form [--workspace FILE]           print the rendered ticket.yml
    py board_templates.py render --out DIR [--workspace FILE]      write DIR/.github/ (the issue
                                                                   form, the board-sync workflow
                                                                   and the scripts it runs)
    py board_templates.py check --out DIR [--workspace FILE]       exit 1 when DIR/.github differs

The templates are ``academy/templates/github-board/.github/``. Everything is copied as is
except the issue form ``ISSUE_TEMPLATE/ticket.yml``, whose "To (instance)" dropdown holds
the placeholder ``"{{instances}}"``: it becomes the workspace's instance names and
``human``, in the order the Project's Instance field uses (``board_project.py``). A new
instance reaches the form by rerunning ``render`` (``/academy:board-migrate`` does it at
cutover), never by editing the options by hand.

The workflow runs from the repository's own checkout, which has no academy in it, so ``render``
also copies what it runs, ``scripts/{board_sync,board_codec}.py`` and the package
``lib/academy_common/``, to ``.github/academy/`` (#162: a hand-made copy went stale and flagged
every ticket with a newer field). ``check`` names each file of the copy that differs from this
academy's, and ``workspace_bootstrap.py`` warns of it. Offline: nothing is sent anywhere.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))

import academy_common as ac  # noqa: E402

TEMPLATES = os.path.join(os.path.dirname(HERE), "templates", "github-board", ".github")
TICKET_FORM = os.path.join("ISSUE_TEMPLATE", "ticket.yml")
PLACEHOLDER = '["{{instances}}"]'


def instance_options(instances):
    """The dropdown's options: the instance names (sorted, as the Project field) + human."""
    out = sorted(instances or [])
    return out + ([ac.HUMAN] if ac.HUMAN not in out else [])


def render_ticket_form(instances, template=None):
    """The issue form with the instance dropdown filled in (a YAML flow list)."""
    if template is None:
        with open(os.path.join(TEMPLATES, TICKET_FORM), encoding="utf-8") as fh:
            template = fh.read()
    if PLACEHOLDER not in template:
        raise ValueError("the ticket form template has no %s placeholder" % PLACEHOLDER)
    return template.replace(PLACEHOLDER, json.dumps(instance_options(instances)))


def rendered_files(instances):
    """{relative path under .github/ ('/'): text} for every template file."""
    out = {}
    for base, _dirs, files in os.walk(TEMPLATES):
        for name in sorted(files):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, TEMPLATES)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if rel == TICKET_FORM:
                text = render_ticket_form(instances, text)
            out[rel.replace(os.sep, "/")] = text
    return out


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def copied_files():
    """``{path under .github/: text}`` of the code the board-sync workflow runs."""
    out = {"academy/scripts/" + n: _read(os.path.join(HERE, n)) for n in ("board_codec.py", "board_sync.py")}
    lib = os.path.join(os.path.dirname(HERE), "lib", "academy_common")
    for n in sorted(os.listdir(lib)):
        if n.endswith(".py"):
            out["academy/lib/academy_common/" + n] = _read(os.path.join(lib, n))
    return out


def _leftovers(out, files):
    """The ``.py`` files of ``out``'s copy of the library that the academy's has not: those of
    the package, and the one-file library it replaced."""
    lib = os.path.join(out, ".github", "academy", "lib")
    have = ["academy/lib/academy_common.py"] if os.path.isfile(os.path.join(lib, "academy_common.py")) else []
    pkg = os.path.join(lib, "academy_common")
    if os.path.isdir(pkg):
        have += ["academy/lib/academy_common/" + n for n in sorted(os.listdir(pkg)) if n.endswith(".py")]
    return [r for r in have if r not in files]


def _differs(out, rel, text):
    try:
        return _read(os.path.join(out, ".github", *rel.split("/"))) != text
    except (OSError, UnicodeDecodeError):
        return True


def copy_drift(out):
    """The files (under ``.github/``) of the board-sync code in the repository ``out`` that are
    not this academy's."""
    files = copied_files()
    return [r for r, t in files.items() if _differs(out, r, t)] + _leftovers(out, files)


def _instances(workspace_path=None):
    ws = ac.load_workspace(workspace_path)
    return list(ws["instances"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("ticket-form", "render", "check"))
    ap.add_argument("--workspace", help="workspace.json (default: the usual lookup)")
    ap.add_argument("--out", help="the board repository's root (render, check)")
    a = ap.parse_args(argv)
    try:
        instances = _instances(a.workspace)
    except ac.ConfigError as exc:
        sys.stderr.write("board_templates: %s\n" % exc)
        return 2
    if a.command == "ticket-form":
        sys.stdout.write(render_ticket_form(instances))
        return 0
    if not a.out:
        sys.stderr.write("board_templates: %s needs --out DIR\n" % a.command)
        return 2
    files = dict(rendered_files(instances), **copied_files())
    drift = _leftovers(a.out, files)
    for rel in drift:
        if a.command == "render":
            os.remove(os.path.join(a.out, ".github", *rel.split("/")))
            print("removed .github/%s" % rel)
        else:
            print("differs: .github/%s (not in this academy)" % rel)
    for rel, text in sorted(files.items()):
        path = os.path.join(a.out, ".github", *rel.split("/"))
        if a.command == "render":
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            print("wrote .github/%s" % rel)
        else:
            if _differs(a.out, rel, text):
                drift.append(rel)
                print("differs: .github/%s" % rel)
    if a.command == "check":
        print("%d file(s) differ" % len(drift))
        return 1 if drift else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
