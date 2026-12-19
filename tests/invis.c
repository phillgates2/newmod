/* NewMod regression harness, Arena.ai, 2026-12-14.
 *
 * Exercises !invis against the real qagame module through dlsym. The
 * behaviour that matters is narrow and worth pinning down:
 *
 *   - a hidden player's entity type is overruled to ET_INVISIBLE after
 *     repeated BG_PlayerStateToEntityState calls
 *   - a visible or dead player's state-sync result is left alone
 *   - a spectator is never touched, because forcing the type there fights
 *     the spectator handling
 *   - disconnecting clears the flag, so a recycled slot cannot come back
 *     invisible
 *
 * ET_INVISIBLE is the engine's own "do not draw this entity" type, so the
 * assertion is really "the cgame will not receive this player as ET_PLAYER".
 *
 * IMPORTANT: this file must be compiled with the same preprocessor macros the
 * module was built with (-DET_LUA -DOMNIBOTS, matching the Makefile defaults).
 * Conditional fields in gclient_t move nmInvisible, so a harness built with a
 * different macro set reads and writes a different offset than the module
 * does, and every assertion fails for a reason that has nothing to do with
 * the code under test.
 */
#include <dlfcn.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/game/g_local.h"

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #expr); \
    exit(1); } } while (0)

static void *module;
static level_locals_t *module_level;
static gentity_t *module_entities;

static void *sym(const char *name) {
    void *p = dlsym(module, name);
    if (!p) { fprintf(stderr, "missing %s: %s\n", name, dlerror()); exit(1); }
    return p;
}

/* The module expects these, and the harness provides the smallest versions
 * that let the invisibility paths run without a real server. */
void trap_SendServerCommand(int client, const char *text) {
    (void)client; (void)text;
}
void trap_Argv(int arg, char *buffer, int bufferLength) {
    (void)arg;
    if (bufferLength > 0) buffer[0] = '\0';
}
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

/* g_local.h declares these as extern. The module defines its own copies, so
 * this file must NOT define them too: doing so leaves the harness writing to
 * a different g_entities than the code under test reads. They are resolved
 * from the loaded module in main() instead. */
#define level       (*module_level)
#define g_entities  (module_entities)

int main(int argc, char **argv) {
    (void)argc;
    CHECK(argv[1] != NULL);

    module = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!module) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }

    module_level = sym("level");
    module_entities = sym("g_entities");

    void (*apply)(gentity_t *) = sym("G_nm_invis_apply");
    void (*clear)(int) = sym("G_nm_invis_clear");
    void (*state_to_entity)(playerState_t *, entityState_t *, int, qboolean) =
        sym("BG_PlayerStateToEntityState");

    /* Stand up four clients: 0 hidden, 1 visible, 2 spectator, 3 hidden then
     * disconnected. */
    memset(g_entities, 0, sizeof(g_entities));
    static gclient_t clients[4];
    memset(clients, 0, sizeof(clients));

    for (int i = 0; i < 4; ++i) {
        g_entities[i].client = &clients[i];
        g_entities[i].client->sess.sessionTeam = TEAM_AXIS;
        g_entities[i].client->ps.clientNum = i;
        g_entities[i].client->ps.pm_type = PM_NORMAL;
        g_entities[i].client->ps.stats[STAT_HEALTH] = 100;
        g_entities[i].s.eType = ET_PLAYER;
    }
    g_entities[2].client->sess.sessionTeam = TEAM_SPECTATOR;

    /* A hidden player must not be sent as ET_PLAYER. */
    clients[0].nmInvisible = qtrue;
    state_to_entity(&clients[0].ps, &g_entities[0].s, 1, qfalse);
    CHECK(g_entities[0].s.eType == ET_PLAYER);
    apply(&g_entities[0]);
    CHECK(g_entities[0].s.eType == ET_INVISIBLE);

    /* End-of-frame and bot synchronization can convert the same player state
     * again after ClientThink. The final per-frame apply must hide it again. */
    state_to_entity(&clients[0].ps, &g_entities[0].s, 2, qfalse);
    CHECK(g_entities[0].s.eType == ET_PLAYER);
    apply(&g_entities[0]);
    CHECK(g_entities[0].s.eType == ET_INVISIBLE);

    /* A visible player must be left alone: apply() must never invent a
     * change for someone who was not hidden. */
    clients[1].nmInvisible = qfalse;
    g_entities[1].s.eType = ET_PLAYER;
    apply(&g_entities[1]);
    CHECK(g_entities[1].s.eType == ET_PLAYER);

    /* ET_INVISIBLE is also the normal state for dead or limbo players. A
     * cleared invis flag must not turn that into a visible ET_PLAYER. */
    clients[1].ps.stats[STAT_HEALTH] = GIB_HEALTH;
    state_to_entity(&clients[1].ps, &g_entities[1].s, 3, qfalse);
    CHECK(g_entities[1].s.eType == ET_INVISIBLE);
    apply(&g_entities[1]);
    CHECK(g_entities[1].s.eType == ET_INVISIBLE);

    /* A spectator is already undrawn; forcing the type would fight the
     * spectator handling in ClientThink. */
    clients[2].nmInvisible = qtrue;
    g_entities[2].s.eType = ET_PLAYER;
    apply(&g_entities[2]);
    CHECK(g_entities[2].s.eType == ET_PLAYER);

    /* Disconnect clears the flag so a recycled slot is not born invisible. */
    clients[3].nmInvisible = qtrue;
    clear(3);
    CHECK(clients[3].nmInvisible == qfalse);

    /* Out-of-range slots must be ignored, not written through. */
    clear(-1);
    clear(MAX_CLIENTS + 5);

    /* A null entity must not crash the per-frame path. */
    apply(NULL);

    /* Clearing a flag and re-applying must restore the visible type, which is
     * what happens on the next ClientThink after !invis off. */
    clients[0].nmInvisible = qfalse;
    state_to_entity(&clients[0].ps, &g_entities[0].s, 4, qfalse);
    apply(&g_entities[0]);
    CHECK(g_entities[0].s.eType == ET_PLAYER);

    printf("invis: hidden players become ET_INVISIBLE, visible players are "
           "untouched, spectators are left alone, disconnect clears the flag\n");
    return 0;
}
