/* Overzealous security helpers, 2026-11-28. No hardware attestation. */
#ifndef OZ_CRYPTO_H
#define OZ_CRYPTO_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void OZ_SHA256(const void *data, size_t length, unsigned char out[32]);
void OZ_HMAC256(const unsigned char key[32], const void *data, size_t length, unsigned char out[32]);
void OZ_Hex(const unsigned char *data, size_t length, char *out);
int OZ_Unhex(const char *text, unsigned char *out, size_t length);
int OZ_HexValid(const char *text, size_t length);
int OZ_ConstantEqual(const void *a, const void *b, size_t length);
void OZ_Erase(void *data, size_t length);
int OZ_Random(void *out, size_t length);
/* Keys live outside the engine's downloadable/searchable virtual filesystem.
 * mode: 0 read only, 1 create if missing, 2 exclusive new enrollment. */
int OZ_PrivateKey(const char *name, unsigned char key[32], int mode);
int OZ_DeleteKey(const char *name);
/* Create/validate a restricted native SQLite file outside game VFS. */
int OZ_PrivateDataFile(const char *name, char *out, size_t size, int exclusive);
int OZ_KeyPath(const char *name, char *out, size_t size);
/* Why the last OZ_PrivateKey/OZ_PrivateDataFile call failed: paths, uids and
 * modes for operator logs; never key material. */
const char *OZ_PrivateError(void);
void OZ_MakeFingerprint(const char scope[33], const unsigned char key[32], const unsigned char mac[6], char out[65]);
/* Called ONLY after an explicit local player consent action. */
int OZ_DeviceFingerprint(const char scope[33], char out[65]);
#ifdef __cplusplus
}
#endif
#endif
