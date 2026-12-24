/* Stops a thread at one step of SQLite until the file $HELD_GO exists; $HELD_AT
 * says that it stands there. The step is the cutting of a -shm file, or with
 * $HELD_WRITE the first write to the file whose name ends in that. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

static void stand(int fd, const char *end) {
  char link[64], name[4096];
  const char *at = getenv("HELD_AT"), *go = getenv("HELD_GO");
  ssize_t size;
  if (!end || !access(go, F_OK) || !access(at, F_OK)) return;
  snprintf(link, sizeof link, "/proc/self/fd/%d", fd);
  size = readlink(link, name, sizeof name - 1);
  if (size < (ssize_t)strlen(end)) return;
  name[size] = 0;
  if (strcmp(name + size - strlen(end), end)) return;
  close(open(at, O_CREAT | O_WRONLY, 0600));
  for (int i = 0; i < 6000 && access(go, F_OK); i++) usleep(10000);
}

static int cut(int fd, int result) {
  stand(fd, getenv("HELD_WRITE") ? NULL : "-shm");
  return result;
}

#define REAL(name) ((__typeof__(&name))dlsym(RTLD_NEXT, #name))
int ftruncate(int fd, off_t n) { return cut(fd, REAL(ftruncate)(fd, n)); }
int ftruncate64(int fd, off64_t n) { return cut(fd, REAL(ftruncate64)(fd, n)); }
ssize_t pwrite(int fd, const void *b, size_t n, off_t o) {
  stand(fd, getenv("HELD_WRITE"));
  return REAL(pwrite)(fd, b, n, o);
}
ssize_t pwrite64(int fd, const void *b, size_t n, off64_t o) {
  stand(fd, getenv("HELD_WRITE"));
  return REAL(pwrite64)(fd, b, n, o);
}
