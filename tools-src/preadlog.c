/* pread/pwrite 偏移记录器（LD_PRELOAD 注入 QEMU，证明读卡区间）。
 * 直接走 syscall（SYS_pread64/SYS_pwrite64），无 dlsym 递归风险。
 * 日志行：pread64 fd=N n=ZU off=LLD ret=LD；PREAD_LOG 指定输出文件。 */
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <unistd.h>
#include <stdio.h>
#include <fcntl.h>
#include <stdlib.h>

static __thread int in_hook = 0;
static int log_fd = -1;

static void log_line(const char *op, int fd, size_t n, long long off, long r) {
    if (in_hook)
        return;
    in_hook = 1;
    if (log_fd < 0) {
        const char *path = getenv("PREAD_LOG");
        log_fd = path ? open(path, O_WRONLY | O_CREAT | O_APPEND, 0644) : 2;
    }
    char line[160];
    int len = snprintf(line, sizeof(line), "%s fd=%d n=%zu off=%lld ret=%ld\n",
                       op, fd, n, off, r);
    if (len > 0 && log_fd >= 0)
        write(log_fd, line, len);
    in_hook = 0;
}

ssize_t pread64(int fd, void *buf, size_t n, off_t off) {
    long r = syscall(SYS_pread64, fd, buf, n, off);
    log_line("pread64", fd, n, (long long)off, r);
    return r;
}

ssize_t pread(int fd, void *buf, size_t n, off_t off) __attribute__((alias("pread64")));

ssize_t pwrite64(int fd, const void *buf, size_t n, off_t off) {
    long r = syscall(SYS_pwrite64, fd, buf, n, off);
    log_line("pwrite64", fd, n, (long long)off, r);
    return r;
}

ssize_t pwrite(int fd, const void *buf, size_t n, off_t off) __attribute__((alias("pwrite64")));
