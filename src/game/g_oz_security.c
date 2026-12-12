/* Overzealous 2026-11-28: connection-bound shrubbot authentication and
 * observe-only input anomaly evidence. Fingerprints are NOT credentials. */
#include "g_local.h"
#include "../security/oz_crypto.h"
#include <stdint.h>

#define OZ_AUTH_TTL 30000
#define OZ_EVIDENCE 8
struct oz_evidence { int time, flags, samples, timing, clock; };
struct oz_connection {
  char nonce[65], guid[33], fingerprint[65];
  char deviceNonce[65]; int deviceIssued, deviceAsked;
  unsigned char credentialHash[32];
  int purpose, issued, lastRequest, requests, authenticated, fingerprintLogged;
  int windowStart, lastCmd, haveCmd, samples, timing;
  int64_t commandMsec;
  int lastAlert, alerts;
  oz_evidence evidence[OZ_EVIDENCE];
};
static oz_connection connections[MAX_CLIENTS];
static char serverScope[33];
static int scopeReady;

static int guid_text(const char *input,char out[33]) {
  if(!input||strlen(input)!=32)return 0;
  for(int i=0;i<32;++i){char c=input[i];if(c>='A'&&c<='F')c+='a'-'A';out[i]=c;}
  out[32]=0;return OZ_HexValid(out,32);
}
static void tell(int slot,const char *text) { trap_SendServerCommand(slot,va("print \"%s\n\"",text)); }
static void key_name(const char *guid,char out[64]) { Com_sprintf(out,64,"admin-%s",guid); }
/* Overzealous, Arena.ai, 2026-12-06: with g_playerDB 1 (default) the server
 * scope and every admin login key are rows in the player database; key
 * files are only used in legacy mode (g_playerDB 0). */
static int use_db(void) { return G_DB_Enabled()?1:0; }
static int credential(int slot,unsigned char key[32],char guid[33]) {
  char name[64];
  if(slot<0||slot>=MAX_CLIENTS||!g_entities[slot].client||!guid_text(level.clients[slot].pers.cl_guid,guid))return 0;
  if(use_db())return G_DB_Credential(guid,key);
  key_name(guid,name);return OZ_PrivateKey(name,key,0);
}
/* The copy an admin takes to their PC, already named the way /ozauth looks
 * for it: admin-<scope>-<guid>.key. Exclusive; never overwrites. */
static void copy_name(const char *guid,char out[OZ_KEY_NAME_MAX]) { Com_sprintf(out,OZ_KEY_NAME_MAX,"admin-%s-%s",serverScope,guid); }
static void report_copy(const char *guid,const unsigned char key[32],const char *what) {
  char name[OZ_KEY_NAME_MAX],path[2304];copy_name(guid,name);
  if(OZ_WriteKeyFile(name,key,path,sizeof(path)))
    G_Printf("OZ: %s\n  A copy for the admin was written to %s\n  Copy that file privately (SFTP/SCP, never chat or downloads) into the admin's game ozmod folder (the name is already right), "
             "then delete it from the server; the server only uses the database. They then type /ozauth %s in the game console. Lost it? oz_exportkey %s\n",what,path,serverScope,guid);
  else G_Printf("OZ: %s\n  ^3The copy for the admin could not be written (%s). The key is safe in the database; fix that and run oz_exportkey %s\n",what,OZ_PrivateError(),guid);
}
static void proof_text(const char *guid,const char *nonce,char out[192]) {
  Com_sprintf(out,192,"oz-admin-v1:%s:%s:%s",serverScope,guid,nonce);
}
void G_OZ_Reset(int slot) {
  if(slot>=0&&slot<MAX_CLIENTS){OZ_Erase(&connections[slot],sizeof(connections[slot]));return;}
  if(slot!=-1)return;
  OZ_Erase(connections,sizeof(connections));serverScope[0]=0;scopeReady=0;
}
/* Called after G_DB_Init: the scope key comes from the player database
 * (legacy mode: server-scope.key). Reports where everything is kept. */
static char copyNames[64][OZ_KEY_NAME_MAX];
void G_OZ_InitScope(void) {
  unsigned char key[32],hash[32];char hex[65];
  serverScope[0]=0;scopeReady=0;
  int db=use_db();
  if(db?G_DB_ServerKey(key):OZ_PrivateKey("server-scope",key,1)){
    OZ_SHA256(key,32,hash);OZ_Hex(hash,32,hex);memcpy(serverScope,hex,32);serverScope[32]=0;scopeReady=1;
  } else if(db)G_Printf("OZ security: server scope key unavailable (player database not usable: %s); admin authentication fails closed.\n",G_DB_KeyStoreReady()?"read failed":"see the PlayerDB lines above");
  else G_Printf("OZ security: private scope key unavailable (%s); admin authentication fails closed.\n",OZ_PrivateError());
  OZ_Erase(key,32);OZ_Erase(hash,32);
  {
    char dir[2048],note[1024],home[MAX_OSPATH],game[MAX_QPATH];
    if(db&&G_DB_KeyStoreReady())G_Printf("OZ security: login keys, the server scope and all player data are in the player database %s\n",G_DB_Path());
    else if(!db&&OZ_PrivateDir(dir,sizeof(dir)))G_Printf("OZ security: legacy mode (g_playerDB 0): key files are in the mod folder %s\n",dir);
    if(OZ_TakePrivateNotice(note,sizeof(note)))G_Printf("OZ security: %s\n",note);
    if(db){
      int copies=OZ_ListKeyFiles(1,copyNames,(int)(sizeof(copyNames)/sizeof(copyNames[0])));
      if(copies>0&&OZ_PrivateDir(dir,sizeof(dir)))
        G_Printf("OZ security: %d admin key cop%s still in %s (admin-<scope>-<GUID>.key). Once each admin has theirs, delete them from the server; the server does not use them.\n",copies,copies==1?"y is":"ies are",dir);
    }
    trap_Cvar_VariableStringBuffer("fs_homepath",home,sizeof(home));
    trap_Cvar_VariableStringBuffer("fs_game",game,sizeof(game));
    if(home[0]&&game[0]&&OZ_IsModuleFolder(va("%s/%s",home,game))!=1)
      G_Printf("^3Overzealous: the engine writes this mod's config, map-vote and log files to %s/%s, not the mod folder %s. "
               "To keep everything in the mod folder, start the server with +set fs_homepath set to the folder that contains %s.\n",
               home,game,OZ_PrivateDir(dir,sizeof(dir))?dir:"(unknown)",game);
  }
}
/* Ask a freshly connected client for its server-scoped device hash. Called
 * once per connection when g_ozDeviceRecord is on. Failure is silent: a
 * client that cannot read an adapter (or an older client build) simply
 * reports "none" and the server records nothing. */
void G_OZ_AskDevice(int slot) {
  if(slot<0||slot>=MAX_CLIENTS||!g_entities[slot].client)return;
  if(!trap_Cvar_VariableIntegerValue("g_ozDeviceRecord"))return;
  if(!scopeReady)return;
  oz_connection *s=&connections[slot];
  if(s->deviceAsked||g_entities[slot].r.svFlags&SVF_BOT)return;
  unsigned char random[32];
  if(!OZ_Random(random,32))return;
  OZ_Hex(random,32,s->deviceNonce);OZ_Erase(random,32);
  s->deviceIssued=level.time;s->deviceAsked=1;
  trap_SendServerCommand(slot,va("oz_device_challenge %s %s",serverScope,s->deviceNonce));
}

qboolean G_OZ_AdminTrusted(gentity_t *ent) {
  int mode;
  if(!ent)return qtrue;              /* the server console is always trusted */
  if(!G_DB_Healthy())return qfalse;  /* fail closed: no database, no admins */
  mode=trap_Cvar_VariableIntegerValue("g_requireAdminAuth");
  if(!mode)return qtrue;             /* 0: legacy GUID-only, spoofable by design */
  int slot=(int)(ent-g_entities);
  if(slot<0||slot>=MAX_CLIENTS)return qfalse;
  /* 1 (default): the owner ran `ozgrant`/`useredit` in the console, so a GUID
   * holding a level is trusted as-is. No key, no /ozauth, nothing for the
   * player to get wrong. Still refused while the player database is unusable,
   * above, so a broken store cannot silently promote people.
   * Strength: cl_guid is client-supplied, so anyone who learns a granted GUID
   * can claim it. Use mode 2 where that matters.
   * NOTE: do not call G_shrubbot_level() here - it calls back into this
   * function, which would recurse forever. Scan the admin list directly. */
  if(mode!=2){
    /* The grant lives in the player database, so legacy key-file mode
     * (g_playerDB 0) has no grant list to consult: fall through to the
     * login-key path rather than trusting everyone. */
    if(!use_db())goto keyed;
    const char *guid=level.clients[slot].pers.cl_guid;
    if(!guid[0])return qfalse;
    for(int i=0;g_shrubbot_admins[i];++i)
      if(!Q_stricmp(g_shrubbot_admins[i]->guid,guid))return g_shrubbot_admins[i]->level>0?qtrue:qfalse;
    return qfalse;
  }
keyed:
  if(!scopeReady)return qfalse;      /* 2: login-key challenge required */
  oz_connection *s=&connections[slot];
  if(!s->authenticated)return qfalse;
  unsigned char key[32],hash[32];char guid[33];
  int ok=credential(slot,key,guid);
  if(ok){OZ_SHA256(key,32,hash);ok=!strcmp(guid,s->guid)&&OZ_ConstantEqual(hash,s->credentialHash,32);}
  OZ_Erase(key,32);OZ_Erase(hash,32);
  if(!ok)s->authenticated=0;
  return ok?qtrue:qfalse;
}
qboolean G_OZ_ClientCommand(int slot,const char *cmd) {
  int begin=!Q_stricmp(cmd,"oz_auth_begin"),fp=!Q_stricmp(cmd,"oz_fp_begin");
  int authReply=!Q_stricmp(cmd,"oz_auth_reply"),fpReply=!Q_stricmp(cmd,"oz_fp_reply");
  int clear=!Q_stricmp(cmd,"oz_fp_clear");
  int devReply=!Q_stricmp(cmd,"oz_device_reply");
  if(!begin&&!fp&&!authReply&&!fpReply&&!clear&&!devReply)return qfalse;
  /* Overzealous 2026-12-12: the answer to a connect-time device challenge.
   * The nonce must match the one we issued, once, within the TTL. */
  if(devReply){
    if(slot<0||slot>=MAX_CLIENTS||!g_entities[slot].client)return qtrue;
    oz_connection *s=&connections[slot];
    char nonce[128],hash[128],label[64];
    trap_Argv(1,nonce,sizeof(nonce));trap_Argv(2,hash,sizeof(hash));
    label[0]=0;if(trap_Argc()>=4)trap_Argv(3,label,sizeof(label));
    int valid=s->deviceNonce[0]&&!strcmp(nonce,s->deviceNonce)&&
              (int64_t)level.time-s->deviceIssued>=0&&(int64_t)level.time-s->deviceIssued<=OZ_AUTH_TTL;
    s->deviceNonce[0]=0;   /* one answer per challenge, like the auth path */
    if(!valid)return qtrue;
    if(Q_stricmp(hash,"none")){
      if(!OZ_HexValid(hash,64)){G_Printf("OZ device: malformed device hash from slot %d ignored\n",slot);return qtrue;}
      if(!(g_entities[slot].r.svFlags&SVF_BOT))G_DB_Mac(slot,hash,label);
      if(!s->fingerprint[0]){Q_strncpyz(s->fingerprint,hash,sizeof(s->fingerprint));}
    }
    return qtrue;
  }
  if(slot<0||slot>=MAX_CLIENTS||!g_entities[slot].client)return qtrue;
  oz_connection *s=&connections[slot];char a[128],b[128];
  if(clear){G_DB_Fingerprint(slot, "");s->fingerprint[0]=0;if(s->purpose==2){s->purpose=0;s->nonce[0]=0;}return qtrue;}
  if(begin||fp){
    if(s->requests&&(int64_t)level.time-s->lastRequest<5000)return qtrue;
    s->lastRequest=level.time;s->requests=1;s->purpose=0;s->nonce[0]=0;
    trap_Argv(1,a,sizeof(a));
    if(trap_Argc()!=2||!scopeReady||strcmp(a,serverScope)){
      tell(slot,scopeReady?va("OZ server scope: %s. Verify it with the owner before consenting/authenticating.",serverScope):"OZ security unavailable.");return qtrue;
    }
    unsigned char random[32],key[32];char guid[33];
    if(begin&&!credential(slot,key,guid)){tell(slot,"OZ: no private admin credential provisioned for this GUID.");OZ_Erase(key,32);return qtrue;}
    OZ_Erase(key,32);
    if(!OZ_Random(random,32)){tell(slot,"OZ: secure randomness unavailable.");return qtrue;}
    OZ_Hex(random,32,s->nonce);OZ_Erase(random,32);s->purpose=begin?1:2;s->issued=level.time;
    if(begin)trap_SendServerCommand(slot,va("oz_auth_challenge %s %s %s",serverScope,guid,s->nonce));
    else trap_SendServerCommand(slot,va("oz_fp_challenge %s %s",serverScope,s->nonce));
    return qtrue;
  }
  trap_Argv(1,a,sizeof(a));trap_Argv(2,b,sizeof(b));
  if(trap_Argc()!=3||s->purpose!=(authReply?1:2)||!OZ_HexValid(a,64)||!OZ_HexValid(b,64))return qtrue;
  int valid=(int64_t)level.time-s->issued>=0&&(int64_t)level.time-s->issued<=OZ_AUTH_TTL;
  if(fpReply)valid=valid&&OZ_ConstantEqual(a,s->nonce,64);
  /* Consume even failed proofs: one response per challenge, no replay. */
  s->purpose=0;
  if(authReply){
    unsigned char key[32],expected[32],received[32];char guid[33],text[192];
    /* a echoes nonce, b is HMAC. No raw secret crosses game transport. */
    valid=valid&&OZ_ConstantEqual(a,s->nonce,64)&&credential(slot,key,guid);
    if(valid){proof_text(guid,s->nonce,text);OZ_HMAC256(key,text,strlen(text),expected);valid=OZ_Unhex(b,received,32)&&OZ_ConstantEqual(expected,received,32);}
    s->authenticated=valid;
    if(valid){Q_strncpyz(s->guid,guid,sizeof(s->guid));OZ_SHA256(key,32,s->credentialHash);}
    OZ_Erase(key,32);OZ_Erase(expected,32);OZ_Erase(received,32);OZ_Erase(text,sizeof(text));
    tell(slot,valid?"OZ: admin credential verified for this connection.":"OZ: admin proof rejected.");
    G_DB_Event(slot,"admin-auth",valid?"credential verified":"proof rejected");
    G_LogPrintf("OZAuth: slot=%d result=%s\n",slot,valid?"verified":"rejected");
  } else if(valid){
    /* Optional, untrusted correlation only. Never grants privileges or bans. */
    if(!s->fingerprint[0]){Q_strncpyz(s->fingerprint,b,sizeof(s->fingerprint));if(!s->fingerprintLogged){G_LogPrintf("OZFingerprint: slot=%d scope=%s value=%s consent=client-request\n",slot,serverScope,b);s->fingerprintLogged=1;}}
    G_DB_Fingerprint(slot,b);
    tell(slot,"OZ: optional fingerprint received (not an authentication credential).");
  }
  s->nonce[0]=0;return qtrue;
}
/* Startup owner bootstrap: create the admin credential for guid unless one
 * exists. Returns 1 created, 2 already present, 0 unavailable. Prints only
 * the path and filename instructions, never key material. */
int G_OZ_EnsureAdminKey(const char *input) {
  char guid[33],name[64],path[2304];unsigned char key[32];int result=0;
  if(!guid_text(input,guid)||!scopeReady){G_Printf("OZ: owner credential not created (key store unavailable).\n");return 0;}
  if(use_db()){
    result=G_DB_NewCredential(guid,key);
    if(!result)G_Printf("OZ: owner credential unavailable (player database not usable).\n");
    else if(result==1)report_copy(guid,key,va("owner login key created in the player database %s",G_DB_Path()));
    OZ_Erase(key,32);return result;
  }
  key_name(guid,name);
  if(OZ_PrivateKey(name,key,0))result=2;
  else if(OZ_PrivateKey(name,key,2))result=1;
  OZ_Erase(key,32);
  if(!result){G_Printf("OZ: owner credential unavailable (%s).\n",OZ_PrivateError());return 0;}
  if(result==1&&OZ_KeyPath(name,path,sizeof(path)))
    G_Printf("OZ: owner login key created at %s\n  Copy it privately (SFTP/SCP, never chat or downloads) to the owner's PC, named admin-%s-%s.key in their ozmod folder (where the game keeps the mod), then type /ozauth %s in the game console.\n",path,serverScope,guid,serverScope);
  return result;
}
qboolean G_OZ_ConsoleCommand(const char *cmd) {
  int enroll=!Q_stricmp(cmd,"oz_enroll"),revoke=!Q_stricmp(cmd,"oz_revoke");
  int status=!Q_stricmp(cmd,"oz_security"),exportkey=!Q_stricmp(cmd,"oz_exportkey");
  if(!enroll&&!revoke&&!status&&!exportkey)return qfalse;
  if(status){
    G_Printf("OZ scope: %s; requireAdminAuth=%d; detector=observe-only\n",scopeReady?serverScope:"unavailable",trap_Cvar_VariableIntegerValue("g_requireAdminAuth"));
    for(int i=0;i<level.maxclients;++i)if(level.clients[i].pers.connected!=CON_DISCONNECTED){
      oz_connection *s=&connections[i];
      G_Printf("  slot=%d authenticated=%d fingerprint=%s evidence=%d\n",i,G_OZ_AdminTrusted(&g_entities[i])&&s->authenticated,s->fingerprint[0]?s->fingerprint:"declined/unavailable",s->alerts);
      int count=s->alerts<OZ_EVIDENCE?s->alerts:OZ_EVIDENCE;
      for(int j=0;j<count;++j){oz_evidence *e=&s->evidence[j];G_Printf("    t=%d flags=%d samples=%d timing=%d clock=%d\n",e->time,e->flags,e->samples,e->timing,e->clock);}
    }
    return qtrue;
  }
  char arg[128],guid[33],name[64],path[2304];unsigned char key[32];trap_Argv(1,arg,sizeof(arg));
  if(trap_Argc()!=2||!guid_text(arg,guid)){G_Printf("Usage: oz_enroll|oz_revoke|oz_exportkey <32-hex-admin-GUID> (trusted server console only)\n");return qtrue;}
  if(use_db()){
    char copy[OZ_KEY_NAME_MAX];
    if(enroll){
      int r=scopeReady?G_DB_NewCredential(guid,key):0;
      if(r==1)report_copy(guid,key,va("login key for %s created in the player database %s",guid,G_DB_Path()));
      else G_Printf(r==2?"OZ enrollment refused: %s already has a login key (never overwritten). Use oz_exportkey for another copy, or oz_revoke first.\n"
                        :"OZ enrollment failed for %s: player database or server scope unavailable.\n",guid);
    } else if(exportkey){
      if(scopeReady&&G_DB_Credential(guid,key))report_copy(guid,key,va("copy of the login key for %s exported from the player database",guid));
      else G_Printf("OZ export: no login key stored for %s (enroll it with oz_enroll).\n",guid);
    } else {
      int ok=G_DB_DeleteCredential(guid),copyGone=0;
      if(scopeReady){copy_name(guid,copy);copyGone=OZ_DeleteKey(copy);}
      for(int i=0;i<MAX_CLIENTS;++i)if(!Q_stricmp(connections[i].guid,guid))G_OZ_Reset(i);
      G_Printf("OZ revoke: %s%s (online matching sessions cleared).\n",ok?"login key deleted from the player database":"no login key stored",copyGone?"; the copy in the mod folder was deleted too":"");
    }
    OZ_Erase(key,32);return qtrue;
  }
  if(exportkey){G_Printf("OZ export: only available with g_playerDB 1; in legacy mode copy the key file itself.\n");return qtrue;}
  key_name(guid,name);
  if(enroll){
    if(!scopeReady||!OZ_PrivateKey(name,key,2)){G_Printf("OZ enrollment failed: unavailable storage or credential already exists. Never overwritten.\n");OZ_Erase(key,32);return qtrue;}
    OZ_Erase(key,32);OZ_KeyPath(name,path,sizeof(path));
    G_Printf("OZ credential created at %s\nTransfer this binary file privately to the verified admin as admin-%s-%s.key in their ozmod folder. Never send it through game chat/downloads.\n",path,serverScope,guid);
  } else {
    int ok=OZ_DeleteKey(name);
    for(int i=0;i<MAX_CLIENTS;++i)if(!Q_stricmp(connections[i].guid,guid))G_OZ_Reset(i);
    G_Printf("OZ revoke: %s (online matching sessions cleared).\n",ok?"deleted":"not deleted/missing");
  }
  return qtrue;
}
void G_OZ_Observe(int slot,const usercmd_t *cmd) {
  if(slot<0||slot>=MAX_CLIENTS||!cmd||!trap_Cvar_VariableIntegerValue("g_ozObserve"))return;
  gentity_t *ent=&g_entities[slot];oz_connection *s=&connections[slot];
  if(!ent->client||ent->r.svFlags&SVF_BOT||ent->client->pers.connected!=CON_CONNECTED||ent->client->sess.sessionTeam==TEAM_SPECTATOR||(ent->client->ps.pm_flags&PMF_LIMBO)||ent->client->pers.localClient||level.intermissiontime||level.time-level.startTime<5000){s->haveCmd=0;return;}
  if(!s->haveCmd||level.time<s->windowStart){s->haveCmd=1;s->lastCmd=cmd->serverTime;s->windowStart=level.time;s->samples=s->timing=0;s->commandMsec=0;return;}
  int64_t delta=(int64_t)cmd->serverTime-s->lastCmd;
  if(!delta)return; /* normal packet duplication is not evidence */
  s->lastCmd=cmd->serverTime;
  if(s->samples<100000)++s->samples;
  int64_t offset=(int64_t)cmd->serverTime-level.time;
  if((offset>2000||offset< -10000||delta< -500)&&s->timing<100000)++s->timing;
  if(delta>0&&delta<=1000&&s->commandMsec<10000000)s->commandMsec+=delta;
  int64_t elapsed=(int64_t)level.time-s->windowStart;
  if(elapsed<10000)return;
  int clock=s->commandMsec>elapsed+elapsed/3+2000;
  int flags=(s->timing>=8?1:0)|(clock?2:0);
  if(flags&&s->samples>=16&&(!s->alerts||(int64_t)level.time-s->lastAlert>=30000)){
    oz_evidence *e=&s->evidence[s->alerts%OZ_EVIDENCE];e->time=level.time;e->flags=flags;e->samples=s->samples;e->timing=s->timing;e->clock=clock;
    if(s->alerts<1000000)++s->alerts;s->lastAlert=level.time;
    G_LogPrintf("OZObserve: slot=%d flags=%d samples=%d timing=%d clock=%d action=review-only\n",slot,flags,s->samples,s->timing,clock);
    G_DB_Event(slot,"observe-review",va("flags=%d samples=%d timing=%d clock=%d; review-only",flags,s->samples,s->timing,clock));
    /* Constant text only, no user-controlled command/log injection. */
    for(int i=0;i<level.maxclients;++i)if(level.clients[i].pers.connected==CON_CONNECTED&&G_shrubbot_level(&g_entities[i])>0&&G_shrubbot_permission(&g_entities[i],'i'))tell(i,va("OZ observe: slot %d timing anomaly recorded; review only, not proof of cheating.",slot));
  }
  s->windowStart=level.time;s->samples=s->timing=0;s->commandMsec=0;
}
