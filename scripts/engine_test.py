"""The identity engine on a server that isn't like this computer: many more cores, the limit on memory that Odoo hands down, and nobody to talk to. Needs no Odoo
and no database, only the engine's own packages (IDENTITY_LIB, /opt/identity) and a C compiler:

    python3 scripts/engine_test.py

The website's server has so many cores that the engine died there before it said a word: some libraries start a thread for each one, and every thread reserves
memory. So this computer pretends to have more than it has. It also writes down who tries to reach the network: ONNX Runtime wants to tell Microsoft what it
runs on, nine seconds after it started, unless it's told not to. It says "All good" at the end.
"""
import base64
import json
import os
import resource
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addons", "ittify_kol", "identity", "engine.py")
PYTHON = os.environ.get("IDENTITY_PYTHON") or ("/usr/bin/python3.12" if os.path.exists("/usr/bin/python3.12") else sys.executable)
LIB = os.environ.get("IDENTITY_LIB", "/opt/identity")
PRETEND = r"""
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <errno.h>
#include <netdb.h>
#include <pthread.h>
#include <sched.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
static int cores(void) { const char *n = getenv("CORES"); return n ? atoi(n) : 1; }
static void fill(size_t size, cpu_set_t *set) { memset(set, 0, size); for (int i = 0; i < cores() && i < (int)size * 8; i++) CPU_SET_S(i, size, set); }
static void note(const char *what) { if (write(2, what, strlen(what)) < 0) return; }
long sysconf(int name) {
    static long (*real)(int);
    if (!real) real = dlsym(RTLD_NEXT, "sysconf");
    return name == _SC_NPROCESSORS_CONF || name == _SC_NPROCESSORS_ONLN ? cores() : real(name);
}
int get_nprocs(void) { return cores(); }
int get_nprocs_conf(void) { return cores(); }
int sched_getaffinity(pid_t pid, size_t size, cpu_set_t *set) { fill(size, set); return 0; }
int pthread_getaffinity_np(pthread_t thread, size_t size, cpu_set_t *set) { fill(size, set); return 0; }
int sched_setaffinity(pid_t pid, size_t size, const cpu_set_t *set) { return 0; }
int pthread_setaffinity_np(pthread_t thread, size_t size, const cpu_set_t *set) { return 0; }
int connect(int s, const struct sockaddr *to, socklen_t size) {
    static int (*real)(int, const struct sockaddr *, socklen_t);
    if (!real) real = dlsym(RTLD_NEXT, "connect");
    if (to->sa_family == AF_INET && ntohl(((const struct sockaddr_in *)to)->sin_addr.s_addr) == 0xC0000201) return real(s, to, size);  /* it asks itself whether there's a way out */
    note("\nNETWORK connect\n");
    errno = ENETUNREACH;
    return -1;
}
int getaddrinfo(const char *name, const char *port, const struct addrinfo *how, struct addrinfo **out) { note("\nNETWORK "); note(name ? name : "?"); note("\n"); return EAI_FAIL; }
"""
bad = []


def check(what, good, more=""):
    print(("  ok  " if good else "  BAD ") + what + ("" if good else f"  {more}"), flush=True)
    if not good:
        bad.append(what)


def picture(wide, high):
    """A grey picture with nothing on it."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\0" + b"\xc8" * 3 * wide) * high
    raw = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
    return base64.b64encode(raw).decode()


def ask(cores, limit, stay, shim, *questions):
    """Start it as Odoo does, on a server with that many cores: what it answered, how it ended, and what it said on the side."""
    with subprocess.Popen([PYTHON, "-X", "faulthandler", "-I", ENGINE, "--lib", LIB], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd="/",
                          env={"PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "LD_PRELOAD": shim, "CORES": str(cores)},
                          preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (limit, resource.getrlimit(resource.RLIMIT_AS)[1]))) as process:
        try:
            process.stdin.write("".join(json.dumps(q) + "\n" for q in questions).encode())
            process.stdin.flush()
            time.sleep(stay)
        except BrokenPipeError:
            pass
        out, aside = process.communicate(timeout=170)
    return [json.loads(line) for line in out.decode().splitlines()], process.returncode, aside.decode(errors="replace")


compiler = shutil.which("cc") or shutil.which("gcc")
if not compiler or not os.path.isdir(LIB):
    sys.exit(f"Not run: {'no C compiler' if not compiler else f'{LIB} is missing'} on this computer.")
with tempfile.TemporaryDirectory() as folder:
    source, shim = os.path.join(folder, "pretend.c"), os.path.join(folder, "pretend.so")
    with open(source, "w", encoding="utf-8") as out:
        out.write(PRETEND)
    subprocess.run([compiler, "-shared", "-fPIC", "-w", "-o", shim, source, "-ldl", "-lpthread"], check=True)
    empty = picture(640, 480)
    for cores, limit, whose, stay in ((1, 3, "background work", 14), (24, 3, "background work", 0), (64, 3, "background work", 0), (64, 1, "the pages", 0), (192, 3, "background work", 0)):
        said, code, aside = ask(cores, limit * 1024 ** 3, stay, shim, {"do": "hello"}, {"do": "front", "images": [empty], "today": "2026-12-26"}, {"do": "live", "images": [empty] * 2, "steps": ["straight", "up"]})
        print(f"{cores} cores, started by {whose} ({limit} GB)")
        check("it starts, and every model works", code == 0 and [a.get("ok") for a in said] == [True] * 3, (code, str(said)[:300], aside[:500]))
        found = [a.get("found", {}) for a in said]
        check("nothing on an empty picture is taken for a card or a face", len(found) == 3 and found[1].get("number") == "" and found[2].get("say") == ["face_none"], str(found)[:400])
        check("it has no way out", bool(said) and said[0].get("alone"))
        if stay:
            check(f"and nothing in it looks for one in {stay} seconds", "NETWORK" not in aside, [line for line in aside.splitlines() if "NETWORK" in line][:3])
print("\nAll good." if not bad else f"\n{len(bad)} wrong: {', '.join(bad)}")
sys.exit(bool(bad))
