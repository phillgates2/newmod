/* Device access is isolated here. ONLY the explicit local consent command
 * invokes this function. No disk serial, machine-id, registry or BIOS probes. */
#ifdef _WIN32
#include <winsock2.h>
#include <windows.h>
#include <iphlpapi.h>
#else
#include <ifaddrs.h>
#include <net/if.h>
#ifdef __APPLE__
#include <net/if_dl.h>
#else
#include <netpacket/packet.h>
#endif
#endif
#include "oz_crypto.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void candidate(const unsigned char *p,size_t n,unsigned char best[6],int *found) {
  static const unsigned char zero[6]={0};
  if(n!=6||(p[0]&1)||!memcmp(p,zero,6))return;
  if(!*found||memcmp(p,best,6)<0){memcpy(best,p,6);*found=1;}
}
int OZ_DeviceFingerprint(const char scope[33],char out[65]) {
  unsigned char best[6]={0},key[32];int found=0;char name[64];out[0]=0;
  if(!OZ_HexValid(scope,32))return 0;
#ifdef _WIN32
  typedef ULONG (WINAPI *adapters_fn)(ULONG,ULONG,PVOID,PIP_ADAPTER_ADDRESSES,PULONG);
  wchar_t path[MAX_PATH];UINT len=GetSystemDirectoryW(path,MAX_PATH);
  if(!len||len+14>=MAX_PATH)return 0;wcscat(path,L"\\iphlpapi.dll");
  HMODULE lib=LoadLibraryW(path);if(!lib)return 0;
  adapters_fn fn=(adapters_fn)GetProcAddress(lib,"GetAdaptersAddresses");ULONG size=16384;
  IP_ADAPTER_ADDRESSES *list=NULL;
  for(int tries=0;fn&&tries<3;++tries){
    if(size>1024*1024)break;
    list=(IP_ADAPTER_ADDRESSES *)malloc(size);if(!list)break;
    ULONG result=fn(AF_UNSPEC,0,NULL,list,&size);
    if(result==NO_ERROR){for(IP_ADAPTER_ADDRESSES *p=list;p;p=p->Next)if(p->IfType!=IF_TYPE_SOFTWARE_LOOPBACK)candidate(p->PhysicalAddress,p->PhysicalAddressLength,best,&found);free(list);break;}
    free(list);list=NULL;if(result!=ERROR_BUFFER_OVERFLOW)break;
  }
  FreeLibrary(lib);
#else
  struct ifaddrs *list=NULL;
  if(getifaddrs(&list)!=0)return 0;
  for(struct ifaddrs *p=list;p;p=p->ifa_next){
    if(!p->ifa_addr||(p->ifa_flags&IFF_LOOPBACK))continue;
#ifdef __APPLE__
    if(p->ifa_addr->sa_family==AF_LINK){struct sockaddr_dl *a=(struct sockaddr_dl *)p->ifa_addr;candidate((unsigned char *)LLADDR(a),a->sdl_alen,best,&found);}
#else
    if(p->ifa_addr->sa_family==AF_PACKET){struct sockaddr_ll *a=(struct sockaddr_ll *)p->ifa_addr;candidate(a->sll_addr,a->sll_halen,best,&found);}
#endif
  }
  freeifaddrs(list);
#endif
  snprintf(name,sizeof(name),"device-%s",scope);
  int ok=found&&OZ_PrivateKey(name,key,1);
  if(ok)OZ_MakeFingerprint(scope,key,best,out);
  OZ_Erase(key,sizeof(key));OZ_Erase(best,sizeof(best));return ok;
}
