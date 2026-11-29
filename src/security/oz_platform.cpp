/* Overzealous, 2026-11-28: native OS randomness/private key storage.
 * Never read secrets through trap_FS (server PK3s can shadow that namespace).
 * No weak PRNG fallback. Key names cannot contain paths. */
#include "oz_crypto.h"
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

static int valid_name(const char *name) {
  if(!name||!name[0]||strlen(name)>160)return 0;
  for(const char *p=name;*p;++p)if(!((*p>='a'&&*p<='z')||(*p>='0'&&*p<='9')||*p=='-'))return 0;
  return 1;
}
/* Give each dedicated server its own profile when several run as one OS
 * user. This is process environment, never downloadable game configuration. */
static int root_path(char *out,size_t size) {
  const char *profile=getenv("OZ_SECURITY_PROFILE");
  if(profile&&(!valid_name(profile)||strlen(profile)>64))return 0;
#ifdef _WIN32
  const char *home=getenv("LOCALAPPDATA");
  if(!home||strlen(home)<3||home[1]!=':')return 0;
  int n=snprintf(out,size,"%s\\Overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#else
  const char *home=getenv("HOME");if(!home||home[0]!='/')return 0;
  int n=snprintf(out,size,"%s/.overzealous-private%s%s",home,profile?"-":"",profile?profile:"");
#endif
  return n>=0&&(size_t)n<size;
}
static int directory(char *out,size_t size,int create) {
  if(!root_path(out,size))return 0;
#ifdef _WIN32
  if(create&&!CreateDirectoryA(out,NULL)&&GetLastError()!=ERROR_ALREADY_EXISTS)return 0;
  DWORD attr=GetFileAttributesA(out);
  return attr!=INVALID_FILE_ATTRIBUTES&&(attr&FILE_ATTRIBUTE_DIRECTORY)&&!(attr&FILE_ATTRIBUTE_REPARSE_POINT);
#else
  struct stat st;
  if(create&&mkdir(out,0700)<0&&errno!=EEXIST)return 0;
  return lstat(out,&st)==0&&S_ISDIR(st.st_mode)&&st.st_uid==geteuid()&&!(st.st_mode&077);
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
  if(f==INVALID_HANDLE_VALUE)return 0;
  BY_HANDLE_FILE_INFORMATION info;DWORD n=0;
  if(GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&info.nFileSizeHigh==0&&info.nFileSizeLow==32)
    ok=ReadFile(f,key,32,&n,NULL)&&n==32;
  CloseHandle(f);
#else
  int f=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);if(f<0)return 0;
  struct stat st;
  if(fstat(f,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==geteuid()&&!(st.st_mode&077)&&st.st_nlink==1&&st.st_size==32){
    size_t used=0;while(used<32){ssize_t n=read(f,key+used,32-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}ok=used==32;
  }
  close(f);
#endif
  if(!ok)OZ_Erase(key,32);return ok;
}
int OZ_PrivateKey(const char *name,unsigned char key[32],int mode) {
  char dir[2048],path[2304];unsigned char generated[32];int ok=0;
  OZ_Erase(key,32);
  if(mode<0||mode>2||!valid_name(name)||!directory(dir,sizeof(dir),mode!=0)||!OZ_KeyPath(name,path,sizeof(path)))return 0;
  if(mode!=2&&read_key(path,key))return 1;
  if(!mode||!OZ_Random(generated,sizeof(generated)))return 0;
#ifdef _WIN32
  HANDLE f=CreateFileA(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_HIDDEN,NULL);
  if(f!=INVALID_HANDLE_VALUE){DWORD n=0;ok=WriteFile(f,generated,32,&n,NULL)&&n==32&&FlushFileBuffers(f);CloseHandle(f);if(!ok)DeleteFileA(path);}
#else
  int f=open(path,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
  if(f>=0){size_t used=0;while(used<32){ssize_t n=write(f,generated+used,32-used);if(n<0&&errno==EINTR)continue;if(n<=0)break;used+=(size_t)n;}ok=used==32&&fsync(f)==0;close(f);if(!ok)unlink(path);}
#endif
  if(ok)memcpy(key,generated,32);
  OZ_Erase(generated,sizeof(generated));
  /* A racing creator can win mode 1, but exclusive enrollment never reuses
   * an existing key. Invalid existing files are never overwritten. */
  return ok||(mode==1&&read_key(path,key));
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
  char dir[2048];
  if(!valid_name(name)||!directory(dir,sizeof(dir),1))return 0;
  int n=snprintf(out,size,"%s/%s.sqlite3",dir,name);
  if(n<0||(size_t)n>=size)return 0;
#ifdef _WIN32
  HANDLE f=CreateFileA(out,GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,NULL,
                      exclusive?CREATE_NEW:OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
  if(f==INVALID_HANDLE_VALUE)return 0;
  BY_HANDLE_FILE_INFORMATION info;
  int ok=GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&info.nNumberOfLinks==1;
  CloseHandle(f);return ok;
#else
  int flags=O_RDWR|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK;
  if(exclusive)flags|=O_EXCL;
  int f=open(out,flags,0600);if(f<0)return 0;
  struct stat st;
  int ok=fstat(f,&st)==0&&S_ISREG(st.st_mode)&&st.st_uid==geteuid()&&!(st.st_mode&077)&&st.st_nlink==1;
  close(f);return ok;
#endif
}
