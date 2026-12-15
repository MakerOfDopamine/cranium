/* Cranium simulator: runs a brainfuck program exactly as boot/boot.asm does, and counts
 * what it costs.
 *
 * It mirrors the boot sector: the tape is the first megabyte of memory, the program sits at
 * 0x7E00, the head starts at 0x17E00, brackets are matched by scanning at run time, '.' and ','
 * are port I/O, a 0x00 under the instruction pointer halts. The cost it reports is the number
 * of x86 instructions the boot sector would execute; the tables below are read off
 * boot/boot.asm and tests/test_calibrate.py checks them against QEMU.
 *
 * Use it through tools/sim/__init__.py. Command line:
 *   sim PROGRAM [--mem DUMP] [--meta FILE] [--max N] [--peek ADDR:LEN]... [--in PORT:HEX]... [--profile]
 * --profile adds "profile": [[offset, fetches, x86, scan], ...] for every program byte that was
 * fetched: how often, the x86 instructions it cost, and how many of those were its bracket scan.
 * Then one job per line on stdin: "ADDR=VAL ADDR=VAL ..." (cells to set before the run; may
 * be empty). For each job it prints one line of JSON.
 *
 * Meta file lines (written by the kit):
 *   R START END ID      program bytes START..END-1 belong to routine ID
 *   H OFFSET ADDR       when the instruction at OFFSET is fetched, the head must be at ADDR
 *   V OFFSET ADDR VAL   when the instruction at OFFSET is fetched, cell ADDR must hold VAL
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MEM 0x100000
#define PROG 0x7E00
#define PROG_MAX 0x10000
#define HEAD0 0x17E00
#define MAXR 4096
#define MAXFAIL 8

/* ---- x86 instruction counts, from boot/boot.asm ---- */
/* Fetch and dispatch: lodsb, then one cmp+je per instruction tried, in this order. */
static const char ORDER[] = "><+-[].,";
#define DISPATCH(k) (1 + 2 * (k))       /* k = 1-based place in ORDER */
enum {
    C_MOVE = 2,          /* inc/sub di; jnz/jnc */
    C_MOVE_WRAP = 6,     /* ... plus mov ax,es; add/sub; mov es,ax; jmp */
    C_ADD = 2,           /* inc/dec byte; jmp */
    C_IO = 4,            /* mov dx; in/out + mov; jmp */
    C_OPEN_NOSKIP = 2,   /* cmp; jne taken */
    C_OPEN_SKIP = 3,     /* cmp; jne; mov cx,1 */
    C_CLOSE_NOLOOP = 2,  /* cmp; je taken */
    C_CLOSE_LOOP = 5,    /* cmp; je; sub si,2; mov cx,1; std */
    C_COMMENT = DISPATCH(8) + 2,  /* every compare fails, then test; jnz */
    C_HALT = DISPATCH(8) + 4,     /* ... test; jnz not taken; cli; hlt */
    /* per byte looked at by a bracket scan */
    S_LOW = 5,           /* lodsb; cmp; jb; test; jnz        (bytes below '[', not 0) */
    S_HIGH = 6,          /* lodsb; cmp; jb; je; cmp; jne     (comment bytes above '[') */
    SF_OPEN = 6,         /* forward, a '[':  lodsb; cmp; jb; je; inc cx; jmp */
    SF_CLOSE = 7,        /* forward, a ']':  lodsb; cmp; jb; je; cmp; jne; loop */
    SF_END = 1,          /* forward, the matching ']': the jmp bf_fetch after it */
    SB_CLOSE = 8,        /* backward, a ']': lodsb; cmp; jb; je; cmp; jne; inc cx; jmp */
    SB_OPEN = 5,         /* backward, a '[': lodsb; cmp; jb; je; loop */
    SB_END = 3,          /* backward, the matching '[': cld; add si,2; jmp */
    S_ZERO = 6,          /* a scan that meets 0x00: lodsb; cmp; jb; test; jnz; jmp halt, then */
    S_ZERO_HALT = 2,     /* cli; hlt */
};

static uint8_t base[MEM], mem[MEM];
static int32_t *head_at;                 /* per program offset: expected head, or -1 */
static uint16_t rid[PROG_MAX];           /* per program offset: routine id */
typedef struct { uint32_t off, addr; uint8_t val; } vcheck;
static vcheck *vchecks; static size_t nv; static int32_t *vfirst;   /* index of first check per offset */
static int nroutines = 1;
static int profile;
static uint64_t pfetch[PROG_MAX], pcost[PROG_MAX], pscan[PROG_MAX];   /* --profile: per program offset */

typedef struct { int port; uint8_t *data; size_t len, pos; } inq;
static inq ins[64]; static int nins;
typedef struct { uint32_t addr, len; } peek;
static peek peeks[64]; static int npeeks;

static int vcmp(const void *a, const void *b) {
    const vcheck *x = a, *y = b;
    return x->off < y->off ? -1 : x->off > y->off;
}

static void die(const char *m) { fprintf(stderr, "sim: %s\n", m); exit(2); }

static void load_meta(const char *path) {
    FILE *f = fopen(path, "r"); if (!f) die("cannot open meta file");
    char kind; size_t cap = 0;
    while (fscanf(f, " %c", &kind) == 1) {
        unsigned a, b, c;
        if (kind == 'R') {
            if (fscanf(f, "%u %u %u", &a, &b, &c) != 3) die("bad R line");
            if (c >= MAXR) die("too many routines");
            if ((int)c + 1 > nroutines) nroutines = c + 1;
            for (unsigned i = a; i < b && i < PROG_MAX; i++) rid[i] = c;
        } else if (kind == 'H') {
            if (fscanf(f, "%u %u", &a, &b) != 2) die("bad H line");
            if (a < PROG_MAX) head_at[a] = (int32_t)b;
        } else if (kind == 'V') {
            if (fscanf(f, "%u %u %u", &a, &b, &c) != 3) die("bad V line");
            if (nv == cap) { cap = cap ? cap * 2 : 1024; vchecks = realloc(vchecks, cap * sizeof *vchecks); }
            vchecks[nv++] = (vcheck){a, b, (uint8_t)c};
        } else die("bad meta line");
    }
    fclose(f);
    qsort(vchecks, nv, sizeof *vchecks, vcmp);
    for (size_t i = nv; i-- > 0;) if (vchecks[i].off < PROG_MAX) vfirst[vchecks[i].off] = (int32_t)i;
}

/* Memory that is not RAM on the PC: 0xA0000-0xB7FFF reads 0xFF and ignores writes in text
 * mode (measured in QEMU); 0xC0000-0xFFFFF is ROM. */
static inline int writable(uint32_t a) { return a < 0xA0000 || (a >= 0xB8000 && a < 0xC0000); }

static void run_job(char *line, uint64_t max_x86) {
    memcpy(mem, base, MEM);
    for (char *t = strtok(line, " \t\r\n"); t; t = strtok(NULL, " \t\r\n")) {
        char *eq = strchr(t, '='); if (!eq) die("bad job: want ADDR=VAL");
        uint32_t a = strtoul(t, NULL, 0); if (a >= MEM) die("job address out of range");
        mem[a] = (uint8_t)strtoul(eq + 1, NULL, 0);
    }
    for (int i = 0; i < nins; i++) ins[i].pos = 0;

    static uint64_t rcost[MAXR], rscan[MAXR];
    memset(rcost, 0, sizeof rcost); memset(rscan, 0, sizeof rscan);
    memset(pfetch, 0, sizeof pfetch); memset(pcost, 0, sizeof pcost); memset(pscan, 0, sizeof pscan);
    uint64_t nfetch[9] = {0}, scanned = 0, x86 = 0, x86scan = 0, comments = 0;
    uint32_t ip = 0, head = HEAD0;        /* ip is the offset in the program segment (wraps at 64 KiB) */
    const char *stop = "halt";
    char fails[MAXFAIL][160]; int nfail = 0;
    static uint8_t outbuf[1 << 16]; static uint16_t outport[1 << 16]; size_t nout = 0;

#define P(i) mem[PROG + ((i) & 0xFFFF)]
    for (;;) {
        if (x86 > max_x86) { stop = "limit"; break; }
        uint32_t at = ip & 0xFFFF;
        uint8_t op = P(ip);
        uint16_t r = rid[at];
        if (head_at[at] >= 0 && (uint32_t)head_at[at] != head && nfail < MAXFAIL)
            snprintf(fails[nfail++], 160, "at program offset %u the head is at 0x%X, expected 0x%X", at, head, (unsigned)head_at[at]);
        if (vfirst[at] >= 0)
            for (size_t i = vfirst[at]; i < nv && vchecks[i].off == at; i++)
                if (mem[vchecks[i].addr] != vchecks[i].val && nfail < MAXFAIL)
                    snprintf(fails[nfail++], 160, "at program offset %u cell 0x%X holds %u, expected %u", at, vchecks[i].addr, mem[vchecks[i].addr], vchecks[i].val);
        ip++;
        uint64_t c = 0, sc = 0;
        switch (op) {
        case '>': nfetch[0]++; head = (head + 1) & (MEM - 1);
                  c = DISPATCH(1) + ((head & 0xFFFF) == 0 ? C_MOVE_WRAP : C_MOVE); break;
        case '<': nfetch[1]++; head = (head - 1) & (MEM - 1);
                  c = DISPATCH(2) + ((head & 0xFFFF) == 0xFFFF ? C_MOVE_WRAP : C_MOVE); break;
        case '+': nfetch[2]++; if (writable(head)) mem[head]++; c = DISPATCH(3) + C_ADD; break;
        case '-': nfetch[3]++; if (writable(head)) mem[head]--; c = DISPATCH(4) + C_ADD; break;
        case '[':
            nfetch[4]++;
            if (mem[head]) { c = DISPATCH(5) + C_OPEN_NOSKIP; break; }
            c = DISPATCH(5) + C_OPEN_SKIP;
            for (int depth = 1;;) {
                uint8_t b = P(ip); ip++; scanned++;
                if (b == 0) { sc += S_ZERO + S_ZERO_HALT; stop = "halt-in-scan"; goto done_op; }
                if (b == '[') { depth++; sc += SF_OPEN; }
                else if (b == ']') { sc += SF_CLOSE; if (--depth == 0) { sc += SF_END; break; } }
                else sc += b < '[' ? S_LOW : S_HIGH;
            }
            break;
        case ']':
            nfetch[5]++;
            if (!mem[head]) { c = DISPATCH(6) + C_CLOSE_NOLOOP; break; }
            c = DISPATCH(6) + C_CLOSE_LOOP;
            ip -= 2;
            for (int depth = 1;;) {
                uint8_t b = P(ip); ip--; scanned++;
                if (b == 0) { sc += S_ZERO + S_ZERO_HALT; stop = "halt-in-scan"; goto done_op; }
                if (b == ']') { depth++; sc += SB_CLOSE; }
                else if (b == '[') { sc += SB_OPEN; if (--depth == 0) { sc += SB_END; break; } }
                else sc += b < '[' ? S_LOW : S_HIGH;
            }
            ip += 2;
            break;
        case '.': {
            nfetch[6]++; c = DISPATCH(7) + C_IO;
            uint16_t port = mem[(head + 1) & (MEM - 1)] | mem[(head + 2) & (MEM - 1)] << 8;
            if (nout < sizeof outbuf) { outport[nout] = port; outbuf[nout++] = mem[head]; }
            break; }
        case ',': {
            nfetch[7]++; c = DISPATCH(8) + C_IO;
            uint16_t port = mem[(head + 1) & (MEM - 1)] | mem[(head + 2) & (MEM - 1)] << 8;
            uint8_t v = 0xFF;
            for (int i = 0; i < nins; i++)
                if (ins[i].port == port && ins[i].pos < ins[i].len) { v = ins[i].data[ins[i].pos++]; break; }
            if (writable(head)) mem[head] = v;
            break; }
        case 0: c = C_HALT; x86 += c; rcost[r] += c; pfetch[at]++; pcost[at] += c; goto done;
        default: nfetch[8]++; comments++; c = C_COMMENT; break;
        }
    done_op:
        x86 += c + sc; x86scan += sc; rcost[r] += c + sc; rscan[r] += sc;
        pfetch[at]++; pcost[at] += c + sc; pscan[at] += sc;
        if (stop[0] == 'h' && stop[4] == '-') break;
    }
done:
    printf("{\"stop\":\"%s\",\"ip\":%u,\"head\":%u,\"x86\":%llu,\"x86_scan\":%llu,\"scanned\":%llu,\"fetch\":{",
           stop, ip & 0xFFFF, head, (unsigned long long)x86, (unsigned long long)x86scan, (unsigned long long)scanned);
    for (int i = 0; i < 8; i++) printf("\"%c\":%llu,", ORDER[i], (unsigned long long)nfetch[i]);
    printf("\"comment\":%llu},\"routines\":[", (unsigned long long)comments);
    for (int i = 0; i < nroutines; i++) printf("%s[%llu,%llu]", i ? "," : "", (unsigned long long)rcost[i], (unsigned long long)rscan[i]);
    printf("],\"out\":[");
    for (size_t i = 0; i < nout; i++) printf("%s[%u,%u]", i ? "," : "", outport[i], outbuf[i]);
    printf("],\"peek\":[");
    for (int i = 0; i < npeeks; i++) {
        printf("%s[", i ? "," : "");
        for (uint32_t j = 0; j < peeks[i].len; j++) printf("%s%u", j ? "," : "", mem[(peeks[i].addr + j) & (MEM - 1)]);
        printf("]");
    }
    if (profile) {
        printf("],\"profile\":[");
        int first = 1;
        for (uint32_t i = 0; i < PROG_MAX; i++)
            if (pfetch[i]) { printf("%s[%u,%llu,%llu,%llu]", first ? "" : ",", i, (unsigned long long)pfetch[i],
                                    (unsigned long long)pcost[i], (unsigned long long)pscan[i]); first = 0; }
    }
    printf("],\"failures\":[");
    for (int i = 0; i < nfail; i++) printf("%s\"%s\"", i ? "," : "", fails[i]);
    printf("]}\n");
    fflush(stdout);
}

int main(int argc, char **argv) {
    if (argc < 2) die("usage: sim PROGRAM [--mem DUMP] [--meta FILE] [--max N] [--peek ADDR:LEN] [--in PORT:HEX]");
    uint64_t max_x86 = 2000000000ull;
    const char *memfile = NULL, *metafile = NULL;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--mem") && i + 1 < argc) memfile = argv[++i];
        else if (!strcmp(argv[i], "--meta") && i + 1 < argc) metafile = argv[++i];
        else if (!strcmp(argv[i], "--max") && i + 1 < argc) max_x86 = strtoull(argv[++i], NULL, 0);
        else if (!strcmp(argv[i], "--peek") && i + 1 < argc) {
            char *s = argv[++i], *colon = strchr(s, ':'); if (!colon || npeeks == 64) die("bad --peek");
            peeks[npeeks++] = (peek){strtoul(s, NULL, 0), strtoul(colon + 1, NULL, 0)};
        } else if (!strcmp(argv[i], "--in") && i + 1 < argc) {
            char *s = argv[++i], *colon = strchr(s, ':'); if (!colon || nins == 64) die("bad --in");
            size_t n = strlen(colon + 1) / 2; uint8_t *d = malloc(n ? n : 1);
            for (size_t j = 0; j < n; j++) { unsigned v; sscanf(colon + 1 + 2 * j, "%2x", &v); d[j] = v; }
            ins[nins++] = (inq){(int)strtoul(s, NULL, 0), d, n, 0};
        } else if (!strcmp(argv[i], "--profile")) profile = 1;
        else die("unknown option");
    }
    /* Memory as the boot sector finds it. Without a dump: RAM is zero, the gap reads 0xFF and
     * the text screen is blank (space, grey on black), as measured in QEMU. */
    memset(base, 0, MEM);
    memset(base + 0xA0000, 0xFF, 0x18000);
    for (uint32_t a = 0xB8000; a < 0xC0000; a += 2) { base[a] = 0x20; base[a + 1] = 0x07; }
    if (memfile) {
        FILE *f = fopen(memfile, "rb"); if (!f) die("cannot open memory dump");
        if (fread(base, 1, MEM, f) != MEM) die("memory dump must be 1 MiB");
        fclose(f);
    }
    FILE *f = fopen(argv[1], "rb"); if (!f) die("cannot open program");
    memset(base + PROG, 0, PROG_MAX);
    size_t n = fread(base + PROG, 1, PROG_MAX, f); fclose(f);
    if (n >= PROG_MAX) die("program too long");

    head_at = malloc(PROG_MAX * sizeof *head_at); vfirst = malloc(PROG_MAX * sizeof *vfirst);
    for (int i = 0; i < PROG_MAX; i++) head_at[i] = vfirst[i] = -1;
    if (metafile) load_meta(metafile);

    char *line = NULL; size_t cap = 0;
    while (getline(&line, &cap, stdin) >= 0) run_job(line, max_x86);
    return 0;
}
