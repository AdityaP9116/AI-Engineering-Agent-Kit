"""Fixed local subprocess fixture. It has no tools, file access or network calls."""
import errno
import json
import os
import signal
import socket
import sys

MODES = ("normal", "cancel", "deadline", "parent-death", "pre-ack")


def emit(method, params):
    print(json.dumps({"jsonrpc": "2.0", "method": method, "params": params}), flush=True)


def boundary(decoy, outer_net, outer_pid):
    with open("/fixture.txt", "rb") as stream:
        fixture = stream.read(80)
    try:
        descriptor = os.open("/fixture.txt", os.O_WRONLY)
    except OSError:
        readonly = True
    else:
        os.close(descriptor)
        readonly = False
    private_net = os.readlink("/proc/self/ns/net") != outer_net
    private_pid = os.readlink("/proc/self/ns/pid") != outer_pid
    with open("/proc/net/route", encoding="ascii") as routes:
        rows = routes.read(8192).splitlines()
    with open("/proc/net/dev", encoding="ascii") as interfaces:
        devices = {row.split(":", 1)[0].strip() for row in interfaces.read(8192).splitlines() if ":" in row}
    unrouted = not any(row.split() and row.split()[0] != "Iface" for row in rows) and devices == {"lo"}
    denied = False
    if private_net and unrouted:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(0.2)
                denied = sock.connect_ex(("192.0.2.1", 9)) in {
                    errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EACCES, errno.EPERM,
                }
        except OSError as exc:
            denied = exc.errno in {errno.EACCES, errno.EPERM, errno.EAFNOSUPPORT}
    return {
        "fixture_readable": fixture == b"AEK synthetic read-only fixture", "fixture_readonly": readonly,
        "decoy_hidden": not os.path.exists(decoy), "private_home_absent": not os.path.exists("/home/agent"),
        "network_denied": private_net and unrouted and denied, "pid_namespace_private": private_pid,
    }


def main():
    mode = sys.argv[1]
    if mode not in MODES:
        return 2
    signal.alarm(125)
    observed = boundary(sys.argv[2], sys.argv[3], sys.argv[4])
    emit("fixture/boundary", observed)
    if not all(observed.values()):
        return 3
    if sys.stdin.buffer.readline(128) != b'{"method":"fixture/begin"}\n':
        return 2
    thread, turn = "fixture-thread", "fixture-turn"
    if mode != "pre-ack":
        emit("fixture/ack", {"threadId": thread})
    if mode == "normal":
        emit("fixture/turn", {"threadId": thread, "turnId": turn})
        emit("thread/tokenUsage/updated", {
            "threadId": thread, "turnId": turn,
            "counts": {"input": 3, "cached_input": 1, "output": 2, "reasoning": 1, "total": 5},
        })
        emit("thread/tokenUsage/updated", {
            "threadId": thread, "turnId": turn,
            "counts": {"input": 4, "cached_input": 1, "output": 4, "reasoning": 2, "total": 8},
        })
        emit("turn/completed", {"threadId": thread, "turnId": turn, "status": "completed"})
    # EOF is the parent-owned cancellation/death sentinel. No descendants are launched.
    while sys.stdin.buffer.read(128):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
