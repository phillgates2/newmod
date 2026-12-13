/* NewMod, Arena.ai, 2026-12-11: player-side console control for admins.
 *
 * Oz shipped a !pconexec that ran commands in a player's console. It is not
 * in this repository's source, and the shipped Oz/Jaymod media carries no
 * trace of the name, so this is an independent implementation of the idea
 * rather than a port: same purpose, built to this codebase's own rules.
 *
 * The shape of the feature is forced by the engine. A server cannot write to
 * another machine's console directly, and ET: Legacy has no server command
 * that would let it try. So the exchange runs in three steps:
 *
 *   1. the admin issues !pcon <player> <cvar> <value>
 *   2. the server asks that client's cgame to perform the change
 *   3. the cgame reports back what it read afterwards
 *
 * Step 2 goes over a normal server command and step 3 over a normal client
 * command, which are the only two channels a mod has. That round trip is also
 * what makes the command honest: the admin is told the client's own
 * post-change value rather than being told the change "succeeded".
 *
 * Everything here is deliberately narrow. A blind "run this string in someone
 * else's console" is a remote code execution hole pointed at every player on
 * the server, so:
 *
 *   - only cvars may be written, never commands, so no bind/exec/disconnect
 *   - only a fixed allowlist may be written, chosen to be things that fix a
 *     player's experience without touching their controls or their identity
 *   - a fixed denylist is checked as well, so a mistake in the allowlist
 *     still cannot reach input, network, or video mode settings
 *   - values are type checked and range checked, and may not carry quotes,
 *     backslashes or command separators
 *   - an admin cannot alter an admin of equal or higher level
 *   - requests and replies are both rate limited, and the reply is paired to
 *     the request by a nonce so a stale or replayed one is ignored
 *   - !pcon get reads a value without writing anything
 */

#include "g_local.h"
#include <errno.h>

extern qboolean _shrubbot_admin_higher(gentity_t *admin, gentity_t *victim);

/* One outstanding request per player. */
typedef struct {
	char		nonce[48];
	char		cvar[MAX_CVAR_VALUE_STRING];
	char		value[MAX_CVAR_VALUE_STRING];
	int			issued;			/* level.time the request was sent */
	int			admin;			/* slot that issued it, -1 for console */
	qboolean	pending;
	int			lastIssue;		/* rate limit for !pcon */
	int			lastReply;		/* rate limit for the client reply */
} pcon_state_t;

static pcon_state_t pcon[MAX_CLIENTS];

enum { pcon_numeric, pcon_boolean, pcon_text };

/* Values an admin may set on a player: chosen so that helping someone with a
 * sound, HUD or crosshair problem never requires touching anything that could
 * hijack their input or break their connection. */
typedef struct {
	const char	*name;
	int			type;
	float		min, max;	/* inclusive bounds for numeric and boolean */
} pcon_cvar_t;

static const pcon_cvar_t pcon_cvars[] = {
	/* audio: the most common "I can't hear anything" complaint */
	{ "s_volume",			pcon_numeric,	0.0f,   1.0f  },
	{ "s_musicvolume",		pcon_numeric,	0.0f,   1.0f  },
	/* HUD and visibility */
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
	/* colour, in case a player has made their HUD unreadable */
	{ "con_color",			pcon_text,		0.0f,   0.0f  },
	{ NULL, 0, 0.0f, 0.0f }
};

/* Never settable, even if a future allowlist entry collides with one. This is
 * the belt to the allowlist's braces: a name here is rejected first, so a
 * mistaken addition above cannot expose input binds, the connection itself,
 * video mode changes, or anything that would let an admin act as the player. */
static const char *pcon_denied[] = {
	"bind", "unbind", "exec", "connect", "disconnect", "quit", "vid_restart",
	"r_mode", "r_fullscreen", "r_customwidth", "r_customheight",
	"sensitivity", "m_pitch", "m_yaw", "m_forward", "m_side", "m_filter",
	"cl_allowdownload", "cl_wwwdownload", "cl_maxpackets", "rate",
	"cl_punkbuster", "cl_guid", "cl_language", "cl_anonymous",
	"com_maxfps", "name", "team", "class", "password",
	"say", "say_team", "say_buddy", "vsay", "vsay_team", "vsay_buddy",
	NULL
};

qboolean G_nm_pcon_list(gentity_t *ent);

static void pcon_say(gentity_t *ent, const char *msg) {
	if (ent && ent->client) {
		trap_SendServerCommand(ent - g_entities, va("print \"%s\n\"", msg));
	} else {
		G_Printf("%s\n", msg);
	}
}

/* Exact, case-insensitive lookup. Substring or prefix matching here would let
 * a shortened name resolve, so the comparison is strict. */
static const pcon_cvar_t *pcon_find(const char *name) {
	int i;
	for (i = 0; pcon_denied[i]; ++i) {
		if (!Q_stricmp(name, pcon_denied[i])) return NULL;
	}
	for (i = 0; pcon_cvars[i].name; ++i) {
		if (!Q_stricmp(name, pcon_cvars[i].name)) return &pcon_cvars[i];
	}
	return NULL;
}

/* A cvar name that could carry syntax is not a cvar name. */
static qboolean pcon_name_safe(const char *name) {
	const char *p;
	if (!name[0] || strlen(name) >= MAX_CVAR_VALUE_STRING) return qfalse;
	for (p = name; *p; ++p) {
		if (!isalnum((unsigned char)*p) && *p != '_' && *p != '-') return qfalse;
	}
	return qtrue;
}

/* Validate a proposed value against the entry's type and bounds. */
static qboolean pcon_value_ok(const pcon_cvar_t *def, const char *value,
							  char *err, int errSize) {
	char *end;
	double number;

	if (!value[0]) {
		Com_sprintf(err, errSize, "^9%s requires a value^7", def->name);
		return qfalse;
	}
	if (strlen(value) >= MAX_CVAR_VALUE_STRING) {
		Com_sprintf(err, errSize, "^9that value is too long^7");
		return qfalse;
	}
	/* No quoting and no separators: one cvar, one value, nothing appended. */
	if (strchr(value, ';') || strchr(value, '\n') || strchr(value, '\r') ||
		strchr(value, '"') || strchr(value, '\\')) {
		Com_sprintf(err, errSize, "^9values may not contain quotes, backslashes or separators^7");
		return qfalse;
	}

	if (def->type == pcon_text) return qtrue;

	/* Numeric and boolean entries must be numbers so they can be ranged. */
	errno = 0;
	number = strtod(value, &end);
	if (end == value || *end || errno == ERANGE) {
		Com_sprintf(err, errSize, "^9%s takes a number, not \"%s\"^7",
					def->name, value);
		return qfalse;
	}
	if (number < def->min || number > def->max) {
		Com_sprintf(err, errSize, "^9%s must be between %g and %g^7",
					def->name, def->min, def->max);
		return qfalse;
	}
	return qtrue;
}

/* A fresh nonce per request. The game module has no cryptographic source of
 * its own, and does not need one: the nonce only has to stop an ordinary
 * client pairing a reply with a request it was never sent, and a client
 * cannot observe these inputs. */
static void pcon_make_nonce(pcon_state_t *st) {
	static unsigned int counter = 0;
	unsigned int mixed = (unsigned int)level.time ^ (++counter << 13) ^
						 (unsigned int)(intptr_t)st;
	Com_sprintf(st->nonce, sizeof(st->nonce), "%08x%08x",
				mixed, (unsigned int)(rand() & 0xffffffff));
}

static gentity_t *pcon_find_player(const char *token, char *err, int errSize) {
	int pids[MAX_CLIENT_MATCHES];
	gentity_t *victim;

	if (ClientNumbersFromString((char *)token, pids) != 1) {
		G_MatchOnePlayer(pids, err, errSize);
		return NULL;
	}
	victim = &g_entities[pids[0]];
	if (!victim->client || victim->client->pers.connected != CON_CONNECTED) {
		Com_sprintf(err, errSize, "^9that player is not connected^7");
		return NULL;
	}
	return victim;
}

static void pcon_report(gentity_t *admin, const char *fmt, ...) {
	char text[MAX_STRING_CHARS];
	va_list ap;
	va_start(ap, fmt);
	Q_vsnprintf(text, sizeof(text), fmt, ap);
	va_end(ap);
	pcon_say(admin, text);
}

/* !pcon <player> <cvar> <value>   set a value on a player's client
 * !pcon get <player> <cvar>       read a value from a player's client
 * !pcon list                      show what may be read or set */
qboolean G_nm_pcon(gentity_t *ent, int skiparg) {
	int argc = trap_Argc() - skiparg;
	char a[MAX_CVAR_VALUE_STRING], b[MAX_CVAR_VALUE_STRING], c[MAX_CVAR_VALUE_STRING];
	char err[MAX_STRING_CHARS];
	qboolean isGet = qfalse;
	const pcon_cvar_t *def;
	gentity_t *victim;
	pcon_state_t *st;
	int slot;

	if (argc >= 1) {
		trap_Argv(1 + skiparg, a, sizeof(a));
		if (!Q_stricmp(a, "list")) return G_nm_pcon_list(ent);
	}

	if (argc < 3) {
		pcon_say(ent, "^dpcon usage: ^2!pcon ^9[^3get^9] [^3name|slot#^9] [^3cvar^9] (^hvalue^9)^7");
		pcon_say(ent, "^dsee what may be changed with ^2!pcon list^7");
		return qfalse;
	}

	trap_Argv(1 + skiparg, a, sizeof(a));
	if (!Q_stricmp(a, "get")) {
		isGet = qtrue;
		if (argc < 4) {
			pcon_say(ent, "^dpcon get usage: ^2!pcon get ^9[^3name|slot#^9] [^3cvar^9]^7");
			return qfalse;
		}
		trap_Argv(2 + skiparg, b, sizeof(b));
		trap_Argv(3 + skiparg, c, sizeof(c));
		a[0] = 0;
	} else {
		Q_strncpyz(b, a, sizeof(b));
		trap_Argv(2 + skiparg, c, sizeof(c));
		a[0] = 0;
	}

	victim = pcon_find_player(b, err, sizeof(err));
	if (!victim) {
		pcon_report(ent, "^dpcon: %s", err);
		return qfalse;
	}
	slot = victim - g_entities;

	if (!_shrubbot_admin_higher(ent, victim)) {
		pcon_say(ent, "^dpcon: ^9you cannot change settings for an admin of equal or higher level^7");
		return qfalse;
	}

	if (!pcon_name_safe(c)) {
		pcon_say(ent, "^dpcon: ^9that is not a cvar name^7");
		return qfalse;
	}
	def = pcon_find(c);
	if (!def) {
		pcon_report(ent, "^dpcon: ^9%s^7 is not a setting an admin may change^7", c);
		pcon_say(ent, "^dtype ^2!pcon list^9 to see the list^7");
		return qfalse;
	}

	if (!isGet) {
		/* The value is the last argument; rejoin the remainder so an admin
		 * who pasted "0 0 0" for a colour gets it as one value. */
		int i;
		a[0] = 0;
		for (i = 3 + skiparg; i <= trap_Argc(); ++i) {
			char part[MAX_CVAR_VALUE_STRING];
			trap_Argv(i, part, sizeof(part));
			if (a[0]) Q_strcat(a, sizeof(a), " ");
			Q_strcat(a, sizeof(a), part);
		}
		if (!pcon_value_ok(def, a, err, sizeof(err))) {
			pcon_report(ent, "^dpcon: %s", err);
			return qfalse;
		}
	}

	st = &pcon[slot];
	if (st->lastIssue && level.time - st->lastIssue < 2000) {
		pcon_say(ent, "^dpcon: ^9that player was asked moments ago; wait two seconds^7");
		return qfalse;
	}
	st->lastIssue = level.time;

	if (isGet) {
		st->value[0] = 0;	/* empty value means read, not write */
	} else {
		Q_strncpyz(st->value, a, sizeof(st->value));
	}
	Q_strncpyz(st->cvar, def->name, sizeof(st->cvar));
	pcon_make_nonce(st);
	st->issued = level.time;
	st->admin = (ent && ent->client) ? (int)(ent - g_entities) : -1;
	st->pending = qtrue;

	trap_SendServerCommand(slot, va("pcon_do %s %s \"%s\" %d",
									st->nonce, st->cvar, st->value, isGet ? 1 : 0));

	if (isGet) {
		pcon_report(ent, "^dpcon: asked ^3%s^7 for ^2%s^7",
					victim->client->pers.netname, st->cvar);
	} else {
		pcon_report(ent, "^dpcon: asked ^3%s^7 to set ^2%s ^9= %s^7",
					victim->client->pers.netname, st->cvar, st->value);
	}

	/* Audit. Changing a setting on another player's machine is exactly what
	 * the admin log exists for. */
	G_LogPrintf("pcon: %s asked %s %s %s\n",
				ent && ent->client ? ent->client->pers.netname : "<console>",
				victim->client->pers.netname,
				isGet ? "to read" : "to set",
				st->cvar);
	return qtrue;
}

/* Client reply to a pcon_do. Shape: pcon_rep <nonce> <status> <value ...>
 * status is "ok", or a reason the cgame can give. */
qboolean G_nm_pcon_client_command(int slot, const char *cmd) {
	pcon_state_t *st;
	gentity_t *victim, *admin;
	char nonce[64], status[64], value[MAX_CVAR_VALUE_STRING];

	if (Q_stricmp(cmd, "pcon_rep")) return qfalse;
	if (slot < 0 || slot >= MAX_CLIENTS || !g_entities[slot].client) return qtrue;

	st = &pcon[slot];
	trap_Argv(1, nonce, sizeof(nonce));
	trap_Argv(2, status, sizeof(status));
	value[0] = 0;
	trap_Argv(3, value, sizeof(value));

	/* Rate limit before doing anything expensive or talkative. A client that
	 * spams this cannot use it to flood an admin or the log. */
	if (st->lastReply && level.time - st->lastReply < 500) return qtrue;
	st->lastReply = level.time;

	if (!st->pending) return qtrue;
	if (level.time - st->issued > 10000) { st->pending = qfalse; return qtrue; }
	if (Q_stricmp(nonce, st->nonce)) return qtrue;

	st->pending = qfalse;
	st->nonce[0] = 0;

	victim = &g_entities[slot];
	admin = (st->admin >= 0 && st->admin < MAX_CLIENTS &&
			 g_entities[st->admin].client) ? &g_entities[st->admin] : NULL;

	if (Q_stricmp(status, "ok")) {
		pcon_report(admin, "^dpcon: ^3%s^7 could not change ^2%s^7: ^9%s^7",
					victim->client->pers.netname, st->cvar, status);
	} else {
		pcon_report(admin, "^dpcon: ^3%s^7 has ^2%s ^9= %s^7",
					victim->client->pers.netname, st->cvar, value);
	}
	G_LogPrintf("pcon: %s %s %s %s\n",
				victim->client->pers.netname, st->cvar,
				Q_stricmp(status, "ok") ? "failed:" : "is", value);
	return qtrue;
}

/* Drop any outstanding request when a player leaves, so a late reply from a
 * reused slot cannot be attributed to the new occupant. */
void G_nm_pcon_clear(int slot) {
	if (slot < 0 || slot >= MAX_CLIENTS) return;
	memset(&pcon[slot], 0, sizeof(pcon[slot]));
}

/* !pcon list: what an admin may read and set. */
qboolean G_nm_pcon_list(gentity_t *ent) {
	int i;
	pcon_say(ent, "^dsettings an admin may change on a player:^7");
	for (i = 0; pcon_cvars[i].name; ++i) {
		if (pcon_cvars[i].type == pcon_text) {
			pcon_report(ent, "  ^2%s^9  text", pcon_cvars[i].name);
		} else {
			pcon_report(ent, "  ^2%s^9  %g to %g", pcon_cvars[i].name,
						pcon_cvars[i].min, pcon_cvars[i].max);
		}
	}
	pcon_say(ent, "^dread any of them with ^2!pcon get <player> <cvar>^7");
	return qtrue;
}
