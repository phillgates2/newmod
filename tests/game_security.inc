/* Included by the native fake-engine command harness. */
static void test_oz_security(void) {
    void (*reset)(int) = sym("G_OZ_Reset");
    qboolean (*trusted)(gentity_t *) = sym("G_OZ_AdminTrusted");
    qboolean (*command)(int,const char *) = sym("G_OZ_ClientCommand");
    qboolean (*console)(const char *) = sym("G_OZ_ConsoleCommand");
    void (*observe)(int,const usercmd_t *) = sym("G_OZ_Observe");
    int (*getkey)(const char *,unsigned char *,int) = sym("OZ_PrivateKey");
    void (*sha)(const void *,size_t,unsigned char *) = sym("OZ_SHA256");
    void (*hex)(const unsigned char *,size_t,char *) = sym("OZ_Hex");
    void (*hmac)(const unsigned char *,const void *,size_t,unsigned char *) = sym("OZ_HMAC256");
    int (*getlevel)(gentity_t *) = sym("G_shrubbot_level");
    qboolean (*permission)(gentity_t *,char) = sym("G_shrubbot_permission");
    char scope[65],nonce[128],oldnonce[128],proof[65],text[192],parsedScope[128],parsedGuid[128];
    unsigned char key[32],digest[32];
    const char *guid="0123456789abcdef0123456789abcdef";
    const char *zeros="0000000000000000000000000000000000000000000000000000000000000000";
    usercmd_t cmd={0};
    setup_clients();reset(-1);((void (*)(void))sym("G_OZ_InitScope"))();require_admin_auth=1; /* legacy key-file mode (g_playerDB 0) */
    snprintf(clients[0].pers.cl_guid,sizeof(clients[0].pers.cl_guid),"%s",guid);
    snprintf(clients[1].pers.cl_guid,sizeof(clients[1].pers.cl_guid),"%s",guid);
    snprintf(admin0.guid,sizeof(admin0.guid),"%s",guid);
    CHECK(!trusted(&ents[0])&&!trusted(&ents[1])&&trusted(NULL));
    CHECK(!permission(&ents[0],'q')&&getlevel(&ents[0])==0);
    CHECK(permission(&ents[0],'h')); /* level zero public help remains */
    CHECK(getkey("server-scope",key,0));sha(key,32,digest);hex(digest,32,scope);scope[32]=0;
    setargs(2,"oz_enroll",guid);CHECK(console("oz_enroll"));
    CHECK(getkey("admin-0123456789abcdef0123456789abcdef",key,0));
    lev->time=20000;reset_messages();setargs(2,"oz_auth_begin",scope);CHECK(command(0,"oz_auth_begin"));
    CHECK(sent_count==1&&sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",parsedScope,parsedGuid,nonce)==3);
    CHECK(!strcmp(parsedScope,scope)&&!strcmp(parsedGuid,guid));
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,guid,nonce);hmac(key,text,strlen(text),digest);hex(digest,32,proof);
    /* A correct proof in a different connection slot cannot authenticate. */
    setargs(3,"oz_auth_reply",nonce,proof);CHECK(command(1,"oz_auth_reply"));CHECK(!trusted(&ents[1]));
    CHECK(command(0,"oz_auth_reply"));CHECK(trusted(&ents[0])&&permission(&ents[0],'q')&&getlevel(&ents[0])==3);
    CHECK(command(0,"oz_auth_reply"));CHECK(trusted(&ents[0])); /* replay has no effect */
    snprintf(oldnonce,sizeof(oldnonce),"%s",nonce);
    reset(0);CHECK(!trusted(&ents[0]));
    setargs(3,"oz_auth_reply",oldnonce,proof);command(0,"oz_auth_reply");CHECK(!trusted(&ents[0]));
    lev->time+=5001;reset_messages();setargs(2,"oz_auth_begin",scope);command(0,"oz_auth_begin");
    CHECK(sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",parsedScope,parsedGuid,nonce)==3);
    CHECK(strcmp(nonce,oldnonce));
    setargs(3,"oz_auth_reply",oldnonce,proof);command(0,"oz_auth_reply");CHECK(!trusted(&ents[0]));
    /* Wrong proof consumes the challenge; a later valid response fails. */
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,guid,nonce);hmac(key,text,strlen(text),digest);hex(digest,32,proof);
    setargs(3,"oz_auth_reply",nonce,proof);command(0,"oz_auth_reply");CHECK(!trusted(&ents[0]));
    lev->time+=5001;reset_messages();setargs(2,"oz_auth_begin",scope);command(0,"oz_auth_begin");
    CHECK(sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",parsedScope,parsedGuid,nonce)==3);
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,guid,nonce);hmac(key,text,strlen(text),digest);hex(digest,32,proof);
    lev->time+=30001;setargs(3,"oz_auth_reply",nonce,proof);command(0,"oz_auth_reply");CHECK(!trusted(&ents[0]));
    /* Fingerprint opt-in request/proof neither authenticates nor grants level. */
    reset_messages();setargs(2,"oz_fp_begin",scope);command(1,"oz_fp_begin");
    CHECK(sscanf(sent[0].text,"oz_fp_challenge %127s %127s",parsedScope,nonce)==2);
    setargs(3,"oz_fp_reply",nonce,zeros);command(1,"oz_fp_reply");CHECK(!trusted(&ents[1])&&getlevel(&ents[1])==0);
    setargs(1,"oz_fp_clear");command(1,"oz_fp_clear");
    /* Authenticate once more then revoke: no GUID-only fallback. */
    reset_messages();setargs(2,"oz_auth_begin",scope);command(0,"oz_auth_begin");
    CHECK(sscanf(sent[0].text,"oz_auth_challenge %127s %127s %127s",parsedScope,parsedGuid,nonce)==3);
    snprintf(text,sizeof(text),"oz-admin-v1:%s:%s:%s",scope,guid,nonce);hmac(key,text,strlen(text),digest);hex(digest,32,proof);
    setargs(3,"oz_auth_reply",nonce,proof);command(0,"oz_auth_reply");CHECK(trusted(&ents[0]));
    setargs(2,"oz_revoke",guid);console("oz_revoke");CHECK(!trusted(&ents[0]));
    /* Normal 50ms commands and duplicates produce no heuristic evidence. */
    oz_observe=1;reset(1);lev->startTime=0;
    for(int i=0;i<500;++i){lev->time=10000+i*50;cmd.serverTime=lev->time;observe(1,&cmd);observe(1,&cmd);}
    reset_messages();setargs(1,"oz_security");console("oz_security");CHECK(!strstr(console_output,"evidence=1"));
    /* Sustained impossible client clock offsets create bounded review-only evidence. */
    for(int i=0;i<800;++i){lev->time+=50;cmd.serverTime=lev->time+5000;observe(1,&cmd);}
    reset_messages();setargs(1,"oz_security");console("oz_security");CHECK(strstr(console_output,"evidence=1")||strstr(console_output,"evidence=2"));
    CHECK(!queued_count&&clients[1].pers.connected==CON_CONNECTED&&ents[1].health==100);
    reset(1);reset_messages();setargs(1,"oz_security");console("oz_security");CHECK(!strstr(console_output,"evidence=1")&&!strstr(console_output,"evidence=2"));
    require_admin_auth=oz_observe=0;reset(-1);
}
