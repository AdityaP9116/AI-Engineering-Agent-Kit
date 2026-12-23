"""Note where a test's Python programs load the project's code from.

AEK copies this file, as sitecustomize.py, to a folder that a test's Python programs read first. It runs in the
test's own Python, not in AEK's, so it uses only the standard library and changes nothing the test can rely on.
"""

import atexit
import contextlib
import importlib.machinery
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUFFIXES = importlib.machinery.all_suffixes()
CODE = tuple(importlib.machinery.SOURCE_SUFFIXES + importlib.machinery.EXTENSION_SUFFIXES)


def _real(path):
    return os.path.normcase(os.path.realpath(path))


def _bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _same(path, other):
    """Whether two module files are equal. For an __init__.py, the first folder also needs all code of the other."""
    pairs = [(path, other)]
    if os.path.basename(path).startswith("__init__."):
        here, there = os.path.dirname(path), os.path.dirname(other)
        pairs += [(os.path.join(here, os.path.relpath(folder, there), name), os.path.join(folder, name))
                  for folder, _, names in os.walk(there) for name in names if name.endswith(CODE)]
    return all(_bytes(one) == _bytes(two) is not None for one, two in pairs)


def _note(kind, name="", path=""):
    # Appended at once, so that a program that ends abruptly still leaves its lines.
    with open(os.path.join(HERE, "loaded.jsonl"), "a") as handle:
        handle.write(json.dumps([kind, name, path]) + "\n")


class Watch:
    """A finder that looks at what the other finders answer, and answers the same."""

    def __init__(self, names, new, stand_ins, inside, added, added_names):
        self.names, self.new, self.stand_ins, self.inside, self.noted = names, new, stand_ins, inside, set()
        self.added, self.added_names = added, added_names

    def follows(self, name):
        """Whether the answer for this name matters. Without added_names, every name can lead to an added link."""
        return (name in self.names or name in self.new or self.added_names is None
                or name.rpartition(".")[2] in self.added_names)

    def within(self, place):
        real = _real(place)
        return any(real.startswith(folder.rstrip(os.sep) + os.sep) or real == folder for folder in self.inside)

    def is_added(self, place):
        """Whether a file, or its place in a package, is new since approval, also through an added link."""
        for path in {os.path.normcase(os.path.abspath(place)), _real(place)}:
            while path not in self.added:
                path, before = os.path.dirname(path), path
                if path == before:
                    break
            else:
                return True
        return False

    def hides(self, name, place):
        """Whether the run has different code that would load under this name if the file was not there."""
        parents, _, last = name.rpartition(".")
        folders = [os.path.join(entry or os.curdir, *parents.split(".")) for entry in sys.path if isinstance(entry, str)]
        below = list(getattr(sys.modules.get(parents), "__path__", []))
        folders += below
        others = [os.path.join(folder, last, "__init__") + suffix for folder in folders for suffix in SUFFIXES]
        others += [os.path.join(folder, last) + suffix for folder in folders for suffix in SUFFIXES]
        for finder in list(sys.meta_path):
            if finder is self or finder is importlib.machinery.PathFinder or not hasattr(finder, "find_spec"):
                continue
            with contextlib.suppress(Exception):  # Another tool's finder, asked a question of our own
                others.append(os.fspath(finder.find_spec(name, below or None).origin))
        return any(os.path.isfile(other) and _real(other) != _real(place) and self.within(other)
                   and not _same(place, other) for other in others)

    def check(self, name, places, again=False):
        for place in places:
            if not isinstance(place, str) or not os.path.isabs(place):
                continue
            real = _real(place)
            if (name, real) in self.noted and not again:
                continue
            self.noted.add((name, real))
            if not self.within(place):
                if name in self.names:
                    _note("outside", name, place)
            elif (real in self.stand_ins and "." not in name) or (
                    os.path.isfile(place) and self.is_added(place) and self.hides(name, place)):
                _note("stand-in", name, place)
            elif name in self.new and self.is_added(place) and self.installed(name):
                _note("replaces", name, place)

    def installed(self, name):
        """Whether the same name would load from outside the commit if the commit did not have it."""
        others = [entry for entry in sys.path if not self.within(entry or os.curdir)]
        spec = importlib.machinery.PathFinder.find_spec(name, others)
        return spec is not None and spec.origin is not None

    def find_spec(self, name, path=None, target=None):
        if not self.follows(name):
            return None
        for finder in list(sys.meta_path):
            find = None if finder is self else getattr(finder, "find_spec", None)
            spec = find(name, path, target) if find else None
            if spec is not None:
                self.check(name, [spec.origin] + list(spec.submodule_search_locations or []))
                return spec
        return None

    def finish(self):
        """Look again at the end, because another finder may have answered first."""
        for name, module in list(sys.modules.items()):
            if self.follows(name):
                # Read without asking the module, because a lazy one would load itself now.
                with contextlib.suppress(AttributeError):
                    self.check(name, [object.__getattribute__(module, "__dict__").get("__file__")], again=True)


def start():
    with open(os.path.join(HERE, "watch.json")) as handle:
        settings = json.load(handle)
    added_names = settings["added_names"]
    watch = Watch(set(settings["names"]), set(settings["new"]),
                  {_real(path) for path in settings["stand_ins"]}, [_real(folder) for folder in settings["inside"]],
                  {os.path.normcase(os.path.abspath(path)) for path in settings["added"]},
                  None if added_names is None else set(added_names))
    _note("started")
    sys.meta_path.insert(0, watch)
    atexit.register(watch.finish)


def hand_over():
    """Leave sys.path as it was, and run the sitecustomize this one stands in for."""
    sys.path[:] = [entry for entry in sys.path if _real(entry or os.curdir) != _real(HERE)]
    sys.modules.pop("sitecustomize", None)
    try:
        __import__("sitecustomize")
    except ImportError as error:
        if getattr(error, "name", "sitecustomize") != "sitecustomize":
            raise


if __name__ == "sitecustomize":
    start()
    hand_over()
