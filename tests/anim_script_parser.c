/* Overzealous, Arena.ai, 2026-12-04: run the real game and client animation
 * script parser (BG_AnimParseAnimScript) against the packaged
 * animations/scripts/human_base.script.
 *
 * A server crashed during init with
 *   "BG_IndexForString: unknown token 'anim_mt_revive'
 *    (animations/scripts/human_base.script, line 102)"
 * because the script named a movement type that the parser's string table did
 * not know. Every unknown state, movetype, event, condition or condition value
 * is an ERR_DROP during level load, so this harness parses the whole shipped
 * script through each module and fails with the module's own error text.
 *
 * Some of human_base.anim's #include files live only in the retail etmain
 * pak0.pk3, which is not redistributable and therefore not in this
 * repository. Animation *names* are thus not what this test checks: the
 * harness registers a synthetic animation group that declares every name the
 * script's legs/torso/both commands reference, so everything else the parser
 * resolves is checked against the real module tables. */
#include <dlfcn.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include "src/game/q_shared.h"
#include "src/game/bg_public.h"
#include "src/game/g_public.h"
#include "src/cgame/cg_public.h"

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #x); exit(1); \
} } while (0)

#define SCRIPT_PATH "pak/animations/scripts/human_base.script"
#define SCRIPT_NAME "animations/scripts/human_base.script"
/* any real skeletal animation file; only its presence/format matters */
#define SYNTH_MDX "animations/human/base/meyer.mdx"
#define MAX_TEXT (1 << 20)

static int load_op, read_op, free_op, location_op, print_op, error_op, milliseconds_op;
static int client_module;
static FILE *open_file;
static jmp_buf error_jump;
static int expect_error;
static char error[4096];
static char *group_text, *group_cursor;
static char *(*parse_ext)(char **, qboolean);
static char first_anim[MAX_QPATH];

static intptr_t fake_syscall(intptr_t op, ...) {
    va_list ap;
    intptr_t result = 0;
    va_start(ap, op);
    if (op == load_op) {
        group_cursor = group_text;
        result = 1;
    } else if (op == read_op) {
        pc_token_t *token;
        char *text;
        CHECK(va_arg(ap, intptr_t) == 1);
        token = va_arg(ap, pc_token_t *);
        text = parse_ext(&group_cursor, qtrue);
        memset(token, 0, sizeof(*token));
        snprintf(token->string, sizeof(token->string), "%s", text);
        if ((text[0] >= '0' && text[0] <= '9') || (text[0] == '-' && text[1])) {
            token->type = TT_NUMBER; token->intvalue = atoi(text); token->floatvalue = atof(text);
        }
        result = *text != '\0';
    } else if (op == free_op) {
        CHECK(va_arg(ap, intptr_t) == 1);
    } else if (op == location_op) {
        char *name;
        int *line;
        CHECK(va_arg(ap, intptr_t) == 1);
        name = va_arg(ap, char *);
        line = va_arg(ap, int *);
        strcpy(name, "synthetic animgroup");
        *line = 1;
    } else if (!client_module && op == G_FS_FOPEN_FILE) {
        /* qagame (USE_MDXFILE) loads the referenced .mdx for per-bone hits */
        const char *qpath = va_arg(ap, const char *);
        fileHandle_t *fh = va_arg(ap, fileHandle_t *);
        char path[MAX_QPATH + 8];
        snprintf(path, sizeof(path), "pak/%s", qpath);
        CHECK(!open_file);
        open_file = fopen(path, "rb");
        *fh = 0;
        result = -1;
        if (open_file) {
            fseek(open_file, 0, SEEK_END);
            result = ftell(open_file);
            fseek(open_file, 0, SEEK_SET);
            *fh = 1;
        }
    } else if (!client_module && op == G_FS_READ) {
        void *buffer = va_arg(ap, void *);
        int len = va_arg(ap, int);
        CHECK(open_file && va_arg(ap, int) == 1);
        CHECK(fread(buffer, 1, (size_t)len, open_file) == (size_t)len);
    } else if (!client_module && op == G_FS_FCLOSE_FILE) {
        CHECK(open_file && va_arg(ap, int) == 1);
        fclose(open_file);
        open_file = NULL;
    } else if (op == milliseconds_op) {
        result = -1;
    } else if (op == CG_R_REGISTERMODEL && print_op == CG_PRINT) {
        result = 1;
    } else if (op == error_op) {
        snprintf(error, sizeof(error), "%s", va_arg(ap, const char *));
        va_end(ap);
        if (!expect_error) {
            fprintf(stderr, "animation script parse error: %s\n", error);
            exit(1);
        }
        longjmp(error_jump, 1);
    } else if (op == print_op) {
        const char *msg = va_arg(ap, const char *);
        if (strstr(msg, "ERROR")) {
            fprintf(stderr, "unexpected parser diagnostic: %s", msg);
            exit(1);
        }
    } else {
        fprintf(stderr, "unexpected syscall %ld (print %d)\n", (long)op, print_op);
        CHECK(0);
    }
    va_end(ap);
    return result;
}

static void *must(void *h, const char *name) {
    void *p = dlsym(h, name);
    if (!p) { fprintf(stderr, "%s: %s\n", name, dlerror()); exit(1); }
    return p;
}

static char *read_file(const char *path) {
    FILE *f = fopen(path, "rb");
    char *buf = calloc(1, MAX_TEXT);
    size_t n;
    CHECK(f && buf);
    n = fread(buf, 1, MAX_TEXT - 1, f);
    CHECK(!ferror(f) && feof(f));
    fclose(f);
    buf[n] = '\0';
    return buf;
}

/* Declare every animation the script's commands name, once each. */
static void build_group(const char *script) {
    char *copy = strdup(script), *p = copy, *tok;
    size_t used;
    CHECK(copy);
    group_text = calloc(1, MAX_TEXT);
    CHECK(group_text);
    used = (size_t)snprintf(group_text, MAX_TEXT, "animgroup { animfile \"" SYNTH_MDX "\" {\n");
    while (*(tok = parse_ext(&p, qtrue))) {
        char needle[MAX_QPATH + 4];
        if (strcasecmp(tok, "legs") && strcasecmp(tok, "torso") && strcasecmp(tok, "both")) {
            continue;
        }
        tok = parse_ext(&p, qfalse);
        if (!*tok || strlen(tok) >= MAX_QPATH) {
            continue;
        }
        snprintf(needle, sizeof(needle), "\n%s ", tok);
        if (strstr(group_text, needle)) {
            continue;
        }
        if (!first_anim[0]) {
            snprintf(first_anim, sizeof(first_anim), "%s", tok);
        }
        used += (size_t)snprintf(group_text + used, MAX_TEXT - used, "%s 0 1 0 20 0 0 0\n", tok);
        CHECK(used < MAX_TEXT - 64);
    }
    snprintf(group_text + used, MAX_TEXT - used, "} }\n");
    free(copy);
}

static void parse_with(void *h, const char *text, const char *name,
                       void (*parse)(animModelInfo_t *, animScriptData_t *, const char *, char *)) {
    qboolean (*group)(const char *, animModelInfo_t *) = must(h, "BG_R_RegisterAnimationGroup");
    animModelInfo_t *model = calloc(1, sizeof(*model));
    animScriptData_t *data = calloc(1, sizeof(*data));
    char *buf = strdup(text);
    CHECK(model && data && buf);
    CHECK(group("synthetic.anim", model));
    CHECK(model->numAnimations > 0);
    parse(model, data, name, buf);
    free(buf); free(data); free(model);
}

static void test_module(const char *path, int client) {
    void *h = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    void (*entry)(intptr_t (*)(intptr_t, ...));
    void (*init_weapons)(void);
    void (*parse)(animModelInfo_t *, animScriptData_t *, const char *, char *);
    char *script;
    if (!h) { fprintf(stderr, "%s\n", dlerror()); exit(1); }
    client_module = client;
    load_op = client ? CG_PC_LOAD_SOURCE : BOTLIB_PC_LOAD_SOURCE;
    read_op = client ? CG_PC_READ_TOKEN : BOTLIB_PC_READ_TOKEN;
    free_op = client ? CG_PC_FREE_SOURCE : BOTLIB_PC_FREE_SOURCE;
    location_op = client ? CG_PC_SOURCE_FILE_AND_LINE : BOTLIB_PC_SOURCE_FILE_AND_LINE;
    print_op = client ? CG_PRINT : G_PRINT;
    error_op = client ? CG_ERROR : G_ERROR;
    milliseconds_op = client ? CG_MILLISECONDS : G_MILLISECONDS;
    entry = must(h, "dllEntry");
    entry(fake_syscall);
    parse_ext = must(h, "COM_ParseExt");
    init_weapons = must(h, "BG_InitWeaponStrings");
    parse = must(h, "BG_AnimParseAnimScript");
    init_weapons();

    script = read_file(SCRIPT_PATH);
    build_group(script);

    /* 1. The packaged script must parse cleanly (any ERR_DROP exits). */
    expect_error = 0;
    parse_with(h, script, SCRIPT_NAME, parse);

    /* 2. Every movement type the engine table defines is accepted, including
     * the revive slot under its table name ("RESUSCITATION", which NQ's
     * released media uses; NQ beta 1.0.2 called it anim_mt_revive). */
    {
        static const char *movetypes[] = {"resuscitation", "RESUSCITATION", "radio", "dead", "idle"};
        char fixture[512];
        size_t i;
        for (i = 0; i < sizeof(movetypes) / sizeof(movetypes[0]); ++i) {
            snprintf(fixture, sizeof(fixture),
                     "ANIMATIONS\nSTATE COMBAT\n{\n\t%s\n\t{\n\t\tdefault\n\t\t{\n\t\t\tboth %s\n\t\t}\n\t}\n}\n",
                     movetypes[i], first_anim);
            parse_with(h, fixture, "fixture", parse);
        }
    }

    /* 3. Tokens from the NQ beta media that this engine does not define must
     * still fail closed with the same diagnostic the server printed, so the
     * clean parse in (1) is meaningful. */
    {
        static const char *bad[] = {"anim_mt_revive", "defending", "not_a_movetype"};
        char fixture[512], want[128];
        size_t i;
        expect_error = 1;
        for (i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
            snprintf(fixture, sizeof(fixture),
                     "ANIMATIONS\nSTATE COMBAT\n{\n\t%s\n\t{\n\t\tdefault\n\t\t{\n\t\t\tboth %s\n\t\t}\n\t}\n}\n",
                     bad[i], first_anim);
            snprintf(want, sizeof(want), "unknown token '%s'", bad[i]);
            error[0] = '\0';
            if (!setjmp(error_jump)) {
                parse_with(h, fixture, "fixture", parse);
                CHECK(0);
            }
            CHECK(strstr(error, want));
        }
        expect_error = 0;
    }

    free(script);
    free(group_text);
    group_text = NULL;
    dlclose(h);
}

int main(int argc, char **argv) {
    CHECK(argc == 3);
    test_module(argv[1], 0);
    test_module(argv[2], 1);
    puts("game/cgame animation script parser tests passed");
    return 0;
}
