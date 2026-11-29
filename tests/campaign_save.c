/* Overzealous, Arena.ai, 2026-11-28: malformed packed campaign saves must
 * never index beyond campaign/map arrays or read beyond the file length. */
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/game/q_shared.h"
#include "src/game/bg_public.h"
#include "src/game/g_public.h"
#include "src/cgame/cg_public.h"
#include "src/ui/ui_public.h"
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #x); exit(1); } } while (0)
static unsigned char data[20000];
static int length, offset, closes, missing, open_op, read_op, close_op, print_op;
static intptr_t fake_syscall(intptr_t op, ...) {
    va_list ap;
    intptr_t result = 0;
    va_start(ap, op);
    if (op == open_op) {
        (void)va_arg(ap, const char *);
        *va_arg(ap, fileHandle_t *) = missing ? 0 : 1;
        offset = closes = 0;
        result = missing ? -1 : length;
    } else if (op == read_op) {
        void *out = va_arg(ap, void *);
        int count = (int)va_arg(ap, intptr_t);
        CHECK(count >= 0 && offset + count <= length);
        memcpy(out, data + offset, count); offset += count;
    } else if (op == close_op) {
        CHECK(va_arg(ap, intptr_t) == 1); ++closes;
    } else CHECK(op == print_op);
    va_end(ap);
    return result;
}
static void *must(void *h, const char *name) {
    void *p = dlsym(h, name);
    if (!p) { fprintf(stderr, "%s: %s\n", name, dlerror()); exit(1); }
    return p;
}
static void put_int(int at, unsigned int value) {
    int i; for (i = 0; i < 4; ++i) data[at + i] = (value >> (8 * i)) & 255;
}
static unsigned int profile_hash(const char *profile) {
    unsigned int hash = 0, i;
    for (i = 0; profile[i]; ++i) hash += (unsigned char)profile[i] * (i + 119);
    return hash;
}
static void valid(const char *profile) {
    memset(data, 0, sizeof(data));
    put_int(0, CPS_IDENT); data[4] = CPS_VERSION;
    put_int(5, 1); put_int(9, profile_hash(profile));
    put_int(13, 123); put_int(17, 1); put_int(21, 456);
    length = 25;
}
static void test_module(const char *path, int kind) {
    void *h = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    void (*entry)(intptr_t (*)(intptr_t, ...));
    qboolean (*load)(const char *, cpsFile_t *, const char *);
    struct { unsigned char before[32]; cpsFile_t file; unsigned char after[32]; } *guard;
    int n, i;
    char large_profile[10000];
    CHECK(h);
    open_op = kind == 0 ? G_FS_FOPEN_FILE : kind == 1 ? CG_FS_FOPENFILE : UI_FS_FOPENFILE;
    read_op = kind == 0 ? G_FS_READ : kind == 1 ? CG_FS_READ : UI_FS_READ;
    close_op = kind == 0 ? G_FS_FCLOSE_FILE : kind == 1 ? CG_FS_FCLOSEFILE : UI_FS_FCLOSEFILE;
    print_op = kind == 0 ? G_PRINT : kind == 1 ? CG_PRINT : UI_PRINT;
    entry = must(h, "dllEntry"); entry(fake_syscall);
    { void (*swap_init)(void) = must(h, "Swap_Init"); swap_init(); }
    load = must(h, "BG_LoadCampaignSave");
    guard = malloc(sizeof(*guard)); CHECK(guard);
    memset(guard, 0xa5, sizeof(*guard));
    valid("test"); CHECK(load("save", &guard->file, "TEST") && closes == 1);
    CHECK(guard->file.campaigns[0].maps[0].mapnameHash == 456);
    for (n = 0; n < 25; ++n) {
        valid("test"); length = n;
        CHECK(!load("save", &guard->file, "test") && closes == 1);
        CHECK(guard->file.header.numCampaigns == 0);
    }
    valid("test"); put_int(5, MAX_CAMPAIGNS + 1);
    CHECK(!load("save", &guard->file, "test") && closes == 1);
    valid("test"); put_int(5, 0xffffffffU);
    CHECK(!load("save", &guard->file, "test") && closes == 1);
    valid("test"); put_int(17, MAX_MAPS_PER_CAMPAIGN + 1);
    CHECK(!load("save", &guard->file, "test") && closes == 1);
    valid("test"); put_int(17, 0xffffffffU);
    CHECK(!load("save", &guard->file, "test") && closes == 1);
    valid("test"); data[4] = CPS_VERSION + 1;
    CHECK(!load("save", &guard->file, "test") && closes == 1);
    valid("test"); CHECK(!load("save", &guard->file, "other") && closes == 1);
    /* Valid maximum counts are not rejected; unsigned hash wraps as on i386. */
    memset(large_profile, 'z', sizeof(large_profile) - 1); large_profile[sizeof(large_profile) - 1] = 0;
    valid(large_profile); put_int(5, MAX_CAMPAIGNS); length = 13;
    for (i = 0; i < MAX_CAMPAIGNS; ++i) {
        put_int(length, i); put_int(length + 4, MAX_MAPS_PER_CAMPAIGN); length += 8;
        for (n = 0; n < MAX_MAPS_PER_CAMPAIGN; ++n) { put_int(length, n); length += 4; }
    }
    CHECK(load("save", &guard->file, large_profile) && closes == 1 && offset == length);
    missing = 1; CHECK(!load("save", &guard->file, "test") && closes == 0); missing = 0;
    for (i = 0; i < 32; ++i) CHECK(guard->before[i] == 0xa5 && guard->after[i] == 0xa5);
    free(guard); dlclose(h);
}
int main(int argc, char **argv) {
    int i; CHECK(argc == 4);
    for (i = 1; i < argc; ++i) test_module(argv[i], i - 1);
    puts("game/cgame/ui campaign-save bounds tests passed"); return 0;
}
