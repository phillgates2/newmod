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
qboolean G_DB_ReadXP(gentity_t *ent, time_t *saved, float *xp);
qboolean G_DB_WriteXP(gentity_t *ent);
void G_DB_ResetXP(void);
void G_DB_AdminEvent(gentity_t *ent, const char *command);
void G_DB_Warning(gentity_t *ent,int slot,const char *detail);
void G_DB_Event(int slot,const char *kind,const char *text);
qboolean G_DB_Importing(void);
#ifdef __cplusplus
}
#endif
#endif
