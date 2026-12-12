/* Unified player/admin store, Overzealous / Arena.ai, 2026-11-28. */
#ifndef G_PLAYERDB_H
#define G_PLAYERDB_H
#ifdef __cplusplus
extern "C" {
#endif
void G_DB_Init(void);
void G_DB_AutoInit(void);
void G_DB_BootstrapOwner(void);
void G_DB_Close(void);
void G_DB_Frame(void);
void G_DB_Begin(int slot);
void G_DB_End(int slot);
void G_DB_ResetSlot(int slot);
qboolean G_DB_Enabled(void);
qboolean G_DB_Healthy(void);
qboolean G_DB_Save(void);
qboolean G_DB_Load(void);
qboolean G_DB_Console(const char *cmd);
qboolean G_DB_Command(gentity_t *ent,int skiparg);
qboolean G_DB_Reserved(const char *cmd);
void G_DB_Fingerprint(int slot,const char *value);
void G_DB_IdleAddress(const char *ip);
void G_DB_Mac(int slot,const char *hash,const char *device);
void G_DB_BanEvidence(const char *ip,const char *guid);
void G_DB_BanIdentity(const char *guid,const char *ip);
qboolean G_DB_ReadXP(gentity_t *ent, time_t *saved, float *xp);
qboolean G_DB_WriteXP(gentity_t *ent);
void G_DB_ResetXP(void);
void G_DB_AdminEvent(gentity_t *ent, const char *command);
void G_DB_Warning(gentity_t *ent,int slot,const char *detail);
void G_DB_Event(int slot,const char *kind,const char *text);
qboolean G_DB_Importing(void);
/* Overzealous, Arena.ai, 2026-12-06: keys, reports and legacy XP live in the
 * same database (see g_playerdb.c). */
int G_DB_KeyStoreReady(void);
int G_DB_ServerKey(unsigned char out[32]);
int G_DB_Credential(const char *guid,unsigned char out[32]);
int G_DB_NewCredential(const char *guid,unsigned char out[32]);
int G_DB_DeleteCredential(const char *guid);
const char *G_DB_Path(void);
qboolean G_DB_Report(const char *reporterGuid,const char *reporter,const char *targetGuid,const char *target,const char *reason);
int G_DB_ImportXP(const char *guid,const char *name,long long stamp,const float *xp);
int G_DB_LegacyXPImported(int mark);
#ifdef __cplusplus
}
#endif
#endif
