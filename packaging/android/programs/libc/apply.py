"""Put the calls of ``android_app.h`` into musl's own files: ``apply.py <tree> <arch>``."""

import re
import sys
from pathlib import Path

SYSCALL_H = '#include "syscall.h"\n'
APP_H = '#include "android_app.h"\n'
OWN_LINK = """\
	if (path && __app_path(path) != path) {
		size_t n = strlen(__app_program);
		if (n > bufsize) n = bufsize;
		memcpy(buf, __app_program, n);
		return n;
	}
"""
# file, the text of musl, what stands there instead
CHANGES = [
    ("src/process/execve.c", SYSCALL_H, SYSCALL_H + APP_H),
    (
        "src/process/execve.c",
        "return syscall(SYS_execve, path, argv, envp);",
        "return __syscall_ret(__app_execve(path, argv, envp));",
    ),
    # bash, for one, puts a handler of its own on every signal that ends a program.
    ("src/signal/sigaction.c", SYSCALL_H, SYSCALL_H + APP_H),
    (
        "src/signal/sigaction.c",
        "	int r = __libc_sigaction(sig, sa, old);\n	if (sig == SIGABRT) {",
        "	if (sig == SIGSYS && __app_answers) sa = 0;\n"
        "	int r = __libc_sigaction(sig, sa, old);\n	if (sig == SIGABRT) {",
    ),
    ("src/fcntl/open.c", SYSCALL_H, SYSCALL_H + APP_H),
    (
        "src/fcntl/open.c",
        "	int fd = __sys_open_cp(",
        "	filename = __app_path(filename);\n	int fd = __sys_open_cp(",
    ),
    ("src/fcntl/openat.c", SYSCALL_H, SYSCALL_H + APP_H),
    (
        "src/fcntl/openat.c",
        "	return syscall_cp(",
        "	filename = __app_path(filename);\n	return syscall_cp(",
    ),
    *(
        change
        for name in ("readlink", "readlinkat")
        for change in (
            (
                f"src/unistd/{name}.c",
                "#include <unistd.h>\n",
                "#include <string.h>\n#include <unistd.h>\n",
            ),
            (f"src/unistd/{name}.c", SYSCALL_H, SYSCALL_H + APP_H),
            (
                f"src/unistd/{name}.c",
                "	char dummy[1];\n",
                "	char dummy[1];\n" + OWN_LINK,
            ),
        )
    ),
    # __app_execve works on the stack of the child.
    (
        "src/process/posix_spawn.c",
        "	char stack[1024+PATH_MAX];",
        "	size_t argc = 0;\n"
        "	while (argv && argv[argc]) argc++;\n"
        "	char stack[4096+6*PATH_MAX+5*(argc+8)*sizeof(char *)];",
    ),
    ("ldso/dynlink.c", '#include "dynlink.h"\n', '#include "dynlink.h"\n' + APP_H),
    (
        "ldso/dynlink.c",
        "		char *ldname = argv[0];\n",
        "		char *ldname = argv[0];\n"
        "		if (aux[0] & (1UL<<AT_EXECFN))\n"
        "			__app_named((char *)aux[AT_EXECFN], argv, envp);\n",
    ),
    (
        "ldso/dynlink.c",
        "		app.name = argv[0];\n		aux[AT_ENTRY]",
        "		app.name = argv[0];\n		__app_start(argv[0]);\n		aux[AT_ENTRY]",
    ),
    (
        "src/network/lookup_name.c",
        '#include "lookup.h"\n',
        '#include "lookup.h"\n' + APP_H,
    ),
    (
        "src/network/lookup_name.c",
        "		if (!cnt) cnt = name_from_dns_search(",
        "		if (!cnt) {\n"
        "			cnt = __app_lookup(buf, MAXADDRS, name, family);\n"
        "			if (cnt == -1) cnt = 0;\n"
        "		}\n"
        "		if (!cnt) cnt = name_from_dns_search(",
    ),
]


def change(tree: Path) -> None:
    """Make every change; a text that is not there once stops the build."""
    for name, old, new in CHANGES:
        path = tree / name
        text = path.read_text()
        if text.count(old) != 1:
            sys.exit(f"{name}: found {text.count(old)} times: {old!r}")
        path.write_text(text.replace(old, new))


def drop_old_calls(tree: Path) -> None:
    """Take away the system calls that only x86_64 has; Android refuses them, and musl
    then uses those that every architecture has."""

    def calls(arch: str) -> set[str]:
        listed = (tree / f"arch/{arch}/bits/syscall.h.in").read_text()
        return set(re.findall(r"#define __NR_(\w+)", listed))

    old = calls("x86_64") - calls("aarch64") - {"arch_prctl"}
    path = tree / "arch/x86_64/bits/syscall.h.in"
    lines = path.read_text().splitlines(keepends=True)
    named = [re.match(r"#define __NR_(\w+)", line) for line in lines]
    kept = [line for line, at in zip(lines, named) if not (at and at[1] in old)]
    path.write_text("".join(kept))


if __name__ == "__main__":
    change(Path(sys.argv[1]))
    if sys.argv[2] == "x86_64":
        drop_old_calls(Path(sys.argv[1]))
