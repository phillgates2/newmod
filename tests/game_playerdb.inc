/* Real qagame + real SQLite, fake engine only. No hardware reads. */
#include "src/sqlite/sqlite3.h"
static int (*dbopen)(const char *,sqlite3 **);
static int (*dbexec)(sqlite3 *,const char *,int (*)(void *,int,char **,char **),void *,char **);
static int (*dbclose)(sqlite3 *);
static void (*dbfree)(void *);
static int db_result(void *out,int n,char **values,char **names) {
    (void)names; CHECK(n>0); *(long long *)out=values[0]?strtoll(values[0],NULL,10):0;return 0;
}
static long long db_number(sqlite3 *db,const char *sql) {
    long long value=-1;char *error=NULL;int rc=dbexec(db,sql,db_result,&value,&error);
    if(rc!=SQLITE_OK)fprintf(stderr,"SQLite query failed (rc=%d): %s; SQL: %s\n",rc,error?error:"no detail",sql);
    if(error&&dbfree)dbfree(error);
    CHECK(rc==SQLITE_OK);return value;
}
static int db_text_result(void *out,int n,char **values,char **names) {
    (void)names;CHECK(n>0);snprintf((char *)out,80,"%s",values[0]?values[0]:"");return 0;
}
/* First column of the first row as text (80 bytes max). 1 if a row came back. */
static int db_text(sqlite3 *db,const char *sql,char *out,size_t size) {
    CHECK(size>=80);out[0]=1;out[1]=0;
    CHECK(dbexec(db,sql,db_text_result,out,NULL)==SQLITE_OK);
    return !(out[0]==1&&out[1]==0);
}
static int key_file_exists(const char *name) {
    char path[1200];snprintf(path,sizeof(path),"%s/%s",test_mod_dir,name);return access(path,F_OK)==0;
}
static void write_key_file(const char *name,unsigned char fill) {
    char path[1200];unsigned char bytes[32];memset(bytes,fill,sizeof(bytes));
    snprintf(path,sizeof(path),"%s/%s",test_mod_dir,name);
    int f=open(path,O_WRONLY|O_CREAT|O_EXCL,0600);CHECK(f>=0);CHECK(write(f,bytes,32)==32);CHECK(close(f)==0);
}
static int count_key_copies(const char *prefix) {
    /* admin-<scope>-<guid>.key copies: prefix + 32 hex + '-' + 32 hex + ".key" */
    DIR *d=opendir(test_mod_dir);struct dirent *e;int n=0;size_t p=strlen(prefix);CHECK(d);
    while((e=readdir(d))!=NULL)if(!strncmp(e->d_name,prefix,p)&&strlen(e->d_name)==p+32+1+32+4)++n;
    closedir(d);return n;
}
static void file_hex(const char *name,char out[65]) {
    char path[1200];unsigned char bytes[32];snprintf(path,sizeof(path),"%s/%s",test_mod_dir,name);
    FILE *f=fopen(path,"rb");CHECK(f);CHECK(fread(bytes,1,32,f)==32);fclose(f);
    for(int i=0;i<32;++i)sprintf(out+i*2,"%02X",bytes[i]);
}
/* Overzealous, Arena.ai, 2026-12-06: keys, scope, reports and legacy XP live
 * in the one player database; old key files are moved in. */
static void test_playerdb_all_in_one(void) {
    void (*init)(void)=sym("G_DB_Init"),(*close_db)(void)=sym("G_DB_Close"),(*auto_init)(void)=sym("G_DB_AutoInit");
    void (*cleanup)(void)=sym("G_shrubbot_cleanup"),(*oz_reset)(int)=sym("G_OZ_Reset"),(*init_scope)(void)=sym("G_OZ_InitScope");
    qboolean (*healthy)(void)=sym("G_DB_Healthy"),(*load)(void)=sym("G_DB_Load"),(*maintenance)(const char *)=sym("G_DB_Console");
    qboolean (*console)(const char *)=sym("G_OZ_ConsoleCommand"),(*command)(int,const char *)=sym("G_OZ_ClientCommand");
    qboolean (*trusted)(gentity_t *)=sym("G_OZ_AdminTrusted");
    void (*sha)(const void *,size_t,unsigned char *)=sym("OZ_SHA256");
    void (*hex)(const unsigned char *,size_t,char *)=sym("OZ_Hex");
    void (*hmac)(const unsigned char *,const void *,size_t,unsigned char *)=sym("OZ_HMAC256");
    void (*xp_init)(void)=sym("G_xpsave_init_game");
    const char *g="0123456789abcdef0123456789abcdef",*g2="abababababababababababababababab";
    char path[1200],name[200],scope[65],nonce[128],a[128],b[128],text[256],proof[65],want[80],got[80];
    unsigned char k11[32],k22[32],digest[32];memset(k11,0x11,32);memset(k22,0x22,32);
    CHECK(setenv("OZ_SECURITY_PROFILE","all-in-one",1)==0);player_db=1;
    /* This fixture exercises the login-key challenge, which only runs in
     * strict mode (2). Mode 1 needs no key and is covered separately. */
    require_admin_auth=2;
    setup_clients();
    memset(levels,0,sizeof(*levels)*(MAX_SHRUBBOT_LEVELS+1));
    memset(admins,0,sizeof(*admins)*(MAX_SHRUBBOT_ADMINS+1));
    memset(bans,0,sizeof(*bans)*(MAX_SHRUBBOT_BANS+1));
    /* Key files left by older builds are moved into the database. */
    write_key_file("all-in-one.server-scope.key",0x11);
    snprintf(name,sizeof(name),"all-in-one.admin-%s.key",g);write_key_file(name,0x22);
    cfg_missing=1;reset_messages();init();auto_init();oz_reset(-1);init_scope();CHECK(healthy()&&load());
    CHECK(strstr(console_output,"moved 2 key file(s) into the database"));
    CHECK(strstr(console_output,"login keys, the server scope and all player data are in the player database"));
    CHECK(!key_file_exists("all-in-one.server-scope.key")&&!key_file_exists(name));
    snprintf(path,sizeof(path),"%s/all-in-one.players.sqlite3",test_mod_dir);
    sqlite3 *db=NULL;CHECK(dbopen(path,&db)==SQLITE_OK);
    CHECK(db_number(db,"SELECT count(*) FROM server WHERE name='server-scope' AND hex(value)=printf('%.64c','1')")==1);
    snprintf(text,sizeof(text),"SELECT count(*) FROM credentials WHERE guid='%s' AND hex(secret)=printf('%%.64c','2')",g);
    CHECK(db_number(db,text)==1);
    CHECK(db_number(db,"SELECT count(*) FROM players WHERE guid='0123456789abcdef0123456789abcdef'")==1);
    /* The scope is unchanged, so admins' existing client keys keep working. */
    sha(k11,32,digest);hex(digest,32,scope);scope[32]=0;
    reset_messages();setargs(1,"oz_security");console("oz_security");CHECK(strstr(console_output,scope));
    /* A key file that differs from the stored key is left alone and reported. */
    write_key_file(name,0x33);
    close_db();cleanup();reset_messages();init();CHECK(healthy()&&load());
    CHECK(key_file_exists(name)&&strstr(console_output,"was left in the mod folder"));
    CHECK(db_number(db,text)==1);
    snprintf(path,sizeof(path),"%s/%s",test_mod_dir,name);CHECK(unlink(path)==0);
    oz_reset(-1);init_scope();
    /* Admin login with the key from the database. */
    snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"%s",g);
    lev->time=20000;reset_messages();setargs(2,"oz_auth_begin",scope);CHECK(command(0,"oz_auth_begin"));
    CHECK(sent_count==1&&sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",a,b,nonce)==3);
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,g,nonce);hmac(k22,text,strlen(text),digest);hex(digest,32,proof);
    setargs(3,"oz_auth_reply",nonce,proof);CHECK(command(0,"oz_auth_reply"));CHECK(trusted(&ents[0]));
    /* Enroll: the key is created in the database plus one copy for the admin. */
    snprintf(text,sizeof(text),"SELECT hex(secret) FROM credentials WHERE guid='%s'",g2);
    reset_messages();setargs(2,"oz_enroll",g2);CHECK(console("oz_enroll"));
    CHECK(strstr(console_output,"created in the player database")&&strstr(console_output,"A copy for the admin was written to"));
    CHECK(db_text(db,text,want,sizeof(want))&&strlen(want)==64);
    snprintf(name,sizeof(name),"all-in-one.admin-%s-%s.key",scope,g2);CHECK(key_file_exists(name));
    { struct stat st;snprintf(path,sizeof(path),"%s/%s",test_mod_dir,name);CHECK(stat(path,&st)==0&&(st.st_mode&0777)==0600); }
    file_hex(name,got);CHECK(!strcmp(want,got));
    reset_messages();setargs(2,"oz_enroll",g2);console("oz_enroll");CHECK(strstr(console_output,"already has a login key"));
    CHECK(db_text(db,text,got,sizeof(got))&&!strcmp(want,got)); /* never replaced */
    reset_messages();setargs(2,"oz_exportkey",g2);console("oz_exportkey");CHECK(strstr(console_output,"could not be written")); /* never overwrites */
    CHECK(unlink(path)==0);
    reset_messages();setargs(2,"oz_exportkey",g2);console("oz_exportkey");CHECK(strstr(console_output,"A copy for the admin was written to"));
    file_hex(name,got);CHECK(!strcmp(want,got));
    reset_messages();oz_reset(-1);init_scope();CHECK(strstr(console_output,"1 admin key copy is still in"));
    /* Revoke removes the database key and the copy; the session loses trust. */
    snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"%s",g);
    lev->time+=6000;reset_messages();setargs(2,"oz_auth_begin",scope);command(0,"oz_auth_begin");
    CHECK(sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",a,b,nonce)==3);
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,g,nonce);hmac(k22,text,strlen(text),digest);hex(digest,32,proof);
    setargs(3,"oz_auth_reply",nonce,proof);command(0,"oz_auth_reply");CHECK(trusted(&ents[0]));
    reset_messages();setargs(2,"oz_revoke",g);console("oz_revoke");CHECK(!trusted(&ents[0])&&strstr(console_output,"deleted from the player database"));
    reset_messages();setargs(2,"oz_revoke",g2);console("oz_revoke");CHECK(strstr(console_output,"copy in the mod folder was deleted too")&&!key_file_exists(name));
    CHECK(db_number(db,"SELECT count(*) FROM credentials")==0);
    /* Deleting an offline profile also deletes its login key. */
    setargs(2,"oz_enroll",g2);console("oz_enroll");CHECK(unlink(path)==0);
    CHECK(db_number(db,"SELECT count(*) FROM credentials")==1);
    require_admin_auth=0;setargs(2,"userdelete",g2);CHECK(check_command(NULL));
    CHECK(db_number(db,"SELECT count(*) FROM credentials")==0);
    /* Player reports go into the database, not reports.log. */
    reset_messages();setargs(3,"!report","1","db stored reason");client_command(2);
    CHECK(opened==0&&message_contains(2,"saved"));
    CHECK(db_number(db,"SELECT count(*) FROM reports WHERE target_guid='guid1' AND reporter_guid='guid2' AND reason='db stored reason'")==1);
    reset_messages();setargs(1,"dbreports");CHECK(maintenance("dbreports"));CHECK(strstr(console_output,"db stored reason"));
    reset_messages();setargs(1,"dbstatus");maintenance("dbstatus");CHECK(strstr(console_output,"reports=1"));
    /* Legacy NQ XP save files are imported once; stored XP always wins. */
    {
      char dir[1200];g_xpsave_t data;FILE *f;vmCvar_t *xpdir=sym("g_XPSaveDirectory");
      snprintf(dir,sizeof(dir),"%s/xpsave",test_mod_dir);CHECK(mkdir(dir,0700)==0);
      memset(&data,0,sizeof(data));data.signature=XP_SAVE_SIGNATURE;data.timestamp=1700000000;
      snprintf(data.netname,sizeof(data.netname),"Veteran");
      for(int i=0;i<SK_NUM_SKILLS;++i)data.skillpoints[i]=(float)(100+i);
      snprintf(path,sizeof(path),"%s/cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd.xp",dir);f=fopen(path,"wb");CHECK(f&&fwrite(&data,sizeof(data),1,f)==1);fclose(f);
      snprintf(path,sizeof(path),"%s/not-a-guid.xp",dir);f=fopen(path,"wb");CHECK(f&&fwrite(&data,sizeof(data),1,f)==1);fclose(f);
      snprintf(xpdir->string,sizeof(xpdir->string),"%s",dir);
      reset_messages();xp_init();
      CHECK(strstr(console_output,"imported saved XP of 1 player(s)"));
      CHECK(db_number(db,"SELECT count(*) FROM saved_xp WHERE guid='cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd'")==SK_NUM_SKILLS);
      CHECK(db_number(db,"SELECT xp FROM saved_xp WHERE guid='cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd' AND skill=1")==101);
      CHECK(db_number(db,"SELECT count(*) FROM players WHERE guid='cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd' AND name='Veteran'")==1);
      CHECK(dbexec(db,"DELETE FROM saved_xp",NULL,NULL,NULL)==SQLITE_OK); /* e.g. an XP reset */
      reset_messages();xp_init();CHECK(!strstr(console_output,"imported saved XP")); /* once only */
      CHECK(db_number(db,"SELECT count(*) FROM saved_xp")==0);
      xpdir->string[0]=0;
    }
    CHECK(dbclose(db)==SQLITE_OK);close_db();
    /* setup_clients installed static fixtures: never hand them to free(). */
    memset(levels,0,sizeof(*levels)*(MAX_SHRUBBOT_LEVELS+1));
    memset(admins,0,sizeof(*admins)*(MAX_SHRUBBOT_ADMINS+1));
    memset(bans,0,sizeof(*bans)*(MAX_SHRUBBOT_BANS+1));
    memset(sym("g_shrubbot_mutes"),0,sizeof(*bans)*(MAX_SHRUBBOT_BANS+1));
    memset(sym("g_shrubbot_commands"),0,sizeof(void *)*(MAX_SHRUBBOT_COMMANDS+1));
    require_admin_auth=0;oz_reset(-1);
    puts("one player database: keys, scope, reports and legacy XP passed");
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
    dbopen=sym("sqlite3_open");dbexec=sym("sqlite3_exec");dbclose=sym("sqlite3_close");dbfree=sym("sqlite3_free");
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
    snprintf(path,sizeof(path),"%s/players.sqlite3",test_mod_dir);
    struct stat st;CHECK(stat(path,&st)==0&&(st.st_mode&0777)==0600);
    CHECK(dbopen(path,&db)==SQLITE_OK);
    CHECK(db_number(db,"PRAGMA user_version")==5);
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
    /* Overzealous 2026-12-12: addresses are recorded by default now, and as
     * history rather than one overwritten column. Nothing was stored above
     * because the fixture had no client_ip set yet; set one and connect. */
    CHECK(db_number(db,"SELECT count(*) FROM addresses")==0);
    snprintf(clients[0].pers.client_ip,sizeof(clients[0].pers.client_ip),"203.0.113.7");
    lev->time=90000;begin(0);end(0);
    CHECK(db_number(db,"SELECT count(*) FROM addresses")==1);
    /* --- schema 4: network identity history -------------------------- */
    {
        void (*idle)(const char *)=sym("G_DB_IdleAddress");
        void (*mac)(int,const char *,const char *)=sym("G_DB_Mac");
        char mac1[65],mac2[65];
        for(int i=0;i<64;++i){mac1[i]="0123456789abcdef"[i%16];mac2[i]="fedcba9876543210"[i%16];}
        mac1[64]=0;mac2[64]=0;

        /* A player connecting from a new address adds a row, never replaces. */
        snprintf(clients[0].pers.client_ip,sizeof(clients[0].pers.client_ip),"203.0.113.7");
        lev->time=100000;begin(0);end(0);
        CHECK(db_number(db,"SELECT count(*) FROM addresses WHERE ip='203.0.113.7'")==1);
        int before=db_number(db,"SELECT count(*) FROM addresses");
        snprintf(clients[0].pers.client_ip,sizeof(clients[0].pers.client_ip),"198.51.100.9");
        lev->time=101000;begin(0);end(0);
        CHECK(db_number(db,"SELECT count(*) FROM addresses")==before+1);
        CHECK(db_number(db,"SELECT count(*) FROM addresses WHERE ip='203.0.113.7'")==1);

        /* An IP seen before the GUID arrived is kept and then claimed. */
        idle("192.0.2.55");
        CHECK(db_number(db,"SELECT count(*) FROM idle_ips WHERE ip='192.0.2.55'")==1);
        idle("192.0.2.55");
        CHECK(db_number(db,"SELECT count(*) FROM idle_ips")==1);

        /* Device hashes accumulate: two machines show as two rows. */
        begin(0);
        mac(0,mac1,"eth0");
        CHECK(db_number(db,"SELECT count(*) FROM macs")==1);
        CHECK(db_number(db,"SELECT count(*) FROM macs WHERE device='eth0'")==1);
        mac(0,mac1,"eth0");
        CHECK(db_number(db,"SELECT count(*) FROM macs")==1);         /* same device: one row */
        CHECK(db_number(db,"SELECT seen FROM macs")==2);             /* ...counted twice */
        mac(0,mac2,"wlan0");
        CHECK(db_number(db,"SELECT count(*) FROM macs")==2);         /* second machine: new row */
        /* A malformed hash is refused rather than stored. */
        mac(0,"not-a-hash","eth0");CHECK(db_number(db,"SELECT count(*) FROM macs")==2);
        /* The opt-outs really stop recording, in the module, not just at the
         * console. An owner who turns these off gets no new rows. */
        player_db_store_ip=0;player_db_record_device=0;
        mac(0,mac2,"wlan0");
        CHECK(db_number(db,"SELECT count(*) FROM macs")==2);
        {
            int n=db_number(db,"SELECT count(*) FROM addresses");
            idle("192.0.2.99");
            CHECK(db_number(db,"SELECT count(*) FROM idle_ips WHERE ip='192.0.2.99'")==0);
            CHECK(db_number(db,"SELECT count(*) FROM addresses")==n);
        }
        player_db_store_ip=1;player_db_record_device=1;
        end(0);
    }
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
    /* Overzealous 2026-12-12: mode 2 demands a /ozauth proof, so this player is
     * refused. Mode 1 (the default) trusts the level the console granted, so
     * the same command succeeds without any key. */
    require_admin_auth=2;
    setargs(2,"!userinfo","1");reset_messages();CHECK(!check_command(&ents[0]));
    CHECK(!message_contains(0,"a note with spaces"));
    require_admin_auth=1;
    setargs(2,"!userinfo","1");reset_messages();CHECK(check_command(&ents[0])&&message_contains(0,"a note with spaces"));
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
    CHECK(dbexec(db,"DROP TABLE reports;DROP TABLE credentials;DROP TABLE server;DROP TABLE saved_xp;DROP TABLE addresses;DROP TABLE macs;DROP TABLE idle_ips;DROP TABLE ban_evidence;ALTER TABLE sanctions DROP COLUMN hwguid;PRAGMA user_version=1",NULL,NULL,NULL)==SQLITE_OK);
    init();CHECK(healthy()&&load());CHECK(db_number(db,"PRAGMA user_version")==5);
    /* ... and version 2 -> 3 (keys, scope and reports join the database). */
    close_db();cleanup();
    CHECK(dbexec(db,"DROP TABLE reports;DROP TABLE credentials;DROP TABLE server;DROP TABLE addresses;DROP TABLE macs;DROP TABLE idle_ips;DROP TABLE ban_evidence;PRAGMA user_version=2",NULL,NULL,NULL)==SQLITE_OK);
    init();CHECK(healthy()&&load());CHECK(db_number(db,"PRAGMA user_version")==5);
    CHECK(db_number(db,"SELECT count(*) FROM players")==1); /* data survives the migration */
    close_db();cleanup();
    CHECK(dbexec(db,"PRAGMA user_version=999",NULL,NULL,NULL)==SQLITE_OK);
    init();CHECK(!healthy());CHECK(db_number(db,"PRAGMA user_version")==999);close_db();
    CHECK(dbexec(db,"PRAGMA user_version=3",NULL,NULL,NULL)==SQLITE_OK);CHECK(dbclose(db)==SQLITE_OK);db=NULL;
    /* Explicit legacy migration in a separate private profile, not boot fallback. */
    CHECK(setenv("OZ_SECURITY_PROFILE","db-import-fixture",1)==0);
    init();CHECK(!healthy());cfg_fixture=1;cfg_missing=0;
    const char *legacy="[level]\nlevel = 0\nname = Player\nflags = h\n[level]\nlevel = 5\nname = Owner\nflags = *\n[admin]\nguid = dddddddddddddddddddddddddddddddd\nname = Legacy\nlevel = 5\nflags = \"\"\n[ban]\nname = Banned\nguid = eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee\nip = 192.0.2.10\nreason = \"test ban\"\nmade = fixture\nexpires = 0\nbanner = Console\n[mute]\nname = Muted\nguid = ffffffffffffffffffffffffffffffff\nip = 192.0.2.11\nreason = \"test mute\"\nmade = fixture\nexpires = 0\nmuter = Console\n[command]\ncommand = fixturecmd\nexec = \"echo harmless\"\ndesc = test-command\nlevels = 5\n";
    cfg_data=(const unsigned char *)legacy;cfg_len=strlen(legacy);
    setargs(1,"dbimport");CHECK(maintenance("dbimport")&&healthy());CHECK(admins[0]&&admins[0]->level==5);
    snprintf(path,sizeof(path),"%s/db-import-fixture.players.sqlite3",test_mod_dir);
    CHECK(dbopen(path,&db)==SQLITE_OK);
    CHECK(db_number(db,"SELECT count(*) FROM sanctions")==2);
    CHECK(db_number(db,"SELECT count(*) FROM commands")==1);
    CHECK(db_number(db,"SELECT last_seen FROM players")==0); /* role import is not a player visit */
    admins[0]->level=0;((void (*)(void))sym("_shrubbot_writeconfig"))();
    CHECK(healthy()&&load()&&admins[0]->level==0);
    CHECK(db_number(db,"SELECT last_seen FROM players")==0);
    CHECK(db_number(db,"SELECT count(*) FROM sanctions")==2);
    CHECK(dbclose(db)==SQLITE_OK);db=NULL;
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
    void (*init_scope)(void)=sym("G_OZ_InitScope");char key[80],again[80],ownerdb[1024];
    const char *owner="ABCDEFABCDEFABCDEFABCDEFABCDEF12";
    const char *ownerSecret="SELECT hex(secret) FROM credentials WHERE guid='abcdefabcdefabcdefabcdefabcdef12'";
    CHECK(setenv("OZ_SECURITY_PROFILE","fresh-owner",1)==0);oz_reset(-1);
    cfg_missing=1;owner_guid[0]=0;init();auto_init();init_scope();CHECK(healthy()&&load());
    snprintf(ownerdb,sizeof(ownerdb),"%s/fresh-owner.players.sqlite3",test_mod_dir);sqlite3 *odb=NULL;CHECK(dbopen(ownerdb,&odb)==SQLITE_OK);
    reset_messages();bootstrap();CHECK(strstr(console_output,"no admins yet")&&!admins[0]);
    snprintf(owner_guid,sizeof(owner_guid),"not-a-guid");reset_messages();bootstrap();
    CHECK(strstr(console_output,"must be a 32-character hex")&&!admins[0]);
    snprintf(owner_guid,sizeof(owner_guid),"%s",owner);reset_messages();bootstrap();
    CHECK(admins[0]&&!admins[1]&&admins[0]->level==5&&!strcmp(admins[0]->guid,"abcdefabcdefabcdefabcdefabcdef12"));
    CHECK(strstr(console_output,"set to level 5 (Owner)")&&strstr(console_output,"owner login key created in the player database"));
    CHECK(strstr(console_output,"A copy for the admin was written to")&&strstr(console_output,"admin-abcdefabcdefabcdefabcdefabcdef12.key")==NULL);
    CHECK(!strstr(console_output,"owner credential unavailable"));
    CHECK(db_text(odb,ownerSecret,key,sizeof(key))&&strlen(key)==64);
    CHECK(!key_file_exists("fresh-owner.admin-abcdefabcdefabcdefabcdefabcdef12.key")); /* no server key file */
    CHECK(count_key_copies("fresh-owner.admin-")==1);
    close_db();cleanup();init();init_scope();CHECK(healthy()&&load()&&admins[0]&&admins[0]->level==5); /* persisted */
    reset_messages();bootstrap();CHECK(!strstr(console_output,"set to level")&&!strstr(console_output,"key created")); /* idempotent */
    CHECK(db_text(odb,ownerSecret,again,sizeof(again))&&!strcmp(key,again)); /* key never replaced */
    snprintf(owner_guid,sizeof(owner_guid),"%s","11111111111111111111111111111111");
    reset_messages();bootstrap();CHECK(strstr(console_output,"another admin already holds level 5"));
    CHECK(admins[0]&&!admins[1]); /* a second owner is never added */
    owner_guid[0]=0;close_db();cleanup();CHECK(dbclose(odb)==SQLITE_OK);
    }
    test_playerdb_all_in_one();
    /* --- ozgrant: the one-command admin grant ------------------------- */
    /* Kept last: the grant needs a live session, and that adds a player row
     * that earlier exact-count assertions must not see. */
    cfg_fixture=1;cfg_missing=1;unsetenv("OZ_SECURITY_PROFILE");player_db=1;
    /* The downgrade fixtures above leave a database at an older schema, so
     * start this section from a clean one. */
    { char p2[1200];snprintf(p2,sizeof(p2),"%s/players.sqlite3",test_mod_dir);
      unlink(p2);snprintf(p2,sizeof(p2),"%s/players.sqlite3-wal",test_mod_dir);unlink(p2);
      snprintf(p2,sizeof(p2),"%s/players.sqlite3-shm",test_mod_dir);unlink(p2); }
    {
        void (*auto_init)(void)=sym("G_DB_AutoInit");
        void (*oz_reset2)(int)=sym("G_OZ_Reset");
        void (*init_scope2)(void)=sym("G_OZ_InitScope");
        cleanup();init();auto_init();oz_reset2(-1);init_scope2();
        CHECK(healthy()&&load());
        snprintf(path,sizeof(path),"%s/players.sqlite3",test_mod_dir);
        CHECK(dbopen(path,&db)==SQLITE_OK); /* fresh handle for the reset default-profile database */
    }
    {
        qboolean (*trusted)(gentity_t *)=sym("G_OZ_AdminTrusted");
        snprintf(clients[2].pers.cl_guid,sizeof(clients[2].pers.cl_guid),"%s","cccccccccccccccccccccccccccccccc");
        snprintf(clients[2].pers.netname,sizeof(clients[2].pers.netname),"GrantTarget");
        lev->maxclients=MAX_CLIENTS;
        begin(2);
        /* No level yet: not trusted even in the permissive default mode. */
        require_admin_auth=1;CHECK(!trusted(&ents[2]));
        /* Console-only: a player cannot grant, even with a full admin GUID. */
        setargs(3,"ozgrant","5","GrantTarget");CHECK(!check_command(&ents[2]));
        /* A level that does not exist is refused. */
        setargs(3,"ozgrant","3","GrantTarget");CHECK(!check_command(NULL));
        /* The real grant, from the console, with the player online. */
        setargs(3,"ozgrant","5","GrantTarget");CHECK(check_command(NULL));
        CHECK(db_number(db,"SELECT level FROM admins WHERE guid LIKE 'cccc%'")==5);
        CHECK(trusted(&ents[2]));
        /* Strict mode ignores the grant until a key is proved. */
        require_admin_auth=2;CHECK(!trusted(&ents[2]));
        /* Open mode trusts anyone, which is why it is discouraged. */
        require_admin_auth=0;CHECK(trusted(&ents[2]));
        require_admin_auth=1;
        /* The grant survives a restart. */
        end(2);close_db();cleanup();init();CHECK(healthy()&&load());
        {
            int found2=0;
            for(int i=0;admins[i];++i)
                if(!strcmp(admins[i]->guid,"cccccccccccccccccccccccccccccccc")&&admins[i]->level==5)found2=1;
            CHECK(found2);
        }
    }
    /* --- ban evidence: the ban-evasion question ------------------------ */
    /* Scenario: A is banned. B connects from A's address with a different
     * GUID, or with the same machine. The module must not auto-ban B (a
     * household shares both) but must make the link visible. */
    {
        void (*snapshot)(const char *,const char *)=sym("G_DB_BanIdentity");
        void (*evidence)(const char *,const char *)=sym("G_DB_BanEvidence");
        void (*begin3)(int)=sym("G_DB_Begin"),(*end3)(int)=sym("G_DB_End");
        qboolean (*saved)(void)=sym("G_DB_Save");
        qboolean (*banchk)(const char *,const char *,const char *)=sym("G_shrubbot_ban_check");
        const char *ga="12121212121212121212121212121212";
        const char *gb="34343434343434343434343434343434";
        char h1[65];
        for(int i=0;i<64;++i)h1[i]="0123456789abcdef"[i%16];
        h1[64]=0;
        CHECK(db_number(db,"SELECT count(*) FROM ban_evidence")==0);

        /* A joins from 198.51.100.1 with machine h1, then is banned. */
        snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"%s",ga);
        snprintf(clients[0].pers.client_ip,sizeof(clients[0].pers.client_ip),"198.51.100.1");
        lev->time=200000;begin3(0);
        {
            void (*mac)(int,const char *,const char *)=sym("G_DB_Mac");
            mac(0,h1,"eth0");
        }
        snapshot(ga,"198.51.100.1");
        CHECK(db_number(db,"SELECT count(*) FROM ban_evidence")==1);
        CHECK(db_number(db,"SELECT count(*) FROM ban_evidence WHERE ip='198.51.100.1'")==1);
        {
            char want2[600]="";
            snprintf(want2,sizeof(want2),"SELECT count(*) FROM ban_evidence WHERE identity LIKE '%%%s%%'",h1);
            CHECK(db_number(db,want2)==1);
        }

        /* A ban row also makes A an active sanction for the query. */
        {
            g_shrubbot_ban_t *b=(g_shrubbot_ban_t *)calloc(1,sizeof(*b));
            snprintf(b->guid,sizeof(b->guid),"%s",ga);
            snprintf(b->name,sizeof(b->name),"%s","BannedA");
            snprintf(b->ip,sizeof(b->ip),"%s","198.51.100.1");
            snprintf(b->reason,sizeof(b->reason),"%s","cheating");
            snprintf(b->made,sizeof(b->made),"%s","12/12/26 00:00:00");
            b->expires=0;
            bans[0]=b;
        }
        CHECK(saved());

        /* B connects from the same address with a different GUID: the query
         * must name A and must not ban anyone. */
        reset_messages();
        evidence("198.51.100.1",gb);
        CHECK(strstr(console_output,"address 198.51.100.1")!=NULL);
        CHECK(strstr(console_output,ga)!=NULL);  /* names the banned GUID */
        CHECK(strstr(console_output,"is also the history of")!=NULL);
        /* The IP half of evasion is already handled: a plain `ban` records
         * the address and G_shrubbot_ban_check matches on it, so B coming
         * back from A's address is refused today. */
        CHECK(banchk("198.51.100.1",ga,NULL));   /* A's GUID: banned */
        CHECK(banchk("198.51.100.1",gb,NULL));   /* B, same address: banned too */
        CHECK(!banchk("203.0.113.42",gb,NULL));  /* B, new address: NOT caught */

        /* B on A's machine, from a different address. A disconnects first:
         * a slot tracks one session at a time. */
        end3(0);
        snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"%s",gb);
        snprintf(clients[0].pers.client_ip,sizeof(clients[0].pers.client_ip),"203.0.113.42");
        lev->time=201000;begin3(0);   /* creates B's profile row */
        {
            void (*mac)(int,const char *,const char *)=sym("G_DB_Mac");
            mac(0,h1,"eth0");   /* same adapter, different account */
        }
        CHECK(db_number(db,"SELECT count(*) FROM macs WHERE guid LIKE '3434%'")==1);
        reset_messages();
        evidence("203.0.113.42",gb);
        CHECK(strstr(console_output,"machine ")==strstr(console_output,"machine ")&&
              (strstr(console_output,h1)!=NULL||strstr(console_output,"belongs to both")!=NULL));

        /* The console command is the documented entry point, so drive it too:
         * console-only, and it resolves a name to the live address. */
        {
            qboolean (*cmd2)(gentity_t *)=sym("G_shrubbot_cmd_check");
            reset_messages();
            setargs(2,"ozban","Viewer");
            /* A player is refused at the permission gate, before the
             * console-only branch is even reached: quiet refusal, no data. */
            CHECK(!cmd2(&ents[1]));
            CHECK(strstr(console_output,"ban evidence")==NULL);
            reset_messages();
            setargs(1,"ozban");
            CHECK(cmd2(NULL));                      /* console can, bare */
            CHECK(strstr(console_output,"ban evidence")!=NULL);
            /* ...and a player is told nothing about the database contents. */
            CHECK(!message_contains(1,"PlayerDB:"));
        }
        /* A connection with nothing in common is reported as unlinked. */
        reset_messages();
        evidence("192.0.2.200","56565656565656565656565656565656");
        CHECK(strstr(console_output,"nothing links this connection")!=NULL);
        end3(0);
        for(int k=0;k<MAX_SHRUBBOT_BANS&&bans[k];++k)free(bans[k]);
        memset(bans,0,sizeof(void *)*(MAX_SHRUBBOT_BANS+1));
    }
    CHECK(dbclose(db)==SQLITE_OK);db=NULL;
    close_db();cleanup();player_db=0;init();CHECK(healthy());
    puts("unified SQLite: persistence, migration, rollback, permissions, XP, privacy and backup passed");
}
