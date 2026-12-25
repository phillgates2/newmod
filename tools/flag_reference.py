#!/usr/bin/env python3
"""Bit-flag ("add the numbers") settings reference for Overzealous.

The meanings are written here by hand; the numeric values are always read
from the C headers, so the tables cannot drift from the code. Run directly to
regenerate docs/server-flags.md; tools/make_manual.py uses the same data for
the PDF manual, and tests/test_flag_reference.py checks completeness.

    python3 tools/flag_reference.py            # writes docs/server-flags.md
    python3 tools/flag_reference.py --check    # exit 1 if the file is stale
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER_GLOBS = ("src/game/*.h", "src/cgame/*.h")
OUTPUT = ROOT / "docs" / "server-flags.md"

# (cvar, default, scope, summary, prefix, [(define, meaning), ...])
# "prefix" is used by the completeness test: every define with that prefix that
# the code actually tests must appear in the list.
SERVER = [
    ("g_medics", "65", "server",
     "Medic behaviour (65 = 1 + 64).", "MEDIC_", [
        ("MEDIC_NOSELFPACKPOISON", "Medics can't use their own health packs to cure poison."),
        ("MEDIC_NOSELFPACK", "Medics can't pick up their own health packs at all."),
        ("MEDIC_REGENRATE21", "Medics regenerate 2 HP/s (1 HP/s above max) instead of 3/2."),
        ("MEDIC_REGENRATE10", "Medics regenerate 1 HP/s (none above max)."),
        ("MEDIC_NOAKIMBO", "Medics can't get akimbo pistols."),
        ("MEDIC_PISTOLONLY", "Medics can't carry or pick up an SMG."),
        ("MEDIC_SYRINGEHEAL", "Medics can heal living teammates with the revive syringe."),
        ("MEDIC_EXTRAHP", "Medics get 12% extra maximum health."),
        ("MEDIC_NOEXTRATEAMHP", "More medics in a team do not raise the team's maximum health."),
        ("MEDIC_NOREGENERATION", "Medics do not regenerate at all."),
        ("MEDIC_MIRRORHEAL", "A medic gains health when a (non-medic) teammate picks up his health pack."),
        ("MEDIC_ALLMAXHP", "Everyone's maximum health is independent of the number of medics."),
        ("MEDIC_FASTRESUSCITATIONING", "Fast revive (was g_fastres)."),
        ("MEDIC_SHAREADRENALINE", "Shared adrenaline syringe (weapon slot 63) for level-4 medics; needs g_adrenaline 256."),
        ("MEDIC_ADRENOTHER_CMD", "/adrenother: a level-4 medic holding the syringe injects the teammate he aims at."),
        ("MEDIC_NOADRENALINE", "Medics never have adrenaline, even with g_adrenaline 256: no needle at spawn or skill-up, "
                               "no /buy adrenaline, no adrenaline pickups, and teammates cannot inject a medic. "
                               "Also disables the shared syringe. Other classes are unaffected."),
    ]),
    ("g_adrenaline", "0", "server (serverinfo A)",
     "Who gets adrenaline and what it does. A class only gets the needle when its bit is set.", "ADF_", [
        ("ADF_NOSPAWN", "Spawn with no needles; get them only from ammo packs or cabinets."),
        ("ADF_NOPACK", "Ammo packs do not contain adrenaline needles."),
        ("ADF_JUSTONE", "Carry at most one needle."),
        ("ADF_NOHEALTH", "Adrenaline does not boost health."),
        ("ADF_NOSTAMINA", "Adrenaline does not boost stamina."),
        ("ADF_EYEGLOW", "Eyes glow red while adrenaline is active."),
        ("ADF_NOHPICK", "No health pickups (packs, cabinets) while adrenaline is active."),
        ("ADF_SOLDIER", "Soldiers get adrenaline."),
        ("ADF_MEDIC", "Medics get adrenaline (unless g_medics has 32768)."),
        ("ADF_ENGINEER", "Engineers get adrenaline."),
        ("ADF_FIELDOPS", "Field ops get adrenaline."),
        ("ADF_COVERTOPS", "Covert ops get adrenaline."),
        ("ADF_HALFDAMAGE", "Players on adrenaline take only half damage."),
    ]),
    ("g_slashKill", "0", "server",
     "Rules for the /kill (suicide) command. Combine at most one charge rule (1, 2 or 4) with any restrictions; without a charge rule you respawn with a full bar.",
     "SLASHKILL_", [
        ("SLASHKILL_HALFCHARGE", "Respawn with half a charge bar after /kill."),
        ("SLASHKILL_ZEROCHARGE", "Respawn with an empty charge bar after /kill."),
        ("SLASHKILL_SAMECHARGE", "Respawn with the charge you had when you used /kill."),
        ("SLASHKILL_NOKILL", "/kill is disabled for players (bots can still use it)."),
        ("SLASHKILL_NOPOISON", "No /kill while poisoned."),
        ("SLASHKILL_NORMALCHARGE", "The charge bar keeps filling normally in limbo after /kill."),
        ("SLASHKILL_NOINFIGHT", "No /kill for 3 seconds after taking damage from anyone (old NQ rule)."),
        ("SLASHKILL_NOFREEZE", "No /kill while frozen."),
        ("SLASHKILL_NOCOMBAT", "No /kill during combat, for everyone (players, admins and bots): for "
                               "g_slashKillCombatTime seconds (default 5) after you damage an enemy or an enemy "
                               "damages you. Covers every weapon including grenades, dynamite, landmines, "
                               "trip mines, artillery, mortar, fire and poison. Teammate, self and world damage "
                               "do not count."),
    ]),
    ("g_friendlyFire", "1", "server (serverinfo)", "Team damage.", "FRIENDLY_FIRE_", [
        ("FRIENDLY_FIRE_NORMAL", "Friendly fire on."),
        ("FRIENDLY_FIRE_HALF", "Friendly fire does half damage."),
        ("FRIENDLY_FIRE_MIRROR", "The attacker takes the same damage he does to a teammate."),
        ("FRIENDLY_FIRE_MOVERS", "Friendly fire also damages your team's vehicles and objects."),
        ("FRIENDLY_FIRE_BOOSTING", "Allow grenade boosting of teammates."),
        ("FRIENDLY_FIRE_NOLANDMINETRIGGER", "Teammates can't trigger your landmines."),
        ("FRIENDLY_FIRE_LANDMINESHURTTEAMMATES", "Landmines hurt teammates."),
    ]),
    ("g_weapons", "0", "server", "Weapon tweaks.", "WPF_", [
        ("WPF_NO_L0_FOPS_BINOCS", "Field ops get binoculars only from Signals level 1."),
        ("WPF_UNDERWATER_SYRINGE", "Syringes work under water."),
        ("WPF_UNDERWATER_PLIERS", "Pliers work under water."),
        ("WPF_TM_AIRSTRIKE_RESTORE_FULL", "A failed or blocked air strike gives back the full charge."),
        ("WPF_TM_AIRSTRIKE_RESTORE_HALF", "A failed or blocked air strike gives back half the charge."),
        ("WPF_LANDMINES_TIMEOUT", "Landmines are kept (and time out) when the owner disconnects or changes team."),
        ("WPF_UNDERWATER_LANDMINES", "Landmines that sink to the ground under water can be armed and defused (the floor does not need surfaceparm landmine)."),
    ]),
    ("g_weaponsOff", "0", "server",
     "Guns to switch off: a set bit takes that weapon out of the game (limbo menu, spawn, pickups, /give, live). "
     "Scoped, deployed and silenced modes follow their base weapon. If every primary of a class is off, it spawns "
     "with its pistol.", "WOF_", [
        ("WOF_KNIFE", "Axis knife."),
        ("WOF_KABAR", "Allied KA-BAR knife."),
        ("WOF_LUGER", "Luger (and the covert ops silenced Luger)."),
        ("WOF_COLT", "Colt .45 (and the silenced Colt)."),
        ("WOF_AKIMBO_LUGERS", "Akimbo Lugers (normal and silenced)."),
        ("WOF_AKIMBO_COLTS", "Akimbo Colts (normal and silenced)."),
        ("WOF_MP40", "MP40."),
        ("WOF_THOMPSON", "Thompson."),
        ("WOF_STEN", "Sten."),
        ("WOF_MP34", "Solothurn S1-100 / MP34 (NQ)."),
        ("WOF_STG44", "StG44 (NQ)."),
        ("WOF_BAR", "Browning Automatic Rifle (NQ), with bipod."),
        ("WOF_VENOM", "Venom (NQ)."),
        ("WOF_MOBILE_MG42", "Mobile MG42, deployed or not."),
        ("WOF_BROWNING", "Browning .30 (NQ), deployed or not."),
        ("WOF_PANZERFAUST", "Panzerfaust."),
        ("WOF_BAZOOKA", "Bazooka (NQ)."),
        ("WOF_FLAMETHROWER", "Flamethrower."),
        ("WOF_MORTAR", "Allied mortar."),
        ("WOF_MORTAR2", "Axis mortar (NQ)."),
        ("WOF_KAR98", "Axis engineer rifle (K43/Kar98). Its rifle grenade is g_weaponsOff2 4."),
        ("WOF_CARBINE", "Allied engineer M1 Garand. Its rifle grenade is g_weaponsOff2 8."),
        ("WOF_GARAND", "Covert ops scoped M1 Garand."),
        ("WOF_K43", "Covert ops scoped K43."),
        ("WOF_FG42", "FG42, scoped or not."),
        ("WOF_SHOTGUN", "Winchester M1897 shotgun (NQ shotgun = Jaymod M97)."),
        ("WOF_JOHNSON", "Johnson M1941 (NQ), scoped or not."),
    ]),
    ("g_weaponsOff2", "4096", "server",
     "Grenades, explosives, tools and moves to switch off, same rules as g_weaponsOff. The default 4096 keeps the "
     "Jaymod molotov off; set 0 (or remove 4096) to turn it on.", "WOF2_", [
        ("WOF2_GRENADE", "Axis stick grenade (the slot stays if molotovs are on, and throws molotovs)."),
        ("WOF2_PINEAPPLE", "Allied frag grenade (same rule)."),
        ("WOF2_GPG40", "Axis rifle grenade."),
        ("WOF2_M7", "Allied rifle grenade."),
        ("WOF2_DYNAMITE", "Dynamite. Careful: dynamite objectives can't be done."),
        ("WOF2_LANDMINE", "Standard landmine type."),
        ("WOF2_BBETTY", "Bouncing Betty landmine type (Jaymod)."),
        ("WOF2_PGAS", "Poison-gas landmine type (Jaymod). With all three mine types off, engineers have no landmines."),
        ("WOF2_SATCHEL", "Covert ops satchel charge and detonator."),
        ("WOF2_TRIPMINE", "Engineer laser tripmine (Jaymod)."),
        ("WOF2_SMOKE_BOMB", "Covert ops smoke grenade."),
        ("WOF2_POISON_GAS", "Covert ops poison-gas grenade (Jaymod)."),
        ("WOF2_MOLOTOV", "Molotov (Jaymod), thrown from the grenade slot: alt-fire with grenades or /nadetype picks frag or molotov. Off by default."),
        ("WOF2_AIRSTRIKE", "Field ops airstrike marker."),
        ("WOF2_ARTILLERY", "Field ops artillery call with binoculars."),
        ("WOF2_BINOCULARS", "Binoculars (this also stops artillery calls)."),
        ("WOF2_SYRINGE", "Medic revive syringe. Careful: nobody can be revived."),
        ("WOF2_ADRENALINE", "Adrenaline syringe."),
        ("WOF2_POISON_SYRINGE", "Poison syringe (NQ)."),
        ("WOF2_ADRENALINE_SHARE", "Adrenaline-share syringe (Jaymod)."),
        ("WOF2_MEDKIT", "Medic health packs."),
        ("WOF2_AMMOPACK", "Field ops ammo packs."),
        ("WOF2_PLIERS", "Engineer pliers. Careful: nothing can be built, repaired, armed or defused."),
        ("WOF2_FOOTKICK", "The kick (NQ)."),
        ("WOF2_THROWING_KNIVES", "Throwing knives with knife alt-fire (NQ)."),
    ]),
    ("g_weaponItems", "1", "server", "Dropped weapons.", "WIF_", [
        ("WIF_DROPMAIN", "Drop the main gun on death."),
        ("WIF_DROPPISTOLS", "Drop pistols on death."),
        ("WIF_PICKUPAMMO", "Picking up a dropped weapon also gives its spare ammo."),
        ("WIF_KEEPWEAPONITEM", "Don't remove empty dropped weapons."),
        ("WIF_KEEPWEAPONITEM2", "Don't remove a dropped weapon if nothing was taken from it."),
        ("WIF_NOGARANDAMMOCLIP", "Don't take the clip from a dropped Garand."),
    ]),
    ("g_unlockWeapons", "0", "server", "Let a class pick up any weapon.", "UNLOCK_WEAPONS_", [
        ("UNLOCK_WEAPONS_SOLDIER", "Soldiers can use any weapon."),
        ("UNLOCK_WEAPONS_MEDIC", "Medics can use any weapon."),
        ("UNLOCK_WEAPONS_ENGINEER", "Engineers can use any weapon."),
        ("UNLOCK_WEAPONS_FIELDOPS", "Field ops can use any weapon."),
        ("UNLOCK_WEAPONS_COVERTOPS", "Covert ops can use any weapon."),
    ]),
    ("g_skills", "0", "server (serverinfo)", "Keep skill rewards when you change class (jp_keepAwards).",
     "JP_KEEP_", [
        ("JP_KEEP_FLAKJACKET", "Keep the engineer level-4 flak jacket."),
        ("JP_KEEP_RECOGNITION", "Keep the field ops level-4 ability to recognise disguised enemies."),
        ("JP_KEEP_ASSASSIN", "Keep the covert ops level-4 backstab bonus."),
        ("JP_KEEP_MINES", "Keep the Battle Sense level-4 landmine spotting."),
    ]),
    ("g_classChange", "0", "server", "Take the class of a dead teammate's body.", "CLASSCHANGE_", [
        ("CLASSCHANGE_ENABLE", "Hold use on a teammate's corpse to switch to its class."),
        ("CLASSCHANGE_KEEPCLASS", "Keep that class on later respawns."),
    ]),
    ("g_asblock", "0", "server", "Air strike blocking.", "ASBLOCK_", [
        ("ASBLOCK_ANNOUNCE", "Announce who blocked an air strike."),
        ("ASBLOCK_EASY", "Easier blocking: a player standing over the canister blocks it."),
        ("ASBLOCK_PLAY_SOUND", "Play a sound when an air strike is blocked."),
        ("ASBLOCK_LVL3_FDOPS_NOBLOCK", "Air strikes from Signals level-3 field ops can't be blocked."),
    ]),
    ("g_goombaFlags", "0", "server", "Jumping on heads (goomba); 0 = off.", "GBF_", [
        ("GBF_ENEMY_ONLY", "Goomba damage hurts enemies only."),
        ("GBF_NO_HOP_DAMAGE", "Short falls (hopping) do no damage to anyone."),
        ("GBF_NO_HOP_TEAMDAMAGE", "Short falls do no damage to teammates."),
        ("GBF_NO_SELF_DAMAGE", "The jumper takes no damage."),
        ("GBF_INSTAGIB", "Real falls always do 500 damage; hops keep their small damage."),
        ("GBF_NO_CORPSE_DAMAGE", "Falling corpses cause no damage."),
    ]),
    ("g_realism", "96", "server (serverinfo R)", "Realism options (96 = 32 + 64).", "REALISM_", [
        ("REALISM_EXTENDED_PRONE", "Slower prone transitions with animations."),
        ("REALISM_NOLADDERGUN", "No shooting on ladders."),
        ("REALISM_COVERT_DISGUISED_HEAD", "A disguised covert ops also takes the victim's head."),
        ("REALISM_AURA_WITH_PVS", "Skill auras only reach players in view (PVS)."),
        ("REALISM_NOLEAN", "Leaning disabled."),
        ("REALISM_NO_AUTO_WEAPON_CHANGE_IF_POISONED", "No automatic weapon switch while poisoned."),
        ("REALISM_MOVER_GIBS_ITEMS", "Vehicles destroy items they drive over."),
        ("REALISM_MOVER_ROTATES_PLAYERS", "Players turn with a rotating vehicle they stand on."),
        ("REALISM_NO_VIEWCHANGE2SPREAD", "Turning does not increase weapon spread."),
        ("REALISM_EASY_DOORS", "Doors that are moving can be reversed."),
    ]),
    ("g_realHead", "1", "server", "Hit boxes.", "REALHEAD_", [
        ("REALHEAD_HEAD", "Use the animated head position for headshots."),
        ("REALHEAD_BONEHITS", "Bone-based hit detection."),
        ("REALHEAD_DEBUG_HEAD", "Debug: show head boxes."),
        ("REALHEAD_DEBUG_LEGS", "Debug: show leg boxes."),
        ("REALHEAD_DEBUG_BODY", "Debug: show body boxes."),
    ]),
    ("g_XPSave", "0", "server", "Keep XP across disconnects and maps.", "XPSF_", [
        ("XPSF_ENABLE", "Save XP when a player disconnects."),
        ("XPSF_NR_MAPRESET", "Don't reset saved XP on map restart."),
        ("XPSF_NR_EVER", "Never reset saved XP."),
        ("XPSF_WIPE_DUP_GUID", "Disconnect a ghost client with the same GUID as a connecting player."),
        ("XPSF_DISABLE_STOPWATCH", "Don't use XP save in stopwatch."),
        ("XPSF_CONVERT", "Convert the old single-file XP save format."),
    ]),
    ("g_XPDecay", "0", "server", "XP decay over time.", "XPDF_", [
        ("XPDF_ENABLE", "Enable XP decay."),
        ("XPDF_NO_DISCONNECT_DECAY", "No decay while disconnected."),
        ("XPDF_NO_CLASS_DECAY", "No decay of your current class's skill."),
        ("XPDF_NO_SPEC_DECAY", "No decay while spectating."),
        ("XPDF_NO_GAMESTATE_DECAY", "Decay only while the game is in progress."),
        ("XPDF_NO_PLAYING_DECAY", "No decay while actively playing."),
        ("XPDF_NO_BS_DECAY", "Battle Sense never decays."),
        ("XPDF_NO_LW_DECAY", "Light Weapons never decays."),
    ]),
    ("g_announcer", "127", "server", "Server announcements (127 = 1 to 64).", "ANNOUNCE_", [
        ("ANNOUNCE_KILLINGSPREES", "Killing sprees."),
        ("ANNOUNCE_DEATHSPREES", "Death sprees."),
        ("ANNOUNCE_MULTIKILL", "Multi-kills."),
        ("ANNOUNCE_FIRSTBLOOD", "First blood."),
        ("ANNOUNCE_FIRSTHEADSHOT", "First headshot."),
        ("ANNOUNCE_KICKSOUND", "Sound when someone is kicked."),
        ("ANNOUNCE_BANSOUND", "Sound when someone is banned."),
        ("ANNOUNCE_PERS_OBJ_MSG_POPUP", "Objective messages with player names in the popup area."),
        ("ANNOUNCE_PERS_OBJ_DISABLED", "No objective messages with player names."),
        ("ANNOUNCE_HPLEFT", "Tell the victim how much health the killer had left."),
    ]),
    ("g_censorPenalty", "1", "server", "What happens to players who use censored words (g_censor).",
     "CNSRPNLTY_", [
        ("CNSRPNLTY_KILL", "Kill (gib unless 4)."),
        ("CNSRPNLTY_KICK", "Kick if the word is in the player's name."),
        ("CNSRPNLTY_NOGIB", "Kill without gibbing."),
        ("CNSRPNLTY_TMPMUTE", "Mute for g_censorMuteTime seconds."),
        ("CNSRPNLTY_XP", "Take g_censorXP XP."),
        ("CNSRPNLTY_BURN", "Set the player on fire."),
        ("CNSRPNLTY_POISON", "Poison the player."),
    ]),
    ("g_disableComplaints", "0", "server", "No team-kill complaints for kills by:", "TKFL_", [
        ("TKFL_MINES", "Landmines."),
        ("TKFL_AIRSTRIKE", "Air strikes and artillery."),
        ("TKFL_MORTAR", "Mortar."),
    ]),
    ("g_voting", "0", "server", "Vote counting.", "VOTEF_", [
        ("VOTEF_USE_TOTAL_VOTERS", "A vote passes on the share of people who voted, not of all players."),
        ("VOTEF_NO_POPULIST_PENALTY", "Votes that pass don't count against vote_limit."),
        ("VOTEF_DISP_CALLER", "Show who called the vote."),
    ]),
    ("g_mapVoteFlags", "0", "server", "Map voting (g_gametype 6).", "MAPVOTE_", [
        ("MAPVOTE_TIE_LEASTPLAYED", "On a tie, pick the map played least recently."),
        ("MAPVOTE_ALT_INTERMISSION", "Alternative intermission (wait for all votes)."),
        ("MAPVOTE_MULTI_VOTE", "Players may vote for several maps."),
        ("MAPVOTE_NO_RANDOMIZE", "Don't shuffle the map list."),
        ("MAPVOTE_NEXTMAP_VOTEMAP", "The nextmap vote starts a map vote."),
    ]),
    ("g_logOptions", "0", "server", "Extra log output.", "LOGOPTS_", [
        ("LOGOPTS_OBIT_CHAT", "Put obituaries in chat."),
        ("LOGOPTS_USERINFO", "Log userinfo changes."),
        ("LOGOPTS_BOTS", "Log bot actions."),
        ("LOGOPTS_CHATS", "Log chat."),
        ("LOGOPTS_PICKUPS", "Log item pickups."),
        ("LOGOPTS_SCRIPTEVENTS", "Log map script events (dynamite planted or defused, objectives)."),
        ("LOGOPTS_GUID", "Log GUIDs."),
        ("LOGOPTS_PRIVMSG", "Log private messages."),
        ("LOGOPTS_REALTIME", "Real-time timestamps."),
        ("LOGOPTS_IP", "Log IP addresses with GUIDs (needs 128)."),
        ("LOGOPTS_LEVELTIME", "Level-time timestamps."),
    ]),
    ("jp_insanity", "0", "server (serverinfo)", "Fun modes.", "JP_INSANITY_", [
        ("JP_INSANITY_SPAWN", "Instant respawn."),
        ("JP_INSANITY_AMMUNITION", "Unlimited ammo."),
        ("JP_INSANITY_MORTARCAM", "Mortar camera."),
        ("JP_INSANITY_MISSILECAM", "Missile camera."),
        ("JP_INSANITY_CHARGEBAR", "Unlimited charge bars (and permanent adrenaline, except medics with g_medics 32768)."),
        ("JP_INSANITY_GUIDED", "Steerable rockets."),
        ("JP_INSANITY_HOMING", "Homing rockets."),
        ("JP_INSANITY_DOGTAGS", "Dog tags can be collected."),
        ("JP_INSANITY_LAUNCH_TK", "Team killers are launched into the air."),
        ("JP_INSANITY_ALLOWBETTING", "Betting."),
        ("JP_INSANITY_ALLOWBUYING", "/buy with credits."),
        ("JP_INSANITY_DYNAKICK", "Dynamite can be kicked."),
        ("JP_INSANITY_KILLERCAM", "Killer camera."),
        ("JP_INSANITY_RIFLENADECAM", "Rifle grenade camera."),
        ("JP_INSANITY_SYRINGEGIBS", "Enemy syringe hits gib instantly."),
    ]),
    ("nq_War", "0", "server", "War mode: everyone spawns with only the enabled weapons and lots of ammo.",
     "WARMODE_", [
        ("WARMODE_ENABLE", "Enable war mode."),
        ("WARMODE_KNIFE", "Knives."),
        ("WARMODE_PANZER", "Panzerfaust / bazooka."),
        ("WARMODE_SNIPER", "Sniper rifles."),
        ("WARMODE_NADE", "Grenades."),
        ("WARMODE_RIFLE", "Rifles."),
        ("WARMODE_FLAMER", "Flamethrowers."),
        ("WARMODE_SHOTGUN", "Shotguns."),
        ("WARMODE_POISON", "Poison syringes."),
        ("WARMODE_SMOKE", "Smoke grenades."),
        ("WARMODE_BINOCS", "Binoculars."),
        ("WARMODE_PLIERS", "Pliers and dynamite."),
    ]),
    ("nq_security", "0", "server (latched)", "Connection security.", "NQS_", [
        ("NQS_DISALLOW_CLIENTS_PB_OFF_CONNECT", "Refuse clients with PunkBuster off."),
        ("NQS_USE_HW_BANS", "Use hardware bans."),
        ("NQS_ENABLE_LOCALHOST_HACK_CHECK", "Reject clients pretending to connect from localhost."),
        ("NQS_DISABLE_DUPLICATE_GUID_KICK", "Don't kick players with a duplicate GUID."),
    ]),
    ("nq_noq", "0", "server (latched)", "NOQ (Lua/SQL admin system) integration.", "NOQ_", [
        ("NOQ_DONT_WRITE", "Don't write the shrubbot file."),
        ("NOQ_DONT_READ_ADMINS", "Don't read admins from the shrubbot file."),
        ("NOQ_DONT_READ_BANS", "Don't read bans from the shrubbot file."),
        ("NOQ_DONT_READ_MUTES", "Don't read mutes from the shrubbot file."),
    ]),
    ("nq_playerspawning", "0", "server", "Spawn points.", "PLAYERSPAWN_", [
        ("PLAYERSPAWN_RANDOM", "Spawn at a random point of the spawn area instead of the closest one."),
    ]),
    ("omnibot_flags", "0", "server", "Omni-bot options (needs a WITH_OMNIBOT build).", "OBF_", [
        ("OBF_DONT_XPSAVE", "No XP save for bots."),
        ("OBF_DONT_MOUNT_TANKS", "Bots can't drive tanks."),
        ("OBF_DONT_MOUNT_GUNS", "Bots can't use mounted guns."),
        ("OBF_DONT_SHOW_BOTCOUNT", "Don't count bots in the server info."),
        ("OBF_GIBBING", "Bots gib enemies that are down."),
        ("OBF_TRIGGER_MINES", "Bots trigger team and spotted mines."),
        ("OBF_SHOVING", "Bots can shove."),
    ]),
    # --- Added 2026-12-11: server cvars the code tests as bit fields but the
    # reference did not list yet. Numeric bits are the literals the code uses.
    ("g_antiwarp", "1", "server", "Warp handling for lagging clients.", "ANTIWARP_", [
        ("ANTIWARP_CMDCORRECT", "Scale movement commands the way PM_CmdScale does, so diagonal movement is not over-counted."),
    ]),
    ("g_debugBullets", "0", "server (debug)", "Bullet debugging. Bit 1 is a flag; values 2, 3 and 4 are thresholds (2 = weapon traces, 3 = plus head boxes, 4 = plus full traces).", "DEBUGBULLETS_", [
        ("DEBUGBULLETS_RAILTRAIL", "Draw each bullet as a red rail trail (bit 1)."),
    ]),
    ("g_debugPlayerHitboxes", "0", "server (debug)", "Draw player hitboxes for debugging.", "HITBOXDEBUG_", [
        ("HITBOXDEBUG_BODY", "Draw the body box (green, bit 1)."),
        ("HITBOXDEBUG_HEAD", "Draw the head box (blue, bit 2)."),
    ]),
    ("g_serverInfo", "1", "server (serverinfo, read-only)", "Which optional entries are advertised in serverinfo.", "SIF_", [
        ("SIF_P", "The P player-count string."),
        ("SIF_PLAYERS", "Players_Axis and Players_Allies."),
        ("SIF_CAMPAIGN_MAPS", "The campaign map list."),
        ("SIF_C", "The C campaign-status string."),
        ("SIF_CHARGE", "Charge times."),
        ("SIF_OPTIMIZED", "The optimised flag."),
    ]),
    ("nq_scriptMode", "0", "server", "No Quarter map-script compatibility switches.", "NQSCRIPT_", [
        ("NQSCRIPT_NQTRIGGER", "Use the NQ versions of the trigger and accum script actions (bit 1)."),
        ("NQSCRIPT_EXACTEVENTS", "Match script events on their exact parameters with a hash compare, as NQ does (bit 2)."),
        ("NQSCRIPT_KEEPENTITYORDER", "Do not run the tag parent after its children, keeping NQ entity ordering (bit 4)."),
    ]),
    ("nq_test", "0", "server (debug)", "Development test switches; leave at 0.", "NQTEST_", [
        ("NQTEST_BIT8", "Test switch read by the weapon code (bit 8)."),
    ]),
    ("g_endAwards", "67108863", "server",
     "Which awards the end-of-map screen hands out. Each bit is one award; the "
     "default 67108863 is every award, so an unmodified server behaves as before. "
     "An award that is switched off shows as \"nobody\" rather than disappearing, so "
     "the remaining awards keep their names. Awards marked * only ever go to the "
     "worst performer, so they are the ones to drop if the server should stay friendly.",
     "ENDAWARD_", [
        ("ENDAWARD_RANKINGOFFICER", "Highest Ranking Officer."),
        ("ENDAWARD_EXPERIENCE", "Highest Experience Points."),
        ("ENDAWARD_FRAGGER", "Highest Fragger (most kills)."),
        ("ENDAWARD_HEADSHOTS", "Most Headshots."),
        ("ENDAWARD_ACCURACY", "Highest Overall Accuracy."),
        ("ENDAWARD_SPREE", "Best Killing Spree."),
        ("ENDAWARD_BOUNTY", "Bounty Hunter (most bounty)."),
        ("ENDAWARD_MAPXP", "Map XP Collector (most XP this map)."),
        ("ENDAWARD_WARHERO", "War Hero (best objective play)."),
        ("ENDAWARD_ENGINEER", "Best Engineer."),
        ("ENDAWARD_MEDIC", "Best Medic."),
        ("ENDAWARD_LIFESAVER", "Life Saver (most revives)."),
        ("ENDAWARD_KNIFE", "Jack the Ripper (most knife kills)."),
        ("ENDAWARD_POISON", "Dr. Overdose (most poison kills)."),
        ("ENDAWARD_EXECUTIONER", "The Executioner (most kills from behind)."),
        ("ENDAWARD_KICK", "Kick Ass (most kick kills)."),
        ("ENDAWARD_GOOMBA", "Super Mario (most goomba stomps)."),
        ("ENDAWARD_PURPLEHEART", "Purple Heart (most deaths, excluding the stunt awards below)."),
        ("ENDAWARD_GRENADIER", "Best Grenadier (most thrown-grenade kills)."),
        ("ENDAWARD_RIFLENADE", "Riflenade Master."),
        ("ENDAWARD_PANZERNOOB", "* Panzernoob (most self/team panzer kills)."),
        ("ENDAWARD_DARWIN", "* Darwin (most accidental deaths)."),
        ("ENDAWARD_NEWTON", "* Isaac Newton (most falling deaths)."),
        ("ENDAWARD_NOFRIENDS", "* I Ain't Got No Friends (most team kills, 5 or more)."),
        ("ENDAWARD_ARTYSPAM", "* Artillery Spammer."),
        ("ENDAWARD_SOULCOLLECTOR", "Soul Collector (most dog tags). Also needs the dog-tag bit in jp_insanity."),
    ]),
]

CLIENT = [
    ("cg_announcer", "1", "client", "Announcer.", "ANNOUNCER_", [
        ("ANNOUNCER_ENABLED", "On (without it nothing is announced)."),
        ("ANNOUNCER_NO_SPREES", "No killing spree, multi-kill, first blood or first headshot announcements."),
        ("ANNOUNCER_OWN_KILLS_ONLY", "Only your own kills (or those of the player you spectate)."),
        ("ANNOUNCER_NO_CP", "No centre-print text."),
        ("ANNOUNCER_NO_SOUND", "No voice."),
    ]),
    ("cg_autoAction", "0", "client", "Automatic actions per map.", "AA_", [
        ("AA_DEMORECORD", "Record a demo."),
        ("AA_SCREENSHOT", "Screenshot at the end of the map."),
        ("AA_STATSDUMP", "Save stats at the end of the map."),
    ]),
    ("cg_drawCrosshairNames", "1", "client", "Names under the crosshair.", "CROSSHAIRNAMES_", [
        ("CROSSHAIRNAMES_ENABLE", "Show names."),
        ("CROSSHAIRNAMES_COLORNAMES", "Coloured names."),
        ("CROSSHAIRNAMES_RANKS", "Show ranks."),
    ]),
    ("cg_drawKillSpree", "2", "client", "Spree display.", "DRAWKILLSPREE_", [
        ("DRAWKILLSPREE_CURRENT", "Current spree."),
        ("DRAWKILLSPREE_KILLS", "Kills."),
        ("DRAWKILLSPREE_BOUNTY", "Bounty."),
        ("DRAWKILLSPREE_DEATHS", "Deaths."),
    ]),
    ("cg_goatSound", "3", "client", "Goat sound for knife kills.", "SOUND_KNIFE", [
        ("SOUND_KNIFE_FRONT", "Front stab."),
        ("SOUND_KNIFE_BACK", "Backstab."),
        ("SOUND_KNIFE_THROW", "Thrown knife."),
    ]),
    ("cg_hitSounds", "1", "client", "Hit sounds.", "HITSOUNDS_", [
        ("HITSOUNDS_ON", "On."),
        ("HITSOUNDS_NOTEAMSHOT", "No sound for team hits."),
        ("HITSOUNDS_NOHEADSHOT", "No headshot sound."),
        ("HITSOUNDS_NOBODYSHOT", "No body-hit sound."),
    ]),
    ("cg_locations", "3", "client", "Location names.", "LOC_", [
        ("LOC_FTEAM", "In the fireteam overlay."),
        ("LOC_CHAT", "In team and voice chat."),
        ("LOC_LANDMINES", "For spotted landmines."),
        ("LOC_KEEPUNKNOWN", "Show 'Unknown' when there is no name."),
        ("LOC_SHOWCOORDS", "Show grid coordinates."),
        ("LOC_SHOWDISTANCE", "Show distance."),
        ("LOC_DEBUG", "Debug output."),
    ]),
    ("cg_popupMessageFilter", "0", "client", "Hide popup messages.", "POPUP_FILTER_", [
        ("POPUP_FILTER_OBJECTIVE", "Objective messages."),
        ("POPUP_FILTER_PICKUPS", "Pickup messages."),
        ("POPUP_FILTER_TEAMJOIN", "Team join messages."),
        ("POPUP_FILTER_CONNECT", "Connect and disconnect messages."),
        ("POPUP_FILTER_MAPINFO", "Map script messages."),
        ("POPUP_FILTER_ENEMYKILLS", "Kills by the enemy team."),
        ("POPUP_FILTER_TEAMKILLS", "Kills by your team."),
        ("POPUP_FILTER_SELFKILLS", "Suicides."),
        ("POPUP_FILTER_OWNKILLS", "Your own kills and deaths."),
        ("POPUP_FILTER_CONSOLEKILLS", "Kill messages in the console."),
    ]),
    ("cg_smallFont", "8", "client", "Use the small font for:", "SMALLFONT_", [
        ("SMALLFONT_CHATS", "Chat."),
        ("SMALLFONT_POPUPS", "Popups."),
        ("SMALLFONT_MISSIONPOPUPS", "Mission popups."),
        ("SMALLFONT_LIMBO", "The limbo menu."),
    ]),
    ("cg_spectator", "3", "client", "Spectator view.", "SPEC_", [
        ("SPEC_PLAYERGLOW", "Players glow in their team colour."),
        ("SPEC_SHOWNAMES", "Show player names."),
    ]),
]

# C variable name -> the cvar name users actually type. The code tests the
# variable, but the setting lives under the registered cvar name.
CVAR_ALIASES = {
    "g_OmniBotFlags": "omnibot_flags",
    "jp_keepAwards": "g_skills",
}

OTHER = [
    ("g_slashKillCombatTime", "5", "Seconds a player counts as \"in combat\" for g_slashKill 256 (1 to 300)."),
    ("z_serverflags", "0", "Internal: 1 = comp settings loaded (set by the server)."),
]


def headers_text():
    return "\n".join(p.read_text(errors="replace") for g in HEADER_GLOBS for p in sorted(ROOT.glob(g)))


def define_values(text=None):
    """NAME -> int for #define NAME <number> and enum NAME = (1<<n)."""
    text = text if text is not None else headers_text()
    vals = {}
    for m in re.finditer(r"^\s*#define\s+([A-Z][A-Z0-9_]+)\s+\(?\s*(0x[0-9A-Fa-f]+|\d+)\s*\)?(?=\s|$)", text, re.M):
        vals.setdefault(m.group(1), int(m.group(2), 0))
    for m in re.finditer(r"^\s*([A-Z][A-Z0-9_]+)\s*=\s*\(\s*1\s*<<\s*(\d+)\s*\)", text, re.M):
        vals.setdefault(m.group(1), 1 << int(m.group(2)))
    return vals


def used_names():
    """Names referenced by code somewhere other than their #define line."""
    used = set()
    for pat in ("src/game/*.c", "src/game/*.cpp", "src/game/*.h", "src/cgame/*.c", "src/cgame/*.h"):
        for p in ROOT.glob(pat):
            for line in p.read_text(errors="replace").splitlines():
                code = line.split("//", 1)[0]
                if re.match(r"\s*#define\s", code) or re.match(r"\s*[A-Z][A-Z0-9_]+\s*=\s*\(", code):
                    code = re.sub(r"^\s*#define\s+\w+", "", code)
                    code = re.sub(r"^\s*[A-Z][A-Z0-9_]+\s*=", "", code)
                used.update(re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", code))
    return used


_USED = None
# Flags the code tests under another name or as a literal.
ALIASES = {"LOC_CHAT": ("LOC_VCHAT", "LOC_TCHAT"), "FRIENDLY_FIRE_NORMAL": ("G_FRIENDLYFIRE",)}


def rows_for(entries, vals):
    global _USED
    if _USED is None:
        _USED = used_names()
    out = []
    for name, meaning in entries:
        if name not in vals:
            raise SystemExit("flag_reference: %s is not defined in the headers" % name)
        if name not in _USED and not any(a in _USED for a in ALIASES.get(name, ())):
            meaning += " *(defined, but has no effect in this build)*"
        out.append((vals[name], name, meaning))
    out.sort(key=lambda r: r[0])
    return out


def all_tables():
    vals = define_values()
    return ([(c, d, s, summ, rows_for(e, vals)) for c, d, s, summ, _p, e in SERVER],
            [(c, d, s, summ, rows_for(e, vals)) for c, d, s, summ, _p, e in CLIENT])


def markdown():
    server, client = all_tables()
    out = ["# Bit-flag settings", "",
           "Generated by `tools/flag_reference.py` from the source headers; do not edit by hand.", "",
           "These cvars are bit fields: add the numbers of the options you want and set the total. "
           "For example `set g_medics 32833` is the default 65 plus 32768 (no adrenaline for medics), and "
           "`set g_slashKill 256` blocks /kill during combat. To check whether an option is on, see whether "
           "its number is part of the total (bitwise AND).", "",
           "## Quick answers", "",
           "| Want | Setting |", "|---|---|",
           "| Medics have no adrenaline | add **32768** to g_medics (default 65 → 32833) |",
           "| Nobody can /kill during combat | add **256** to g_slashKill; length with g_slashKillCombatTime (seconds, default 5) |",
           "| Old NQ rule: no /kill 3 s after being hit | add 64 to g_slashKill |",
           "| Trip mines count as combat | yes, with 256: the mine's owner and the victim are both in combat when it damages an enemy |",
           "| Switch off panzerfaust and bazooka | `set g_weaponsOff 98304` (32768 + 65536) |",
           "| Turn the Jaymod molotov on | `set g_weaponsOff2 0` (default 4096 = molotov off) |",
           "",
           "## Server settings", ""]
    # A single comma-run of 36 links is unreadable and impossible to scan.
    # One link per line in a table gives every cvar its own row with its
    # current default, which is what someone looking up a bit field wants.
    out += ["| Cvar | Default | Summary |", "| --- | ---: | --- |"]
    for cvar, default, _scope, summary, _rows in server:
        out.append("| [%s](#%s) | %s | %s |"
                   % (cvar, cvar.lower(), default, summary.replace("|", "\\|")))
    out.append("")
    for section, tables in (("server", server), ("client", client)):
        if section == "client":
            out += ["## Client (player) settings", "",
                    "Players set these in their own config. A client bit field is "
                    "read by the cgame, so the server cannot change it for them.", ""]
            out += ["| Cvar | Default | Summary |", "| --- | ---: | --- |"]
            for cvar, default, _scope, summary, _rows in tables:
                out.append("| [%s](#%s) | %s | %s |"
                           % (cvar, cvar.lower(), default, summary.replace("|", "\\|")))
            out.append("")
        for cvar, default, scope, summary, rows in tables:
            out += ["### %s" % cvar, "", "%s Default **%s**; %s." % (summary, default, scope), "",
                    "| Value | Name | Effect |", "|---:|---|---|"]
            for v, name, meaning in rows:
                out.append("| %d | `%s` | %s |" % (v, name, meaning.replace("|", "\\|")))
            out.append("")
    out += ["## Related numeric settings", "", "| Cvar | Default | Meaning |", "|---|---|---|"]
    for c, d, m in OTHER:
        out.append("| %s | %s | %s |" % (c, d, m))
    out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    text = markdown()
    if "--check" in sys.argv:
        current = OUTPUT.read_text() if OUTPUT.exists() else ""
        if current != text:
            print("docs/server-flags.md is out of date; run python3 tools/flag_reference.py")
            sys.exit(1)
        print("docs/server-flags.md is up to date")
    else:
        OUTPUT.write_text(text)
        print("wrote", OUTPUT.relative_to(ROOT))
