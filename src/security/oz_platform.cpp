/* Overzealous, 2026-11-28: native OS randomness/private key storage.
 * Never read secrets through trap_FS (server PK3s can shadow that namespace).
 * No weak PRNG fallback. Key names cannot contain paths. */
/* Overzealous, Arena.ai, 2026-12-04: 64-bit stat/open on 32-bit Linux (also
 * set by the Makefile). Old 32-bit lstat()/fstat() fail with EOVERFLOW when an
 * inode number exceeds 2^32, which made every private-directory check fail on
 * i386 servers regardless of permissions. */
#if !defined(_WIN32) && !defined(_FILE_OFFSET_BITS)
#define _FILE_OFFSET_BITS 64
#endif
#include "oz_crypto.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <bcrypt.h>
#else
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

/* Last storage failure reason for operator logs. It holds paths, uids and
 * modes only, never key material. */
static char lastError[640];
static void clear_error(void) { lastError[0]=0; }
static int fail(const char *fmt,...) {
  va_list ap;va_start(ap,fmt);vsnprintf(lastError,sizeof(lastError),fmt,ap);va_end(ap);
  return 0;
}
const char *OZ_PrivateError(void) { return lastError[0]?lastError:"no detail recorded"; }
static int valid_name(const char *name) {
  if(!name||!name[0]||strlen(name)>160)return 0;
  for(const char *p=name;*p;++p)if(!((*p>='a'&&*p<='z')||(*p>='0'&&*p<='9')||*p=='-'))return 0;
  return 1;
}
/* Overzealous, Arena.ai, 2026-12-06: private files (keys, player database)
 * live directly in the mod's root folder, the folder this module was loaded
 * from (server: ozmod/ next to qagame; client: the ozmod/ folder the engine
 * extracts cgame into). They are still opened only through native OS calls,
 * never trap_FS, and ET: Legacy only serves referenced .pk3 files for
 * download. Each file must be mode 600, owned by the server user, a single
 * link and not a symlink, so a web server running as another user (HTTP
 * download mirror) cannot read them. */
static int module_dir(char *out,size_t size) {
#ifdef _WIN32
  HMODULE self=NULL;
  if(!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                         (LPCSTR)(void *)&module_dir,&self))
    return fail("cannot find the mod folder (Windows error %lu)",(unsigned long)GetLastError());
  DWORD n=GetModuleFileNameA(self,out,(DWORD)size);
  if(!n||n>=size)return fail("mod folder path is too long");
  char *cut=strrchr(out,'\\'),*slash=strrchr(out,'/');
  if(slash>cut)cut=slash;
  if(!cut||cut==out)return fail("cannot find the mod folder from %s",out);
  *cut=0;
#else
  Dl_info info;char resolved[PATH_MAX];
  memset(&info,0,sizeof(info));
  if(!dladdr((void *)&module_dir,&info)||!info.dli_fname||!info.dli_fname[0])
    return fail("cannot find the mod folder this module was loaded from");
  if(!realpath(info.dli_fname,resolved))return fail("realpath %s: %s",info.dli_fname,strerror(errno));
  char *cut=strrchr(resolved,'/');
  if(!cut)return fail("cannot find the mod folder from %s",resolved);
  if(cut==resolved)cut[1]=0;else *cut=0;
  if(strlen(resolved)>=size)return fail("mod folder path is too long");
  memcpy(out,resolved,strlen(resolved)+1);
#endif
  return 1;
}
/* Several servers sharing one mod folder can each set OZ_SECURITY_PROFILE
 * (process environment, never downloadable game configuration); their files
 * are then named <profile>.<name>.key / .sqlite3. */
static int profile_prefix(char *out,size_t size) {
  const char *profile=getenv("OZ_SECURITY_PROFILE");
  out[0]=0;
  if(!profile)return 1;
  if(!valid_name(profile)||strlen(profile)>64)
    return fail("OZ_SECURITY_PROFILE '%.64s' is invalid (use 1-64 chars of a-z, 0-9, '-')",profile);
  int n=snprintf(out,size,"%s.",profile);
  return n>0&&(size_t)n<size;
}
static int root_path(char *out,size_t size) {
  char prefix[80];
  if(!profile_prefix(prefix,sizeof(prefix)))return 0;
  return module_dir(out,size);
}
/* Where builds before 2026-12-06 kept these files. */
static int old_root_path(char *out,size_t size) {
  const char *profile=getenv("OZ_SECURITY_PROFILE");
  if(profile&&(!valid_name(profile)||strlen(profile)>64))return 0;
#ifdef _WIN32
  const char *home=getenv("LOCALAPPDATA");
  if(!home||strlen(home)<3||home[1]!=':')return 0;
  int n=snprintf(out,size,"%s\\Overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#else
  const char *home=getenv("HOME");
  if(!home||home[0]!='/')return 0;
  int n=snprintf(out,size,"%s/.overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#endif
  return n>0&&(size_t)n<size;
}
static char notice[1024];
/* Notices accumulate until the startup report takes them. */
static void add_notice(const char *text) {
  size_t used=strlen(notice);
  if(used+3>=sizeof(notice))return;
  snprintf(notice+used,sizeof(notice)-used,"%s%s",used?"; ":"",text);
}
int OZ_TakePrivateNotice(char *out,size_t size) {
  if(!notice[0]||!size)return 0;
  snprintf(out,size,"%s",notice);notice[0]=0;return 1;
}
/* Only our own private file names move: <name>.key, <name>.sqlite3 and the
 * SQLite side files. */
static int private_file_name(const char *file) {
  static const char *ext[]={".sqlite3-journal",".sqlite3-wal",".sqlite3-shm",".sqlite3",".key"};
  size_t len=strlen(file);
  for(size_t i=0;i<sizeof(ext)/sizeof(ext[0]);++i){
    size_t e=strlen(ext[i]);char base[192];
    if(len<=e||len-e>=sizeof(base)||strcmp(file+len-e,ext[i]))continue;
    memcpy(base,file,len-e);base[len-e]=0;
    return valid_name(base);
  }
  return 0;
}
#ifndef _WIN32
/* rename() across file systems fails with EXDEV: copy exclusively, then drop
 * the original. */
static int copy_private(const char *from,const char *to) {
  int in=open(from,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
  if(in<0)return 0;
  int out=open(to,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
  if(out<0){close(in);return 0;}
  char buf[65536];int ok=1;
  for(;;){
    ssize_t n=read(in,buf,sizeof(buf));
    if(n<0&&errno==EINTR)continue;
    if(n<0){ok=0;break;}
    if(n==0)break;
    for(ssize_t done=0;done<n;){ssize_t w=write(out,buf+done,(size_t)(n-done));if(w<0&&errno==EINTR)continue;if(w<=0){ok=0;break;}done+=w;}
    if(!ok)break;
  }
  ok=ok&&fsync(out)==0;
  close(in);ok=close(out)==0&&ok;
  OZ_Erase(buf,sizeof(buf));
  if(!ok){unlink(to);return 0;}
  unlink(from);	/* the copy is complete; a leftover original is harmless */
  return 1;
}
#endif
/* One-time move from the old private folder into the mod folder. Existing
 * files in the mod folder are never overwritten; the old folder is removed
 * only when it is empty afterwards. Cheap when there is nothing to move. */
static void migrate_old_files(const char *dir) {
  char old[2048],prefix[80],from[2400],to[2400];int moved=0,kept=0,failed=0;
  if(!old_root_path(old,sizeof(old))||!profile_prefix(prefix,sizeof(prefix)))return;
#ifdef _WIN32
  DWORD attr=GetFileAttributesA(old);
  if(attr==INVALID_FILE_ATTRIBUTES||!(attr&FILE_ATTRIBUTE_DIRECTORY)||(attr&FILE_ATTRIBUTE_REPARSE_POINT))return;
  char pattern[2100];snprintf(pattern,sizeof(pattern),"%s\\*",old);
  WIN32_FIND_DATAA fd;HANDLE h=FindFirstFileA(pattern,&fd);
  if(h==INVALID_HANDLE_VALUE)return;
  do{
    if(fd.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)||!private_file_name(fd.cFileName))continue;
    snprintf(from,sizeof(from),"%s\\%s",old,fd.cFileName);
    snprintf(to,sizeof(to),"%s\\%s%s",dir,prefix,fd.cFileName);
    if(GetFileAttributesA(to)!=INVALID_FILE_ATTRIBUTES){++kept;continue;}
    if(MoveFileExA(from,to,MOVEFILE_COPY_ALLOWED|MOVEFILE_WRITE_THROUGH))++moved;else ++failed;
  }while(FindNextFileA(h,&fd));
  FindClose(h);
  RemoveDirectoryA(old);
#else
  struct stat st;
  if(lstat(old,&st)!=0||!S_ISDIR(st.st_mode)||st.st_uid!=geteuid())return;
  DIR *d=opendir(old);
  if(!d)return;
  struct dirent *e;
  while((e=readdir(d))!=NULL){
    if(!private_file_name(e->d_name))continue;
    snprintf(from,sizeof(from),"%s/%s",old,e->d_name);
    snprintf(to,sizeof(to),"%s/%s%s",dir,prefix,e->d_name);
    struct stat fs,ts;
    if(lstat(from,&fs)!=0||!S_ISREG(fs.st_mode)||fs.st_uid!=geteuid()||fs.st_nlink!=1){++failed;continue;}
    if(lstat(to,&ts)==0){++kept;continue;}
    if(rename(from,to)==0||(errno==EXDEV&&copy_private(from,to)))++moved;else ++failed;
  }
  closedir(d);
  rmdir(old);
#endif
  if(!moved&&!kept&&!failed)return;
  char text[1024];
  int n=snprintf(text,sizeof(text),"moved %d private file(s) from %s into the mod folder %s",moved,old,dir);
  if(kept&&n>0&&(size_t)n<sizeof(text))
    n+=snprintf(text+n,sizeof(text)-n,"; %d left in %s because the mod folder already has a file with that name (compare them and delete the old one)",kept,old);
  if(failed&&n>0&&(size_t)n<sizeof(text))
    snprintf(text+n,sizeof(text)-n,"; %d could not be moved (wrong owner, link or permissions) - move them by hand",failed);
  add_notice(text);
}
static int directory(char *out,size_t size,int create) {
  (void)create;
  if(!root_path(out,size))return 0;
#ifdef _WIN32
  DWORD attr=GetFileAttributesA(out);
  if(attr==INVALID_FILE_ATTRIBUTES)return fail("%s does not exist (Windows error %lu)",out,(unsigned long)GetLastError());
  if(!(attr&FILE_ATTRIBUTE_DIRECTORY))return fail("%s is not a directory",out);
#else
  struct stat st;
  if(stat(out,&st)!=0)return fail("stat %s: %s",out,strerror(errno));
  if(!S_ISDIR(st.st_mode))return fail("%s exists but is not a directory",out);
  if(st.st_uid!=geteuid())return fail("mod folder %s is owned by uid %ld but the server runs as uid %ld (chown it)",out,(long)st.st_uid,(long)geteuid());
  if((st.st_mode&002)&&!(st.st_mode&S_ISVTX)){
    /* Overzealous, Arena.ai, 2026-12-05: a world-writable mod folder (often
     * left by "chmod -R 777") would let any local account delete or swap the
     * player database. The folder is ours, so remove only the "everyone may
     * write" bit (777 -> 775) instead of refusing to start, and say so. The
     * change is made on the opened directory itself (no symlink following). */
    int d=open(out,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    struct stat ds;
    int fixed=d>=0&&fstat(d,&ds)==0&&S_ISDIR(ds.st_mode)&&ds.st_uid==geteuid()&&ds.st_dev==st.st_dev&&ds.st_ino==st.st_ino&&
              fchmod(d,(ds.st_mode&07777)&~(mode_t)S_IWOTH)==0;
    int why=errno;
    if(d>=0)close(d);
    if(!fixed)return fail("mod folder %s has mode %03o; it must not be writable by everyone, and removing that failed (%s) - run chmod o-w on it",
                          out,(unsigned)(st.st_mode&0777),strerror(why));
    char text[2304];
    snprintf(text,sizeof(text),"the mod folder %s was writable by everyone (mode %03o); removed that permission (now %03o) so other accounts cannot delete or replace the player database",
             out,(unsigned)(st.st_mode&0777),(unsigned)(st.st_mode&0777&~S_IWOTH));
    add_notice(text);
  }
#endif
  migrate_old_files(out);
  return 1;
}
/* 1 if path is the folder this module was loaded from, 0 if not, -1 if it
 * cannot be told (missing folder). Used to warn when the engine's
 * fs_homepath sends config/log files to another folder. */
int OZ_IsModuleFolder(const char *path) {
  char dir[2048];
  if(!path||!path[0]||!module_dir(dir,sizeof(dir)))return -1;
#ifdef _WIN32
  char full[2048];
  DWORD n=GetFullPathNameA(path,sizeof(full),full,NULL);
  if(!n||n>=sizeof(full))return -1;
  size_t len=strlen(full);
  while(len>3&&(full[len-1]=='\\'||full[len-1]=='/'))full[--len]=0;
  for(char *p=full;*p;++p)if(*p=='/')*p='\\';
  return _stricmp(full,dir)==0;
#else
  char resolved[PATH_MAX];
  if(!realpath(path,resolved))return -1;
  return strcmp(resolved,dir)==0;
#endif
}
int OZ_PrivateDir(char *out,size_t size) {
  clear_error();
  return directory(out,size,0);
}
int OZ_KeyPath(const char *name,char *out,size_t size) {
  char dir[2048],prefix[80];
  if(!valid_name(name)||!profile_prefix(prefix,sizeof(prefix))||!root_path(dir,sizeof(dir)))return 0;
#ifdef _WIN32
  int n=snprintf(out,size,"%s\\%s%s.key",dir,prefix,name);
#else
  int n=snprintf(out,size,"%s/%s%s.key",dir,prefix,name);
#endif
  return n>=0&&(size_t)n<size;
}
int OZ_Random(void *out,size_t length) {
#ifdef _WIN32
  typedef LONG (WINAPI *random_fn)(BCRYPT_ALG_HANDLE,PUCHAR,ULONG,ULONG);
  wchar_t path[MAX_PATH];UINT n=GetSystemDirectoryW(path,MAX_PATH);
  if(!n||n+12>=MAX_PATH||length>0xffffffffUL)return 0;
  wcscat(path,L"\\bcrypt.dll");
  HMODULE lib=LoadLibraryW(path);if(!lib)return 0;
  random_fn fn=(random_fn)GetProcAddress(lib,"BCryptGenRandom");
  int ok=fn&&fn(NULL,(PUCHAR)out,(ULONG)length,BCRYPT_USE_SYSTEM_PREFERRED_RNG)>=0;
  FreeLibrary(lib);if(!ok)OZ_Erase(out,length);return ok;
#else
  int fd=open("/dev/urandom",O_RDONLY|O_CLOEXEC);if(fd<0)return 0;
  size_t used=0;
  while(used<length){ssize_t n=read(fd,(unsigned char *)out+used,length-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}
  close(fd);if(used!=length)OZ_Erase(out,length);return used==length;
#endif
}
static int read_key(const char *path,unsigned char key[32]) {
  int ok=0;
#ifdef _WIN32
  HANDLE f=CreateFileA(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
  if(f==INVALID_HANDLE_VALUE)return fail("cannot open %s (Windows error %lu)",path,(unsigned long)GetLastError());
  BY_HANDLE_FILE_INFORMATION info;DWORD n=0;
  if(GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&info.nFileSizeHigh==0&&info.nFileSizeLow==32)
    ok=ReadFile(f,key,32,&n,NULL)&&n==32;
  if(!ok)fail("%s is not a readable 32-byte key file",path);
  CloseHandle(f);
#else
  int f=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
  if(f<0)return fail("open %s: %s",path,strerror(errno));
  struct stat st;
  if(fstat(f,&st)!=0)fail("fstat %s: %s",path,strerror(errno));
  else if(!S_ISREG(st.st_mode))fail("%s is not a regular file",path);
  else if(st.st_uid!=geteuid())fail("%s is owned by uid %ld but the server runs as uid %ld",path,(long)st.st_uid,(long)geteuid());
  else if(st.st_mode&077)fail("%s has mode %03o; it must be 600 (chmod 600)",path,(unsigned)(st.st_mode&0777));
  else if(st.st_nlink!=1)fail("%s has %ld hard links; it must have exactly 1",path,(long)st.st_nlink);
  else if(st.st_size!=32)fail("%s is %lld bytes; a key must be exactly 32 raw bytes (not hex/text)",path,(long long)st.st_size);
  else {
    size_t used=0;while(used<32){ssize_t n=read(f,key+used,32-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}ok=used==32;
    if(!ok)fail("short read from %s",path);
  }
  close(f);
#endif
  if(!ok)OZ_Erase(key,32);return ok;
}
/* Create a new 32-byte key file exclusively (mode 600); never overwrites. */
static int create_key_file(const char *path,const unsigned char bytes[32]) {
  int ok=0;
#ifdef _WIN32
  HANDLE f=CreateFileA(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_HIDDEN,NULL);
  if(f==INVALID_HANDLE_VALUE)return fail("create %s (Windows error %lu; an existing file is never overwritten)",path,(unsigned long)GetLastError());
  DWORD n=0;ok=WriteFile(f,bytes,32,&n,NULL)&&n==32&&FlushFileBuffers(f);CloseHandle(f);
  if(!ok){fail("write %s failed (disk full?)",path);DeleteFileA(path);}
#else
  char existing[sizeof(lastError)];snprintf(existing,sizeof(existing),"%s",lastError);
  int f=open(path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
  if(f<0){
    /* EEXIST: an invalid file is in the way and is never overwritten; keep
     * the read_key reason (wrong mode/owner/size) as the useful one. */
    if(errno==EEXIST)return fail("%s (existing file is never overwritten; fix or remove it)",existing[0]?existing:path);
    return fail("create %s: %s",path,strerror(errno));
  }
  size_t used=0;while(used<32){ssize_t n=write(f,bytes+used,32-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}
  ok=used==32&&fsync(f)==0;ok=close(f)==0&&ok;
  if(!ok){fail("write %s failed (disk full?)",path);unlink(path);}
#endif
  return ok;
}
int OZ_PrivateKey(const char *name,unsigned char key[32],int mode) {
  char dir[2048],path[2304];unsigned char generated[32];int ok=0;
  OZ_Erase(key,32);clear_error();
  if(mode<0||mode>2||!valid_name(name))return fail("invalid key request");
  if(!directory(dir,sizeof(dir),mode!=0)||!OZ_KeyPath(name,path,sizeof(path)))return 0;
  if(mode!=2&&read_key(path,key))return 1;
  if(!mode)return 0;
  if(!OZ_Random(generated,sizeof(generated)))return fail("no OS randomness (/dev/urandom) to create %s",path);
  ok=create_key_file(path,generated);
  if(ok)memcpy(key,generated,32);
  OZ_Erase(generated,sizeof(generated));
  /* A racing creator can win mode 1, but exclusive enrollment never reuses
   * an existing key. Invalid existing files are never overwritten. */
  if(ok||mode!=1)return ok;
  char reason[sizeof(lastError)];snprintf(reason,sizeof(reason),"%s",lastError);
  if(read_key(path,key))return 1;
  snprintf(lastError,sizeof(lastError),"%s",reason);
  return 0;
}
int OZ_DeleteKey(const char *name) {
  char dir[2048],path[2304];
  if(!valid_name(name)||!directory(dir,sizeof(dir),0)||!OZ_KeyPath(name,path,sizeof(path)))return 0;
#ifdef _WIN32
  return DeleteFileA(path)!=0;
#else
  return unlink(path)==0;
#endif
}

/* Overzealous, Arena.ai, 2026-12-06: write a copy of a key held in the
 * player database, e.g. the file an admin copies to their PC. Exclusive. */
int OZ_WriteKeyFile(const char *name,const unsigned char key[32],char *path,size_t size) {
  char dir[2048];clear_error();
  if(!valid_name(name))return fail("invalid key file name");
  if(!directory(dir,sizeof(dir),1)||!OZ_KeyPath(name,path,size))return 0;
  lastError[0]=0;return create_key_file(path,key);
}
/* kind 0: server key files (server-scope, admin-<guid>) to import into the
 * database. kind 1: key copies made for admins (admin-<scope>-<guid>). */
static int hex_run(const char *p,size_t n) {
  for(size_t i=0;i<n;++i)if(!((p[i]>='0'&&p[i]<='9')||(p[i]>='a'&&p[i]<='f')))return 0;
  return 1;
}
static int key_kind(const char *base) {
  size_t n=strlen(base);
  if(!strcmp(base,"server-scope"))return 0;
  if(n==38&&!strncmp(base,"admin-",6)&&hex_run(base+6,32))return 0;
  if(n==71&&!strncmp(base,"admin-",6)&&hex_run(base+6,32)&&base[38]=='-'&&hex_run(base+39,32))return 1;
  return -1;
}
int OZ_ListKeyFiles(int kind,char (*names)[OZ_KEY_NAME_MAX],int max) {
  char dir[2048],prefix[80];int count=0;size_t plen;clear_error();
  if(!directory(dir,sizeof(dir),0)||!profile_prefix(prefix,sizeof(prefix)))return -1;
  plen=strlen(prefix);
#ifdef _WIN32
  char pattern[2100];snprintf(pattern,sizeof(pattern),"%s\\*.key",dir);
  WIN32_FIND_DATAA fd;HANDLE h=FindFirstFileA(pattern,&fd);
  if(h==INVALID_HANDLE_VALUE)return 0;
  do{
    const char *file=fd.cFileName;
    if(fd.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))continue;
#else
  DIR *d=opendir(dir);
  if(!d)return fail("cannot list %s: %s",dir,strerror(errno))-1;
  struct dirent *e;
  while((e=readdir(d))!=NULL){
    const char *file=e->d_name;
#endif
    size_t len=strlen(file);char base[OZ_KEY_NAME_MAX];
    if(len<=plen+4||strncmp(file,prefix,plen)||strcmp(file+len-4,".key")||len-plen-4>=sizeof(base))continue;
    memcpy(base,file+plen,len-plen-4);base[len-plen-4]=0;
    if(!plen&&strchr(base,'.'))continue;	/* another profile's file */
    if(key_kind(base)!=kind||count>=max)continue;
    memcpy(names[count++],base,strlen(base)+1);
#ifdef _WIN32
  }while(FindNextFileA(h,&fd));
  FindClose(h);
#else
  }
  closedir(d);
#endif
  return count;
}

int OZ_PrivateDataFile(const char *name,char *out,size_t size,int exclusive) {
  char dir[2048],prefix[80];clear_error();
  if(!valid_name(name))return fail("invalid data file name");
  if(!directory(dir,sizeof(dir),1)||!profile_prefix(prefix,sizeof(prefix)))return 0;
#ifdef _WIN32
  int n=snprintf(out,size,"%s\\%s%s.sqlite3",dir,prefix,name);
#else
  int n=snprintf(out,size,"%s/%s%s.sqlite3",dir,prefix,name);
#endif
  if(n<0||(size_t)n>=size)return fail("data file path is too long");
#ifdef _WIN32
  HANDLE f=CreateFileA(out,GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,NULL,
                      exclusive?CREATE_NEW:OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
  if(f==INVALID_HANDLE_VALUE)return fail("cannot open %s (Windows error %lu)",out,(unsigned long)GetLastError());
  BY_HANDLE_FILE_INFORMATION info;
  int ok=GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&info.nNumberOfLinks==1;
  if(!ok)fail("%s is not a plain single-link file",out);
  CloseHandle(f);return ok;
#else
  int flags=O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK;
  if(exclusive)flags|=O_EXCL;
  int f=open(out,flags,0600);if(f<0)return fail("open %s: %s",out,strerror(errno));
  struct stat st;int ok=0;
  if(fstat(f,&st)!=0)fail("fstat %s: %s",out,strerror(errno));
  else if(!S_ISREG(st.st_mode))fail("%s is not a regular file",out);
  else if(st.st_uid!=geteuid())fail("%s is owned by uid %ld but the server runs as uid %ld (chown it)",out,(long)st.st_uid,(long)geteuid());
  else if(st.st_mode&077)fail("%s has mode %03o; it must be 600 (chmod 600)",out,(unsigned)(st.st_mode&0777));
  else if(st.st_nlink!=1)fail("%s has %ld hard links; it must have exactly 1",out,(long)st.st_nlink);
  else ok=1;
  close(f);return ok;
#endif
}
