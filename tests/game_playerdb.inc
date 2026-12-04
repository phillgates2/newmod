/* Real qagame + real SQLite, fake engine only. No hardware reads. */
#include "src/sqlite/sqlite3.h"
static int (*dbopen)(const char *,sqlite3 **);
static int (*dbexec)(sqlite3 *,const char *,int (*)(void *,int,char **,char **),void *,char **);
static int (*dbclose)(sqlite3 *);
static int db_result(void *out,int n,char **values,char **names) {
    (void)names; CHECK(n>0); *(long long *)out=values[0]?strtoll(values[0],NULL,10):0;return 0;
}
static long long db_number(sqlite3 *db,const char *sql) {
    long long value=-1;CHECK(dbexec(db,sql,db_result,&value,NULL)==SQLITE_OK);return value;
}
static void test_playerdb(void) {
    void (*init)(void)=sym("G_DB_Init"),(*close_db)(void)=sym("G_DB_Close"),(*frame)(void)=sym("G_DB_Frame");
    void (*begin)(int)=sym("G_DB_Begin"),(*end)(int)=sym("G_DB_End");
    void (*fp)(int,const char *)=sym("G_DB_Fingerprint");
    qboolean (*healthy)(void)=sym("G_DB_Healthy"),(*save)(void)=sym("G_DB_Save"),(*load)(void)=sym("G_DB_Load");
    qboolean (*maintenance)(const char *)=sym("G_DB_Console");
    qboolean (*write_xp)(gentity_t *)=sym("G_DB_WriteXP");
    qboolean (*read_xp)(gentity_t *,time_t *,float *)=sym("G_DB_ReadXP");
    void (*reset_xp)(void)=sym("G_DB_ResetXP"),(*cleanup)(void)=sym("G_shrubbot_cleanup");
    dbopen=sym("sqlite3_open");dbexec=sym("sqlite3_exec");dbclose=sym("sqlite3_close");
    setup_clients();require_admin_auth=0;player_db=1;
    /* setup_clients installs static fixtures: never hand them to free(). */
    memset(levels,0,sizeof(*levels)*(MAX_SHRUBBOT_LEVELS+1));
    memset(admins,0,sizeof(*admins)*(MAX_SHRUBBOT_ADMINS+1));
    memset(bans,0,sizeof(*bans)*(MAX_SHRUBBOT_BANS+1));
    memset(sym("g_shrubbot_mutes"),0,sizeof(*bans)*(MAX_SHRUBBOT_BANS+1));
    memset(sym("g_shrubbot_commands"),0,sizeof(void *)*(MAX_SHRUBBOT_COMMANDS+1));
    init();CHECK(!healthy());setargs(1,"dbstatus");CHECK(maintenance("dbstatus"));
    setargs(1,"dbinit");CHECK(maintenance("dbinit")&&healthy());
    CHECK(levels[0]&&levels[0]->level==0&&levels[1]->level==5);
    sqlite3 *db=NULL;char path[1024];
    snprintf(path,sizeof(path),"%s/.overzealous-private/players.sqlite3",getenv("HOME"));
    struct stat st;CHECK(stat(path,&st)==0&&(st.st_mode&0777)==0600);
    CHECK(dbopen(path,&db)==SQLITE_OK);
    CHECK(db_number(db,"PRAGMA user_version")==2);
    CHECK(db_number(db,"SELECT initialized FROM meta")==1);
    setargs(1,"dbimport");CHECK(maintenance("dbimport"));CHECK(db_number(db,"SELECT count(*) FROM levels")==2);
    snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
    snprintf(clients[1].pers.cl_guid,sizeof(clients[1].pers.cl_guid),"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
    snprintf(clients[0].pers.netname,sizeof(clients[0].pers.netname),"O'Brien; DROP TABLE players;");
    lev->time=1000;clients[0].sess.kills=10;clients[0].sess.deaths=5;
    begin(0);begin(0);CHECK(db_number(db,"SELECT visits FROM players ORDER BY id LIMIT 1")==1);
    clients[0].sess.kills=12;clients[0].sess.deaths=6;clients[0].sess.damage_given=100;
    lev->time=32000;frame();
    CHECK(db_number(db,"SELECT kills FROM players ORDER BY id LIMIT 1")==2);
    CHECK(db_number(db,"SELECT play_msec FROM players ORDER BY id LIMIT 1")==31000);
    CHECK(db_number(db,"SELECT length(last_ip) FROM players ORDER BY id LIMIT 1")==0);
    snprintf(clients[0].pers.netname,sizeof(clients[0].pers.netname),"Renamed");
    clients[0].sess.kills=0;lev->time=64000;frame();
    CHECK(db_number(db,"SELECT kills FROM players ORDER BY id LIMIT 1")==2); /* session counters reset safely */
    CHECK(db_number(db,"SELECT count(*) FROM aliases WHERE guid='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'")==2);
    fp(0,"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc");
    CHECK(db_number(db,"SELECT length(fingerprint) FROM players ORDER BY id LIMIT 1")==64);
    fp(0,"");CHECK(db_number(db,"SELECT length(fingerprint) FROM players ORDER BY id LIMIT 1")==0);
    for(int i=0;i<SK_NUM_SKILLS;++i)clients[0].sess.skillpoints[i]=(float)(i+10);
    CHECK(write_xp(&ents[0]));float xp[SK_NUM_SKILLS];time_t stamp=0;
    CHECK(read_xp(&ents[0],&stamp,xp)&&stamp>0&&xp[0]==10&&xp[SK_NUM_SKILLS-1]==SK_NUM_SKILLS+9);
    /* Gameplay XP entrypoints use SQLite without any g_XPSaveDirectory. */
    ((vmCvar_t *)sym("g_XPSave"))->integer=1;
    ((vmCvar_t *)sym("g_XPSaveDirectory"))->string[0]=0;
    for(int i=0;i<SK_NUM_SKILLS;++i)clients[0].sess.skillpoints[i]=0;
    clients[0].sess.startxptotal=0;
    qboolean (*load_xp)(gentity_t *)=sym("G_xpsave_load");
    CHECK(load_xp(&ents[0])&&clients[0].sess.skillpoints[0]==10);
    reset_xp();CHECK(!read_xp(&ents[0],&stamp,xp));
    begin(1);
    setargs(4,"useredit","0","-level","5");CHECK(check_command(NULL));
    CHECK(db_number(db,"SELECT level FROM admins")==5);
    setargs(4,"useredit","1","-note","a note with spaces");CHECK(check_command(NULL));
    CHECK(db_number(db,"SELECT count(*) FROM players WHERE note='a note with spaces'")==1);
    require_admin_auth=1;
    setargs(2,"!userinfo","1");reset_messages();CHECK(!check_command(&ents[0]));
    CHECK(!message_contains(0,"a note with spaces"));
    require_admin_auth=0;
    setargs(2,"!userinfo","1");reset_messages();CHECK(check_command(&ents[0])&&message_contains(0,"a note with spaces"));
    setargs(4,"!useredit","0","-level","0");CHECK(!check_command(&ents[0])); /* self hierarchy */
    setargs(4,"!useredit","1","-flags","*");CHECK(!check_command(&ents[0])); /* console only */
    setargs(4,"levadd","3","Moderator","hiqse");CHECK(check_command(NULL));
    CHECK(db_number(db,"SELECT count(*) FROM levels")==3);
    setargs(4,"useredit","1","-level","3");CHECK(check_command(NULL));
    setargs(2,"levdelete","3");CHECK(!check_command(NULL)); /* foreign key protects live assignments */
    CHECK(db_number(db,"SELECT count(*) FROM levels")==3);
    setargs(2,"userdelete","1");CHECK(!check_command(NULL)); /* connected */
    end(1);clients[1].pers.connected=CON_DISCONNECTED;setargs(2,"userdelete","bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
    CHECK(check_command(NULL));CHECK(db_number(db,"SELECT count(*) FROM players")==1);
    /* Failed compatibility save rolls back and restores authoritative views,
       but locks admin permissions/admission until explicit recovery. */
    int saved_level=admins[0]->level;admins[0]->level=123456;
    CHECK(!save()&&!healthy());
    CHECK(db_number(db,"SELECT level FROM admins")==saved_level);
    CHECK(admins[0]->level==saved_level);
    CHECK(load()&&healthy());
    CHECK(dbexec(db,"BEGIN;SELECT count(*) FROM players",NULL,NULL,NULL)==SQLITE_OK);
    admins[0]->level=0;
    CHECK(!save()&&!healthy()); /* COMMIT busy: rollback, not a dangling transaction */
    CHECK(db_number(db,"SELECT level FROM admins")==saved_level);
    CHECK(dbexec(db,"COMMIT",NULL,NULL,NULL)==SQLITE_OK);
    CHECK(load()&&healthy());
    /* Corrupt/oversized view is never partially published. */
    CHECK(dbexec(db,"UPDATE levels SET flags=printf('%0100d',0) WHERE level=5",NULL,NULL,NULL)==SQLITE_OK);
    g_shrubbot_level_t *old=levels[0];CHECK(!load()&&!healthy()&&levels[0]==old);
    CHECK(dbexec(db,"UPDATE levels SET flags='*' WHERE level=5",NULL,NULL,NULL)==SQLITE_OK);
    CHECK(load()&&healthy());
    end(0);clients[0].pers.connected=CON_DISCONNECTED;
    setargs(1,"dbbackup");reset_messages();CHECK(maintenance("dbbackup"));CHECK(strstr(console_output,"consistent private backup"));
    char backup_path[1200];const char *backup_text=strstr(console_output,"backup at ");CHECK(backup_text);
    snprintf(backup_path,sizeof(backup_path),"%s",backup_text+10);
    char *newline=strchr(backup_path,'\n');if(newline)*newline=0;
    sqlite3 *copy=NULL;CHECK(dbopen(backup_path,&copy)==SQLITE_OK);
    CHECK(db_number(copy,"SELECT count(*) FROM players")==1);
    CHECK(db_number(copy,"SELECT level FROM admins")==saved_level);
    CHECK(dbclose(copy)==SQLITE_OK);
    /* Verify a version-1 -> version-2 migration with pre-migration backup. */
    close_db();cleanup();
    CHECK(dbexec(db,"DROP TABLE saved_xp;ALTER TABLE sanctions DROP COLUMN hwguid;PRAGMA user_version=1",NULL,NULL,NULL)==SQLITE_OK);
    init();CHECK(healthy()&&load());CHECK(db_number(db,"PRAGMA user_version")==2);
    close_db();cleanup();
    CHECK(dbexec(db,"PRAGMA user_version=999",NULL,NULL,NULL)==SQLITE_OK);
    init();CHECK(!healthy());CHECK(db_number(db,"PRAGMA user_version")==999);close_db();
    CHECK(dbexec(db,"PRAGMA user_version=2",NULL,NULL,NULL)==SQLITE_OK);CHECK(dbclose(db)==SQLITE_OK);
    /* Explicit legacy migration in a separate private profile, not boot fallback. */
    CHECK(setenv("OZ_SECURITY_PROFILE","db-import-fixture",1)==0);
    init();CHECK(!healthy());cfg_fixture=1;cfg_missing=0;
    const char *legacy="[level]\nlevel = 0\nname = Player\nflags = h\n[level]\nlevel = 5\nname = Owner\nflags = *\n[admin]\nguid = dddddddddddddddddddddddddddddddd\nname = Legacy\nlevel = 5\nflags = \"\"\n[ban]\nname = Banned\nguid = eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee\nip = 192.0.2.10\nreason = \"test ban\"\nmade = fixture\nexpires = 0\nbanner = Console\n[mute]\nname = Muted\nguid = ffffffffffffffffffffffffffffffff\nip = 192.0.2.11\nreason = \"test mute\"\nmade = fixture\nexpires = 0\nmuter = Console\n[command]\ncommand = fixturecmd\nexec = \"echo harmless\"\ndesc = test-command\nlevels = 5\n";
    cfg_data=(const unsigned char *)legacy;cfg_len=strlen(legacy);
    setargs(1,"dbimport");CHECK(maintenance("dbimport")&&healthy());CHECK(admins[0]&&admins[0]->level==5);
    snprintf(path,sizeof(path),"%s/.overzealous-private-db-import-fixture/players.sqlite3",getenv("HOME"));
    CHECK(dbopen(path,&db)==SQLITE_OK);
    CHECK(db_number(db,"SELECT count(*) FROM sanctions")==2);
    CHECK(db_number(db,"SELECT count(*) FROM commands")==1);
    CHECK(db_number(db,"SELECT last_seen FROM players")==0); /* role import is not a player visit */
    admins[0]->level=0;((void (*)(void))sym("_shrubbot_writeconfig"))();
    CHECK(healthy()&&load()&&admins[0]->level==0);
    CHECK(db_number(db,"SELECT last_seen FROM players")==0);
    CHECK(db_number(db,"SELECT count(*) FROM sanctions")==2);
    CHECK(dbclose(db)==SQLITE_OK);
    close_db();cleanup();
    /* First start fills a new store automatically (g_main calls AutoInit). */
    void (*auto_init)(void)=sym("G_DB_AutoInit");
    CHECK(setenv("OZ_SECURITY_PROFILE","auto-fresh",1)==0);
    cfg_missing=1;init();CHECK(!healthy());reset_messages();auto_init();CHECK(healthy()&&load());
    CHECK(strstr(console_output,"creating a new store")&&strstr(console_output,"PlayerDB: initialized"));
    CHECK(levels[0]&&levels[0]->level==0&&levels[1]&&levels[1]->level==5&&!levels[2]&&!admins[0]);
    close_db();cleanup();init();CHECK(healthy());reset_messages();auto_init(); /* existing store untouched */
    CHECK(!strstr(console_output,"first start")&&load()&&levels[1]&&levels[1]->level==5);
    close_db();cleanup();
    /* An existing legacy shrubbot file is imported, never discarded. */
    CHECK(setenv("OZ_SECURITY_PROFILE","auto-import",1)==0);
    cfg_missing=0;cfg_data=(const unsigned char *)legacy;cfg_len=strlen(legacy);
    init();reset_messages();auto_init();CHECK(healthy()&&load()&&admins[0]&&admins[0]->level==5&&bans[0]);
    CHECK(strstr(console_output,"importing legacy shrubbot.cfg automatically"));
    close_db();cleanup();
    /* A broken legacy file keeps the store uninitialized: no silent fresh start. */
    CHECK(setenv("OZ_SECURITY_PROFILE","auto-broken",1)==0);
    { static const char broken[]="[level]\nlevel = 0\0[admin]\n";
      cfg_data=(const unsigned char *)broken;cfg_len=sizeof(broken)-1; }
    init();reset_messages();auto_init();CHECK(!healthy()&&strstr(console_output,"automatic import failed"));
    close_db();cleanup();init();CHECK(!healthy());close_db();cleanup(); /* still uninitialized next start */
    /* g_playerDBAutoInit 0 restores the manual step. */
    CHECK(setenv("OZ_SECURITY_PROFILE","auto-off",1)==0);
    db_auto_init=0;cfg_missing=1;init();reset_messages();auto_init();
    CHECK(!healthy()&&strstr(console_output,"g_playerDBAutoInit is 0"));
    db_auto_init=1;close_db();cleanup();
    /* Fresh server owner: g_ownerGUID gets the top level and a login key. */
    {
    void (*bootstrap)(void)=sym("G_DB_BootstrapOwner");void (*oz_reset)(int)=sym("G_OZ_Reset");
    int (*getkey)(const char *,unsigned char *,int)=sym("OZ_PrivateKey");unsigned char key[32],again[32];
    const char *owner="ABCDEFABCDEFABCDEFABCDEFABCDEF12",*ownerKey="admin-abcdefabcdefabcdefabcdefabcdef12";
    CHECK(setenv("OZ_SECURITY_PROFILE","fresh-owner",1)==0);oz_reset(-1);
    cfg_missing=1;owner_guid[0]=0;init();auto_init();CHECK(healthy()&&load());
    reset_messages();bootstrap();CHECK(strstr(console_output,"no admins yet")&&!admins[0]);
    snprintf(owner_guid,sizeof(owner_guid),"not-a-guid");reset_messages();bootstrap();
    CHECK(strstr(console_output,"must be a 32-character hex")&&!admins[0]);
    snprintf(owner_guid,sizeof(owner_guid),"%s",owner);reset_messages();bootstrap();
    CHECK(admins[0]&&!admins[1]&&admins[0]->level==5&&!strcmp(admins[0]->guid,"abcdefabcdefabcdefabcdefabcdef12"));
    CHECK(strstr(console_output,"set to level 5 (Owner)")&&strstr(console_output,"owner login key created at"));
    CHECK(!strstr(console_output,"owner credential unavailable"));
    CHECK(getkey(ownerKey,key,0));
    close_db();cleanup();init();CHECK(healthy()&&load()&&admins[0]&&admins[0]->level==5); /* persisted */
    reset_messages();bootstrap();CHECK(!strstr(console_output,"set to level")&&!strstr(console_output,"key created")); /* idempotent */
    CHECK(getkey(ownerKey,again,0)&&!memcmp(key,again,32)); /* key never replaced */
    snprintf(owner_guid,sizeof(owner_guid),"%s","11111111111111111111111111111111");
    reset_messages();bootstrap();CHECK(strstr(console_output,"another admin already holds level 5"));
    CHECK(admins[0]&&!admins[1]); /* a second owner is never added */
    owner_guid[0]=0;close_db();cleanup();
    }
    cfg_fixture=0;unsetenv("OZ_SECURITY_PROFILE");player_db=0;init();CHECK(healthy());
    puts("unified SQLite: persistence, migration, rollback, permissions, XP, privacy and backup passed");
}
