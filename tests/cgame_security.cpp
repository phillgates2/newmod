/* Exercise the real client state machine with a counting hardware stub. */
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "src/cgame/cg_local.h"
#include "src/security/oz_crypto.h"

#undef vsnprintf

cg_t cg;
static const char *args[8];static int argc_,now_,reads,keys,sends,devices;
static char last[512];
int trap_Argc(void) {return argc_;}
void trap_Argv(int n,char *out,int size) {snprintf(out,size,"%s",n<argc_?args[n]:"");}
int trap_Milliseconds(void) {return now_;}
void trap_SendClientCommand(const char *text) {++sends;snprintf(last,sizeof(last),"%s",text);}
void QDECL CG_Printf(const char *,...) {}
void QDECL Com_sprintf(char *out,int size,const char *fmt,...) {va_list a;va_start(a,fmt);vsnprintf(out,size,fmt,a);va_end(a);}
void Q_strncpyz(char *out,const char *text,int size) {snprintf(out,size,"%s",text);}
int Q_stricmp(const char *a,const char *b) {return strcasecmp(a,b);}
char *QDECL va(const char *fmt,...) {static char out[1024];va_list a;va_start(a,fmt);vsnprintf(out,sizeof(out),fmt,a);va_end(a);return out;}
int OZ_PrivateKey(const char *,unsigned char key[32],int mode) {assert(mode==0);++keys;memset(key,7,32);return 1;}
int OZ_KeyPath(const char *,char *out,size_t size) {snprintf(out,size,"%s","ozmod/admin.key");return 1;}
const char *OZ_PrivateError(void) {return "fixture";}
int OZ_DeviceFingerprint(const char *,char out[65]) {++reads;memset(out,'c',64);out[64]=0;return 1;}
int OZ_DeviceFingerprintEx(const char *,char out[65],char *label,size_t) {++devices;memset(out,'d',64);out[64]=0;if(label)snprintf(label,8,"%s","eth0");return 1;}
#include "src/cgame/cg_oz_security.c"
static const char *scope="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
static const char *guid="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
static const char *nonce="dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd";
static void local(const char *cmd,const char *arg) {argc_=arg?2:1;args[0]=cmd;args[1]=arg?arg:"";assert(CG_OZ_ConsoleCommand(cmd));}
static void challenge(int auth,const char *sc) {argc_=auth?4:3;args[0]=auth?"oz_auth_challenge":"oz_fp_challenge";args[1]=sc;args[2]=auth?guid:nonce;args[3]=nonce;assert(CG_OZ_ServerCommand(args[0]));}
int main(void) {
  CG_OZ_Reset();challenge(0,scope);challenge(1,scope);assert(!reads&&!keys&&!sends);
  local("ozfingerprint",NULL);assert(!reads&&!keys);challenge(0,scope);assert(!reads);
  local("ozfingerprint",scope);challenge(0,"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee");assert(!reads);
  local("ozfingerprint",scope);now_+=30001;challenge(0,scope);assert(!reads);
  local("ozfingerprint",scope);CG_OZ_Reset();challenge(0,scope);assert(!reads);
  local("ozfingerprint",scope);challenge(0,scope);assert(reads==1&&!keys);assert(strstr(last,"oz_fp_reply "));
  challenge(0,scope);assert(reads==1);
  local("ozfingerprint",scope);local("ozfingerprint","off");challenge(0,scope);assert(reads==1);
  local("ozauth",scope);challenge(1,scope);assert(keys==1&&reads==1);assert(strstr(last,"oz_auth_reply "));
  challenge(1,scope);assert(keys==1);
  /* Overzealous 2026-12-12: the server-directed device challenge needs no
   * local consent command, is single-use, and reports the interface label. */
  argc_=3;args[0]="oz_device_challenge";args[1]=scope;args[2]=nonce;assert(CG_OZ_ServerCommand(args[0]));
  assert(devices==1);assert(strstr(last,"oz_device_reply ")&&strstr(last,nonce)&&strstr(last,"eth0"));
  argc_=3;args[0]="oz_device_challenge";args[1]=scope;args[2]=nonce;assert(CG_OZ_ServerCommand(args[0]));
  assert(devices==2);
  /* a malformed scope must not read the device at all */
  argc_=3;args[0]="oz_device_challenge";args[1]="not-hex";args[2]=nonce;assert(CG_OZ_ServerCommand(args[0]));
  assert(devices==2);
  cg.demoPlayback=qtrue;
  argc_=3;args[0]="oz_device_challenge";args[1]=scope;args[2]=nonce;assert(CG_OZ_ServerCommand(args[0]));
  assert(devices==2);
  cg.demoPlayback=qfalse;
  cg.demoPlayback=qtrue;local("ozfingerprint",scope);challenge(0,scope);local("ozauth",scope);challenge(1,scope);assert(keys==1&&reads==1);
  puts("client security: unsolicited challenges, scope mismatch, expiry, reset, single-use consent, device challenge and demos passed");
}
