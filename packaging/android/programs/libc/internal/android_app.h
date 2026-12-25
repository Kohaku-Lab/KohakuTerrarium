#ifndef ANDROID_APP_H
#define ANDROID_APP_H

#include <features.h>

struct address;

/* The program this loader was started with, and the loader itself; empty
 * when the kernel started the program directly. */
extern hidden char __app_program[4096];
extern hidden char __app_loader[4096];

/* Whether refused system calls are answered; no program takes SIGSYS from then on. */
extern hidden int __app_answers;

/* Remember both and answer refused system calls with ENOSYS. */
hidden void __app_start(const char *program);

/* Started under the name of a link: run the program its neighbour ".<name>"
 * leads to.  Returns when there is none. */
hidden void __app_named(const char *as, char *const argv[], char *const envp[]);

/* The path to open or read in place of /proc/self/exe, else the path itself. */
hidden const char *__app_path(const char *path);

/* execve for programs in the app's own folder. */
hidden int __app_execve(const char *path, char *const argv[], char *const envp[]);

/* Names through the resolver of Android; -1 when there is none to ask. */
hidden int __app_lookup(struct address *buf, int max, const char *name, int family);

#endif
