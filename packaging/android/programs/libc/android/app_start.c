#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ucontext.h>
#include <unistd.h>
#include "syscall.h"
#include "android_app.h"

char __app_program[4096];
char __app_loader[4096];
int __app_answers;

/* The filter of Android traps a system call it does not know. */
static void refused(int sig, siginfo_t *info, void *context)
{
	ucontext_t *uc = context;
#if defined(__aarch64__)
	uc->uc_mcontext.regs[0] = -ENOSYS;
#elif defined(__x86_64__)
	uc->uc_mcontext.gregs[REG_RAX] = -ENOSYS;
#endif
}

static void answer_refused(void)
{
	struct sigaction sa = { .sa_sigaction = refused, .sa_flags = SA_SIGINFO|SA_NODEFER|SA_ONSTACK|SA_RESTART };
	__app_answers = !sigaction(SIGSYS, &sa, 0);
}

static void read_link(const char *path, char *to, size_t size)
{
	int r = __syscall(SYS_readlinkat, AT_FDCWD, path, to, size - 1);
	to[r > 0 ? r : 0] = 0;
}

void __app_named(const char *as, char *const argv[], char *const envp[])
{
	const char *name = strrchr(as, '/');
	size_t dir = name ? ++name - as : 0;
	char link[PATH_MAX], program[PATH_MAX];
	int r;

	if (!name) name = as;
	if (dir + strlen(name) + 2 > sizeof link) return;
	memcpy(link, as, dir);
	link[dir] = '.';
	strcpy(link + dir + 1, name);
	read_link(link, program, sizeof program);
	if (!program[0]) return;
	read_link("/proc/self/exe", __app_loader, sizeof __app_loader);
	r = __app_execve(program, argv, envp);
	dprintf(2, "%s: cannot run %s: %s\n", name, program, strerror(-r));
	_exit(r == -ENOENT ? 127 : 126);
}

void __app_start(const char *program)
{
	size_t n = 0, l = strlen(program);
	int r;

	answer_refused();
	read_link("/proc/self/exe", __app_loader, sizeof __app_loader);
	if (*program != '/') {
		r = __syscall(SYS_getcwd, __app_program, sizeof __app_program - 1);
		if (r <= 0) return;
		n = strlen(__app_program);
		__app_program[n++] = '/';
	}
	if (n + l >= sizeof __app_program) {
		__app_program[0] = 0;
		return;
	}
	memcpy(__app_program + n, program, l + 1);
}

/* A program linked with this libc has no loader of its own to look at. */
__attribute__((constructor)) static void start_static(void)
{
	const char *loader = getenv("KT_APP_LOADER");

	if (__app_loader[0]) return;
	answer_refused();
	if (loader && strlen(loader) < sizeof __app_loader) strcpy(__app_loader, loader);
}

const char *__app_path(const char *path)
{
	if (__app_program[0] && path && !strcmp(path, "/proc/self/exe"))
		return __app_program;
	return path;
}
