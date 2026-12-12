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
/* Keys and the player database live directly in the mod's root folder (the
 * folder this module was loaded from), opened with native OS calls only,
 * never through the engine's virtual filesystem. Files from the old
 * ~/.overzealous-private folder are moved there automatically.
 * mode: 0 read only, 1 create if missing, 2 exclusive new enrollment. */
int OZ_PrivateKey(const char *name, unsigned char key[32], int mode);
int OZ_DeleteKey(const char *name);
/* Create/validate a restricted native SQLite file outside game VFS. */
int OZ_PrivateDataFile(const char *name, char *out, size_t size, int exclusive);
int OZ_KeyPath(const char *name, char *out, size_t size);
/* Overzealous, Arena.ai, 2026-12-06: with g_playerDB 1 the server keeps its
 * keys in the player database. These move old key files in and write the
 * copies admins take to their PC (exclusive, mode 600, never overwritten). */
#define OZ_KEY_NAME_MAX 80
int OZ_WriteKeyFile(const char *name, const unsigned char key[32], char *path, size_t size);
/* kind 0: server-scope/admin-<guid> files; kind 1: admin-<scope>-<guid>
 * copies. Returns the count (names without profile prefix/.key) or -1. */
int OZ_ListKeyFiles(int kind, char (*names)[OZ_KEY_NAME_MAX], int max);
/* Why the last OZ_PrivateKey/OZ_PrivateDataFile call failed: paths, uids and
 * modes for operator logs; never key material. */
const char *OZ_PrivateError(void);
/* The mod folder holding the private files (1 = ok; see OZ_PrivateError). */
int OZ_PrivateDir(char *out, size_t size);
/* One-shot report of files moved from the old private folder (1 = report). */
int OZ_TakePrivateNotice(char *out, size_t size);
/* 1 if path is the mod folder, 0 if another folder, -1 if unknown. */
int OZ_IsModuleFolder(const char *path);
void OZ_MakeFingerprint(const char scope[33], const unsigned char key[32], const unsigned char mac[6], char out[65]);
/* Called ONLY after an explicit local player consent action. */
int OZ_DeviceFingerprint(const char scope[33], char out[65]);
/* Server-directed read (g_ozDeviceRecord 1): the same scoped hash, taken
 * without a local command, because the server asked for it. The hash is
 * scoped to the server, so it cannot be compared across servers. */
int OZ_DeviceFingerprintEx(const char scope[33], char out[65], char *label, size_t labelSize);
#ifdef __cplusplus
}
#endif
#endif
