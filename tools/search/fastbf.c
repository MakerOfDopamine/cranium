/* tools/search: a fast evaluator and enumerator for short pieces of Cranium brainfuck.
 *
 * Costs are x86 instructions the boot sector executes, with the same tables as tools/sim/sim.c
 * (read off boot/boot.asm). tests/test_search.py checks that this file's costs equal the real
 * simulator's. Unlike the simulator this runs a piece of code on a small window of cells many
 * times in one process, which is what a search needs.
 *
 * Built as a shared library and used through tools/search/__init__.py (ctypes).
 *
 * The window: cells 0..W-1. The task says which of them the code may read or write ("allowed");
 * a candidate that tests or changes any other cell is rejected, so it can never rely on a cell
 * the kit's own version does not need. Moving the head over a cell without touching it is fine,
 * but the head may not leave the window.
 *
 * Holes: bytes 1..4 in the code stand for bodies that the caller supplies later (the then/else
 * of kit.test, the body of kit.when). Executing a hole costs nothing here (the body's own cost
 * is the same whatever surrounds it), but scanning over it costs what scanning a body of
 * hole_len plain bytes costs, and it counts hole_len bytes. At a hole the task can require the
 * head to be on a cell and some cells to hold given values (what the body is promised), then
 * write cells (what the body may have done) and forbid cells from then on (cells the body may
 * have changed in ways the code after it must not depend on). Each hole may run at most once,
 * and exactly on the cases the task says.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXCODE 512
#define MAXW 64
#define MAXH 4
#define MAXL 4
#define MAXK 32

/* ---- costs, from tools/sim/sim.c ---- */
enum {
    X_RIGHT = 5, X_LEFT = 7, X_INC = 9, X_DEC = 11,
    X_OPEN_ENTER = 13,           /* DISPATCH(5) + C_OPEN_NOSKIP */
    X_OPEN_SKIP = 14,            /* DISPATCH(5) + C_OPEN_SKIP, then the scan */
    X_CLOSE_LEAVE = 15,          /* DISPATCH(6) + C_CLOSE_NOLOOP */
    X_CLOSE_LOOP = 18,           /* DISPATCH(6) + C_CLOSE_LOOP, then the scan */
    X_HALT = 21,
    S_LOW = 5, SF_OPEN = 6, SF_CLOSE = 7, SF_END = 1, SB_CLOSE = 8, SB_OPEN = 5, SB_END = 3,
};

typedef struct {
    int32_t W, h0, hend;          /* window size, head at start and at the end (< 0: not checked) */
    int32_t ncases, nholes;
    int64_t cap;                  /* a case costing more than this is a failure (stops endless loops) */
    const uint8_t *allowed;       /* W: 1 = the code may test or change this cell */
    const uint8_t *care;          /* W: 1 = checked at the end */
    const uint8_t *init;          /* ncases x W */
    const uint8_t *final;         /* ncases x W */
    const uint8_t *must;          /* ncases: bit k set = hole k must run (once); clear = must not run */
    int32_t hole_len[MAXH], hole_head[MAXH];
    const uint8_t *hole_care;     /* nholes x W: cells checked when the hole is reached */
    const uint8_t *hole_pre;      /* nholes x ncases x W */
    const uint8_t *hole_setm;     /* nholes x W: cells the hole writes */
    const uint8_t *hole_set;      /* nholes x ncases x W */
    const uint8_t *hole_poison;   /* nholes x W: cells forbidden after the hole */
} task_t;

typedef struct {
    int n;
    uint8_t code[MAXCODE];
    int16_t match[MAXCODE];
    int32_t scan[MAXCODE];        /* '[': cost of skipping forward; ']': cost of jumping back */
    int bytes;                    /* program bytes, holes counted as their length */
} prog_t;

enum { OK = 0, F_UNBALANCED = 1, F_WRONG = 2, F_LIMIT = 3, F_FORBIDDEN = 4, F_HOLE = 5, F_HEAD = 6, F_WINDOW = 7 };

static int weight_low(const task_t *t, uint8_t b) {
    return (b >= 1 && b <= MAXH) ? S_LOW * t->hole_len[b - 1] : S_LOW;
}

static int prepare(const task_t *t, prog_t *p) {
    int16_t stack[MAXCODE]; int sp = 0;
    p->bytes = 0;
    for (int i = 0; i < p->n; i++) {
        uint8_t b = p->code[i];
        p->bytes += (b >= 1 && b <= MAXH) ? t->hole_len[b - 1] : 1;
        if (b == '[') stack[sp++] = i;
        else if (b == ']') {
            if (!sp) return F_UNBALANCED;
            int j = stack[--sp];
            p->match[i] = j; p->match[j] = i;
        }
    }
    if (sp) return F_UNBALANCED;
    for (int i = 0; i < p->n; i++) {
        if (p->code[i] == '[') {               /* forward: bytes i+1 .. match */
            int j = p->match[i], c = 0;
            for (int k = i + 1; k < j; k++) {
                uint8_t b = p->code[k];
                c += b == '[' ? SF_OPEN : b == ']' ? SF_CLOSE : weight_low(t, b);
            }
            p->scan[i] = c + SF_CLOSE + SF_END;
        } else if (p->code[i] == ']') {        /* backward: bytes i-1 .. match */
            int j = p->match[i], c = 0;
            for (int k = i - 1; k > j; k--) {
                uint8_t b = p->code[k];
                c += b == ']' ? SB_CLOSE : b == '[' ? SB_OPEN : weight_low(t, b);
            }
            p->scan[i] = c + SB_OPEN + SB_END;
        }
    }
    return OK;
}

/* One case. Returns OK and the cost (without the final halt), or a failure code. */
static int run_case(const task_t *t, const prog_t *p, int c, int64_t cap, int64_t *cost_out) {
    const int W = t->W;
    uint8_t tape[MAXW], poison[MAXW];
    memcpy(tape, t->init + (size_t)c * W, W);
    memset(poison, 0, W);
    int head = t->h0, ran = 0;
    int64_t cost = 0;
    for (int ip = 0; ip < p->n; ip++) {
        uint8_t op = p->code[ip];
        switch (op) {
        case '>': cost += X_RIGHT; if (++head >= W) return F_WINDOW; break;
        case '<': cost += X_LEFT; if (--head < 0) return F_WINDOW; break;
        case '+': case '-':
            if (!t->allowed[head] || poison[head]) return F_FORBIDDEN;
            if (op == '+') { tape[head]++; cost += X_INC; } else { tape[head]--; cost += X_DEC; }
            break;
        case '[':
            if (!t->allowed[head] || poison[head]) return F_FORBIDDEN;
            if (tape[head]) cost += X_OPEN_ENTER;
            else { cost += X_OPEN_SKIP + p->scan[ip]; ip = p->match[ip]; }
            break;
        case ']':
            if (!t->allowed[head] || poison[head]) return F_FORBIDDEN;
            if (!tape[head]) cost += X_CLOSE_LEAVE;
            else { cost += X_CLOSE_LOOP + p->scan[ip]; ip = p->match[ip]; }
            break;
        default:
            if (op >= 1 && op <= MAXH) {
                int k = op - 1, bit = 1 << k;
                if ((ran & bit) || !(t->must[c] & bit) || head != t->hole_head[k]) return F_HOLE;
                ran |= bit;
                const uint8_t *care = t->hole_care + (size_t)k * W;
                const uint8_t *pre = t->hole_pre + ((size_t)k * t->ncases + c) * W;
                const uint8_t *setm = t->hole_setm + (size_t)k * W;
                const uint8_t *set = t->hole_set + ((size_t)k * t->ncases + c) * W;
                const uint8_t *pois = t->hole_poison + (size_t)k * W;
                for (int i = 0; i < W; i++) {
                    if (care[i] && tape[i] != pre[i]) return F_HOLE;
                    if (setm[i]) tape[i] = set[i];
                    if (pois[i]) poison[i] = 1;
                }
            } else return F_FORBIDDEN;      /* '.', ',' and comments are not searched */
        }
        if (cost > cap) return F_LIMIT;
    }
    if (t->hend >= 0 && head != t->hend) return F_HEAD;   /* hend < 0: anywhere (for tests) */
    if (ran != t->must[c]) return F_HOLE;
    const uint8_t *fin = t->final + (size_t)c * W;
    for (int i = 0; i < W; i++)
        if (t->care[i] && !poison[i] && tape[i] != fin[i]) return F_WRONG;
    *cost_out = cost;
    return OK;
}

/* Run every case of the task. costs: ncases slots. Returns OK, or failure code + 16 * (case + 1). */
int fb_eval(const task_t *t, const uint8_t *code, int n, int64_t *costs, int32_t *bytes_out) {
    static prog_t p;
    if (n > MAXCODE) return F_UNBALANCED;
    p.n = n; memcpy(p.code, code, n);
    int r = prepare(t, &p);
    if (r) return r;
    *bytes_out = p.bytes;
    for (int c = 0; c < t->ncases; c++) {
        r = run_case(t, &p, c, t->cap, &costs[c]);
        if (r) return r + 16 * (c + 1);
    }
    return OK;
}

/* ------------------------------------------------------------------ enumeration */

typedef struct {
    int64_t obj, total; int32_t bytes, n; uint8_t code[MAXCODE];
} entry_t;

typedef struct {
    const task_t *t;
    const char *alpha; int nalpha;
    int maxlen, maxdepth, maxrun, balanced, lo, hi;   /* balanced: every loop ends on its own cell */
    int nL; int64_t L[MAXL]; int K;
    const int64_t *ref;        /* the kit's cost per case */
    int64_t refbytes;
    entry_t best[2][MAXL][MAXK]; int nbest[2][MAXL];  /* [0]: best in total; [1]: never dearer on any case */
    int64_t *costs;
    uint64_t tried, correct;
    uint8_t code[MAXCODE];
    int depth, used, all_holes, off;
    int offstack[MAXCODE];
} search_t;

static void offer(search_t *s, int kind, int li, int64_t obj, int64_t total, int bytes, int n) {
    entry_t *b = s->best[kind][li]; int *nb = &s->nbest[kind][li];
    int pos = *nb;
    while (pos > 0 && (b[pos - 1].obj > obj || (b[pos - 1].obj == obj && b[pos - 1].bytes > bytes))) pos--;
    if (pos >= s->K) return;
    int last = *nb < s->K ? *nb : s->K - 1;
    memmove(&b[pos + 1], &b[pos], (last - pos) * sizeof *b);
    b[pos].obj = obj; b[pos].total = total; b[pos].bytes = bytes; b[pos].n = n;
    memcpy(b[pos].code, s->code, n);
    if (*nb < s->K) (*nb)++;
}

static void consider(search_t *s, int n) {
    static prog_t p;
    const task_t *t = s->t;
    s->tried++;
    p.n = n; memcpy(p.code, s->code, n);
    if (prepare(t, &p)) return;
    int64_t total = 0;
    for (int c = 0; c < t->ncases; c++) {
        if (run_case(t, &p, c, t->cap, &s->costs[c])) return;
        total += s->costs[c];
    }
    s->correct++;
    for (int li = 0; li < s->nL; li++) {
        int64_t L = s->L[li];
        int64_t obj = total + L * p.bytes * t->ncases;
        offer(s, 0, li, obj, total, p.bytes, n);
        int never = 1;
        for (int c = 0; c < t->ncases && never; c++)
            if (s->costs[c] + L * p.bytes > s->ref[c] + L * s->refbytes) never = 0;
        if (never) offer(s, 1, li, obj, total, p.bytes, n);
    }
}

static int inverse(uint8_t a, uint8_t b) {
    return (a == '+' && b == '-') || (a == '-' && b == '+') || (a == '>' && b == '<') || (a == '<' && b == '>')
        || (a == '[' && b == ']') || (a == ']' && b == '[');
}

static void gen(search_t *s, int pos, int run) {
    const task_t *t = s->t;
    if (pos > 0 && s->depth == 0 && s->used == s->all_holes && (!s->balanced || s->off == t->hend))
        consider(s, pos);
    int holes_left = __builtin_popcount(s->all_holes & ~s->used);
    if (pos == s->maxlen || pos + s->depth + holes_left > s->maxlen) return;   /* no room to finish */
    uint8_t last = pos ? s->code[pos - 1] : 0;
    for (int a = 0; a < s->nalpha; a++) {
        uint8_t ch = (uint8_t)s->alpha[a];
        if (last && inverse(last, ch)) continue;
        int nrun = ch == last ? run + 1 : 1;
        if (nrun > s->maxrun && ch != '[' && ch != ']') continue;
        int saved_off = s->off;
        if (ch >= 1 && ch <= MAXH) {
            int bit = 1 << (ch - 1);
            if ((s->used & bit) || !(s->all_holes & bit)) continue;
            if (s->balanced && s->off != t->hole_head[ch - 1]) continue;
            s->used |= bit;
            s->code[pos] = ch; gen(s, pos + 1, 0);
            s->used &= ~bit;
            continue;
        }
        if (ch == '[') {
            if (s->depth >= s->maxdepth) continue;
            if (s->balanced && !t->allowed[s->off]) continue;
            s->offstack[s->depth++] = s->off;
            s->code[pos] = ch; gen(s, pos + 1, nrun);
            s->depth--;
            continue;
        }
        if (ch == ']') {
            if (!s->depth) continue;
            if (s->balanced && s->off != s->offstack[s->depth - 1]) continue;
            s->depth--;
            s->code[pos] = ch; gen(s, pos + 1, nrun);
            s->offstack[s->depth++] = s->off;
            continue;
        }
        if (s->balanced) {
            if (ch == '>') { if (s->off + 1 > s->hi) continue; s->off++; }
            else if (ch == '<') { if (s->off - 1 < s->lo) continue; s->off--; }
            else if (!t->allowed[s->off]) continue;
        }
        s->code[pos] = ch; gen(s, pos + 1, nrun);
        s->off = saved_off;
    }
}

/* Enumerate every program up to maxlen over alpha (holes as bytes 1..4, each used exactly
 * once), keep the K best per L in two lists. Results go to out as text, one line each:
 *   kind L-index objective total bytes hex-code
 * Returns the number of programs tried; *correct_out gets how many were correct. */
int64_t fb_search(const task_t *t, const char *alpha, int maxlen, int maxdepth, int maxrun, int balanced,
                  int lo, int hi, const int64_t *L, int nL, int K, const int64_t *ref, int64_t refbytes,
                  int32_t all_holes, char *out, int outcap, int64_t *correct_out) {
    search_t *s = calloc(1, sizeof *s);
    s->t = t; s->alpha = alpha; s->nalpha = (int)strlen(alpha);
    s->maxlen = maxlen; s->maxdepth = maxdepth; s->maxrun = maxrun; s->balanced = balanced;
    s->lo = lo; s->hi = hi;
    s->nL = nL < MAXL ? nL : MAXL; for (int i = 0; i < s->nL; i++) s->L[i] = L[i];
    s->K = K < MAXK ? K : MAXK;
    s->ref = ref; s->refbytes = refbytes;
    s->costs = malloc(sizeof(int64_t) * (t->ncases ? t->ncases : 1));
    s->all_holes = all_holes; s->off = t->h0;
    gen(s, 0, 0);
    int w = 0;
    for (int kind = 0; kind < 2; kind++)
        for (int li = 0; li < s->nL; li++)
            for (int i = 0; i < s->nbest[kind][li]; i++) {
                entry_t *e = &s->best[kind][li][i];
                if (w + 32 + 2 * e->n + 64 >= outcap) break;
                w += snprintf(out + w, outcap - w, "%d %d %lld %lld %d ", kind, li,
                              (long long)e->obj, (long long)e->total, e->bytes);
                for (int k = 0; k < e->n; k++) w += snprintf(out + w, outcap - w, "%02x", e->code[k]);
                w += snprintf(out + w, outcap - w, "\n");
            }
    out[w] = 0;
    int64_t tried = (int64_t)s->tried;
    *correct_out = (int64_t)s->correct;
    free(s->costs); free(s);
    return tried;
}
