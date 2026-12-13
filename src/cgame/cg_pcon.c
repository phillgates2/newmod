/* NewMod, Arena.ai, 2026-12-11: client half of !pcon.
 *
 * The server cannot touch another machine's cvars, so an admin request
 * arrives here as the server command "pcon_do <nonce> <cvar> "<value>" <get>"
 * and this file performs it, then answers with "pcon_rep <nonce> <status>
 * <value>" so the admin sees the client's own post-change value.
 *
 * There is no general "execute this in the console" path here on purpose. A
 * server that could make a client run arbitrary console syntax could rebind
 * its keys, exec a config, or disconnect it, and any compromised or hostile
 * server would gain that over every player who joined it. The client
 * therefore re-checks everything the server checked, against its own copy of
 * the allowlist, and refuses anything outside it. A malicious server gains
 * nothing beyond writing the handful of settings below, and even then only
 * within the ranges listed.
 *
 * The allowlist is duplicated from the game module rather than shared through
 * a header so that a change on one side cannot silently widen the other; if
 * the two disagree the client refuses, which is the safe direction.
 */

#include "cg_local.h"
#include <errno.h>

enum { pcon_numeric, pcon_boolean, pcon_text };

typedef struct {
	const char	*name;
	int			type;
	float		min, max;
} pcon_cvar_t;

static const pcon_cvar_t pcon_allowed[] = {
	{ "s_volume",			pcon_numeric,	0.0f,   1.0f  },
	{ "s_musicvolume",		pcon_numeric,	0.0f,   1.0f  },
	{ "cg_drawgun",			pcon_boolean,	0.0f,   2.0f  },
	{ "cg_drawcrosshair",	pcon_boolean,	0.0f,   1.0f  },
	{ "cg_crosshairSize",	pcon_numeric,	16.0f, 128.0f },
	{ "cg_crosshairAlpha",	pcon_numeric,	0.0f,   1.0f  },
	{ "cg_crosshairHealth",	pcon_boolean,	0.0f,   1.0f  },
	{ "cg_crosshairPulse",	pcon_boolean,	0.0f,   1.0f  },
	{ "cg_drawFPS",			pcon_boolean,	0.0f,   1.0f  },
	{ "cg_lagometer",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_drawClock",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_viewsize",		pcon_numeric,	50.0f, 100.0f },
	{ "cg_fov",				pcon_numeric,	90.0f, 120.0f },
	{ "cg_thirdperson",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_autoReload",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_autoSwitch",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_drawIcons",		pcon_boolean,	0.0f,   1.0f  },
	{ "cg_teamChatsOnly",	pcon_boolean,	0.0f,   1.0f  },
	{ "con_color",			pcon_text,		0.0f,   0.0f  },
	{ NULL, 0, 0.0f, 0.0f }
};

static const pcon_cvar_t *PCON_Find(const char *name) {
	int i;
	for (i = 0; pcon_allowed[i].name; ++i) {
		if (!Q_stricmp(name, pcon_allowed[i].name)) return &pcon_allowed[i];
	}
	return NULL;
}

/* Values arrive quoted as one field. Strip the quoting and refuse anything
 * that still carries console syntax, so the cvar can only receive a value. */
static qboolean PCON_ParseValue(const pcon_cvar_t *def, const char *raw,
								char *out, int outSize) {
	size_t len;
	char *end;
	double number;

	if (!raw || !raw[0]) {
		if (def->type == pcon_text) { out[0] = 0; return qtrue; }
		return qfalse;
	}
	len = strlen(raw);
	/* Tolerate the surrounding quotes the server used for the single field. */
	if (len >= 2 && raw[0] == '"' && raw[len - 1] == '"') {
		len -= 2;
		if ((int)len >= outSize) return qfalse;
		memcpy(out, raw + 1, len);
		out[len] = 0;
	} else {
		if ((int)len >= outSize) return qfalse;
		Q_strncpyz(out, raw, outSize);
	}

	if (strchr(out, ';') || strchr(out, '\n') || strchr(out, '\r') ||
		strchr(out, '"') || strchr(out, '\\')) return qfalse;

	if (def->type == pcon_text) return qtrue;

	errno = 0;
	number = strtod(out, &end);
	if (end == out || *end || errno == ERANGE) return qfalse;
	if (number < def->min || number > def->max) return qfalse;
	return qtrue;
}

/* Answer the server. The value we send back is read after the write, so a
 * client that clamps or rejects the value reports what actually happened
 * rather than echoing the request. */
static void PCON_Reply(const char *nonce, const char *status, const char *value) {
	char clean[256];
	size_t i;

	if (!value) value = "";
	/* The reply travels as client command tokens, so it must not contain
	 * quotes or newlines that would break the field apart. */
	for (i = 0; value[i] && i < sizeof(clean) - 1; ++i) {
		char ch = value[i];
		clean[i] = (ch == '"' || ch == '\\' || ch == '\n' || ch == '\r') ? ' ' : ch;
	}
	clean[i] = 0;
	trap_SendClientCommand(va("pcon_rep %s %s %s", nonce, status, clean));
}

qboolean CG_PCON_ServerCommand(const char *cmd) {
	const char	*nonce;

	if (Q_stricmp(cmd, "pcon_do")) return qfalse;

	nonce = CG_Argv(1);
	const char	*cvarName = CG_Argv(2);
	const char	*rawValue = CG_Argv(3);
	int			isGet = atoi(CG_Argv(4));
	const pcon_cvar_t *def;
	char		value[MAX_CVAR_VALUE_STRING];
	char		actual[MAX_CVAR_VALUE_STRING];

	if (!nonce[0] || !cvarName[0]) return qtrue;

	/* Refuse to act while not actually connected to this server. */
	if (cgs.clientinfo[cg.clientNum].team < TEAM_AXIS &&
		cgs.clientinfo[cg.clientNum].infoValid == qfalse) {
		PCON_Reply(nonce, "notconnected", "");
		return qtrue;
	}

	def = PCON_Find(cvarName);
	if (!def) {
		PCON_Reply(nonce, "notallowed", "");
		return qtrue;
	}

	if (isGet) {
		trap_Cvar_VariableStringBuffer(def->name, actual, sizeof(actual));
		PCON_Reply(nonce, "ok", actual);
		return qtrue;
	}

	if (!PCON_ParseValue(def, rawValue, value, sizeof(value))) {
		PCON_Reply(nonce, "badvalue", "");
		return qtrue;
	}
	if (def->type == pcon_text && !value[0]) {
		PCON_Reply(nonce, "badvalue", "");
		return qtrue;
	}

	trap_Cvar_Set(def->name, value);
	trap_Cvar_VariableStringBuffer(def->name, actual, sizeof(actual));

	CG_Printf("^2pcon^7: an admin set %s to %s\n", def->name, actual);

	PCON_Reply(nonce, "ok", actual);
	return qtrue;
}
