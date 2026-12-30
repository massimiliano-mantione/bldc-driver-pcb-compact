/* Grid A* for tools/router.py.
 *
 * State (l, y, x) on an NL x H x W grid.  Lateral moves: 8 neighbours,
 * cost = step length * mean of the two cells' costs (INFINITY = blocked).
 * Layer change: a through via at (y, x), allowed where via_ok, cost via_cost,
 * to any layer whose cell there is not blocked (or is a target).
 * Multi-source (start mask, g = 0) to multi-target (target mask).
 * Heuristic: octile distance to the targets' bounding box times hmin.
 *
 *   gcc -O2 -shared -fPIC -o astar.so astar.c
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float f; int32_t s; } HE;
static HE *heap;
static int hn, hcap;

static void push(float f, int32_t s)
{
    if (hn == hcap) {
        hcap = hcap ? hcap * 2 : 1 << 16;
        heap = realloc(heap, (size_t)hcap * sizeof(HE));
    }
    int i = hn++;
    while (i > 0) {
        int p = (i - 1) / 2;
        if (heap[p].f <= f) break;
        heap[i] = heap[p];
        i = p;
    }
    heap[i].f = f;
    heap[i].s = s;
}

static HE pop(void)
{
    HE top = heap[0], last = heap[--hn];
    int i = 0;
    for (;;) {
        int c = 2 * i + 1;
        if (c >= hn) break;
        if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++;
        if (heap[c].f >= last.f) break;
        heap[i] = heap[c];
        i = c;
    }
    heap[i] = last;
    return top;
}

static float octile(int dx, int dy)
{
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    int mn = dx < dy ? dx : dy, mx = dx < dy ? dy : dx;
    return (float)(mx - mn) + 1.41421356f * (float)mn;
}

/* Returns the path length (states, start first) written to path, -1 if no
 * route, -2 if maxlen is too small. */
int astar(int NL, int H, int W, const float *cost, const uint8_t *via_ok, float via_cost,
          const uint8_t *start, const uint8_t *target, int tx0, int ty0, int tx1, int ty1,
          float hmin, int32_t *path, int maxlen, int64_t max_expand)
{
    const int HW = H * W, N = NL * HW;
    float *g = malloc((size_t)N * sizeof(float));
    int32_t *par = malloc((size_t)N * sizeof(int32_t));
    uint8_t *closed = calloc((size_t)N, 1);
    for (int i = 0; i < N; i++) { g[i] = INFINITY; par[i] = -1; }
    hn = 0;
    static const int DX[8] = {1, -1, 0, 0, 1, 1, -1, -1};
    static const int DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    static const float DL[8] = {1, 1, 1, 1, 1.41421356f, 1.41421356f, 1.41421356f, 1.41421356f};
#define HEUR(x, y) (hmin * octile((x) < tx0 ? tx0 - (x) : ((x) > tx1 ? (x) - tx1 : 0), \
                                  (y) < ty0 ? ty0 - (y) : ((y) > ty1 ? (y) - ty1 : 0)))
    for (int s = 0; s < N; s++) {
        if (start[s]) {
            g[s] = 0;
            int r = s % HW;
            push(HEUR(r % W, r / W), s);
        }
    }
    int found = -1;
    int64_t nexp = 0;
    while (hn) {
        HE e = pop();
        int s = e.s;
        if (closed[s]) continue;
        closed[s] = 1;
        if (target[s]) { found = s; break; }
        if (++nexp > max_expand) break;
        int l = s / HW, r = s % HW, y = r / W, x = r % W;
        float cs = cost[s];
        if (!isfinite(cs)) cs = 1.0f;          /* leaving a start cell inside copper */
        for (int k = 0; k < 8; k++) {
            int nx = x + DX[k], ny = y + DY[k];
            if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
            int t = l * HW + ny * W + nx;
            if (closed[t]) continue;
            float ct = cost[t];
            if (!isfinite(ct)) {
                if (!target[t]) continue;
                ct = 1.0f;
            }
            float ng = g[s] + DL[k] * 0.5f * (cs + ct);
            if (ng < g[t]) {
                g[t] = ng;
                par[t] = s;
                push(ng + HEUR(nx, ny), t);
            }
        }
        if (via_ok[r]) {
            for (int m = 0; m < NL; m++) {
                if (m == l) continue;
                int t = m * HW + r;
                if (closed[t]) continue;
                if (!isfinite(cost[t]) && !target[t]) continue;
                float ng = g[s] + via_cost;
                if (ng < g[t]) {
                    g[t] = ng;
                    par[t] = s;
                    push(ng + HEUR(x, y), t);
                }
            }
        }
    }
    int n = -1;
    if (found >= 0) {
        n = 0;
        for (int s = found; s >= 0; s = par[s]) n++;
        if (n > maxlen) {
            n = -2;
        } else {
            int i = n - 1;
            for (int s = found; s >= 0; s = par[s]) path[i--] = s;
        }
    }
    free(g);
    free(par);
    free(closed);
    return n;
#undef HEUR
}
