/* Reads and writes flash pages exactly as they are on the chip (2112 bytes a page, error correction bytes included).
 *   nandraw info  /dev/mtdX
 *   nandraw read  /dev/mtdX FIRST COUNT > file        blocks of 64 pages
 *   nandraw write /dev/mtdX FIRST COUNT < file        erases each block, writes it, reads it back; empty pages are skipped
 *   nandraw erase /dev/mtdX FIRST COUNT
 * A block marked bad is refused. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
struct mtd_info_user { uint8_t type; uint32_t flags, size, erasesize, writesize, oobsize; uint64_t padding; };
struct erase_info_user { uint32_t start, length; };
#define MEMGETINFO _IOR('M', 1, struct mtd_info_user)
#define MEMERASE _IOW('M', 2, struct erase_info_user)
#define MEMGETBADBLOCK _IOW('M', 11, long long)
#define MTDFILEMODE _IO('M', 19)
enum { PAGE = 2112, PAGES = 64, BLOCK = 131072 };
static uint8_t a[PAGE * PAGES], b[PAGE * PAGES];
static unsigned last;
static int full(int fd, uint8_t *p, size_t n, int out) {
  for (size_t k = 0; k < n;) { ssize_t r = out ? write(fd, p + k, n - k) : read(fd, p + k, n - k); if (r <= 0) return -1; k += r; }
  return 0;
}
static int pages(int fd, unsigned block, uint8_t *p) { /* in raw mode the position still counts pages of 2048 bytes */
  for (int i = 0; i < PAGES; i++) {
    if (lseek(fd, (off_t)block * BLOCK + i * 2048, SEEK_SET) < 0) return -1;
    if (block == last && i == PAGES - 1) { /* the kernel refuses a raw read here, it would end 64 bytes outside: only an empty page is certain */
      ioctl(fd, MTDFILEMODE, 0);
      int r = read(fd, p + i * PAGE, 2048);
      ioctl(fd, MTDFILEMODE, 3);
      for (int k = 0; r == 2048 && k < 2048; k++) if (p[i * PAGE + k] != 0xFF) r = 0;
      if (r != 2048) fprintf(stderr, "the last page is not empty: only 2048 bytes of it are right\n");
      memset(p + i * PAGE + 2048, 0xFF, 64);
      continue;
    }
    if (read(fd, p + i * PAGE, PAGE) != PAGE) return -1;
  }
  return 0;
}
static int flips(const uint8_t *x, const uint8_t *y, size_t n) { int c = 0; for (size_t i = 0; i < n; i++) c += __builtin_popcount(x[i] ^ y[i]); return c; }
int main(int n, char **v) {
  struct mtd_info_user m;
  if (n < 3) return 2;
  int w = v[1][0] == 'w' || v[1][0] == 'e', fd = open(v[2], w ? O_RDWR : O_RDONLY);
  if (fd < 0 || ioctl(fd, MEMGETINFO, &m)) { perror(v[2]); return 1; }
  if (v[1][0] == 'i') { printf("size %u block %u page %u spare %u flags %x\n", m.size, m.erasesize, m.writesize, m.oobsize, m.flags); return 0; }
  if (n < 5 || m.erasesize != BLOCK || m.writesize != 2048) return 2;
  last = m.size / BLOCK - 1;
  unsigned first = atoi(v[3]), count = atoi(v[4]);
  if ((uint64_t)(first + count) * BLOCK > m.size) { fprintf(stderr, "outside the section\n"); return 1; }
  if (v[1][0] != 'e' && ioctl(fd, MTDFILEMODE, 3)) { perror("raw mode"); return 1; }
  for (unsigned k = first; k < first + count; k++) {
    long long at = (long long)k * BLOCK;
    int bad = ioctl(fd, MEMGETBADBLOCK, &at);
    if (v[1][0] == 'r') {
      if (bad || pages(fd, k, a)) { fprintf(stderr, "block %u: %s\n", k, bad ? "bad" : strerror(errno)); memset(a, bad ? 0 : 0xEE, sizeof a); }
      if (full(1, a, sizeof a, 1)) return 1;
      continue;
    }
    if (bad) { fprintf(stderr, "block %u is bad, stopped\n", k); return 1; }
    if (v[1][0] == 'w' && full(0, a, sizeof a, 0)) { fprintf(stderr, "input too short\n"); return 1; }
    struct erase_info_user e = {k * BLOCK, BLOCK};
    if (ioctl(fd, MEMERASE, &e)) { fprintf(stderr, "erase %u: %s\n", k, strerror(errno)); return 1; }
    if (v[1][0] == 'e') continue;
    memset(b, 0xFF, PAGE);
    for (int i = 0; i < PAGES; i++) {
      if (!memcmp(a + i * PAGE, b, PAGE)) continue;
      if (lseek(fd, (off_t)k * BLOCK + i * 2048, SEEK_SET) < 0 || write(fd, a + i * PAGE, PAGE) != PAGE) { fprintf(stderr, "write %u.%d: %s\n", k, i, strerror(errno)); return 1; }
    }
    if (pages(fd, k, b)) { fprintf(stderr, "read back %u: %s\n", k, strerror(errno)); return 1; }
    fprintf(stderr, "block %u written, %d bits differ on reading back\n", k, flips(a, b, sizeof a));
  }
  return 0;
}
