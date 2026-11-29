/* Overzealous, Arena.ai, 2026-11-28: sound-file list bounds, literal %
 * filenames, exact buffer-size rejection and file-handle cleanup. */
#include <dlfcn.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/cgame/cg_local.h"
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #x); exit(1); } } while (0)
static char list[8192], error[2048];
static int mode, opened, closed, reads, scripts, percent_seen, expect_error;
static jmp_buf error_jump;
static intptr_t fake_syscall(intptr_t op, ...) {
    va_list ap; intptr_t result = 0;
    va_start(ap, op);
    if (op == CG_FS_FOPENFILE) {
        const char *path = va_arg(ap, const char *);
        fileHandle_t *f = va_arg(ap, fileHandle_t *);
        CHECK(va_arg(ap, intptr_t) == FS_READ);
        ++opened;
        if (!strcmp(path, "sound/scripts/filelist.txt")) {
            *f = 1;
            result = mode == 1 ? 100000 : mode == 3 ? 0 : (int)strlen(list);
        } else {
            ++scripts;
            if (!strcmp(path, "sound/scripts/%n.sounds")) percent_seen = 1;
            *f = 2; result = mode == 2 ? 100000 : 1;
        }
    } else if (op == CG_FS_READ) {
        void *out = va_arg(ap, void *);
        int count = (int)va_arg(ap, intptr_t);
        int f = (int)va_arg(ap, intptr_t);
        ++reads;
        CHECK(count < 100000);
        if (f == 1) { CHECK(count == (int)strlen(list)); memcpy(out, list, count); }
        else { CHECK(f == 2 && count == 1); *(char *)out = ' '; }
    } else if (op == CG_FS_FCLOSEFILE) {
        int f = (int)va_arg(ap, intptr_t); CHECK(f == 1 || f == 2); ++closed;
    } else if (op == CG_ERROR) {
        snprintf(error, sizeof(error), "%s", va_arg(ap, const char *));
        va_end(ap); CHECK(expect_error); longjmp(error_jump, 1);
    } else CHECK(op == CG_PRINT);
    va_end(ap); return result;
}
static void *must(void *h, const char *name) {
    void *p = dlsym(h, name); if (!p) { fprintf(stderr, "%s: %s\n", name, dlerror()); exit(1); } return p;
}
static void reset(int which) {
    mode = which; opened = closed = reads = scripts = percent_seen = 0; error[0] = 0;
}
int main(int argc, char **argv) {
    void *h;
    void (*entry)(intptr_t (*)(intptr_t, ...)), (*init)(void), (*dso)(void);
    int i;
    CHECK(argc == 2); h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL); CHECK(h);
    entry = must(h, "dllEntry"); entry(fake_syscall);
    init = must(h, "CG_SoundInit");
    /* Crash diagnostics must not dereference a fixed i386 ELF base address. */
    dso = must(h, "_Z13linux_dsoinfov"); dso();
    strcpy(list, "%n.sounds ");
    reset(0); init(); CHECK(percent_seen && scripts == 2 && opened == closed);
    for (i = 1; i < 15; ++i) strcat(list, "test.sounds ");
    reset(0); init(); CHECK(scripts == 16 && opened == closed);
    strcat(list, "too_many.sounds "); reset(0); expect_error = 1;
    if (!setjmp(error_jump)) { init(); CHECK(0); }
    CHECK(strstr(error, "Too many sound files") && opened == closed && scripts == 0);
    reset(1);
    if (!setjmp(error_jump)) { init(); CHECK(0); }
    CHECK(strstr(error, "too big") && opened == closed && reads == 0);
    strcpy(list, "test.sounds "); reset(2);
    if (!setjmp(error_jump)) { init(); CHECK(0); }
    CHECK(strstr(error, "too big") && opened == closed && reads == 1);
    expect_error = 0; reset(3); init(); CHECK(opened == closed && reads == 0);
    dlclose(h); puts("cgame sound loader and relocated ELF diagnostics tests passed"); return 0;
}
