/* Overzealous / Arena.ai, 2026-11-28. Jaymod-inspired management on NQ.
 * SQLite is authoritative; shrubbot arrays are bounded compatibility views.
 * No SQL console, no VFS database, no hardware identifiers.
 * Overzealous, Arena.ai, 2026-12-06: one database for everything about a
 * player. Schema 3 adds the admin login keys (credentials), the server scope
 * key (server) and player reports (reports); key files and legacy XP save
 * files from older builds are moved in automatically. Secrets never leave
 * this file except as the exclusive copy an owner hands to an admin.
 */
#include "g_local.h"
#include "../sqlite/sqlite3.h"
#include "../security/oz_crypto.h"
#include <stdint.h>
#include <limits.h>
#include <errno.h>
#include <math.h>

static sqlite3 *db;
static int enabled, ready, failed, importing, storeIP, nextFrame, schemaVersion;
static char dbPath[2304];
struct db_slot { char guid[33]; int tick, kills, deaths, damage; };
static db_slot slots[MAX_CLIENTS];
static int bootstrapping;
#define DB_SCHEMA 5
static const char *schema3=
  "BEGIN IMMEDIATE;"
  "CREATE TABLE server(name TEXT PRIMARY KEY,value BLOB NOT NULL);"
  "CREATE TABLE credentials(guid TEXT PRIMARY KEY REFERENCES players(guid) ON DELETE CASCADE,secret BLOB NOT NULL CHECK(typeof(secret)='blob' AND length(secret)=32),created_at INTEGER NOT NULL);"
  "CREATE TABLE reports(id INTEGER PRIMARY KEY,at INTEGER NOT NULL,reporter_guid TEXT NOT NULL,reporter TEXT NOT NULL,target_guid TEXT NOT NULL,target TEXT NOT NULL,reason TEXT NOT NULL);"
  "CREATE INDEX reports_target ON reports(target_guid,id);"
  "PRAGMA user_version=3;COMMIT;";

/* Overzealous 2026-12-12 (schema 4): every player's network identity, kept as
 * first-class history rather than a single overwritten column.
 *  addresses  one row per (guid, ip) ever seen, with first/last seen and count
 *  macs       one row per (guid, mac hash) seen, with first/last seen and count
 *  idle_ips   IPs that were seen but not yet tied to a GUID (pre-auth join);
 *             claimed by G_DB_Begin when the GUID arrives, so a handshake that
 *             never completes still leaves the address on record.
 * Existing columns (players.last_ip, players.fingerprint) stay as the "most
 * recent value" convenience; the tables above are the authoritative history. */
static const char *schema4=
  "BEGIN IMMEDIATE;"
  "CREATE TABLE addresses(guid TEXT NOT NULL,ip TEXT NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,seen INTEGER NOT NULL DEFAULT 1,PRIMARY KEY(guid,ip));"
  "CREATE INDEX addresses_ip ON addresses(ip);"
  "CREATE TABLE macs(guid TEXT NOT NULL,hash TEXT NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,seen INTEGER NOT NULL DEFAULT 1,device TEXT NOT NULL DEFAULT '',PRIMARY KEY(guid,hash));"
  "CREATE INDEX macs_hash ON macs(hash);"
  "CREATE TABLE idle_ips(ip TEXT PRIMARY KEY,first_seen INTEGER NOT NULL,claimed_by TEXT NOT NULL DEFAULT '');"
  "PRAGMA user_version=4;COMMIT;";

/* Overzealous 2026-12-12 (schema 5): ban evidence, so a ban survives the
 * cheap evasions.
 *
 * A ban is a (guid, ip) pair, and either one alone is trivial to shed: a new
 * GUID from the same machine, or the same GUID behind a new address. A sanit
 * can therefore carry the device hashes and the address history its target
 * had at the moment it was applied. The console decides what to do with that
 * evidence (NM_BanEvidenceQuery), because only a human knows whether two
 * players sharing a machine are a household or an evasion. Nothing here
 * blocks anything on its own.
 *
 *  ban_evidence  a snapshot taken when a sanction is applied: the target
 *                GUID, the address it was banned from, and every machine
 *                hash known for it. Separate from sanctions because
 *                G_DB_Save rebuilds that table from memory on every write, so
 *                a column there would not survive a map change. Keyed by
 *                (guid, made) so the same player can be banned twice and both
 *                snapshots are kept. */
static const char *schema5=
  "BEGIN IMMEDIATE;"
  "CREATE TABLE ban_evidence(guid TEXT NOT NULL,made TEXT NOT NULL,identity TEXT NOT NULL DEFAULT '',ip TEXT NOT NULL DEFAULT '',at INTEGER NOT NULL,PRIMARY KEY(guid,made));"
  "CREATE INDEX ban_evidence_at ON ban_evidence(at);"
  "PRAGMA user_version=5;COMMIT;";

qboolean G_DB_Enabled(void) { return enabled?qtrue:qfalse; }
qboolean G_DB_Healthy(void) { return !enabled||(db&&ready&&!failed)?qtrue:qfalse; }
qboolean G_DB_Importing(void) { return importing?qtrue:qfalse; }
static int sql(const char *text) { return db&&sqlite3_exec(db,text,NULL,NULL,NULL)==SQLITE_OK; }
static sqlite3_stmt *prepare(const char *text) {
  sqlite3_stmt *s=NULL;
  if(!db||sqlite3_prepare_v2(db,text,-1,&s,NULL)!=SQLITE_OK)return NULL;
  return s;
}
static void bind(sqlite3_stmt *s,int index,const char *text) { sqlite3_bind_text(s,index,text?text:"",-1,SQLITE_TRANSIENT); }
static int done(sqlite3_stmt *s) { if(!s)return 0;int ok=sqlite3_step(s)==SQLITE_DONE;sqlite3_finalize(s);return ok; }
static void fault(void) {
  /* Overzealous, Arena.ai, 2026-12-04: say why, so operators need not guess. */
  if(!failed){
    const char *why=db?sqlite3_errmsg(db):OZ_PrivateError();
    G_Printf("PlayerDB: operation failed (%s); privileged access disabled. Check disk/permissions, then use dbload. No legacy fallback.\n",why?why:"unknown");
  }
  failed=1;
}
static int guid(const char *in,char out[33]) {
  if(!in||strlen(in)!=32)return 0;
  for(int i=0;i<32;++i){char c=in[i];out[i]=c>='A'&&c<='F'?c+32:c;}out[32]=0;
  return OZ_HexValid(out,32);
}
static void clean(const char *in,char *out,size_t size) {
  size_t i=0;while(in&&*in&&i+1<size){unsigned char c=*in++;out[i++]=(c<32||c==127||c=='"'||c=='\\')?' ':(char)c;}out[i]=0;
}
static int integer(const char *in,int *out,int max=INT_MAX) {
  if(!in||!*in)return 0;
  errno=0;char *end;long n=strtol(in,&end,10);
  if(errno||*end||n<0||n>max)return 0;*out=(int)n;return 1;
}
static int textcol(sqlite3_stmt *s,int col,char *out,size_t cap) {
  const char *p=(const char *)sqlite3_column_text(s,col);int n=sqlite3_column_bytes(s,col);
  if(!p||n<0||(size_t)n>=cap||memchr(p,0,n))return 0;
  memcpy(out,p,n);out[n]=0;return 1;
}
static int intcol(sqlite3_stmt *s,int col,int *out) {
  sqlite3_int64 n=sqlite3_column_int64(s,col);
  if(sqlite3_column_type(s,col)!=SQLITE_INTEGER||n<INT_MIN||n>INT_MAX)return 0;
  *out=(int)n;return 1;
}
static sqlite3_int64 now(void) { time_t t=time(NULL);return t==(time_t)-1?0:(sqlite3_int64)t; }
static int touch(const char *key,const char *name) {
  sqlite3_stmt *s=prepare("INSERT INTO players(guid,name,first_seen,last_seen) VALUES(?,?,?,?) ON CONFLICT(guid) DO UPDATE SET name=excluded.name,first_seen=CASE WHEN players.first_seen=0 THEN excluded.first_seen ELSE players.first_seen END,last_seen=excluded.last_seen");
  if(!s)return 0;bind(s,1,key);bind(s,2,name);sqlite3_bind_int64(s,3,now());sqlite3_bind_int64(s,4,now());return done(s);
}
static int ensure_profile(const char *key,const char *name) {
  /* Changing a role must not pretend an offline admin was just seen playing. */
  sqlite3_stmt *s=prepare("INSERT INTO players(guid,name,first_seen,last_seen) VALUES(?,?,0,0) ON CONFLICT(guid) DO NOTHING");
  if(!s)return 0;bind(s,1,key);bind(s,2,name);return done(s);
}
/* Defined below, next to the other schema-4 identity helpers. */
static void record_address(const char *guid_key,const char *ip);
static void claim_idle(const char *guid_key,const char *ip);

static void audit(const char *target,const char *actor,const char *kind,const char *detail) {
  if(!db||!ready||failed)return;
  char safe[256];clean(detail,safe,sizeof(safe));
  sqlite3_stmt *s=prepare("INSERT INTO events(guid,actor,kind,detail,at) VALUES(?,?,?,?,?)");
  if(!s){fault();return;}bind(s,1,target);bind(s,2,actor);bind(s,3,kind);bind(s,4,safe);sqlite3_bind_int64(s,5,now());
  if(!done(s)||!sql("DELETE FROM events WHERE id <= (SELECT coalesce(max(id),0)-10000 FROM events)"))fault();
}
void G_DB_Warning(gentity_t *ent,int slot,const char *detail) {
  if(slot>=0&&slot<MAX_CLIENTS&&slots[slot].guid[0])audit(slots[slot].guid,ent?ent->client->pers.cl_guid:"console","warning",detail);
}
void G_DB_Event(int slot,const char *kind,const char *detail) {
  if(slot>=0&&slot<MAX_CLIENTS&&slots[slot].guid[0])audit(slots[slot].guid,slots[slot].guid,kind,detail);
}

static int backup_db(char path[2304]) {
  unsigned char random[8];char hex[17],name[64];sqlite3 *dest=NULL;
  if(!OZ_Random(random,sizeof(random)))return 0;
  OZ_Hex(random,sizeof(random),hex);Com_sprintf(name,sizeof(name),"players-backup-%s",hex);
  int created=OZ_PrivateDataFile(name,path,2304,1);
  int ok=created&&sqlite3_open_v2(path,&dest,SQLITE_OPEN_READWRITE|SQLITE_OPEN_NOFOLLOW,NULL)==SQLITE_OK;
  if(ok){sqlite3_backup *b=sqlite3_backup_init(dest,"main",db,"main");ok=b!=NULL;
    if(b){ok=sqlite3_backup_step(b,-1)==SQLITE_DONE;ok=sqlite3_backup_finish(b)==SQLITE_OK&&ok;}}
  if(dest)ok=sqlite3_close(dest)==SQLITE_OK&&ok;
  if(!ok&&created)remove(path);return ok;
}
static const char *schema=
  "BEGIN IMMEDIATE;"
  "CREATE TABLE meta(id INTEGER PRIMARY KEY CHECK(id=1),initialized INTEGER NOT NULL);INSERT INTO meta VALUES(1,0);"
  "CREATE TABLE players(id INTEGER PRIMARY KEY AUTOINCREMENT,guid TEXT UNIQUE NOT NULL COLLATE NOCASE,name TEXT NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,visits INTEGER NOT NULL DEFAULT 0,play_msec INTEGER NOT NULL DEFAULT 0,kills INTEGER NOT NULL DEFAULT 0,deaths INTEGER NOT NULL DEFAULT 0,damage INTEGER NOT NULL DEFAULT 0,last_ip TEXT NOT NULL DEFAULT '',fingerprint TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '');"
  "CREATE TABLE aliases(guid TEXT NOT NULL REFERENCES players(guid) ON DELETE CASCADE,name TEXT NOT NULL,seen INTEGER NOT NULL,PRIMARY KEY(guid,name));"
  "CREATE TABLE skills(guid TEXT NOT NULL REFERENCES players(guid) ON DELETE CASCADE,skill INTEGER NOT NULL,xp REAL NOT NULL,PRIMARY KEY(guid,skill));"
  "CREATE TABLE levels(level INTEGER PRIMARY KEY,name TEXT NOT NULL,flags TEXT NOT NULL);"
  "CREATE TABLE admins(guid TEXT PRIMARY KEY REFERENCES players(guid) ON DELETE CASCADE,name TEXT NOT NULL,level INTEGER NOT NULL REFERENCES levels(level),flags TEXT NOT NULL);"
  "CREATE TABLE sanctions(kind INTEGER NOT NULL,ordinal INTEGER NOT NULL,name TEXT NOT NULL,guid TEXT NOT NULL,ip TEXT NOT NULL,reason TEXT NOT NULL,made TEXT NOT NULL,expires INTEGER NOT NULL,banner TEXT NOT NULL,PRIMARY KEY(kind,ordinal));"
  "CREATE TABLE commands(keyword TEXT PRIMARY KEY,exec TEXT NOT NULL,description TEXT NOT NULL,levels TEXT NOT NULL);"
  "CREATE TABLE events(id INTEGER PRIMARY KEY,guid TEXT NOT NULL,actor TEXT NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL,at INTEGER NOT NULL);"
  "CREATE INDEX events_guid ON events(guid,id);"
  "PRAGMA user_version=1;COMMIT;";

/* ---- secrets: server scope and admin login keys ---------------------- */
static int keystore(void) { return db&&!failed&&schemaVersion==DB_SCHEMA; }
/* 1 found, 0 missing, -1 error. The statement is always finalized. */
static int read_secret(sqlite3_stmt *s,unsigned char out[32]) {
  if(!s)return -1;
  int r=sqlite3_step(s),ok=r==SQLITE_ROW&&sqlite3_column_type(s,0)==SQLITE_BLOB&&sqlite3_column_bytes(s,0)==32;
  if(ok)memcpy(out,sqlite3_column_blob(s,0),32);
  sqlite3_finalize(s);
  return ok?1:(r==SQLITE_DONE||r==SQLITE_ROW?0:-1);
}
static int stored_scope(unsigned char out[32]) { return read_secret(prepare("SELECT value FROM server WHERE name='server-scope'"),out); }
static int stored_credential(const char *key,unsigned char out[32]) {
  sqlite3_stmt *s=prepare("SELECT secret FROM credentials WHERE guid=?");if(s)bind(s,1,key);
  return read_secret(s,out);
}
static int put_secret(const char *query,const char *text,const unsigned char value[32],sqlite3_int64 when) {
  sqlite3_stmt *s=prepare(query);if(!s)return 0;
  int i=1;if(text)bind(s,i++,text);
  sqlite3_bind_blob(s,i++,value,32,SQLITE_STATIC);
  if(when>=0)sqlite3_bind_int64(s,i,when);
  return done(s);
}
static const char *admin_name(const char *key) {
  for(int i=0;g_shrubbot_admins[i];++i)if(!Q_stricmp(g_shrubbot_admins[i]->guid,key)&&g_shrubbot_admins[i]->name[0])return g_shrubbot_admins[i]->name;
  return "admin";
}
/* Key files from older builds (server-scope.key, admin-<guid>.key, already
 * moved from ~/.overzealous-private into the mod folder) go into the
 * database. The transaction commits before any file is deleted; a file whose
 * key differs from the one already stored is left alone and reported. */
static char keyNames[MAX_SHRUBBOT_ADMINS+64][OZ_KEY_NAME_MAX];
static char keyDrop[MAX_SHRUBBOT_ADMINS+64];
static void import_key_files(void) {
  if(!keystore())return;
  int n=OZ_ListKeyFiles(0,keyNames,(int)(sizeof(keyNames)/sizeof(keyNames[0])));
  if(n<=0)return;
  int moved=0,kept=0,bad=0,ok=sql("BEGIN IMMEDIATE");
  unsigned char key[32],have[32];
  for(int i=0;ok&&i<n;++i){
    keyDrop[i]=0;
    if(!OZ_PrivateKey(keyNames[i],key,0)){++bad;G_Printf("PlayerDB: %s.key not moved into the database (%s).\n",keyNames[i],OZ_PrivateError());continue;}
    int scope=!strcmp(keyNames[i],"server-scope"),r;char g[33];
    if(scope)ok=put_secret("INSERT INTO server(name,value) VALUES('server-scope',?) ON CONFLICT(name) DO NOTHING",NULL,key,-1);
    else ok=guid(keyNames[i]+6,g)&&ensure_profile(g,admin_name(g))&&
            put_secret("INSERT INTO credentials(guid,secret,created_at) VALUES(?,?,?) ON CONFLICT(guid) DO NOTHING",g,key,now());
    if(!ok)break;
    if(sqlite3_changes(db)==1){keyDrop[i]=1;++moved;continue;}
    r=scope?stored_scope(have):stored_credential(g,have);
    if(r<0){ok=0;break;}
    if(r==1&&OZ_ConstantEqual(key,have,32)){keyDrop[i]=1;++moved;}
    else {++kept;G_Printf("^3PlayerDB: %s.key was left in the mod folder: the database already holds a different %s. Keep the one in use (the database) and delete the file, or revoke and re-enroll.\n",
                          keyNames[i],scope?"server scope key":"login key for that GUID");}
  }
  OZ_Erase(key,32);OZ_Erase(have,32);
  if(!ok||!sql("COMMIT")){sql("ROLLBACK");fault();return;}
  for(int i=0;i<n;++i)if(keyDrop[i]&&!OZ_DeleteKey(keyNames[i]))G_Printf("PlayerDB: %s.key is now in the database but the file could not be deleted; delete it by hand.\n",keyNames[i]);
  if(moved)audit("","startup","keys-imported",va("%d key file(s) moved into the database",moved));
  if(moved||kept||bad)G_Printf("PlayerDB: moved %d key file(s) into the database %s%s\n",moved,dbPath,
                               kept||bad?va("; %d left in the mod folder (see above)",kept+bad):"");
}
int G_DB_KeyStoreReady(void) { return keystore(); }
/* The server scope key; created once in the database when missing. */
int G_DB_ServerKey(unsigned char out[32]) {
  OZ_Erase(out,32);
  if(!keystore())return 0;
  int r=stored_scope(out);
  if(r==1)return 1;
  if(r<0){fault();return 0;}
  unsigned char fresh[32];
  if(!OZ_Random(fresh,32))return 0;
  int ok=put_secret("INSERT INTO server(name,value) VALUES('server-scope',?) ON CONFLICT(name) DO NOTHING",NULL,fresh,-1);
  OZ_Erase(fresh,32);
  if(!ok){fault();return 0;}
  return stored_scope(out)==1;
}
int G_DB_Credential(const char *input,unsigned char out[32]) {
  char key[33];OZ_Erase(out,32);
  if(!keystore()||!guid(input,key))return 0;
  int r=stored_credential(key,out);
  if(r<0)fault();
  return r==1;
}
/* 1 created, 2 one already exists (returned in out), 0 failure. Never
 * replaces an existing key. */
int G_DB_NewCredential(const char *input,unsigned char out[32]) {
  char key[33];OZ_Erase(out,32);
  if(!keystore()||!guid(input,key))return 0;
  int r=stored_credential(key,out);
  if(r==1)return 2;
  if(r<0){fault();return 0;}
  if(!OZ_Random(out,32))return 0;
  int ok=sql("BEGIN IMMEDIATE")&&ensure_profile(key,admin_name(key))&&
         put_secret("INSERT INTO credentials(guid,secret,created_at) VALUES(?,?,?)",key,out,now())&&sql("COMMIT");
  if(!ok){sql("ROLLBACK");OZ_Erase(out,32);return 0;}
  audit(key,"console","login-key","login key created in the database");
  return 1;
}
int G_DB_DeleteCredential(const char *input) {
  char key[33];
  if(!keystore()||!guid(input,key))return 0;
  sqlite3_stmt *s=prepare("DELETE FROM credentials WHERE guid=?");if(!s)return 0;bind(s,1,key);
  if(!done(s))return 0;
  int changed=sqlite3_changes(db)>0;
  if(changed)audit(key,"console","login-key","login key revoked");
  return changed;
}
const char *G_DB_Path(void) { return db?dbPath:""; }

void G_DB_Init(void) {
  if(db)sqlite3_close(db);db=NULL;memset(slots,0,sizeof(slots));ready=failed=importing=nextFrame=schemaVersion=bootstrapping=0;
  enabled=trap_Cvar_VariableIntegerValue("g_playerDB")!=0;
  storeIP=trap_Cvar_VariableIntegerValue("g_playerDBStoreIP")!=0;
  if(!enabled)return;
  if(!OZ_PrivateDataFile("players",dbPath,sizeof(dbPath),0)||
     sqlite3_open_v2(dbPath,&db,SQLITE_OPEN_READWRITE|SQLITE_OPEN_CREATE|SQLITE_OPEN_NOFOLLOW,NULL)!=SQLITE_OK){fault();return;}
  sqlite3_busy_timeout(db,100);sqlite3_extended_result_codes(db,1);
  sqlite3_db_config(db,SQLITE_DBCONFIG_DEFENSIVE,1,NULL);
  sqlite3_limit(db,SQLITE_LIMIT_LENGTH,1024*1024);
  sqlite3_limit(db,SQLITE_LIMIT_SQL_LENGTH,65536);
  /* secure_delete: a revoked login key is overwritten, not left in free pages. */
  if(!sql("PRAGMA foreign_keys=ON;PRAGMA trusted_schema=OFF;PRAGMA journal_mode=DELETE;PRAGMA synchronous=FULL;PRAGMA secure_delete=ON;")){fault();return;}
  sqlite3_stmt *s=prepare("PRAGMA user_version");
  int version=-1;if(s&&sqlite3_step(s)==SQLITE_ROW)version=sqlite3_column_int(s,0);sqlite3_finalize(s);
  int fresh=version==0;
  if(version==0){
    /* Never reinterpret an unrelated existing database as an empty store. */
    s=prepare("SELECT count(*) FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'");
    int empty=s&&sqlite3_step(s)==SQLITE_ROW&&sqlite3_column_int(s,0)==0;sqlite3_finalize(s);
    if(!empty||!sql(schema)){sql("ROLLBACK");fault();return;}
    version=1;
  }
  if(!fresh&&version>=1&&version<DB_SCHEMA){
    char backup[2304];
    if(!backup_db(backup)){fault();return;}
    G_Printf("PlayerDB: pre-migration backup at %s\n",backup);
  }
  if(version==1){
    if(!sql("BEGIN IMMEDIATE;ALTER TABLE sanctions ADD COLUMN hwguid TEXT NOT NULL DEFAULT '';CREATE TABLE saved_xp(guid TEXT NOT NULL REFERENCES players(guid) ON DELETE CASCADE,skill INTEGER NOT NULL,xp REAL NOT NULL,saved_at INTEGER NOT NULL,PRIMARY KEY(guid,skill));PRAGMA user_version=2;COMMIT;")){
      sql("ROLLBACK");fault();return;
    }
    version=2;
  }
  if(version==2){
    if(!sql(schema3)){sql("ROLLBACK");fault();return;}
    version=3;
  }
  if(version==3){
    if(!sql(schema4)){sql("ROLLBACK");fault();return;}
    version=4;
  }
  if(version==4){
    if(!sql(schema5)){sql("ROLLBACK");fault();return;}
    version=5;
  }
  schemaVersion=version;
  if(version!=DB_SCHEMA){G_Printf("PlayerDB: schema %d unsupported (expected %d). Restore a compatible backup; no downgrade attempted.\n",version,DB_SCHEMA);fault();return;}
  s=prepare("PRAGMA quick_check");
  int ok=s&&sqlite3_step(s)==SQLITE_ROW&&!strcmp((const char *)sqlite3_column_text(s,0),"ok");sqlite3_finalize(s);
  if(!ok){fault();return;}
  s=prepare("SELECT initialized FROM meta WHERE id=1");
  if(!s||sqlite3_step(s)!=SQLITE_ROW){sqlite3_finalize(s);fault();return;}
  ready=sqlite3_column_int(s,0)==1;sqlite3_finalize(s);
  G_Printf("PlayerDB: %s (%s). %s\n",dbPath,sqlite3_libversion(),ready?"SQLite is authoritative":"Not initialized yet");
  import_key_files();
}

/* Transactionally persist all compatibility views, never a partially written
 * flat file. A failure locks privileged access until a successful dbload. */
qboolean G_DB_Save(void) {
  if(!enabled)return qfalse;
  if(!db||failed||(!ready&&!bootstrapping)||!sql("BEGIN IMMEDIATE")){fault();return qfalse;}
  int ok=sql("DELETE FROM admins;DELETE FROM levels;DELETE FROM sanctions;DELETE FROM commands;");
  for(int i=0;ok&&g_shrubbot_levels[i];++i){
    g_shrubbot_level_t *v=g_shrubbot_levels[i];
    sqlite3_stmt *s=prepare("INSERT INTO levels VALUES(?,?,?)");if(!s){ok=0;break;}
    sqlite3_bind_int(s,1,v->level);bind(s,2,v->name);bind(s,3,v->flags);ok=done(s);
  }
  for(int i=0;ok&&g_shrubbot_admins[i];++i){
    g_shrubbot_admin_t *v=g_shrubbot_admins[i];char key[33];
    if(!guid(v->guid,key)||!ensure_profile(key,v->name)){ok=0;break;}
    sqlite3_stmt *s=prepare("INSERT INTO admins VALUES(?,?,?,?)");if(!s){ok=0;break;}
    bind(s,1,key);bind(s,2,v->name);sqlite3_bind_int(s,3,v->level);bind(s,4,v->flags);ok=done(s);
  }
  for(int kind=0;ok&&kind<2;++kind){
    g_shrubbot_ban_t **list=kind?g_shrubbot_mutes:g_shrubbot_bans;
    for(int i=0;ok&&list[i];++i){
      g_shrubbot_ban_t *v=list[i];sqlite3_stmt *s=prepare("INSERT INTO sanctions(kind,ordinal,name,guid,ip,reason,made,expires,banner,hwguid) VALUES(?,?,?,?,?,?,?,?,?,?)");if(!s){ok=0;break;}
      sqlite3_bind_int(s,1,kind);sqlite3_bind_int(s,2,i);bind(s,3,v->name);bind(s,4,v->guid);bind(s,5,v->ip);bind(s,6,v->reason);bind(s,7,v->made);sqlite3_bind_int(s,8,v->expires);bind(s,9,v->banner);bind(s,10,v->hwguid);ok=done(s);
    }
  }
  for(int i=0;ok&&g_shrubbot_commands[i];++i){
    g_shrubbot_command_t *v=g_shrubbot_commands[i];char levels[512]="";
    for(int j=0;j<MAX_SHRUBBOT_LEVELS&&v->levels[j]!=-1;++j)Q_strcat(levels,sizeof(levels),va("%d ",v->levels[j]));
    sqlite3_stmt *s=prepare("INSERT INTO commands VALUES(?,?,?,?)");if(!s){ok=0;break;}
    bind(s,1,v->command);bind(s,2,v->exec);bind(s,3,v->desc);bind(s,4,levels);ok=done(s);
  }
  if(ok)ok=sql("UPDATE meta SET initialized=1 WHERE id=1;COMMIT;");
  if(!ok){sql("ROLLBACK");if(ready)(void)G_DB_Load();fault();return qfalse;}
  ready=1;return qtrue;
}

struct snapshot {
  g_shrubbot_level_t *levels[MAX_SHRUBBOT_LEVELS+1];
  g_shrubbot_admin_t *admins[MAX_SHRUBBOT_ADMINS+1];
  g_shrubbot_ban_t *bans[2][MAX_SHRUBBOT_BANS+1];
  g_shrubbot_command_t *commands[MAX_SHRUBBOT_COMMANDS+1];
};
static void free_snapshot(snapshot *p) {
  if(!p)return;
  for(int i=0;i<MAX_SHRUBBOT_LEVELS;++i)free(p->levels[i]);
  for(int i=0;i<MAX_SHRUBBOT_ADMINS;++i)free(p->admins[i]);
  for(int k=0;k<2;++k)for(int i=0;i<MAX_SHRUBBOT_BANS;++i)free(p->bans[k][i]);
  for(int i=0;i<MAX_SHRUBBOT_COMMANDS;++i)free(p->commands[i]);free(p);
}
qboolean G_DB_Load(void) {
  if(!db||!ready)return qfalse;
  sqlite3_stmt *fk=prepare("PRAGMA foreign_key_check");
  int valid=fk&&sqlite3_step(fk)==SQLITE_DONE;sqlite3_finalize(fk);
  if(!valid){fault();return qfalse;}
  snapshot *p=(snapshot *)calloc(1,sizeof(*p));if(!p){fault();return qfalse;}
  sqlite3_stmt *s=NULL;int ok=sql("BEGIN"),r=SQLITE_ERROR,n=0;
  if(ok){s=prepare("SELECT level,name,flags FROM levels ORDER BY level");ok=s!=NULL;}
  while(ok&&(r=sqlite3_step(s))==SQLITE_ROW){
    if(n==MAX_SHRUBBOT_LEVELS){ok=0;break;}
    g_shrubbot_level_t *v=p->levels[n++]=(g_shrubbot_level_t *)calloc(1,sizeof(*v));
    ok=v&&intcol(s,0,&v->level)&&v->level>=0&&textcol(s,1,v->name,sizeof(v->name))&&textcol(s,2,v->flags,sizeof(v->flags));
  }
  ok=ok&&r==SQLITE_DONE&&n>0;sqlite3_finalize(s);s=NULL;n=0;
  if(ok){s=prepare("SELECT guid,name,level,flags FROM admins ORDER BY guid");ok=s!=NULL;}
  while(ok&&(r=sqlite3_step(s))==SQLITE_ROW){
    if(n==MAX_SHRUBBOT_ADMINS){ok=0;break;}
    g_shrubbot_admin_t *v=p->admins[n++]=(g_shrubbot_admin_t *)calloc(1,sizeof(*v));char normalized[33];
    ok=v&&textcol(s,0,v->guid,sizeof(v->guid))&&guid(v->guid,normalized)&&textcol(s,1,v->name,sizeof(v->name))&&intcol(s,2,&v->level)&&textcol(s,3,v->flags,sizeof(v->flags));
  }
  ok=ok&&r==SQLITE_DONE;sqlite3_finalize(s);s=NULL;
  for(int k=0;ok&&k<2;++k){
    n=0;s=prepare("SELECT name,guid,ip,reason,made,expires,banner,hwguid FROM sanctions WHERE kind=? ORDER BY ordinal");ok=s!=NULL;if(s)sqlite3_bind_int(s,1,k);
    while(ok&&(r=sqlite3_step(s))==SQLITE_ROW){
      if(n==MAX_SHRUBBOT_BANS){ok=0;break;}
      g_shrubbot_ban_t *v=p->bans[k][n++]=(g_shrubbot_ban_t *)calloc(1,sizeof(*v));
      ok=v&&textcol(s,0,v->name,sizeof(v->name))&&textcol(s,1,v->guid,sizeof(v->guid))&&textcol(s,2,v->ip,sizeof(v->ip))&&textcol(s,3,v->reason,sizeof(v->reason))&&textcol(s,4,v->made,sizeof(v->made))&&intcol(s,5,&v->expires)&&textcol(s,6,v->banner,sizeof(v->banner))&&textcol(s,7,v->hwguid,sizeof(v->hwguid));
    }
    ok=ok&&r==SQLITE_DONE;sqlite3_finalize(s);s=NULL;
  }
  n=0;if(ok){s=prepare("SELECT keyword,exec,description,levels FROM commands ORDER BY keyword");ok=s!=NULL;}
  while(ok&&(r=sqlite3_step(s))==SQLITE_ROW){
    if(n==MAX_SHRUBBOT_COMMANDS){ok=0;break;}
    g_shrubbot_command_t *v=p->commands[n++]=(g_shrubbot_command_t *)calloc(1,sizeof(*v));char levels[512];
    ok=v&&textcol(s,0,v->command,sizeof(v->command))&&textcol(s,1,v->exec,sizeof(v->exec))&&textcol(s,2,v->desc,sizeof(v->desc))&&textcol(s,3,levels,sizeof(levels));
    if(!ok)break;for(int j=0;j<=MAX_SHRUBBOT_LEVELS;++j)v->levels[j]=-1;
    char *token=strtok(levels," ");int j=0;
    while(ok&&token){if(j==MAX_SHRUBBOT_LEVELS||!integer(token,&v->levels[j++])){ok=0;break;}token=strtok(NULL," ");}
  }
  ok=ok&&r==SQLITE_DONE;sqlite3_finalize(s);
  if(ok)ok=sql("COMMIT");
  if(!ok){sql("ROLLBACK");free_snapshot(p);fault();return qfalse;}
  G_shrubbot_cleanup();
  memcpy(g_shrubbot_levels,p->levels,sizeof(p->levels));memcpy(g_shrubbot_admins,p->admins,sizeof(p->admins));
  memcpy(g_shrubbot_bans,p->bans[0],sizeof(p->bans[0]));memcpy(g_shrubbot_mutes,p->bans[1],sizeof(p->bans[1]));
  memcpy(g_shrubbot_commands,p->commands,sizeof(p->commands));free(p);failed=0;G_shrubbot_restore_mutes();return qtrue;
}

static void checkpoint(int slot) {
  db_slot *v=&slots[slot];gclient_t *c=&level.clients[slot];
  if(!v->guid[0]||!G_DB_Healthy()||!db)return;
  char key[33],name[MAX_NAME_LENGTH];
  if(!guid(c->pers.cl_guid,key)||strcmp(key,v->guid))return;
  clean(c->pers.netname,name,sizeof(name));
  sqlite3_int64 elapsed=(sqlite3_int64)level.time-v->tick;if(elapsed<0)elapsed=0;
  int k=c->sess.kills<0?0:c->sess.kills,d=c->sess.deaths<0?0:c->sess.deaths,damage=c->sess.damage_given<0?0:c->sess.damage_given;
  int ok=sql("BEGIN IMMEDIATE")&&touch(key,name);
  sqlite3_stmt *s=ok?prepare("UPDATE players SET play_msec=play_msec+?,kills=kills+?,deaths=deaths+?,damage=damage+?,last_ip=? WHERE guid=?"):NULL;
  if(!s)ok=0;
  if(ok){
    sqlite3_bind_int64(s,1,elapsed);sqlite3_bind_int(s,2,k>v->kills?k-v->kills:0);sqlite3_bind_int(s,3,d>v->deaths?d-v->deaths:0);sqlite3_bind_int(s,4,damage>v->damage?damage-v->damage:0);
    bind(s,5,storeIP?c->pers.client_ip:"");bind(s,6,key);ok=done(s);
    /* A reconnect or a DHCP renew mid-session adds a row rather than
     * replacing the previous address. */
    if(ok&&storeIP)record_address(key,c->pers.client_ip);
  }
  if(ok){s=prepare("INSERT INTO aliases VALUES(?,?,?) ON CONFLICT(guid,name) DO UPDATE SET seen=excluded.seen");ok=s!=NULL;
    if(s){bind(s,1,key);bind(s,2,name);sqlite3_bind_int64(s,3,now());ok=done(s);}}
  if(ok){s=prepare("DELETE FROM aliases WHERE guid=? AND name NOT IN (SELECT name FROM aliases WHERE guid=? ORDER BY seen DESC,name LIMIT 8)");ok=s!=NULL;
    if(s){bind(s,1,key);bind(s,2,key);ok=done(s);}}
  for(int i=0;ok&&i<SK_NUM_SKILLS;++i){
    double xp=c->sess.skillpoints[i];if(!isfinite(xp))xp=0;if(xp>1000000000)xp=1000000000;if(xp< -1000000000)xp= -1000000000;
    s=prepare("INSERT INTO skills VALUES(?,?,?) ON CONFLICT(guid,skill) DO UPDATE SET xp=excluded.xp");ok=s!=NULL;
    if(s){bind(s,1,key);sqlite3_bind_int(s,2,i);sqlite3_bind_double(s,3,xp);ok=done(s);}
  }
  if(ok)ok=sql("COMMIT");
  if(!ok){sql("ROLLBACK");fault();return;}
  v->tick=level.time;v->kills=k;v->deaths=d;v->damage=damage;
}
void G_DB_Begin(int slot) {
  if(!db||!G_DB_Healthy()||slot<0||slot>=MAX_CLIENTS||slots[slot].guid[0]||!g_entities[slot].client||g_entities[slot].r.svFlags&SVF_BOT)return;
  gclient_t *c=&level.clients[slot];char key[33],name[MAX_NAME_LENGTH];
  if(c->pers.connected!=CON_CONNECTED||!guid(c->pers.cl_guid,key))return;
  clean(c->pers.netname,name,sizeof(name));
  if(!touch(key,name)){fault();return;}
  sqlite3_stmt *s=prepare("UPDATE players SET visits=visits+1 WHERE guid=?");
  if(!s){fault();return;}bind(s,1,key);if(!done(s)){fault();return;}
  Q_strncpyz(slots[slot].guid,key,sizeof(slots[slot].guid));slots[slot].tick=level.time;
  slots[slot].kills=c->sess.kills;slots[slot].deaths=c->sess.deaths;slots[slot].damage=c->sess.damage_given;
  /* Overzealous 2026-12-12: network identity is recorded here, on the first
   * frame the GUID is known, so it covers every player rather than only
   * those who opt in to a fingerprint. */
  if(storeIP){claim_idle(key,c->pers.client_ip);record_address(key,c->pers.client_ip);}
  audit(key,key,"connect","connection/map session began");checkpoint(slot);
}
void G_DB_End(int slot) { if(slot>=0&&slot<MAX_CLIENTS){checkpoint(slot);G_DB_Event(slot,"disconnect","connection/map session ended");memset(&slots[slot],0,sizeof(slots[slot]));} }
void G_DB_ResetSlot(int slot) { if(slot>=0&&slot<MAX_CLIENTS)memset(&slots[slot],0,sizeof(slots[slot])); }
void G_DB_Frame(void) {
  if(!db||!G_DB_Healthy()||level.time<nextFrame)return;
  nextFrame=level.time>INT_MAX-30000?INT_MAX:level.time+30000;
  for(int i=0;i<level.maxclients&&i<MAX_CLIENTS;++i)if(level.clients[i].pers.connected==CON_CONNECTED){G_DB_Begin(i);checkpoint(i);}
}
void G_DB_Close(void) {
  if(!db)return;
  for(int i=0;i<MAX_CLIENTS;++i)G_DB_End(i);
  sqlite3_close(db);db=NULL;ready=0;
}
void G_DB_Fingerprint(int slot,const char *value) {
  if(!db||!G_DB_Healthy()||slot<0||slot>=MAX_CLIENTS)return;
  G_DB_Begin(slot);if(!slots[slot].guid[0]||(*value&&!OZ_HexValid(value,64)))return;
  sqlite3_stmt *s=prepare("UPDATE players SET fingerprint=? WHERE guid=?");
  if(!s){fault();return;}bind(s,1,value);bind(s,2,slots[slot].guid);if(!done(s))fault();
  G_DB_Event(slot,*value?"fingerprint-consent":"fingerprint-clear",*value?"scoped hash stored by explicit request":"scoped hash removed");
}

/* ---- network identity history (schema 4) ---------------------------- */

/* Upsert one (guid, ip) row. Called on every connect and periodically in
 * G_DB_Frame, so a long session with a DHCP change records both addresses. */
static void record_address(const char *guid_key,const char *ip) {
  if(!db||!G_DB_Healthy()||!guid_key||!guid_key[0]||!ip||!ip[0])return;
  /* Guard here too, not only at the call sites: the opt-out must hold for
   * every path that can reach this function. */
  if(!trap_Cvar_VariableIntegerValue("g_playerDBStoreIP"))return;
  if(strlen(ip)>MAX_IP_LENGTH-1)return;
  char safe[MAX_IP_LENGTH];clean(ip,safe,sizeof(safe));
  sqlite3_stmt *s=prepare("INSERT INTO addresses VALUES(?,?,?,?,1) ON CONFLICT(guid,ip) DO UPDATE SET last_seen=excluded.last_seen,seen=seen+1");
  if(!s){fault();return;}
  bind(s,1,guid_key);bind(s,2,safe);sqlite3_bind_int64(s,3,now());sqlite3_bind_int64(s,4,now());
  if(!done(s))fault();
}
/* An IP seen before the GUID is known (slot barely joined). Kept so a client
 * that never finishes the handshake still leaves an address on record. */
void G_DB_IdleAddress(const char *ip) {
  if(!db||!G_DB_Healthy()||!ip||!ip[0]||strlen(ip)>MAX_IP_LENGTH-1)return;
  if(!trap_Cvar_VariableIntegerValue("g_playerDBStoreIP"))return;
  char safe[MAX_IP_LENGTH];clean(ip,safe,sizeof(safe));
  sqlite3_stmt *s=prepare("INSERT INTO idle_ips(ip,first_seen,claimed_by) VALUES(?,?,'') ON CONFLICT(ip) DO NOTHING");
  if(!s){fault();return;}bind(s,1,safe);sqlite3_bind_int64(s,2,now());if(!done(s))fault();
}
/* Attach any idle IP rows to this connection's guid, then clear the claim.
 * Rows are never deleted outright: the address history is the point. */
static void claim_idle(const char *guid_key,const char *ip) {
  if(!db||!G_DB_Healthy()||!guid_key||!guid_key[0])return;
  if(ip&&ip[0]){
    sqlite3_stmt *s=prepare("UPDATE idle_ips SET claimed_by=? WHERE ip=?");
    if(s){bind(s,1,guid_key);bind(s,2,ip);done(s);}
    record_address(guid_key,ip);
  }
}
/* Record a server-scoped MAC hash for this GUID. hash is a 64-hex value or
 * empty (client could not read an adapter). Records history, never overwrites
 * a previous device: multi-machine players show every machine. */
void G_DB_Mac(int slot,const char *hash,const char *device) {
  if(!db||!G_DB_Healthy()||slot<0||slot>=MAX_CLIENTS)return;
  if(!trap_Cvar_VariableIntegerValue("g_ozDeviceRecord"))return;
  G_DB_Begin(slot);
  if(!slots[slot].guid[0]||!hash||!OZ_HexValid(hash,64))return;
  char safe[64]="";if(device)clean(device,safe,sizeof(safe));
  sqlite3_stmt *s=prepare("INSERT INTO macs VALUES(?,?,?,?,1,?) ON CONFLICT(guid,hash) DO UPDATE SET last_seen=excluded.last_seen,seen=seen+1,device=excluded.device");
  if(!s){fault();return;}
  bind(s,1,slots[slot].guid);bind(s,2,hash);sqlite3_bind_int64(s,3,now());sqlite3_bind_int64(s,4,now());bind(s,5,safe);
  if(!done(s)){fault();return;}
  {sqlite3_stmt *u=prepare("UPDATE players SET fingerprint=? WHERE guid=?");if(u){bind(u,1,hash);bind(u,2,slots[slot].guid);done(u);}}
  G_DB_Event(slot,"device-recorded","a server-scoped device hash was recorded for this player");
}

/* --- ban evidence ---------------------------------------------------------
 * Overzealous 2026-12-12.
 *
 * The question this answers: a player was banned, and a few minutes later a
 * different GUID appears from the same address or the same machine. Is that
 * the same person, or a sibling on the family PC?
 *
 * The module will not guess. This gathers what the database already knows
 * about the ban targets and about the connecting address, prints it in one
 * block, and leaves the decision to a human. `ozban` applies no automatable
 * rule: it is a policy question whether shared hardware means evasion.
 *
 * Every identifier is server-scoped or already in the ban record, so this
 * adds no new information collection: it only correlates what schema 4
 * records. */
/* Snapshot the target's identity so a later rename, GUID change or pruned
 * history cannot erase what the ban was applied against. Called when a ban is
 * recorded; harmless when the database is off. */
void G_DB_BanIdentity(const char *target,const char *ip) {
  char key[33];
  time_t t=time(NULL);
  if(!db||!G_DB_Healthy()||!target||!guid(target,key)||t==(time_t)-1)return;
  /* Identity is the GUID plus every machine hash ever seen for it, so the
   * evidence survives the macs rows being pruned. Addresses are already in
   * the sanction row (column ip), so they are not duplicated here. */
  /* Bounded: a profile with more machines than this keeps the most
   * recently seen ones. */
  enum { MAX_IDENT_HASHES = 8 };
  char ident[33+1+MAX_IDENT_HASHES*65];
  int n=snprintf(ident,sizeof(ident),"%s|",key);
  if(n<0||(size_t)n>=sizeof(ident))return;
  sqlite3_stmt *s=prepare("SELECT hash FROM macs WHERE guid=? ORDER BY seen DESC");
  if(s){
    bind(s,1,key);
    int taken=0;
    while(taken<MAX_IDENT_HASHES&&sqlite3_step(s)==SQLITE_ROW&&(size_t)n+66<sizeof(ident)){
      char h[65]="";if(!textcol(s,0,h,sizeof(h)))continue;
      n+=snprintf(ident+n,sizeof(ident)-(size_t)n,"%s,",h);
      ++taken;
    }
    sqlite3_finalize(s);
  }
  /* One snapshot per (guid, minute): a repeated ban of the same player in the
   * same minute refreshes rather than fills the table. */
  char made[32];
  strftime(made,sizeof(made),"%Y-%m-%dT%H:%M",gmtime(&t));
  sqlite3_stmt *u=prepare("INSERT INTO ban_evidence VALUES(?,?,?,?,?) "
                          "ON CONFLICT(guid,made) DO UPDATE SET identity=excluded.identity,ip=excluded.ip,at=excluded.at");
  if(u){
    bind(u,1,key);bind(u,2,made);bind(u,3,ident);bind(u,4,ip?ip:"");sqlite3_bind_int64(u,5,(long long)t);
    if(!done(u))fault();
  }
  audit(key,"console","ban-evidence","identity snapshot recorded with the sanction");
  /* Keep the table bounded; the oldest snapshots fall off first. */
  (void)sql("DELETE FROM ban_evidence WHERE rowid <= (SELECT coalesce(max(rowid),0)-2000 FROM ban_evidence)");
}

void G_DB_BanEvidence(const char *ip,const char *guid) {
  if(!db||!G_DB_Healthy()){G_Printf("PlayerDB: no database, so no ban evidence is available.\n");return;}
  time_t t=time(NULL);
  if(t==(time_t)-1){G_Printf("PlayerDB: the clock is unreadable; evidence is unavailable.\n");return;}
  G_Printf("PlayerDB: ban evidence. This is information, not a verdict; the console decides.\n");
  /* The connecting client itself, if we already know it. */
  if(guid&&guid[0]){
    sqlite3_stmt *s=prepare("SELECT name,first_seen,last_seen FROM players WHERE guid=?");
    if(s){
      bind(s,1,guid);
      if(sqlite3_step(s)==SQLITE_ROW){
        char name[MAX_NAME_LENGTH]="";textcol(s,0,name,sizeof(name));
        G_Printf("PlayerDB:   this GUID %s (%s), first seen %lld, last seen %lld\n",guid,name,
                 (long long)sqlite3_column_int64(s,1),(long long)sqlite3_column_int64(s,2));
      }
      sqlite3_finalize(s);
    }
  }
  /* Addresses shared with a currently banned or muted player. This is the
   * strongest cheap signal: the same NAT address, minutes later. */
  int shown=0;
  sqlite3_stmt *a=prepare("SELECT DISTINCT p.guid,p.name,x.ip,s.kind "
                          "FROM sanctions s JOIN players p ON p.guid=s.guid "
                          "JOIN addresses x ON x.guid=p.guid "
                          "WHERE x.ip=? AND (s.expires=0 OR s.expires>?)");
  if(a&&ip&&ip[0]){
    bind(a,1,ip);sqlite3_bind_int64(a,2,(long long)t-SHRUBBOT_BAN_EXPIRE_OFFSET);
    while(sqlite3_step(a)==SQLITE_ROW){
      char bg[33]="",bn[MAX_NAME_LENGTH]="",bip[64]="";
      textcol(a,0,bg,sizeof(bg));textcol(a,1,bn,sizeof(bn));textcol(a,2,bip,sizeof(bip));
      G_Printf("PlayerDB:   address %s is also the history of %s (%s), who is %s\n",
               bip,bn,bg,sqlite3_column_int(a,3)?"muted":"banned");
      ++shown;
    }
  }
  sqlite3_finalize(a);
  /* Machine matches: a banned player's device hash belongs to this
   * connection too. The hash is scoped to this server, so a match means the
   * same adapter was read by this server - not a coincidence across servers. */
  if(guid&&guid[0]){
    sqlite3_stmt *m=prepare("SELECT DISTINCT p.guid,p.name,m.hash,s.kind "
                            "FROM sanctions s JOIN players p ON p.guid=s.guid "
                            "JOIN macs m ON m.guid=p.guid "
                            "WHERE (s.expires=0 OR s.expires>?) AND m.hash IN (SELECT hash FROM macs WHERE guid=?)");
    if(m){
      sqlite3_bind_int64(m,1,(long long)t-SHRUBBOT_BAN_EXPIRE_OFFSET);bind(m,2,guid);
      while(sqlite3_step(m)==SQLITE_ROW){
        char bg[33]="",bn[MAX_NAME_LENGTH]="",bh[65]="";
        textcol(m,0,bg,sizeof(bg));textcol(m,1,bn,sizeof(bn));textcol(m,2,bh,sizeof(bh));
        if(!strcmp(bg,guid))continue;   /* the banned player coming back */
        G_Printf("PlayerDB:   machine %s belongs to both this GUID and %s (%s), who is %s\n",
                 bh,bn,bg,sqlite3_column_int(m,3)?"muted":"banned");
        ++shown;
      }
    }
    sqlite3_finalize(m);
  }
  /* A GUID seen from many addresses in a short window is either an evasion
   * attempt or a mobile connection; say which facts apply, not which it is. */
  if(guid&&guid[0]){
    sqlite3_stmt *r=prepare("SELECT count(*) FROM addresses WHERE guid=? AND last_seen>?");
    if(r){
      bind(r,1,guid);sqlite3_bind_int64(r,2,(long long)t-86400);
      if(sqlite3_step(r)==SQLITE_ROW){
        int n=sqlite3_column_int(r,0);
        if(n>3)G_Printf("PlayerDB:   note: this GUID used %d addresses in the last 24 hours\n",n);
      }
      sqlite3_finalize(r);
    }
  }
  if(!shown)G_Printf("PlayerDB:   nothing links this connection to an active sanction.\n");
  G_Printf("PlayerDB: to ban anyway: `ban <name>`; to also ban this address: `banip <ip> %s`.\n",ip?ip:"<ip>");
}


/* One-time initialization shared by the console commands and first start.
 * imp=1 parses the legacy shrubbot file into one transaction; imp=0 creates
 * levels 0 (Player) and 5 (Owner) with no admins. Never overwrites a store. */
static int db_initialize(int imp,const char *actor) {
  if(ready||failed){G_Printf("PlayerDB: initialization/import requires a healthy, uninitialized store; existing data is never overwritten.\n");return 0;}
  if(imp&&nq_noq.integer){G_Printf("PlayerDB: import requires nq_noq=0 so no legacy sections are silently skipped.\n");return 0;}
  if(imp){importing=1;int ok=G_shrubbot_readconfig(NULL,0);importing=0;if(!ok){G_Printf("PlayerDB: legacy import parse failed; SQLite unchanged.\n");return 0;}}
  else {
    G_shrubbot_cleanup();
    g_shrubbot_levels[0]=(g_shrubbot_level_t *)calloc(1,sizeof(g_shrubbot_level_t));
    g_shrubbot_levels[1]=(g_shrubbot_level_t *)calloc(1,sizeof(g_shrubbot_level_t));
    if(!g_shrubbot_levels[0]||!g_shrubbot_levels[1]){G_shrubbot_cleanup();fault();return 0;}
    Q_strncpyz(g_shrubbot_levels[0]->name,"Player",MAX_NAME_LENGTH);Q_strncpyz(g_shrubbot_levels[0]->flags,"iahC",MAX_SHRUBBOT_FLAGS);
    g_shrubbot_levels[1]->level=5;Q_strncpyz(g_shrubbot_levels[1]->name,"Owner",MAX_NAME_LENGTH);Q_strncpyz(g_shrubbot_levels[1]->flags,"*",MAX_SHRUBBOT_FLAGS);
  }
  bootstrapping=1;int saved=G_DB_Save();bootstrapping=0;
  if(!saved){G_shrubbot_cleanup();G_Printf("PlayerDB: initialization failed; SQLite transaction rolled back.\n");return 0;}
  G_Printf("PlayerDB: initialized. SQLite now owns levels, admins, bans, mutes and custom commands. Back up the legacy file; do not edit it for live permissions.\n");
  audit("",actor,imp?"legacy-import":"initialize","unified store initialized");
  return 1;
}

/* First start: create the store's contents so the server admits players
 * without a manual step. An existing non-empty legacy shrubbot file is
 * imported (never discarded); if that import fails the store stays
 * uninitialized and players stay locked out, so no admins or bans are lost
 * silently. g_playerDBAutoInit 0 restores the manual dbinit/dbimport step. */
void G_DB_AutoInit(void) {
  if(!enabled||!db||ready||failed)return;
  if(!trap_Cvar_VariableIntegerValue("g_playerDBAutoInit")){
    G_Printf("PlayerDB: g_playerDBAutoInit is 0; run dbimport or dbinit from the trusted console before admitting players.\n");return;
  }
  fileHandle_t f=0;int len=g_shrubbot.string[0]?trap_FS_FOpenFile(g_shrubbot.string,&f,FS_READ):-1;
  if(f)trap_FS_FCloseFile(f);
  if(len>0&&f){
    G_Printf("PlayerDB: first start; importing legacy %s automatically.\n",g_shrubbot.string);
    if(!db_initialize(1,"startup"))
      G_Printf("PlayerDB: automatic import failed; new players are refused so no admins or bans are lost. Fix %s and restart (or run dbimport), or move it aside and restart to start fresh.\n",g_shrubbot.string);
  } else {
    G_Printf("PlayerDB: first start; creating a new store (level 0 Player, level 5 Owner, no admins yet).\n");
    if(!db_initialize(0,"startup"))G_Printf("PlayerDB: automatic initialization failed; run dbstatus, then dbinit from the trusted console.\n");
  }
}

/* Fresh server: g_ownerGUID (set in the server config) names the owner. If
 * nobody holds the top level yet, that GUID gets it and its login key is
 * created. Never demotes anyone, never replaces an existing owner or key. */
void G_DB_BootstrapOwner(void) {
  char raw[64],key[33];int top=-1,owners=0,count=0;const char *topName="";
  g_shrubbot_admin_t *mine=NULL;
  if(!enabled||!db||!G_DB_Healthy())return;
  trap_Cvar_VariableStringBuffer("g_ownerGUID",raw,sizeof(raw));
  if(!raw[0]){
    if(!g_shrubbot_admins[0])G_Printf("PlayerDB: no admins yet. Add  set g_ownerGUID \"<your 32-hex ET GUID>\"  to the server config and restart to create the owner and their login key.\n");
    return;
  }
  if(!guid(raw,key)){G_Printf("PlayerDB: g_ownerGUID must be a 32-character hex ET GUID (type cl_guid in the owner's game console); ignored.\n");return;}
  for(int i=0;g_shrubbot_levels[i];++i)if(g_shrubbot_levels[i]->level>top){top=g_shrubbot_levels[i]->level;topName=g_shrubbot_levels[i]->name;}
  if(top<=0){G_Printf("PlayerDB: g_ownerGUID ignored: no admin level above 0 exists (create one with levadd).\n");return;}
  for(int i=0;g_shrubbot_admins[i];++i){
    ++count;
    if(!Q_stricmp(g_shrubbot_admins[i]->guid,key))mine=g_shrubbot_admins[i];
    else if(g_shrubbot_admins[i]->level>=top)++owners;
  }
  if(!mine||mine->level<top){
    if(owners){G_Printf("PlayerDB: g_ownerGUID ignored: another admin already holds level %d. Use setlevel from the console instead.\n",top);return;}
    if(!mine){
      if(count>=MAX_SHRUBBOT_ADMINS){G_Printf("PlayerDB: g_ownerGUID ignored: admin list is full.\n");return;}
      mine=(g_shrubbot_admin_t *)calloc(1,sizeof(*mine));
      if(!mine){G_Printf("PlayerDB: g_ownerGUID: out of memory.\n");return;}
      Q_strncpyz(mine->guid,key,sizeof(mine->guid));Q_strncpyz(mine->name,"Owner",sizeof(mine->name));
      g_shrubbot_admins[count]=mine;
    }
    mine->level=top;
    if(!G_DB_Save()){G_Printf("PlayerDB: could not save the owner from g_ownerGUID; nothing changed.\n");return;}
    audit(key,"startup","owner-bootstrap",va("g_ownerGUID assigned level %d",top));
    G_Printf("PlayerDB: owner %s set to level %d (%s) from g_ownerGUID.\n",key,top,topName);
  }
  (void)G_OZ_EnsureAdminKey(key);
}

static void response(gentity_t *ent,const char *text);
/* Maintenance is trusted-console only, before Lua hooks. No arbitrary paths
 * or SQL are accepted. Backup uses SQLite's consistent online-backup API. */
qboolean G_DB_Console(const char *cmd) {
  int status=!Q_stricmp(cmd,"dbstatus"),init=!Q_stricmp(cmd,"dbinit"),imp=!Q_stricmp(cmd,"dbimport"),backup=!Q_stricmp(cmd,"dbbackup"),load=!Q_stricmp(cmd,"dbload"),save=!Q_stricmp(cmd,"dbsave");
  int reports=!Q_stricmp(cmd,"dbreports");
  if(!status&&!init&&!imp&&!backup&&!load&&!save&&!reports)return qfalse;
  if(trap_Argc()!=1){G_Printf("PlayerDB: maintenance commands accept no arguments.\n");return qtrue;}
  if(!enabled||!db){G_Printf("PlayerDB: disabled or unavailable; no legacy fallback while enabled.\n");return qtrue;}
  if(status){
    G_Printf("PlayerDB: path=%s initialized=%d healthy=%d schema=%d sqlite=%s\n",dbPath,ready,!failed,schemaVersion,sqlite3_libversion());
    sqlite3_stmt *s=prepare("SELECT (SELECT count(*) FROM players),(SELECT count(*) FROM admins),(SELECT count(*) FROM levels),(SELECT count(*) FROM events),(SELECT count(*) FROM credentials),(SELECT count(*) FROM reports),(SELECT count(*) FROM saved_xp WHERE skill=0)");
    if(s&&sqlite3_step(s)==SQLITE_ROW)G_Printf("PlayerDB: players=%d admins=%d levels=%d audit=%d login-keys=%d reports=%d saved-xp=%d\n",sqlite3_column_int(s,0),sqlite3_column_int(s,1),sqlite3_column_int(s,2),sqlite3_column_int(s,3),sqlite3_column_int(s,4),sqlite3_column_int(s,5),sqlite3_column_int(s,6));sqlite3_finalize(s);return qtrue;
  }
  if(reports){
    /* Trusted console only: newest 20 player reports, oldest first. */
    sqlite3_stmt *s=prepare("SELECT id,at,reporter,reporter_guid,target,target_guid,reason FROM (SELECT * FROM reports ORDER BY id DESC LIMIT 20) ORDER BY id");
    int r=SQLITE_ERROR,shown=0;
    if(s)while((r=sqlite3_step(s))==SQLITE_ROW){
      char line[900];++shown;
      Com_sprintf(line,sizeof(line),"#%d %lld %s (%s) reported %s (%s): %s",sqlite3_column_int(s,0),(long long)sqlite3_column_int64(s,1),
                  sqlite3_column_text(s,2),sqlite3_column_text(s,3),sqlite3_column_text(s,4),sqlite3_column_text(s,5),sqlite3_column_text(s,6));
      response(NULL,line);
    }
    sqlite3_finalize(s);
    G_Printf(r==SQLITE_DONE?"PlayerDB: %d report(s) shown (newest 20; Unix times).\n":"PlayerDB: could not read reports.\n",shown);return qtrue;
  }
  if(init||imp){(void)db_initialize(imp,"console");return qtrue;}
  if(load){if(G_DB_Load())G_Printf("PlayerDB: authoritative views reloaded.\n");else G_Printf("PlayerDB: reload failed; existing views retained, privileged access stays disabled.\n");return qtrue;}
  if(save){if(!ready){G_Printf("PlayerDB: initialize with dbinit/dbimport first.\n");return qtrue;}if(G_DB_Save())G_Printf("PlayerDB: transaction committed.\n");return qtrue;}
  if(backup){
    char path[2304];
    if(backup_db(path))G_Printf("PlayerDB: consistent private backup at %s\n",path);
    else G_Printf("PlayerDB: backup failed (no existing backup overwritten).\n");return qtrue;
  }
  return qtrue;
}

/* New management commands use the existing single shrubbot registry/help,
 * syntax, stealth/chat dispatch and authenticated permission model. */
static void response(gentity_t *ent,const char *text) {
  char safe[900];clean(text,safe,sizeof(safe));
  if(ent)trap_SendServerCommand((int)(ent-g_entities),va("print \"%s\n\"",safe));else G_Printf("%s\n",safe);
}
static int access(gentity_t *ent,char flag) {
  return !ent||(G_OZ_AdminTrusted(ent)&&G_shrubbot_level(ent)>0&&G_shrubbot_permission(ent,flag));
}
static const char *actor(gentity_t *ent) {return ent?ent->client->pers.cl_guid:"console";}
static int target(const char *input,char key[33]) {
  int id;
  if(input[0]=='#'&&integer(input+1,&id)){
    sqlite3_stmt *s=prepare("SELECT guid FROM players WHERE id=?");if(!s)return 0;sqlite3_bind_int(s,1,id);
    int ok=sqlite3_step(s)==SQLITE_ROW&&textcol(s,0,key,33);sqlite3_finalize(s);return ok;
  }
  if(guid(input,key))return 1;
  int slots_[MAX_CLIENT_MATCHES];int count=ClientNumbersFromString((char *)input,slots_);
  return count==1&&slots_[0]>=0&&slots_[0]<MAX_CLIENTS&&guid(level.clients[slots_[0]].pers.cl_guid,key);
}
static int target_level(const char *key) {
  sqlite3_stmt *s=prepare("SELECT level FROM admins WHERE guid=?");if(!s)return INT_MAX;bind(s,1,key);
  int r=sqlite3_step(s),n=r==SQLITE_ROW?sqlite3_column_int(s,0):(r==SQLITE_DONE?0:INT_MAX);sqlite3_finalize(s);return n;
}
static int visible(gentity_t *ent,const char *key) {
  if(!ent)return 1;
  int l=target_level(key);if(l>G_shrubbot_level(ent))return 0;
  if(G_shrubbot_stored_permission(key,SBF_INCOGNITO))return !Q_stricmp(key,ent->client->pers.cl_guid);
  return 1;
}
qboolean G_DB_Reserved(const char *cmd) {
  const char *names[]={"userlist","userinfo","useredit","userdelete","userhistory","levlist","levinfo","levadd","levedit","levdelete","seen","ozgrant","ozban",NULL};
  if(!enabled)return qfalse;
  for(int i=0;names[i];++i)if(!Q_stricmp(cmd,names[i]))return qtrue;
  return qfalse;
}
qboolean G_DB_Command(gentity_t *ent,int skiparg) {
  if(!enabled){response(ent,"PlayerDB is disabled; new management commands require SQLite.");return qfalse;}
  if(!db||!G_DB_Healthy()){response(ent,"PlayerDB unavailable/uninitialized; contact the owner (dbimport/dbinit/dbload).");return qfalse;}
  char cmd[32],a[128],b[128],c[MAX_STRING_CHARS];int argc=Q_SayArgc()-skiparg;
  Q_SayArgv(skiparg,cmd,sizeof(cmd));if(cmd[0]=='!')memmove(cmd,cmd+1,strlen(cmd));
  Q_SayArgv(skiparg+1,a,sizeof(a));Q_SayArgv(skiparg+2,b,sizeof(b));Q_SayArgv(skiparg+3,c,sizeof(c));
  int listing=!Q_stricmp(cmd,"userlist")||!Q_stricmp(cmd,"seen"),info=!Q_stricmp(cmd,"userinfo"),history=!Q_stricmp(cmd,"userhistory");
  if(!access(ent,(info||history)?'e':!Q_stricmp(cmd,"seen")?'i':'s')||(ent&&(info||history)&&!NM_FineGrainedAllowed(ent,SBF_CAN_VIEW_USERINFO))){response(ent,"PlayerDB: authenticated admin permission required.");return qfalse;}
  if(listing){
    int page=1;const char *filter="";
    if(!Q_stricmp(cmd,"seen")){if(argc!=2)goto usage;filter=a;}
    else if(argc==3&&!Q_stricmp(a,"-name"))filter=b;
    else if(argc>2||(argc==2&&!integer(a,&page,100000))||page<1)goto usage;
    /* Scan a bounded database page; hidden rows can make a page sparse. */
    sqlite3_stmt *s=prepare("SELECT id,guid,name,visits,last_seen FROM players WHERE instr(lower(name),lower(?))>0 ORDER BY id LIMIT 12 OFFSET ?");
    if(!s)return qfalse;bind(s,1,filter);sqlite3_bind_int(s,2,(page-1)*12);int r;
    response(ent,"id / level / visits / last-seen Unix time / name (claimed GUID profiles, not authenticated identities)");
    while((r=sqlite3_step(s))==SQLITE_ROW){const char *key=(const char *)sqlite3_column_text(s,1);if(!visible(ent,key))continue;
      response(ent,va("#%d level=%d visits=%lld last=%lld %s",sqlite3_column_int(s,0),target_level(key),(long long)sqlite3_column_int64(s,3),(long long)sqlite3_column_int64(s,4),sqlite3_column_text(s,2)));}
    sqlite3_finalize(s);response(ent,va("Page %d; !userlist <page> or !userlist -name <substring>.",page));return r==SQLITE_DONE?qtrue:qfalse;
  }
  if(info||history){
    char key[33];if(argc!=2||!target(a,key)||!visible(ent,key))goto usage;
    if(history){sqlite3_stmt *s=prepare("SELECT at,actor,kind,detail FROM events WHERE guid=? ORDER BY id DESC LIMIT 12");if(!s)return qfalse;bind(s,1,key);
      while(sqlite3_step(s)==SQLITE_ROW)response(ent,va("%lld actor=%s %s %s",(long long)sqlite3_column_int64(s,0),ent?(const unsigned char *)"admin":sqlite3_column_text(s,1),sqlite3_column_text(s,2),sqlite3_column_text(s,3)));sqlite3_finalize(s);return qtrue;}
    sqlite3_stmt *s=prepare("SELECT id,name,first_seen,last_seen,visits,play_msec,kills,deaths,damage,last_ip,fingerprint,note FROM players WHERE guid=?");if(!s)return qfalse;bind(s,1,key);
    if(sqlite3_step(s)!=SQLITE_ROW){sqlite3_finalize(s);response(ent,"PlayerDB: no matching stored profile.");return qfalse;}
    int identifiers=!ent||G_shrubbot_permission(ent,'f');
    response(ent,va("#%d %s GUID=%s level=%d (GUID is not authentication)",sqlite3_column_int(s,0),sqlite3_column_text(s,1),identifiers?key:"hidden (requires f)",target_level(key)));
    response(ent,va("first=%lld last=%lld visits=%lld observed-play-ms=%lld",(long long)sqlite3_column_int64(s,2),(long long)sqlite3_column_int64(s,3),(long long)sqlite3_column_int64(s,4),(long long)sqlite3_column_int64(s,5)));
    response(ent,va("observed kills=%lld deaths=%lld damage=%lld last-IP=%s",(long long)sqlite3_column_int64(s,6),(long long)sqlite3_column_int64(s,7),(long long)sqlite3_column_int64(s,8),identifiers?sqlite3_column_text(s,9):(const unsigned char *)"hidden (requires f)"));
    response(ent,va("optional fingerprint=%s note=%s",identifiers?sqlite3_column_text(s,10):(const unsigned char *)"hidden (requires f)",sqlite3_column_text(s,11)));sqlite3_finalize(s);
    s=prepare("SELECT name FROM aliases WHERE guid=? ORDER BY seen DESC LIMIT 8");if(s){bind(s,1,key);while(sqlite3_step(s)==SQLITE_ROW)response(ent,va("alias: %s",sqlite3_column_text(s,0)));sqlite3_finalize(s);}
    s=prepare("SELECT skill,xp FROM skills WHERE guid=? ORDER BY skill");if(s){bind(s,1,key);while(sqlite3_step(s)==SQLITE_ROW)response(ent,va("last observed skill %d XP=%.2f",sqlite3_column_int(s,0),sqlite3_column_double(s,1)));sqlite3_finalize(s);}
    s=prepare("SELECT (SELECT created_at FROM credentials WHERE guid=?1),(SELECT count(*) FROM reports WHERE target_guid=?1),(SELECT count(*) FROM saved_xp WHERE guid=?1)");
    if(s){bind(s,1,key);
      if(sqlite3_step(s)==SQLITE_ROW){
        char login[96];
        if(!identifiers)Q_strncpyz(login,"hidden (requires f)",sizeof(login));
        else if(sqlite3_column_type(s,0)==SQLITE_NULL)Q_strncpyz(login,"none",sizeof(login));
        else Com_sprintf(login,sizeof(login),"stored in the database since %lld",(long long)sqlite3_column_int64(s,0));
        response(ent,va("admin login key: %s; reports against: %d; saved XP: %s",login,sqlite3_column_int(s,1),sqlite3_column_int(s,2)?"yes":"no"));
      }
      sqlite3_finalize(s);}
    return qtrue;
  }
  /* Overzealous 2026-12-12: the low-friction admin grant. The owner types
   *   ozgrant <level> <target>
   * in the SERVER console, with the player online. No key file, no /ozauth:
   * the GUID the player is connected with becomes trusted for that level from
   * then on. That is exactly as strong as cl_guid, which is client-supplied -
   * a secret who learns a granted GUID can claim it. Set g_requireAdminAuth 2
   * to go back to the login-key challenge.
   * Console only (ent==NULL): a player must never grant themselves. */
  if(!Q_stricmp(cmd,"ozgrant")){
    int lev;
    char key[33];
    if(ent){response(ent,"PlayerDB: ozgrant is console-only.");return qfalse;}
    if(argc!=3||!integer(a,&lev)||!target(b,key))goto usage;
    int levelExists=0;
    for(int i=0;g_shrubbot_levels[i];++i)if(g_shrubbot_levels[i]->level==lev){levelExists=1;break;}
    if(!levelExists){G_Printf("PlayerDB: no level %d exists; see levlist.\n",lev);return qfalse;}
    int old=target_level(key);
    int found=-1;
    for(int i=0;i<MAX_CLIENTS;++i)if(slots[i].guid[0]&&!strcmp(slots[i].guid,key)){found=i;break;}
    if(found<0&&old<=0){G_Printf("PlayerDB: %s must be connected (or already have a level) so the grant applies to a live player.\n",key);return qfalse;}
    int count=0;
    g_shrubbot_admin_t *mine=NULL;
    for(int i=0;g_shrubbot_admins[i];++i){++count;if(!Q_stricmp(g_shrubbot_admins[i]->guid,key))mine=g_shrubbot_admins[i];}
    if(!mine){
      if(count>=MAX_SHRUBBOT_ADMINS){G_Printf("PlayerDB: admin list is full.\n");return qfalse;}
      mine=(g_shrubbot_admin_t *)calloc(1,sizeof(*mine));
      if(!mine){G_Printf("PlayerDB: out of memory.\n");return qfalse;}
      Q_strncpyz(mine->guid,key,sizeof(mine->guid));
      Q_strncpyz(mine->name,found>=0?level.clients[found].pers.netname:"admin",sizeof(mine->name));
      g_shrubbot_admins[count]=mine;
    }
    mine->level=lev;
    if(!G_DB_Save()){G_Printf("PlayerDB: could not save the grant; nothing changed.\n");return qfalse;}
    audit(key,"console","admin-grant",va("ozgrant assigned level %d",lev));
    G_Printf("PlayerDB: %s is now level %d (%s). It is trusted from its next connect; no login key needed.\n",key,lev,found>=0?level.clients[found].pers.netname:"offline");
    return qtrue;
  }
  /* Overzealous 2026-12-12: correlate a connecting address/GUID with active
   * sanctions, so evasions are visible instead of assumed. Console-only and
   * read-only: it prints evidence and bans nobody. */
  if(!Q_stricmp(cmd,"ozban")){
    char who[MAX_STRING_CHARS]="",whoip[64]="";
    if(ent){response(ent,"PlayerDB: ozban is console-only.");return qfalse;}
    argc=Q_SayArgc()-skiparg;
    if(argc>4)goto usage;
    Q_SayArgv(skiparg+1,who,sizeof(who));
    if(argc>=3)Q_SayArgv(skiparg+2,whoip,sizeof(whoip));
    char key[33]="";int slot=-1;
    if(who[0]){
      if(!target(who,key)){
        int nums[MAX_CLIENT_MATCHES];int n=ClientNumbersFromString(who,nums);
        if(n==1&&nums[0]>=0&&nums[0]<MAX_CLIENTS)slot=nums[0];
      }
      else{
        for(int i=0;i<MAX_CLIENTS;++i)
          if(slots[i].guid[0]&&!Q_stricmp(slots[i].guid,key)){slot=i;break;}
      }
      if(!key[0]&&slot>=0)Q_strncpyz(key,slots[slot].guid,sizeof(key));
      if(!key[0]&&slot<0){G_Printf("PlayerDB: no player matches \"%s\"; give a name, slot or GUID.\n",who);return qfalse;}
    }
    /* Default address: the slot's live address, or the last one on record. */
    if(!whoip[0]){
      if(slot>=0&&level.clients[slot].pers.client_ip[0])
        Q_strncpyz(whoip,level.clients[slot].pers.client_ip,sizeof(whoip));
      else if(key[0]){
        sqlite3_stmt *s=prepare("SELECT last_ip FROM players WHERE guid=?");
        if(s){bind(s,1,key);if(sqlite3_step(s)==SQLITE_ROW)textcol(s,0,whoip,sizeof(whoip));sqlite3_finalize(s);}
      }
      /* strip a port if the engine reported host:port */
      for(char *c=whoip;*c;++c)if(*c==':'){*c=0;break;}
    }
    G_DB_BanEvidence(whoip,key);
    return qtrue;
  }
  if(!Q_stricmp(cmd,"levlist")||!Q_stricmp(cmd,"levinfo")){
    int n=-1;if(!Q_stricmp(cmd,"levinfo")&&(argc!=2||!integer(a,&n)))goto usage;
    if(!Q_stricmp(cmd,"levlist")&&argc!=1)goto usage;
    for(int i=0;g_shrubbot_levels[i];++i){g_shrubbot_level_t *v=g_shrubbot_levels[i];if(n>=0&&n!=v->level)continue;if(ent&&v->level>G_shrubbot_level(ent))continue;response(ent,va("level=%d name=%s flags=%s",v->level,v->name,v->flags));}return qtrue;
  }
  if(!Q_stricmp(cmd,"useredit")||!Q_stricmp(cmd,"userdelete")){
    char key[33];if(!target(a,key))goto usage;
    int old=target_level(key);
    if(ent&&(old>=G_shrubbot_level(ent)||G_shrubbot_stored_permission(key,SBF_IMMUTABLE)||!NM_FineGrainedAllowed(ent,SBF_CAN_SETLEVEL))){response(ent,"PlayerDB: target hierarchy/permission denied.");return qfalse;}
    int remove=!Q_stricmp(cmd,"userdelete"),lev=0;
    sqlite3_stmt *s=NULL;
    if(remove){
      if(argc!=2)goto usage;
      for(int i=0;i<MAX_CLIENTS;++i)if(slots[i].guid[0]&&!strcmp(slots[i].guid,key)){response(ent,"PlayerDB: disconnect this profile's live sessions before deleting it.");return qfalse;}
      s=prepare("DELETE FROM players WHERE guid=?");if(s)bind(s,1,key);
    } else {
      if(argc<4)goto usage;
      if(!Q_stricmp(b,"-level")){
        if(argc!=4)goto usage;
        if(!integer(c,&lev)|| (ent&&lev>=G_shrubbot_level(ent)))goto usage;
        int exists=0,count=0;for(int i=0;g_shrubbot_levels[i];++i)if(g_shrubbot_levels[i]->level==lev)exists=1;
        for(int i=0;g_shrubbot_admins[i];++i)++count;
        if(!exists||(!old&&count>=MAX_SHRUBBOT_ADMINS))goto usage;
        s=prepare("INSERT INTO admins(guid,name,level,flags) SELECT guid,name,?,'' FROM players WHERE guid=? ON CONFLICT(guid) DO UPDATE SET level=excluded.level");
        if(s){sqlite3_bind_int(s,1,lev);bind(s,2,key);}
      } else if(!Q_stricmp(b,"-note")){
        const char *note=Q_SayConcatArgs(skiparg+3);
        if(strlen(note)>255)goto usage;s=prepare("UPDATE players SET note=? WHERE guid=?");if(s){bind(s,1,note);bind(s,2,key);}
      } else if(!Q_stricmp(b,"-flags")){
        if(ent||argc!=4||strlen(c)>=MAX_SHRUBBOT_FLAGS)goto usage;s=prepare("UPDATE admins SET flags=? WHERE guid=?");if(s){bind(s,1,c);bind(s,2,key);}
      } else goto usage;
    }
    if(!done(s)){response(ent,"PlayerDB: update rejected; database unchanged.");return qfalse;}
    if(sqlite3_changes(db)==0){response(ent,"PlayerDB: no matching record changed.");return qfalse;}
    if(!G_DB_Load())return qfalse;
    audit(key,actor(ent),cmd,remove?"stored profile deleted":(!Q_stricmp(b,"-flags")?"per-user flags changed":!Q_stricmp(b,"-level")?"admin level changed":"note changed"));response(ent,remove?"PlayerDB: committed. The profile, its admin level and its login key were deleted (bans/mutes are kept).":"PlayerDB: committed. Assigning a level never bypasses login.");return qtrue;
  }
  if(!Q_stricmp(cmd,"levadd")||!Q_stricmp(cmd,"levedit")||!Q_stricmp(cmd,"levdelete")){
    if(ent){response(ent,"PlayerDB: level definition/flag changes require the trusted server console.");return qfalse;}
    int n;if(!integer(a,&n))goto usage;sqlite3_stmt *s=NULL;
    if(!Q_stricmp(cmd,"levdelete")){
      if(argc!=2||n==0)goto usage;
      for(int i=0;g_shrubbot_commands[i];++i)for(int j=0;j<MAX_SHRUBBOT_LEVELS&&g_shrubbot_commands[i]->levels[j]!=-1;++j)if(g_shrubbot_commands[i]->levels[j]==n){response(ent,"PlayerDB: level is referenced by a custom command.");return qfalse;}
      s=prepare("DELETE FROM levels WHERE level=?");if(s)sqlite3_bind_int(s,1,n);
    } else if(!Q_stricmp(cmd,"levadd")){
      int count=0;while(g_shrubbot_levels[count])++count;
      if(argc!=4||count>=MAX_SHRUBBOT_LEVELS||strlen(b)>=MAX_NAME_LENGTH||strlen(c)>=MAX_SHRUBBOT_FLAGS)goto usage;
      s=prepare("INSERT INTO levels VALUES(?,?,?)");if(s){sqlite3_bind_int(s,1,n);bind(s,2,b);bind(s,3,c);}
    } else {
      if(argc!=4)goto usage;
      if(!Q_stricmp(b,"-name")&&strlen(c)<MAX_NAME_LENGTH)s=prepare("UPDATE levels SET name=? WHERE level=?");
      else if(!Q_stricmp(b,"-flags")&&strlen(c)<MAX_SHRUBBOT_FLAGS)s=prepare("UPDATE levels SET flags=? WHERE level=?");else goto usage;
      if(s){bind(s,1,c);sqlite3_bind_int(s,2,n);}
    }
    if(!done(s)){response(ent,"PlayerDB: rejected (duplicate/missing level or level still used by admins).");return qfalse;}
    if(!sqlite3_changes(db)){response(ent,"PlayerDB: no matching level changed.");return qfalse;}
    if(!G_DB_Load())return qfalse;audit("","console",cmd,"level definitions changed");response(ent,"PlayerDB: level change committed.");return qtrue;
  }
usage:
  response(ent,"Usage: !userlist [page|-name text], !userinfo/!userhistory <slot|name|#record|GUID>, !useredit <target> <-level|-note|-flags> <value>, !userdelete <target>");
  response(ent,"Owner: levadd <level> <name> <flags>, levedit <level> <-name|-flags> <value>, levdelete <level>; dbstatus/dbinit/dbimport/dbload/dbsave/dbbackup/dbreports.");return qfalse;
}

qboolean G_DB_ReadXP(gentity_t *ent,time_t *saved,float *xp) {
  char key[33];
  if(!db||!G_DB_Healthy()||!ent||!ent->client||!guid(ent->client->pers.cl_guid,key))return qfalse;
  sqlite3_stmt *s=prepare("SELECT skill,xp,saved_at FROM saved_xp WHERE guid=? ORDER BY skill");
  if(!s){fault();return qfalse;}bind(s,1,key);int count=0,r;sqlite3_int64 stamp=0;double total=0;
  while((r=sqlite3_step(s))==SQLITE_ROW){
    int i=sqlite3_column_int(s,0);double n=sqlite3_column_double(s,1);sqlite3_int64 t=sqlite3_column_int64(s,2);
    if(i!=count||i>=SK_NUM_SKILLS||!isfinite(n)||n< -1000000000||n>1000000000||t<0||(count&&stamp!=t))break;
    total+=n;if(total>INT_MAX||total<INT_MIN)break;stamp=t;xp[count++]=(float)n;
  }
  sqlite3_finalize(s);
  if(r!=SQLITE_DONE||count!=SK_NUM_SKILLS)return qfalse;
  *saved=(time_t)stamp;return (sqlite3_int64)*saved==stamp?qtrue:qfalse;
}
qboolean G_DB_WriteXP(gentity_t *ent) {
  char key[33],name[MAX_NAME_LENGTH];
  if(!db||!G_DB_Healthy()||!ent||!ent->client||!guid(ent->client->pers.cl_guid,key))return qfalse;
  clean(ent->client->pers.netname,name,sizeof(name));
  int ok=sql("BEGIN IMMEDIATE")&&touch(key,name);sqlite3_int64 stamp=now();double total=0;
  for(int i=0;ok&&i<SK_NUM_SKILLS;++i){
    double n=ent->client->sess.skillpoints[i];total+=n;if(!isfinite(n)||n< -1000000000||n>1000000000||total>INT_MAX||total<INT_MIN){ok=0;break;}
    sqlite3_stmt *s=prepare("INSERT INTO saved_xp VALUES(?,?,?,?) ON CONFLICT(guid,skill) DO UPDATE SET xp=excluded.xp,saved_at=excluded.saved_at");
    if(!s){ok=0;break;}bind(s,1,key);sqlite3_bind_int(s,2,i);sqlite3_bind_double(s,3,n);sqlite3_bind_int64(s,4,stamp);ok=done(s);
  }
  if(ok)ok=sql("COMMIT");if(!ok){sql("ROLLBACK");fault();return qfalse;}return qtrue;
}
void G_DB_ResetXP(void) {
  if(db&&G_DB_Healthy()){if(!sql("DELETE FROM saved_xp"))fault();else audit("","console","xp-reset","saved XP cleared (observed skill snapshots retained)");}
}
void G_DB_AdminEvent(gentity_t *ent,const char *command) {
  /* Do not copy arbitrary command arguments, report text or credentials. */
  if(ent&&G_shrubbot_level(ent)<=0)return;
  if(command&&Q_stricmp(command,"report"))audit("",ent?ent->client->pers.cl_guid:"console","admin-command",command);
}

/* Overzealous, Arena.ai, 2026-12-06: player reports are stored in the
 * database (newest 10000 kept); the reason is never copied into the
 * profile history that lower admins can read. */
qboolean G_DB_Report(const char *reporterGuid,const char *reporter,const char *targetGuid,const char *target,const char *reason) {
  char rk[33],tk[33];
  if(!db||!G_DB_Healthy())return qfalse;
  const char *rg=guid(reporterGuid,rk)?rk:reporterGuid,*tg=guid(targetGuid,tk)?tk:targetGuid;
  sqlite3_stmt *s=prepare("INSERT INTO reports(at,reporter_guid,reporter,target_guid,target,reason) VALUES(?,?,?,?,?,?)");
  if(!s)return qfalse;
  sqlite3_bind_int64(s,1,now());bind(s,2,rg);bind(s,3,reporter);bind(s,4,tg);bind(s,5,target);bind(s,6,reason);
  if(!done(s))return qfalse;
  sqlite3_int64 id=sqlite3_last_insert_rowid(db);
  if(!sql("DELETE FROM reports WHERE id <= (SELECT coalesce(max(id),0)-10000 FROM reports)"))return qfalse;
  if(tg==tk)audit(tk,rg,"reported",va("player report #%lld stored (read it with dbreports)",(long long)id));
  return qtrue;
}
/* Legacy NQ XP save files (g_XPSaveDirectory/<guid>.xp) are imported once;
 * a stored entry always wins. 1 imported, 2 already stored, 0 skipped. */
int G_DB_ImportXP(const char *input,const char *name,long long stamp,const float *xp) {
  char key[33],safe[MAX_NAME_LENGTH];
  if(!db||!G_DB_Healthy()||!guid(input,key)||stamp<0)return 0;
  for(int i=0;i<SK_NUM_SKILLS;++i)if(!isfinite(xp[i])||xp[i]< -1000000000||xp[i]>1000000000)return 0;
  sqlite3_stmt *s=prepare("SELECT count(*) FROM saved_xp WHERE guid=?");if(!s)return 0;bind(s,1,key);
  int present=sqlite3_step(s)==SQLITE_ROW&&sqlite3_column_int(s,0)>0;sqlite3_finalize(s);
  if(present)return 2;
  clean(name,safe,sizeof(safe));if(!safe[0])Q_strncpyz(safe,"unknown",sizeof(safe));
  int ok=sql("BEGIN IMMEDIATE")&&ensure_profile(key,safe);
  for(int i=0;ok&&i<SK_NUM_SKILLS;++i){
    s=prepare("INSERT INTO saved_xp VALUES(?,?,?,?)");if(!s){ok=0;break;}
    bind(s,1,key);sqlite3_bind_int(s,2,i);sqlite3_bind_double(s,3,xp[i]);sqlite3_bind_int64(s,4,stamp);ok=done(s);
  }
  if(ok)ok=sql("COMMIT");
  if(!ok){sql("ROLLBACK");return 0;}
  return 1;
}
/* mark=0: 1 if the legacy XP folder was already imported. mark=1: record it. */
int G_DB_LegacyXPImported(int mark) {
  if(!db||!G_DB_Healthy())return mark?0:1;
  if(mark){
    sqlite3_stmt *s=prepare("INSERT INTO server(name,value) VALUES('legacy-xp-imported',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value");
    if(!s)return 0;sqlite3_bind_int64(s,1,now());return done(s);
  }
  sqlite3_stmt *s=prepare("SELECT count(*) FROM server WHERE name='legacy-xp-imported'");if(!s)return 1;
  int r=sqlite3_step(s)==SQLITE_ROW?sqlite3_column_int(s,0)>0:1;sqlite3_finalize(s);return r;
}
