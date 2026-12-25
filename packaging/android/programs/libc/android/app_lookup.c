#include <arpa/inet.h>
#include <netdb.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include "../network/lookup.h"
#include "android_app.h"

#define ANSWER 222
#define ANDROID_EAI_AGAIN 2

static int get(int fd, void *buf, size_t len)
{
	char *p = buf;
	while (len) {
		ssize_t n = read(fd, p, len);
		if (n <= 0) return 0;
		p += n;
		len -= n;
	}
	return 1;
}

static int get32(int fd, uint32_t *v)
{
	if (!get(fd, v, 4)) return 0;
	*v = ntohl(*v);
	return 1;
}

static int read_answer(int fd, struct address *buf, int max)
{
	char code[4], skip[256];
	uint32_t more, field, len;
	int cnt = 0;

	if (!get(fd, code, 4)) return EAI_AGAIN;
	if ((code[0]-'0')*100 + (code[1]-'0')*10 + (code[2]-'0') != ANSWER) {
		/* The reason comes in the byte order of this machine. */
		if (!get32(fd, &len) || !get(fd, &field, 4)) return EAI_AGAIN;
		return field == ANDROID_EAI_AGAIN ? EAI_AGAIN : EAI_NONAME;
	}
	for (;;) {
		union { struct sockaddr sa; struct sockaddr_in in; struct sockaddr_in6 in6; char raw[128]; } a;
		if (!get32(fd, &more)) return EAI_AGAIN;
		if (!more) break;
		for (int i = 0; i < 4; i++) if (!get32(fd, &field)) return EAI_AGAIN;
		if (!get32(fd, &len) || len > sizeof a || !get(fd, &a, len)) return EAI_AGAIN;
		if (cnt < max && (a.sa.sa_family == AF_INET || a.sa.sa_family == AF_INET6)) {
			struct address *to = buf + cnt++;
			memset(to, 0, sizeof *to);
			to->family = a.sa.sa_family;
			if (to->family == AF_INET) {
				memcpy(to->addr, &a.in.sin_addr, 4);
			} else {
				memcpy(to->addr, &a.in6.sin6_addr, 16);
				to->scopeid = a.in6.sin6_scope_id;
			}
		}
		if (!get32(fd, &len)) return EAI_AGAIN;
		for (; len; len -= len < sizeof skip ? len : sizeof skip)
			if (!get(fd, skip, len < sizeof skip ? len : sizeof skip)) return EAI_AGAIN;
	}
	return cnt ? cnt : EAI_NONAME;
}

int __app_lookup(struct address *buf, int max, const char *name, int family)
{
	struct sockaddr_un to = { .sun_family = AF_UNIX, .sun_path = "/dev/socket/dnsproxyd" };
	char ask[512];
	int r, len, fd = socket(AF_UNIX, SOCK_STREAM|SOCK_CLOEXEC, 0);

	if (fd < 0) return -1;
	if (connect(fd, (void *)&to, sizeof to)) {
		close(fd);
		return -1;
	}
	len = snprintf(ask, sizeof ask, "getaddrinfo %s ^ 0 %d %d 0 0", name, family, SOCK_STREAM);
	r = len < (int)sizeof ask && send(fd, ask, len + 1, MSG_NOSIGNAL) == len + 1
		? read_answer(fd, buf, max) : EAI_AGAIN;
	close(fd);
	return r;
}
