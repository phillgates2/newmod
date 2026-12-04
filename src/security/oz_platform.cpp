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
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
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
/* Give each dedicated server its own profile when several run as one OS
 * user. This is process environment, never downloadable game configuration. */
static int root_path(char *out,size_t size) {
  const char *profile=getenv("OZ_SECURITY_PROFILE");
  if(profile&&(!valid_name(profile)||strlen(profile)>64))
    return fail("OZ_SECURITY_PROFILE '%.64s' is invalid (use 1-64 chars of a-z, 0-9, '-')",profile);
#ifdef _WIN32
  const char *home=getenv("LOCALAPPDATA");
  if(!home||strlen(home)<3||home[1]!=':')return fail("LOCALAPPDATA is not set to a drive path");
  int n=snprintf(out,size,"%s\\Overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#else
  const char *home=getenv("HOME");
  if(!home||home[0]!='/')return fail("HOME is %s; it must be an absolute path for the server user",home?"not absolute":"not set");
  int n=snprintf(out,size,"%s/.overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#endif
  if(n<0||(size_t)n>=size)return fail("private directory path is too long");
  return 1;
}
static int directory(char *out,size_t size,int create) {
  if(!root_path(out,size))return 0;
#ifdef _WIN32
  if(create&&!CreateDirectoryA(out,NULL)&&GetLastError()!=ERROR_ALREADY_EXISTS)
    return fail("cannot create %s (Windows error %lu)",out,(unsigned long)GetLastError());
  DWORD attr=GetFileAttributesA(out);
  if(attr==INVALID_FILE_ATTRIBUTES)return fail("%s does not exist (Windows error %lu)",out,(unsigned long)GetLastError());
  if(!(attr&FILE_ATTRIBUTE_DIRECTORY)||(attr&FILE_ATTRIBUTE_REPARSE_POINT))return fail("%s is not a plain directory (file or reparse point)",out);
  return 1;
#else
  struct stat st;
  if(create&&mkdir(out,0700)<0&&errno!=EEXIST)return fail("mkdir %s: %s",out,strerror(errno));
  if(lstat(out,&st)!=0)return fail("lstat %s: %s",out,strerror(errno));
  if(S_ISLNK(st.st_mode))return fail("%s is a symlink; use a real directory",out);
  if(!S_ISDIR(st.st_mode))return fail("%s exists but is not a directory",out);
  if(st.st_uid!=geteuid())return fail("%s is owned by uid %ld but the server runs as uid %ld (chown it)",out,(long)st.st_uid,(long)geteuid());
  if(st.st_mode&077)return fail("%s has mode %03o; it must be 700 with no group/other access (chmod 700)",out,(unsigned)(st.st_mode&0777));
  return 1;
#endif
}
int OZ_KeyPath(const char *name,char *out,size_t size) {
  char dir[2048];
  if(!valid_name(name)||!root_path(dir,sizeof(dir)))return 0;
  int n=snprintf(out,size,"%s/%s.key",dir,name);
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
int OZ_PrivateKey(const char *name,unsigned char key[32],int mode) {
  char dir[2048],path[2304];unsigned char generated[32];int ok=0;
  OZ_Erase(key,32);clear_error();
  if(mode<0||mode>2||!valid_name(name))return fail("invalid key request");
  if(!directory(dir,sizeof(dir),mode!=0)||!OZ_KeyPath(name,path,sizeof(path)))return 0;
  if(mode!=2&&read_key(path,key))return 1;
  if(!mode)return 0;
  if(!OZ_Random(generated,sizeof(generated)))return fail("no OS randomness (/dev/urandom) to create %s",path);
#ifdef _WIN32
  HANDLE f=CreateFileA(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_HIDDEN,NULL);
  if(f!=INVALID_HANDLE_VALUE){DWORD n=0;ok=WriteFile(f,generated,32,&n,NULL)&&n==32&&FlushFileBuffers(f);CloseHandle(f);if(!ok)DeleteFileA(path);}
#else
  char existing[sizeof(lastError)];snprintf(existing,sizeof(existing),"%s",lastError);
  int f=open(path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
  if(f<0){
    /* EEXIST: an invalid file is in the way and is never overwritten; keep
     * the read_key reason (wrong mode/owner/size) as the useful one. */
    if(errno==EEXIST)fail("%s (existing file is never overwritten; fix or remove it)",existing);
    else fail("create %s: %s",path,strerror(errno));
  }
  if(f>=0){size_t used=0;while(used<32){ssize_t n=write(f,generated+used,32-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}ok=used==32&&fsync(f)==0;close(f);if(!ok){fail("write %s failed (disk full?)",path);unlink(path);}}
#endif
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

int OZ_PrivateDataFile(const char *name,char *out,size_t size,int exclusive) {
  char dir[2048];clear_error();
  if(!valid_name(name))return fail("invalid data file name");
  if(!directory(dir,sizeof(dir),1))return 0;
  int n=snprintf(out,size,"%s/%s.sqlite3",dir,name);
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
