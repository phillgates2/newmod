/* Overzealous 2026-11-28. No automatic credential use or hardware reads.
 * Player must explicitly invoke a local command each map/connection. */
#include "cg_local.h"
#include "../security/oz_crypto.h"
static char pendingScope[33];
static int pendingPurpose,pendingTime;
void CG_OZ_Reset(void) { pendingScope[0]=0;pendingPurpose=0;pendingTime=0; }
qboolean CG_OZ_ConsoleCommand(const char *cmd) {
  int auth=!Q_stricmp(cmd,"ozauth"),fp=!Q_stricmp(cmd,"ozfingerprint");
  if(!auth&&!fp)return qfalse;
  CG_OZ_Reset();
  if(cg.demoPlayback){CG_Printf("OZ: unavailable during demo playback.\n");return qtrue;}
  char arg[128];trap_Argv(1,arg,sizeof(arg));
  if(fp&&!Q_stricmp(arg,"off")){trap_SendClientCommand("oz_fp_clear");CG_Printf("OZ: connection fingerprint cleared; prior server logs are not erased.\n");return qtrue;}
  if(trap_Argc()!=2||!OZ_HexValid(arg,32)){
    CG_Printf(auth?"Usage: ozauth <verified-server-scope>. Uses your privately provisioned admin key, never a hardware ID.\n":"OPT-IN: ozfingerprint <verified-server-scope> consents to reading a network MAC, sending only a scoped keyed hash, and server logging that hash. Optional and spoofable. ozfingerprint off clears connection state.\n");
    trap_SendClientCommand(auth?"oz_auth_begin query":"oz_fp_begin query");return qtrue;
  }
  Q_strncpyz(pendingScope,arg,sizeof(pendingScope));pendingPurpose=auth?1:2;pendingTime=trap_Milliseconds();
  trap_SendClientCommand(va("%s %s",auth?"oz_auth_begin":"oz_fp_begin",pendingScope));
  return qtrue;
}
qboolean CG_OZ_ServerCommand(const char *cmd) {
  int auth=!Q_stricmp(cmd,"oz_auth_challenge"),fp=!Q_stricmp(cmd,"oz_fp_challenge");
  /* Overzealous 2026-12-12: the server asks for the scoped device hash on
   * connect (g_ozDeviceRecord). No local command is required for this path;
   * the value is a server-scoped HMAC, never the raw MAC, so it cannot be
   * used to track a player across servers. */
  if(!Q_stricmp(cmd,"oz_device_challenge")){
    char scope[128],nonce[128],reply[65],label[64];
    if(cg.demoPlayback)return qtrue;
    trap_Argv(1,scope,sizeof(scope));trap_Argv(2,nonce,sizeof(nonce));
    if(trap_Argc()!=3||!OZ_HexValid(scope,32)||!OZ_HexValid(nonce,64))return qtrue;
    if(!OZ_DeviceFingerprintEx(scope,reply,label,sizeof(label)))
      trap_SendClientCommand(va("oz_device_reply %s none",nonce));
    else {
      /* label is an interface name: letters, digits and a little punctuation */
      char safe[64];int i=0;
      for(;label[i]&&i<(int)sizeof(safe)-1;++i){char c=label[i];safe[i]=(c>32&&c<127&&c!='"'&&c!='\\')?c:'_';}
      safe[i]=0;
      trap_SendClientCommand(va("oz_device_reply %s %s %s",nonce,reply,safe[0]?safe:"-"));
      OZ_Erase(reply,sizeof(reply));
    }
    return qtrue;
  }
  if(!auth&&!fp)return qfalse;
  if(cg.demoPlayback||pendingPurpose!=(auth?1:2))return qtrue;
  char scope[128],guid[128],nonce[128],name[128],text[192],reply[65];
  trap_Argv(1,scope,sizeof(scope));
  if(auth){trap_Argv(2,guid,sizeof(guid));trap_Argv(3,nonce,sizeof(nonce));}
  else {guid[0]=0;trap_Argv(2,nonce,sizeof(nonce));}
  int64_t elapsed=(int64_t)trap_Milliseconds()-pendingTime;
  int valid=elapsed>=0&&elapsed<=30000&&trap_Argc()==(auth?4:3)&&!strcmp(scope,pendingScope)&&OZ_HexValid(scope,32)&&OZ_HexValid(nonce,64)&&(!auth||OZ_HexValid(guid,32));
  CG_OZ_Reset(); /* consume local consent, including malformed challenges */
  if(!valid)return qtrue;
  if(auth){
    unsigned char key[32],digest[32];
    Com_sprintf(name,sizeof(name),"admin-%s-%s",scope,guid);
    if(!OZ_PrivateKey(name,key,0)){
      char path[2304];
      if(OZ_KeyPath(name,path,sizeof(path)))CG_Printf("OZ: no readable private admin key for this server/GUID (looked for %s: %s). Ask the owner to provision it securely.\n",path,OZ_PrivateError());
      else CG_Printf("OZ: no readable private admin key for this server/GUID; ask the owner to provision it securely.\n");
      return qtrue;
    }
    Com_sprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,guid,nonce);
    OZ_HMAC256(key,text,strlen(text),digest);OZ_Hex(digest,32,reply);
    OZ_Erase(key,32);OZ_Erase(digest,32);OZ_Erase(text,sizeof(text));
    trap_SendClientCommand(va("oz_auth_reply %s %s",nonce,reply));OZ_Erase(reply,sizeof(reply));
  } else {
    /* Only entry point into native device enumeration: explicit pending
     * local consent, same scope, single use, within 30 seconds. */
    if(!OZ_DeviceFingerprint(scope,reply)){CG_Printf("OZ: fingerprint unavailable; you can continue playing normally.\n");return qtrue;}
    trap_SendClientCommand(va("oz_fp_reply %s %s",nonce,reply));OZ_Erase(reply,sizeof(reply));
    CG_Printf("OZ: sent a server-scoped fingerprint, not your raw MAC. This is not authentication.\n");
  }
  return qtrue;
}
