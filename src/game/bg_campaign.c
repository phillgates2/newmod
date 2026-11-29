/*
 * name:	bg_campaign.c
 *
 * desc:
 *
 * NQQS:
 *
 */

#include "q_shared.h"

#ifdef GAMEDLL
#include "g_local.h"
#else
#ifdef CGAMEDLL
#include "../cgame/cg_local.h"
#else
#include "../ui/ui_local.h"
#endif
#endif

// Campaign File Handling

/* Campaign saves are packed little-endian records, not native structs.
 * The engine read trap returns no byte count; check the advertised length
 * before every read and never trust on-disk array counts. */
static qboolean BG_CPS_ReadInt( fileHandle_t f, int *remaining, int *value ) {
	if( *remaining < (int)sizeof(int) ) return qfalse;
	trap_FS_Read( value, sizeof(int), f );
	*value = LittleLong( *value );
	*remaining -= sizeof(int);
	return qtrue;
}

qboolean BG_LoadCampaignSave( const char *filename, cpsFile_t *file, const char *profile ) {
	fileHandle_t f = 0;
	unsigned int hash = 0;
	const unsigned char *ch = (const unsigned char *)profile;
	int i, j, remaining;
	unsigned char version = 0;

	memset( file, 0, sizeof(*file) );
	remaining = trap_FS_FOpenFile( filename, &f, FS_READ );
	if( remaining < 0 || !f ) {
		if( f ) trap_FS_FCloseFile( f );
		return qfalse;
	}

	if( !BG_CPS_ReadInt( f, &remaining, &file->header.ident ) ||
		file->header.ident != CPS_IDENT || remaining < 1 ) goto invalid;
	trap_FS_Read( &version, 1, f );
	--remaining;
	file->header.version = version;
	if( version != CPS_VERSION ||
		!BG_CPS_ReadInt( f, &remaining, &file->header.numCampaigns ) ||
		!BG_CPS_ReadInt( f, &remaining, &file->header.profileHash ) ||
		file->header.numCampaigns < 0 || file->header.numCampaigns > MAX_CAMPAIGNS ) goto invalid;

	/* Match the legacy 32-bit hash on every native architecture. */
	for( i = 0; ch[i]; ++i ) hash += (unsigned int)tolower(ch[i]) * ((unsigned int)i + 119);
	if( (unsigned int)file->header.profileHash != hash ) goto invalid;

	for( i = 0; i < file->header.numCampaigns; ++i ) {
		cpsCampaign_t *campaign = &file->campaigns[i];
		if( !BG_CPS_ReadInt( f, &remaining, &campaign->shortnameHash ) ||
			!BG_CPS_ReadInt( f, &remaining, &campaign->progress ) ||
			campaign->progress < 0 || campaign->progress > MAX_MAPS_PER_CAMPAIGN ) goto invalid;
		for( j = 0; j < campaign->progress; ++j ) {
			if( !BG_CPS_ReadInt( f, &remaining, &campaign->maps[j].mapnameHash ) ) goto invalid;
		}
	}

	trap_FS_FCloseFile( f );
	return qtrue;

invalid:
	trap_FS_FCloseFile( f );
	memset( file, 0, sizeof(*file) );
	Com_Printf( "^1WARNING: BG_LoadCampaignSave: invalid, truncated or mismatched campaignsave\n" );
	return qfalse;
}

/*
qboolean BG_StoreCampaignSave( const char *filename, cpsFile_t *file, const char *profile ) {
	fileHandle_t f;
	long hash;
	char *ch;
	int i, j;

	// open the file
	if( trap_FS_FOpenFile( filename, &f, FS_WRITE ) < 0 ) {
		return( qfalse );
	}

	// write the header
	file->header.ident = CPS_IDENT;
	file->header.version = CPS_VERSION;

	trap_FS_Write( &file->header.ident, sizeof(int), f );
	trap_FS_Write( &file->header.version, 1, f );
	trap_FS_Write( &file->header.numCampaigns, sizeof(int), f );

	// generate hash for profile
	for( hash = 0, ch = (char *)profile; *ch != '\0'; ch++ ) {
		hash += (long)(tolower(*ch))*((ch-profile)+119);
	}

	file->header.profileHash = (int)hash;

	trap_FS_Write( &file->header.profileHash, sizeof(int), f );

	// write the campaigns and maps
	for( i = 0; i < file->header.numCampaigns; i++ ) {
		trap_FS_Write( &file->campaigns[i].shortnameHash, sizeof(int), f );
		trap_FS_Write( &file->campaigns[i].progress, sizeof(int), f );

		// all completed maps
		for( j = 0; j < file->campaigns[i].progress; j++ ) {
			trap_FS_Write( &file->campaigns[i].maps[j].mapnameHash, sizeof(int), f );
		}
	}

	// done
	trap_FS_FCloseFile( f );

	return( qtrue );
}
*/
