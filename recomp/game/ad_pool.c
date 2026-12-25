/*
 * ad_pool.c – a few threads for the HD picture (docs/notes/hd-art.md, "Speed").
 *
 * ad_parallel(n, fn, ctx) runs fn(ctx, 0 .. n-1) on them and on the caller and returns when all are
 * done. Not to be nested: called from a job it runs the work in place. AD_THREADS=<n> sets the
 * number of threads including the caller (1 = none).
 */
#include "ad_hd.h"

#include <SDL2/SDL.h>
#include <stdio.h>
#include <stdlib.h>

#define MAX_THREADS 8

static void (*s_fn)(void *, int);
static void *s_ctx;
static int s_n, s_threads = -1, s_busy;
static SDL_atomic_t s_next;
static SDL_sem *s_start, *s_done;

static void work(void)
{
    for (int i; (i = SDL_AtomicAdd(&s_next, 1)) < s_n;) s_fn(s_ctx, i);
}
static int SDLCALL worker(void *user)
{
    (void)user;
    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_HIGH);
    for (;;) {
        SDL_SemWait(s_start);
        work();
        SDL_SemPost(s_done);
    }
}
static void start(void)
{
    const char *e = getenv("AD_THREADS");
    int want = e && atoi(e) > 0 ? atoi(e) : SDL_GetCPUCount() / 2;
    if (want > MAX_THREADS) want = MAX_THREADS;
    s_threads = 1;
    if (want < 2 || !(s_start = SDL_CreateSemaphore(0)) || !(s_done = SDL_CreateSemaphore(0))) return;
    while (s_threads < want) {
        SDL_Thread *t = SDL_CreateThread(worker, "ad_hd", NULL);
        if (!t) break;
        SDL_DetachThread(t);
        s_threads++;
    }
    fprintf(stderr, "[ADS] HD picture on %d threads\n", s_threads);
}

void ad_parallel(int n, void (*fn)(void *ctx, int i), void *ctx)
{
    if (s_threads < 0) start();
    int help = n - 1 < s_threads - 1 ? n - 1 : s_threads - 1;
    if (s_busy || help < 1) {
        for (int i = 0; i < n; i++) fn(ctx, i);
        return;
    }
    s_busy = 1;
    s_fn = fn; s_ctx = ctx; s_n = n;
    SDL_AtomicSet(&s_next, 0);
    for (int i = 0; i < help; i++) SDL_SemPost(s_start);
    work();
    for (int i = 0; i < help; i++) SDL_SemWait(s_done);
    s_busy = 0;
}
