/* Overzealous, Arena.ai, 2026-11-28. SHA-256 (FIPS 180-4) and HMAC
 * (RFC 2104), fixed-width arithmetic. New code; known-answer tests required. */
#include "oz_crypto.h"
#include <string.h>

struct oz_sha { uint32_t h[8]; uint64_t bytes; unsigned char block[64]; size_t used; };
static uint32_t rr(uint32_t x, unsigned n) { return (x >> n) | (x << (32-n)); }
static const uint32_t k[64] = {
  0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
  0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
  0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
  0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
  0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
  0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
  0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
  0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};
static void init(oz_sha *s) {
  static const uint32_t iv[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
  memset(s,0,sizeof(*s)); memcpy(s->h,iv,sizeof(iv));
}
static void transform(oz_sha *s) {
  uint32_t w[64],a,b,c,d,e,f,g,h;
  for(unsigned i=0;i<16;++i) w[i]=((uint32_t)s->block[i*4]<<24)|((uint32_t)s->block[i*4+1]<<16)|((uint32_t)s->block[i*4+2]<<8)|s->block[i*4+3];
  for(unsigned i=16;i<64;++i) {
    uint32_t x=w[i-15],y=w[i-2];
    w[i]=w[i-16]+(rr(x,7)^rr(x,18)^(x>>3))+w[i-7]+(rr(y,17)^rr(y,19)^(y>>10));
  }
  a=s->h[0];b=s->h[1];c=s->h[2];d=s->h[3];e=s->h[4];f=s->h[5];g=s->h[6];h=s->h[7];
  for(unsigned i=0;i<64;++i) {
    uint32_t t1=h+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+k[i]+w[i];
    uint32_t t2=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));
    h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
  }
  s->h[0]+=a;s->h[1]+=b;s->h[2]+=c;s->h[3]+=d;s->h[4]+=e;s->h[5]+=f;s->h[6]+=g;s->h[7]+=h;
  OZ_Erase(w,sizeof(w));
}
static void update(oz_sha *s,const void *data,size_t n) {
  const unsigned char *p=(const unsigned char *)data; s->bytes+=n;
  while(n) { size_t take=64-s->used; if(take>n)take=n; memcpy(s->block+s->used,p,take);s->used+=take;p+=take;n-=take;
    if(s->used==64) {transform(s);s->used=0;}
  }
}
static void finish(oz_sha *s,unsigned char out[32]) {
  uint64_t bits=s->bytes*8; unsigned char pad[128]={0x80};
  size_t count=s->used<56?56-s->used:120-s->used;
  update(s,pad,count);
  for(unsigned i=0;i<8;++i)pad[i]=(unsigned char)(bits>>(56-8*i));
  update(s,pad,8);
  for(unsigned i=0;i<32;++i)out[i]=(unsigned char)(s->h[i/4]>>(24-8*(i%4)));
  OZ_Erase(s,sizeof(*s));OZ_Erase(pad,sizeof(pad));
}
void OZ_SHA256(const void *data,size_t n,unsigned char out[32]) { oz_sha s;init(&s);update(&s,data,n);finish(&s,out); }
void OZ_HMAC256(const unsigned char key[32],const void *data,size_t n,unsigned char out[32]) {
  unsigned char pad[64],digest[32]; oz_sha s;
  for(unsigned i=0;i<64;++i)pad[i]=(i<32?key[i]:0)^0x36;
  init(&s);update(&s,pad,64);update(&s,data,n);finish(&s,digest);
  for(unsigned i=0;i<64;++i)pad[i]=(i<32?key[i]:0)^0x5c;
  init(&s);update(&s,pad,64);update(&s,digest,32);finish(&s,out);
  OZ_Erase(pad,sizeof(pad));OZ_Erase(digest,sizeof(digest));
}
void OZ_Erase(void *data,size_t n) { volatile unsigned char *p=(volatile unsigned char *)data;while(n--)*p++=0; }
void OZ_Hex(const unsigned char *data,size_t n,char *out) { static const char hex[]="0123456789abcdef";for(size_t i=0;i<n;++i){out[2*i]=hex[data[i]>>4];out[2*i+1]=hex[data[i]&15];}out[2*n]=0; }
int OZ_HexValid(const char *p,size_t n) { if(!p||strlen(p)!=n)return 0;for(size_t i=0;i<n;++i)if(!((p[i]>='0'&&p[i]<='9')||(p[i]>='a'&&p[i]<='f')))return 0;return 1; }
int OZ_Unhex(const char *p,unsigned char *out,size_t n) { if(!OZ_HexValid(p,2*n))return 0;for(size_t i=0;i<n;++i){unsigned a=p[2*i],b=p[2*i+1];out[i]=(unsigned char)(((a<='9'?a-'0':a-'a'+10)<<4)|(b<='9'?b-'0':b-'a'+10));}return 1; }
int OZ_ConstantEqual(const void *a,const void *b,size_t n) { const unsigned char *x=(const unsigned char *)a,*y=(const unsigned char *)b;volatile unsigned diff=0;for(size_t i=0;i<n;++i)diff|=x[i]^y[i];return diff==0; }
void OZ_MakeFingerprint(const char scope[33],const unsigned char key[32],const unsigned char mac[6],char out[65]) {
  unsigned char message[64]={0},digest[32];
  memcpy(message,"overzealous-device-v1",21);memcpy(message+22,scope,32);memcpy(message+54,mac,6);
  OZ_HMAC256(key,message,60,digest);OZ_Hex(digest,32,out);OZ_Erase(message,sizeof(message));OZ_Erase(digest,sizeof(digest));
}
