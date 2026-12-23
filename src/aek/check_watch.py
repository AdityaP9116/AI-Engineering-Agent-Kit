"""Note where a test's Python programs load the project's code from.

AEK copies this file, as sitecustomize.py, to a folder that a test's Python programs read first. It runs in the
test's own Python, not in AEK's, so it uses only the standard library and changes nothing the test can rely on.
"""

import atexit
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

    def __init__(self, names, inside):
        self.names, self.inside, self.noted = names, inside, set()

    def check(self, name, places):
        for place in places:
            if not isinstance(place, str) or not os.path.isabs(place):
                continue
            real = _real(place)
            if (name, real) not in self.noted and not any(
                    real.startswith(folder.rstrip(os.sep) + os.sep) for folder in self.inside):
                self.noted.add((name, real))
                _note("outside", name, place)

    def find_spec(self, name, path=None, target=None):
        if name not in self.names:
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
            if name in self.names:
                self.check(name, [getattr(module, "__file__", None)])


def start():
    with open(os.path.join(HERE, "watch.json")) as handle:
        settings = json.load(handle)
    watch = Watch(set(settings["names"]), [_real(folder) for folder in settings["inside"]])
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
