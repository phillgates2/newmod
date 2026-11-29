/* Overzealous, Arena.ai, 2026-11-28: run the real game/client character
 * parser against packaged assets using a minimal engine token dispatcher. */
#include <dlfcn.h>
#include <limits.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/game/q_shared.h"
#include "src/game/bg_public.h"
#include "src/game/g_public.h"
#include "src/cgame/cg_public.h"

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #x); exit(1); \
} } while (0)

static int load_op, read_op, free_op, location_op, print_op, error_op, milliseconds_op, frees, expect_error;
static jmp_buf error_jump;
static char input[100000], *cursor, error[4096];
static const char *fixture;
static char *(*parse_token)(char **, qboolean);

static intptr_t fake_syscall(intptr_t op, ...) {
    va_list ap;
    intptr_t result = 0;
    va_start(ap, op);
    if (op == load_op) {
        const char *path = va_arg(ap, const char *);
        if (fixture) {
            snprintf(input, sizeof(input), "%s", fixture);
        } else {
            FILE *f = fopen(path, "rb");
            size_t n;
            CHECK(f);
            n = fread(input, 1, sizeof(input) - 1, f);
            CHECK(!ferror(f) && feof(f));
            input[n] = '\0';
            fclose(f);
        }
        cursor = input;
        error[0] = '\0';
        frees = 0;
        result = 1;
    } else if (op == read_op) {
        pc_token_t *token;
        char *text;
        CHECK(va_arg(ap, intptr_t) == 1);
        token = va_arg(ap, pc_token_t *);
        text = parse_token(&cursor, qtrue);
        memset(token, 0, sizeof(*token));
        snprintf(token->string, sizeof(token->string), "%s", text);
        if (text[0] >= '0' && text[0] <= '9') {
            token->type = TT_NUMBER; token->intvalue = atoi(text); token->floatvalue = atof(text);
        }
        result = *text != '\0';
    } else if (op == free_op) {
        CHECK(va_arg(ap, intptr_t) == 1);
        ++frees;
    } else if (op == location_op) {
        char *name;
        int *line;
        CHECK(va_arg(ap, intptr_t) == 1);
        name = va_arg(ap, char *);
        line = va_arg(ap, int *);
        strcpy(name, "character fixture");
        *line = 1;
    } else if (op == milliseconds_op) {
        result = -1; /* keep the loading-screen refresh throttled */
    } else if (op == CG_R_REGISTERMODEL && print_op == CG_PRINT) {
        result = 1;
    } else if (op == error_op) {
        snprintf(error, sizeof(error), "%s", va_arg(ap, const char *));
        va_end(ap);
        CHECK(expect_error);
        longjmp(error_jump, 1);
    } else if (op == print_op) {
        snprintf(error, sizeof(error), "%s", va_arg(ap, const char *));
    } else {
        fprintf(stderr, "unexpected asset syscall %ld (print %d)\n", (long)op, print_op);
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

static void test_module(const char *path, int client) {
    void *h = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    void (*entry)(intptr_t (*)(intptr_t, ...));
    qboolean (*parse)(const char *, bg_characterDef_t *);
    bg_characterDef_t def;
    const char *teams[] = {"axis", "allied"};
    const char *classes[] = {"soldier", "medic", "engineer", "fieldops", "cvops"};
    char file[256], skin[64];
    int t, c;
    CHECK(h);
    load_op = client ? CG_PC_LOAD_SOURCE : BOTLIB_PC_LOAD_SOURCE;
    read_op = client ? CG_PC_READ_TOKEN : BOTLIB_PC_READ_TOKEN;
    free_op = client ? CG_PC_FREE_SOURCE : BOTLIB_PC_FREE_SOURCE;
    location_op = client ? CG_PC_SOURCE_FILE_AND_LINE : BOTLIB_PC_SOURCE_FILE_AND_LINE;
    print_op = client ? CG_PRINT : G_PRINT;
    error_op = client ? CG_ERROR : G_ERROR;
    milliseconds_op = client ? CG_MILLISECONDS : G_MILLISECONDS;
    entry = must(h, "dllEntry");
    entry(fake_syscall);
    parse_token = must(h, "COM_ParseExt");
    parse = must(h, "BG_ParseCharacterFile");
    fixture = NULL;
    for (t = 0; t < 2; ++t) for (c = 0; c < 5; ++c) {
        snprintf(file, sizeof(file), "pak/characters/temperate/%s/%s.char", teams[t], classes[c]);
        memset(&def, 0, sizeof(def));
        CHECK(parse(file, &def));
        CHECK(frees == 1 && !*error);
        CHECK(!strcmp(def.undressedCorpseModel, "models/players/temperate/common/naked.mdm"));
        snprintf(skin, sizeof(skin), "%s_%s", teams[t], classes[c]);
        CHECK(!strcmp(def.undressedCorpseSkin, skin));
        CHECK(*def.mesh && *def.animationGroup && *def.animationScript && *def.hudheadskin);
    }
    /* The compatibility field is optional and case-insensitive. Parsing must
     * continue past it without overwriting the NQ corpse model. */
    fixture = "characterDef { UnDrEsSeDmOdEl live.mdm undressedCorpseModel corpse.mdm skin soldier }";
    memset(&def, 0, sizeof(def));
    CHECK(parse("fixture", &def) && frees == 1 && !*error);
    CHECK(!strcmp(def.undressedCorpseModel, "corpse.mdm") && !strcmp(def.skin, "soldier"));
    fixture = "characterDef { mesh body.mdm }";
    CHECK(parse("fixture", &def) && frees == 1);
    fixture = "characterDef { undressedModel";
    CHECK(!parse("fixture", &def) && frees == 1);
    CHECK(strstr(error, "expected undressedModel filename"));
    fixture = "characterDef { unsupportedModel model.mdm }";
    CHECK(!parse("fixture", &def) && frees == 1);
    CHECK(strstr(error, "unknown token 'unsupportedModel'"));

    fixture = "characterDef { mesh body.mdm";
    CHECK(!parse("fixture", &def) && frees == 1 && strstr(error, "unexpected EOF"));
    fixture = "characterDef { undressedModel }";
    CHECK(!parse("fixture", &def) && frees == 1 && strstr(error, "expected undressedModel filename"));
    {
        char oversized[256];
        memset(oversized, 'x', sizeof(oversized));
        memcpy(oversized, "characterDef { mesh ", 20);
        strcpy(oversized + 20 + MAX_QPATH, " }");
        fixture = oversized;
        CHECK(!parse("fixture", &def) && frees == 1 && strstr(error, "expected mesh filename"));
    }
    {
        bg_character_t *(*get)(int, int) = must(h, "BG_GetCharacter");
        bg_character_t *(*get_ps)(playerState_t *) = must(h, "BG_GetCharacterForPlayerstate");
        playerState_t ps = {0};
        CHECK(get(TEAM_AXIS, -1) == get(TEAM_AXIS, PC_SOLDIER));
        CHECK(get(TEAM_ALLIES, INT_MAX) == get(TEAM_ALLIES, PC_SOLDIER));
        ps.persistant[PERS_TEAM] = TEAM_ALLIES; ps.stats[STAT_PLAYER_CLASS] = NUM_PLAYER_CLASSES;
        CHECK(get_ps(&ps) == get(TEAM_ALLIES, PC_SOLDIER));
    }
    if (client) {
        qboolean (*group)(const char *, animModelInfo_t *) = must(h, "BG_R_RegisterAnimationGroup");
        void (*clear)(void) = must(h, "BG_ClearAnimationPool");
        animModelInfo_t *model = calloc(1, sizeof(*model));
        char *many = calloc(1, sizeof(input));
        int i;
        CHECK(model && many);
        fixture = "animgroup {";
        CHECK(!group("fixture", model) && frees == 1 && strstr(error, "unexpected EOF"));
        fixture = "animgroup { animfile test.mdx { idle 0 1 1 10 0 0 0 } }";
        CHECK(group("fixture", model) && frees == 1 && model->numAnimations == 1);
        strcpy(many, "animgroup { animfile test.mdx { ");
        for (i = 0; i < MAX_MODEL_ANIMATIONS; ++i) strcat(many, "idle 0 1 1 10 0 0 0 ");
        strcat(many, "} }"); fixture = many;
        CHECK(group("fixture", model) && frees == 1 && model->numAnimations == MAX_MODEL_ANIMATIONS);
        strcpy(many + strlen(many) - 3, "idle 0 1 1 10 0 0 0 } }");
        clear();
        CHECK(!group("fixture", model) && frees == 1 && strstr(error, "too many animations"));
        CHECK(model->numAnimations == MAX_MODEL_ANIMATIONS);
        free(model); free(many);
    }
    {
        qboolean (*conditions)(char **, animScriptItem_t *) = must(h, "_Z18BG_ParseConditionsPPcP16animScriptItem_t");
        static animScriptItem_t item;
        char *p = "not_a_condition";
        memset(&item, 0, sizeof(item));
        expect_error = 1;
        if (!setjmp(error_jump)) { conditions(&p, &item); CHECK(0); }
        CHECK(strstr(error, "unknown condition"));
        memset(&item, 0, sizeof(item));
        p = "CROUCHING"; item.numConditions = NUM_ANIM_CONDITIONS;
        if (!setjmp(error_jump)) { conditions(&p, &item); CHECK(0); }
        CHECK(strstr(error, "too many conditions"));
        {
            static const char *bad_values[] = {"ENEMY_TEAM invalid", "HEALTH_LEVEL invalid", "AISTATE invalid", "PLAYERCLASS invalid", "GEN_BITFLAG invalid", "HOLDING invalid"};
            int i;
            for (i = 0; i < 6; ++i) {
                memset(&item, 0, sizeof(item)); p = (char *)bad_values[i];
                if (!setjmp(error_jump)) { conditions(&p, &item); CHECK(0); }
                CHECK(strstr(error, "unknown") || strstr(error, "unexpected"));
            }
        }
        expect_error = 0;
    }
    dlclose(h);
}

int main(int argc, char **argv) {
    CHECK(argc == 3);
    test_module(argv[1], 0);
    test_module(argv[2], 1);
    puts("game/cgame character parser tests passed");
    return 0;
}
