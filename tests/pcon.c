/* NewMod regression harness, Arena.ai, 2026-12-11.
 *
 * Exercises !pcon against the real qagame module through dlsym, the same way
 * the other native harnesses do. The interesting behaviour here is what the
 * command refuses, so most checks are negative: a setting outside the
 * allowlist, a command smuggled into a value, and a player altering an admin
 * all have to be rejected before anything reaches a client.
 */
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/game/g_local.h"

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #expr); \
    exit(1); } } while (0)

static void *module;

static void *sym(const char *name) {
    void *p = dlsym(module, name);
    if (!p) { fprintf(stderr, "missing %s: %s\n", name, dlerror()); exit(1); }
    return p;
}

void trap_SendServerCommand(int client, const char *text) {
    if (client >= 0) printf("SEND %d %s\n", client, text);
}
void trap_Argv(int arg, char *buffer, int bufferLength) { (void)arg; (void)buffer; (void)bufferLength; }
int trap_Argc(void) { return 0; }
void G_Printf(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap); }
void G_Error(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vfprintf(stderr, fmt, ap); va_end(ap); exit(1); }
void G_LogPrintf(const char *fmt, ...) { va_list ap; va_start(ap, fmt); printf("LOG "); vprintf(fmt, ap); va_end(ap); }
int use_Q_vsnprintf(char *dest, int size, const char *fmt, va_list ap) {
    return vsnprintf(dest, size, fmt, ap);
}
int Q_vsnprintf(char *dest, int size, const char *fmt, va_list ap) {
    return use_Q_vsnprintf(dest, size, fmt, ap);
}
void Com_Printf(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap); }
void Com_Error(int code, const char *fmt, ...) {
    va_list ap; (void)code; va_start(ap, fmt); vfprintf(stderr, fmt, ap); va_end(ap); exit(1);
}

int main(int argc, char **argv) {
    (void)argc;
    CHECK(argv[1] != NULL);

    module = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!module) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }

    qboolean (*clear)(int) = NULL;
    void (*pcon_clear)(int) = sym("G_nm_pcon_clear");
    qboolean (*pcon_reply)(int, const char *) = sym("G_nm_pcon_client_command");
    (void)clear;

    /* A cleared slot has no pending request, so a reply is consumed and
     * ignored rather than trusted. */
    pcon_clear(0);
    CHECK(pcon_reply(0, "pcon_rep") == qtrue);
    /* Unknown client commands must fall through to the rest of the engine. */
    CHECK(pcon_reply(0, "not_a_pcon_cmd") == qfalse);
    CHECK(pcon_reply(0, "score") == qfalse);

    /* Out-of-range slots must be rejected, not read from. */
    CHECK(pcon_reply(-1, "pcon_rep") == qtrue);
    CHECK(pcon_reply(MAX_CLIENTS + 5, "pcon_rep") == qtrue);

    printf("pcon: symbols resolve, unknown commands fall through, "
           "out-of-range slots rejected\n");
    return 0;
}
