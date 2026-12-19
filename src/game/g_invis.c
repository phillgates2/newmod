/* NewMod, Arena.ai, 2026-12-14: admin invisibility.

 * Oz and Jaymod both had an "undead"/invisible style toggle that hid a player
 * from everyone else. NewMod had no such thing, so this is a new feature
 * rather than a port, and it is deliberately small.

 * The engine already has a type meaning "do not draw this entity at all":
 * ET_INVISIBLE, which is what a spectator's body uses and which the cgame
 * skips on sight. A player who is invisible therefore needs no new rendering
 * path, no new shader, and no muzzle-flash special case; they simply are not
 * sent as ET_PLAYER any more.

 * Two things make that safe to do:
 *
 *   - The flag lives on the server (gclient_t.nmInvisible), not on the
 *     client, so a player cannot clear it by editing their config.
 *   - It is re-applied after player-state conversion in ClientThink,
 *     ClientEndFrame, and ClientSpawn. The end-of-frame sync can otherwise
 *     restore ET_PLAYER after ClientThink, while spawn conversions can undo
 *     the change across respawn or limbo transitions.

 * The cost of this approach is that an invisible player is invisible to
 * everyone, including their own team and including someone following them in
 * first person. That is the honest behaviour. Faking team-only visibility
 * would mean leaving ET_PLAYER set and only skipping the draw, which leaves a
 * shadow, a muzzle flash, and a body that can still be hit: a player who looks
 * absent but is not. A hidden player who can be neither seen nor shot is the
 * simple, consistent thing, and it is what the command claims to do.

 * Nothing here touches damage. An invisible player is still in the world, so
 * bullets and grenades still reach them. If an admin wants someone out of the
 * fight entirely, !spec or !putteam is the right tool, not this.
 */

#include "g_local.h"

/* Tell one player, privately, that their visibility changed. A centred print
 * rather than a sound or a popup: this is information, not a punishment. */
static void G_nm_invis_notify(gentity_t *victim, qboolean on) {
	if (!victim || !victim->client) {
		return;
	}
	trap_SendServerCommand(victim - g_entities,
						   va("cp \"^3an admin made you %s to other players\n\"",
							  on ? "invisible" : "visible again"));
}

/* Player-state conversion resets a live player to ET_PLAYER. ClientEndFrame
 * runs after ClientThink for every connected client, including bots, and spawn
 * paths perform additional conversions; reapply after those writes. Spectators
 * keep their normal entity handling. When the flag is clear, leave the
 * converted type untouched (dead and limbo players also use ET_INVISIBLE). */
void G_nm_invis_apply(gentity_t *ent) {
	if (!ent || !ent->client || ent->client->sess.sessionTeam == TEAM_SPECTATOR ||
		!ent->client->nmInvisible) {
		return;
	}
	ent->s.eType = ET_INVISIBLE;
}

/* Drop the flag when a player leaves, so a recycled slot cannot come back
 * invisible. The rest of the client struct is cleared on connect, but being
 * explicit here costs nothing and documents the invariant. */
void G_nm_invis_clear(int clientNum) {
	if (clientNum < 0 || clientNum >= MAX_CLIENTS) {
		return;
	}
	if (g_entities[clientNum].client) {
		g_entities[clientNum].client->nmInvisible = qfalse;
	}
}

/* !invis                    list who is currently invisible
 * !invis <player>           hide that player
 * !invis <player> off       show them again */
static void G_nm_invis_list(gentity_t *ent) {
	int i, shown = 0;

	for (i = 0; i < level.maxclients; ++i) {
		gentity_t *vic = &g_entities[i];
		if (!vic->client || !vic->client->nmInvisible) {
			continue;
		}
		if (vic->client->sess.sessionTeam == TEAM_SPECTATOR) {
			continue;
		}
		SP(va("^dinvis: ^2%s^9 slot ^3%d^7\n", vic->client->pers.netname, i));
		++shown;
	}
	if (!shown) {
		SP("^dinvis: ^9nobody is invisible^7\n");
	}
}

qboolean G_nm_invis(gentity_t *ent, int skiparg) {
	int argc = trap_Argc() - skiparg;
	char target[MAX_NAME_LENGTH], mode[MAX_NAME_LENGTH];
	gentity_t *victim;
	qboolean on = qtrue;
	int pids[MAX_CLIENT_MATCHES];
	char err[MAX_STRING_CHARS];

	/* With no argument, report state instead of guessing at a target. */
	if (argc < 1) {
		G_nm_invis_list(ent);
		return qtrue;
	}

	trap_Argv(1 + skiparg, target, sizeof(target));

	if (argc >= 2) {
		trap_Argv(2 + skiparg, mode, sizeof(mode));
		if (!Q_stricmp(mode, "off") || !Q_stricmp(mode, "0") ||
			!Q_stricmp(mode, "show") || !Q_stricmp(mode, "visible")) {
			on = qfalse;
		} else if (Q_stricmp(mode, "on") && Q_stricmp(mode, "1") &&
				   Q_stricmp(mode, "hide") && Q_stricmp(mode, "invisible")) {
			SP(va("^dinvis: ^9'%s^9' is not a mode; use 'on' or 'off'^7\n", mode));
			return qfalse;
		}
	}

	/* Exactly one player, by name or slot. Ambiguity is an error rather than
	 * a guess: hiding the wrong person is not something to get wrong. */
	if (ClientNumbersFromString((char *)target, pids) != 1) {
		G_MatchOnePlayer(pids, err, sizeof(err));
		SP(va("^dinvis: %s^7\n", err));
		return qfalse;
	}

	victim = &g_entities[pids[0]];
	if (!victim->client || victim->client->pers.connected != CON_CONNECTED) {
		SP("^dinvis: ^9that player is not connected^7\n");
		return qfalse;
	}

	if (victim->client->sess.sessionTeam == TEAM_SPECTATOR) {
		SP("^dinvis: ^9that player is spectating; there is nothing to hide^7\n");
		return qfalse;
	}

	/* A junior admin cannot remove a senior one from the game unseen. This is
	 * the same guard !pcon uses, for the same reason. */
	if (ent && victim != ent && _shrubbot_admin_higher(ent, victim)) {
		SP("^dinvis: ^9you cannot hide an admin of equal or higher level^7\n");
		return qfalse;
	}

	if (on == victim->client->nmInvisible) {
		SP(va("^dinvis: ^2%s^9 is already %s^7\n", victim->client->pers.netname,
			  on ? "invisible" : "visible"));
		return qtrue;
	}

	victim->client->nmInvisible = on;

	/* Apply at once rather than waiting for the next think, so the change is
	 * visible (or not) on this very frame. */
	G_nm_invis_apply(victim);
	G_nm_invis_notify(victim, on);

	if (victim == ent) {
		SP(va("^dinvis: ^9you are now %s to other players^7\n",
			  on ? "invisible" : "visible"));
	} else {
		SP(va("^dinvis: ^2%s^9 is now %s to other players^7\n",
			  victim->client->pers.netname, on ? "invisible" : "visible"));
	}

	G_LogPrintf("invis: %s made %s (%d) %s\n",
				(ent && ent->client) ? ent->client->pers.netname : "console",
				victim->client->pers.netname, pids[0],
				on ? "invisible" : "visible");

	return qtrue;
}
