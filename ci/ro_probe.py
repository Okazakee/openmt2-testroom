#!/usr/bin/env python3
"""Read-only / writable-leaf proof for the headless container.

Run inside the container before any test.  Every ``--ro label=path`` target
must refuse a write with EROFS (read-only filesystem); every ``--rw
label=path`` directory must accept a create/write/unlink of a scratch file.
A target that is missing, writable when it must be read-only, or unwritable
when it must be writable fails the run (exit 1) - the wrapper turns that into
exit 2 before the tests start.

    ro_probe.py --ro workspace=/workspace/openmt2 --ro build=/workspace/openmt2/builds/client/openmt2 \
                --rw run_dir=... --rw tmp=/tmp
"""
import argparse
import errno
import os
import sys

READ_ONLY = 0
READ_WRITE = 1


def probe_ro(label, path):
    if os.path.isdir(path):
        target = os.path.join(path, ".testroom-ro-probe-%d" % os.getpid())
    elif os.path.lexists(path):
        target = path
        # appending to an existing file: O_WRONLY|O_APPEND opens without
        # truncating, and on a read-only mount the open itself fails EROFS
    else:
        return "missing", "%s: %s does not exist" % (label, path)
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    except OSError as e:
        if e.errno == errno.EROFS:
            return "EROFS", None
        return "errno=%s" % errno.errorcode.get(e.errno, e.errno), \
            "%s: %s gave %s, expected EROFS" % (label, target, errno.errorcode.get(e.errno, e.errno))
    os.close(fd)
    # a write succeeded: try to remove the scratch file we may have created
    if os.path.isdir(path):
        try:
            os.unlink(target)
        except OSError:
            pass
    return "WRITABLE", "%s: %s accepted a write (must be read-only)" % (label, target)


def probe_rw(label, path):
    if not os.path.isdir(path):
        return "missing", "%s: %s is not a directory" % (label, path)
    target = os.path.join(path, ".testroom-rw-probe-%d" % os.getpid())
    try:
        with open(target, "wb") as fh:
            fh.write(b"testroom-rw-probe\n")
        with open(target, "rb") as fh:
            if fh.read() != b"testroom-rw-probe\n":
                return "bad-read", "%s: %s readback mismatch" % (label, target)
        os.unlink(target)
    except OSError as e:
        return "errno=%s" % errno.errorcode.get(e.errno, e.errno), \
            "%s: %s is not writable (%s)" % (label, path, e)
    return "ok", None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ro", action="append", default=[], metavar="LABEL=PATH")
    ap.add_argument("--rw", action="append", default=[], metavar="LABEL=PATH")
    args = ap.parse_args()
    ro_parts, rw_parts, errors = [], [], []
    for spec in args.ro:
        label, _, path = spec.partition("=")
        state, err = probe_ro(label, path)
        ro_parts.append("%s=%s" % (label, state))
        if err:
            errors.append(err)
    for spec in args.rw:
        label, _, path = spec.partition("=")
        state, err = probe_rw(label, path)
        rw_parts.append("%s=%s" % (label, state))
        if err:
            errors.append(err)
    line = "ro_probe " + " ".join(ro_parts) + " rw_probe " + " ".join(rw_parts)
    if errors:
        print(line + " verdict=FAIL")
        for e in errors:
            print("ro_probe: " + e, file=sys.stderr)
        return 1
    print(line + " verdict=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
