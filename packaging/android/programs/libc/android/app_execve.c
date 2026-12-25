#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <limits.h>
#include <fcntl.h>
#include <link.h>
#include <string.h>
#include <unistd.h>
#include "syscall.h"
#include "android_app.h"

#define HEAD 512
#define LINKER "/system/bin/linker64"

/* Runs between vfork and exec: no malloc, no changes to the parent's memory. */

static int direct(const char *path, char *const argv[], char *const envp[])
{
	return __syscall(SYS_execve, path, argv, envp);
}

static int head_of(const char *path, char *buf, int len, off_t at)
{
	int r, fd = __sys_open(path, O_RDONLY|O_CLOEXEC);
	if (fd < 0) return fd;
	r = __syscall(SYS_pread64, fd, buf, len, __SYSCALL_LL_PRW(at));
	__syscall(SYS_close, fd);
	return r;
}

/* /bin/x and /usr/bin/x that Android does not have: x of the new PATH. */
static const char *known(const char *path, char *const envp[], char *buf)
{
	const char *name = 0, *p, *z;
	size_t l, n;

	if (!strncmp(path, "/bin/", 5)) name = path + 5;
	else if (!strncmp(path, "/usr/bin/", 9)) name = path + 9;
	else if (!strncmp(path, "/usr/local/bin/", 15)) name = path + 15;
	if (!name || !*name || strchr(name, '/')) return path;
	if (!__syscall(SYS_faccessat, AT_FDCWD, path, F_OK)) return path;
	for (p = 0; envp && *envp; envp++)
		if (!strncmp(*envp, "PATH=", 5)) p = *envp + 5;
	l = strlen(name);
	for (; p && *p; p = *z ? z + 1 : z) {
		z = __strchrnul(p, ':');
		n = z - p;
		if (!n || n + l + 2 > PATH_MAX) continue;
		memcpy(buf, p, n);
		buf[n] = '/';
		memcpy(buf + n + 1, name, l + 1);
		if (!__syscall(SYS_faccessat, AT_FDCWD, buf, X_OK)) return buf;
	}
	return path;
}

static int run(const char *path, char *const argv[], char *const envp[], int depth);

static int run_script(const char *path, char *head, char *const argv[], char *const envp[], int depth)
{
	char *interp, *arg = 0, *end = strchr(head, '\n');
	size_t argc = 0;
	int i = 0;

	if (!end || depth > 3) return -ENOEXEC;
	while (end > head && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r')) end--;
	*end = 0;
	for (interp = head + 2; *interp == ' ' || *interp == '\t'; interp++);
	if (!*interp) return -ENOEXEC;
	if ((arg = strpbrk(interp, " \t"))) {
		*arg++ = 0;
		arg += strspn(arg, " \t");
	}
	while (argv && argv[argc]) argc++;
	char *next[argc + 4];
	next[i++] = interp;
	if (arg && *arg) next[i++] = arg;
	next[i++] = (char *)path;
	for (size_t k = 1; k < argc; k++) next[i++] = argv[k];
	next[i] = 0;
	return run(interp, next, envp, depth + 1);
}

/* 'm' for a program of this libc, 'a' for one of Android, 0 for others. */
static int kind(const char *path, const char *head, int len)
{
	const ElfW(Ehdr) *eh = (void *)head;
	ElfW(Phdr) ph;
	char interp[64];

	if (len < (int)sizeof *eh || memcmp(eh->e_ident, ELFMAG, SELFMAG)) return 0;
	for (int i = 0; i < eh->e_phnum; i++) {
		if (head_of(path, (void *)&ph, sizeof ph, eh->e_phoff + i * eh->e_phentsize) != sizeof ph) return 0;
		if (ph.p_type != PT_INTERP) continue;
		int n = head_of(path, interp, sizeof interp - 1, ph.p_offset);
		if (n <= 0) return 0;
		interp[n] = 0;
		if (strstr(interp, "/ld-musl-")) return 'm';
		if (strstr(interp, "/linker64")) return 'a';
		return 0;
	}
	return 0;
}

static int run_elf(int how, const char *path, char *const argv[], char *const envp[])
{
	size_t argc = 0;
	int i = 0;

	while (argv && argv[argc]) argc++;
	char *next[argc + 6];
	if (how == 'm') {
		next[i++] = __app_loader;
		if (argc) {
			next[i++] = "--argv0";
			next[i++] = argv[0];
		}
		next[i++] = "--";
	} else {
		next[i++] = LINKER;
	}
	next[i++] = (char *)path;
	for (size_t k = 1; k < argc; k++) next[i++] = argv[k];
	next[i] = 0;
	return direct(how == 'm' ? __app_loader : LINKER, next, envp);
}

static int run(const char *path, char *const argv[], char *const envp[], int depth)
{
	union { ElfW(Ehdr) align; char text[HEAD]; } head;
	char found[PATH_MAX];
	int r, n, how;

	path = known(__app_path(path), envp, found);
	r = direct(path, argv, envp);
	if (r != -EACCES && r != -ENOENT) return r;
	if (__syscall(SYS_faccessat, AT_FDCWD, path, X_OK)) return r;
	n = head_of(path, head.text, HEAD - 1, 0);
	if (n < 3) return r;
	head.text[n] = 0;
	if (head.text[0] == '#' && head.text[1] == '!')
		return run_script(path, head.text, argv, envp, depth);
	how = kind(path, head.text, n);
	return how ? run_elf(how, path, argv, envp) : r;
}

int __app_execve(const char *path, char *const argv[], char *const envp[])
{
	if (!__app_loader[0] || !path) return direct(path, argv, envp);
	return run(path, argv, envp, 0);
}
