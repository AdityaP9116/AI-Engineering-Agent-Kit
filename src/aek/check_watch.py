"""Note where a test's Python programs load the project's code from.

AEK copies this file, as sitecustomize.py, to a folder that a test's Python programs read first. It runs in the
test's own Python, not in AEK's, so it uses only the standard library and changes nothing the test can rely on.
"""

import atexit
import importlib.machinery
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _real(path):
    return os.path.normcase(os.path.realpath(path))


def _note(kind, name="", path=""):
    # Appended at once, so that a program that ends abruptly still leaves its lines.
    with open(os.path.join(HERE, "loaded.jsonl"), "a") as handle:
        handle.write(json.dumps([kind, name, path]) + "\n")


class Watch:
    """A finder that looks at what the other finders answer, and answers the same."""

    def __init__(self, names, new, stand_ins, inside):
        self.names, self.new, self.stand_ins, self.inside, self.noted = names, new, stand_ins, inside, set()

    def within(self, place):
        real = _real(place)
        return any(real.startswith(folder.rstrip(os.sep) + os.sep) or real == folder for folder in self.inside)

    def check(self, name, places):
        for place in places:
            if not isinstance(place, str) or not os.path.isabs(place):
                continue
            real = _real(place)
            if (name, real) in self.noted:
                continue
            self.noted.add((name, real))
            if not self.within(place):
                if name in self.names:
                    _note("outside", name, place)
            elif real in self.stand_ins:
                _note("stand-in", name, place)
            elif name in self.new and self.installed(name):
                _note("replaces", name, place)

    def installed(self, name):
        """Whether the same name would load from outside the commit if the commit did not have it."""
        others = [entry for entry in sys.path if not self.within(entry or os.curdir)]
        spec = importlib.machinery.PathFinder.find_spec(name, others)
        return spec is not None and spec.origin is not None

    def find_spec(self, name, path=None, target=None):
        if name not in self.names and name not in self.new:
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
            if name in self.names or name in self.new:
                self.check(name, [getattr(module, "__file__", None)])


def start():
    with open(os.path.join(HERE, "watch.json")) as handle:
        settings = json.load(handle)
    watch = Watch(set(settings["names"]), set(settings["new"]),
                  {_real(path) for path in settings["stand_ins"]}, [_real(folder) for folder in settings["inside"]])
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
