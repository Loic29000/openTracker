/* Preflop all-in equity of every starting hand class against every other
 * (169 x 169), by Monte Carlo with a fixed seed, for the push/fold solver.
 *
 *   gcc -O2 -o preflop_equity preflop_equity.c && ./preflop_equity 200000 > table.txt
 *   python build_table.py table.txt   (writes opentracker/assets/preflop_equity.json)
 *
 * Classes follow the 13 x 13 grid, aces first: index = row * 13 + col; the
 * diagonal holds the pairs, above it the suited hands, below it the offsuit
 * hands (row = higher rank). Output: one line per (i, j), i <= j:
 *   i j equity_of_i_x1e6 compatible_combos_of_j_per_combo_of_i
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint64_t rng = 0x9E3779B97F4A7C15ULL;
static inline uint64_t next(void) { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; }
static inline int below(int n) { return (int)(next() % (uint64_t)n); }

/* card = rank * 4 + suit, rank 0 = deuce ... 12 = ace */
static int straight_high(int mask) {
    if (mask & (1 << 12)) mask = (mask << 1) | 1; else mask <<= 1; /* bit 0 = ace as one */
    for (int h = 13; h >= 4; h--) if (((mask >> (h - 4)) & 31) == 31) return h; /* h: 4 = five-high */
    return -1;
}
static int top_bits(int mask, int n) { int out = 0; for (int r = 12; r >= 0 && n; r--) if (mask & (1 << r)) { out |= 1 << r; n--; } return out; }

static uint32_t eval7(const int *c) {
    int counts[13] = {0}, suit_mask[4] = {0}, suit_n[4] = {0}, all = 0;
    for (int i = 0; i < 7; i++) { int r = c[i] >> 2, s = c[i] & 3; counts[r]++; suit_mask[s] |= 1 << r; suit_n[s]++; all |= 1 << r; }
    for (int s = 0; s < 4; s++) if (suit_n[s] >= 5) {
        int sh = straight_high(suit_mask[s]);
        if (sh >= 0) return (8u << 24) | (uint32_t)sh;
        return (5u << 24) | (uint32_t)top_bits(suit_mask[s], 5);
    }
    int quad = -1, trips[2] = {-1, -1}, pairs[3] = {-1, -1, -1}, nt = 0, np = 0;
    for (int r = 12; r >= 0; r--) {
        if (counts[r] == 4) quad = r;
        else if (counts[r] == 3) { if (nt < 2) trips[nt++] = r; }
        else if (counts[r] == 2) { if (np < 3) pairs[np++] = r; }
    }
    if (quad >= 0) return (7u << 24) | ((uint32_t)quad << 16) | (uint32_t)top_bits(all & ~(1 << quad), 1);
    if (nt >= 1 && (nt >= 2 || np >= 1)) {
        int pair = nt >= 2 ? trips[1] : pairs[0];
        if (nt >= 2 && np >= 1 && pairs[0] > pair) pair = pairs[0];
        return (6u << 24) | ((uint32_t)trips[0] << 16) | ((uint32_t)pair << 8);
    }
    int sh = straight_high(all);
    if (sh >= 0) return (4u << 24) | (uint32_t)sh;
    if (nt == 1) return (3u << 24) | ((uint32_t)trips[0] << 16) | (uint32_t)top_bits(all & ~(1 << trips[0]), 2);
    if (np >= 2) return (2u << 24) | ((uint32_t)pairs[0] << 20) | ((uint32_t)pairs[1] << 16)
                        | (uint32_t)top_bits(all & ~(1 << pairs[0]) & ~(1 << pairs[1]), 1);
    if (np == 1) return (1u << 24) | ((uint32_t)pairs[0] << 16) | (uint32_t)top_bits(all & ~(1 << pairs[0]), 3);
    return (uint32_t)top_bits(all, 5);
}

/* every two-card combo of a class */
static int combos(int cls, int out[][2]) {
    int row = cls / 13, col = cls % 13, n = 0;
    int hi = 12 - (row < col ? row : col), lo = 12 - (row < col ? col : row);
    for (int a = 0; a < 4; a++) for (int b = 0; b < 4; b++) {
        if (row == col) { if (a < b) { out[n][0] = hi * 4 + a; out[n][1] = hi * 4 + b; n++; } }
        else if (row < col ? a == b : a != b) { out[n][0] = hi * 4 + a; out[n][1] = lo * 4 + b; n++; }
    }
    return n;
}

int main(int argc, char **argv) {
    long samples = argc > 1 ? atol(argv[1]) : 200000;
    static int cmb[169][12][2], ncmb[169];
    for (int k = 0; k < 169; k++) ncmb[k] = combos(k, cmb[k]);
    for (int i = 0; i < 169; i++) for (int j = i; j < 169; j++) {
        int compatible = 0;
        for (int a = 0; a < ncmb[i]; a++) for (int b = 0; b < ncmb[j]; b++) {
            int *x = cmb[i][a], *y = cmb[j][b];
            if (x[0] != y[0] && x[0] != y[1] && x[1] != y[0] && x[1] != y[1]) compatible++;
        }
        double score = 0; long done = 0;
        while (done < samples && compatible) {
            int *x = cmb[i][below(ncmb[i])], *y = cmb[j][below(ncmb[j])];
            if (x[0] == y[0] || x[0] == y[1] || x[1] == y[0] || x[1] == y[1]) continue;
            int used[52] = {0}, h1[7], h2[7];
            used[x[0]] = used[x[1]] = used[y[0]] = used[y[1]] = 1;
            h1[0] = x[0]; h1[1] = x[1]; h2[0] = y[0]; h2[1] = y[1];
            for (int k = 2; k < 7; ) { int c = below(52); if (used[c]) continue; used[c] = 1; h1[k] = h2[k] = c; k++; }
            uint32_t v1 = eval7(h1), v2 = eval7(h2);
            score += v1 > v2 ? 1.0 : v1 == v2 ? 0.5 : 0.0;
            done++;
        }
        printf("%d %d %ld %.4f\n", i, j, done ? (long)(1e6 * score / done + 0.5) : 500000L,
               (double)compatible / ncmb[i]);
    }
    return 0;
}
