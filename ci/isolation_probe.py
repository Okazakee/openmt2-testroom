#!/usr/bin/env python3
"""Headless isolation probe (E07 P1).

Run *inside* the headless CI container, with the run Xvfb already started.
It proves the isolation boundary is real instead of asserting it:

  interfaces   the network namespace has exactly ``lo``
  dns          a name lookup against the container resolver fails
  udp          a UDP datagram to an external address fails
  tcp_connect  a TCP connection to an external address fails
  listeners    no TCP listening socket, no socket bound below port 1024
  x11_socket   the X socket lives on the private container tmpfs and no
               host X socket / Xauthority is bind-mounted

Exit 0 only when every check passes; exit 1 with the failing reasons on
stderr otherwise.  The summary line written on stdout is what the wrapper
records in the evidence metadata.  Requires no privileges and no network.

    isolation_probe.py [--display :99] [--x11-dir /tmp/.X11-unix]
"""
import argparse
import errno
import os
import socket
import sys

FAILED = []


def fail(what, detail):
    FAILED.append("%s: %s" % (what, detail))
    return "FAIL"


def check_interfaces():
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError as e:
        return fail("interfaces", "cannot list /sys/class/net (%s)" % e)
    if names != ["lo"]:
        return fail("interfaces", "expected only lo, found %s" % names)
    return "lo"


def check_dns():
    try:
        socket.getaddrinfo("example.com", 80, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return "blocked"
    except OSError as e:
        # any resolver failure is a blocked lookup
        return "blocked(%s)" % e.__class__.__name__
    return fail("dns", "example.com resolved inside the isolated container")


def check_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        try:
            s.sendto(b"\x00", ("1.1.1.1", 53))
        except OSError:
            return "blocked"
        return fail("udp", "sent a datagram to 1.1.1.1:53")
    finally:
        s.close()


def check_tcp_connect():
    try:
        s = socket.create_connection(("1.1.1.1", 443), timeout=3)
    except OSError:
        return "blocked"
    else:
        s.close()
        return fail("tcp_connect", "connected to 1.1.1.1:443")


def _proc_sockets():
    """Yield (proto, local_port, state) from /proc/net/{tcp,tcp6,udp,udp6}."""
    for name in ("tcp", "tcp6", "udp", "udp6"):
        path = "/proc/net/" + name
        try:
            with open(path) as fh:
                lines = fh.read().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            f = line.split()
            if len(f) < 4:
                continue
            try:
                port = int(f[1].split(":")[1], 16)
            except (IndexError, ValueError):
                continue
            yield name, port, f[3]


def check_listeners():
    listeners = 0
    privileged = []
    for proto, port, state in _proc_sockets():
        if proto.startswith("tcp") and state == "0A":
            listeners += 1
            if port < 1024:
                privileged.append("%s:%d" % (proto, port))
        # a bound (non-listening) TCP or UDP socket below 1024 is also refused
        if not proto.startswith("tcp") and state == "07" and port < 1024:
            privileged.append("%s:%d" % (proto, port))
    if listeners:
        return fail("listeners", "%d TCP listening socket(s) in the container" % listeners)
    if privileged:
        return fail("listeners", "socket(s) bound below port 1024: %s" % ", ".join(privileged))
    return "0/0"


def _mountinfo():
    with open("/proc/self/mountinfo") as fh:
        for line in fh:
            # id parent major:minor root mountpoint opts [optional...] - fstype source
            pre, _, post = line.partition(" - ")
            f = pre.split()
            if len(f) < 5:
                continue
            yield f[3], f[4], (post.split() or [""])[0]


def check_x11_socket(x11_dir, display):
    tmp_fs = None
    x11_mounts = []
    xauth_mounts = []
    for root, mp, fstype in _mountinfo():
        if mp == "/tmp":
            tmp_fs = fstype
        if mp.rstrip("/") == x11_dir.rstrip("/"):
            x11_mounts.append(mp)
        if "Xauthority" in root or ".X11-unix" in root:
            xauth_mounts.append(root)
    if tmp_fs != "tmpfs":
        return fail("x11_socket", "/tmp is not a private tmpfs (fstype=%s)" % tmp_fs)
    if x11_mounts:
        return fail("x11_socket", "host X socket bind-mounted at %s" % x11_mounts)
    if xauth_mounts:
        return fail("x11_socket", "X authority path mounted from the host: %s" % xauth_mounts)
    num = display.lstrip(":").split(".")[0] if display else ""
    sock = os.path.join(x11_dir, "X" + num) if num.isdigit() else ""
    if sock and not os.path.exists(sock):
        return fail("x11_socket", "display socket %s missing" % sock)
    if os.path.exists(os.path.join(os.path.expanduser("~"), ".Xauthority")):
        return fail("x11_socket", "~/.Xauthority present in the container")
    return "private-tmpfs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--display", default=os.environ.get("DISPLAY", ""))
    ap.add_argument("--x11-dir", default="/tmp/.X11-unix")
    args = ap.parse_args()
    parts = [
        "interfaces=%s" % check_interfaces(),
        "dns=%s" % check_dns(),
        "udp=%s" % check_udp(),
        "tcp_connect=%s" % check_tcp_connect(),
        "listeners=%s" % check_listeners(),
        "x11_socket=%s" % check_x11_socket(args.x11_dir, args.display),
    ]
    if FAILED:
        print("isolation PROBE FAIL: " + " ".join(parts))
        for f in FAILED:
            print("isolation_probe: " + f, file=sys.stderr)
        return 1
    print("isolation " + " ".join(parts) + " verdict=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
