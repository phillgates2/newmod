/*
 * name:	bg_character.c
 *
 * desc:	Character definition code
 *
 * NQQS:
 *
 */

#include "q_shared.h"
#include "bg_public.h"

bg_character_t	alliedClassCharacters[NUM_PLAYER_CLASSES];
bg_character_t	axisClassCharacters[NUM_PLAYER_CLASSES];

static qboolean BG_PCF_ParseError( int handle, char *format, ... ) {
	int line;
	char filename[128];
	va_list argptr;
	static char string[4096];

	va_start( argptr, format );
	Q_vsnprintf( string, sizeof(string), format, argptr );
	va_end( argptr );

	filename[0] = '\0';
	line = 0;
	trap_PC_SourceFileAndLine( handle, filename, &line );

	Com_Printf( S_COLOR_RED "ERROR: %s, line %d: %s\n", filename, line, string );

	trap_PC_FreeSource( handle );

	return qfalse;
}

/* Reject missing/braced/oversized paths instead of silently accepting a
 * truncated character definition (or eating its closing brace as a value). */
static qboolean BG_PCF_ParseString( int handle, char *out, size_t size ) {
	pc_token_t token;
	if( !trap_PC_ReadToken( handle, &token ) || !token.string[0] ||
		!strcmp( token.string, "{" ) || !strcmp( token.string, "}" ) ||
		strlen( token.string ) >= size ) {
		return qfalse;
	}
	Q_strncpyz( out, token.string, size );
	return qtrue;
}

qboolean BG_ParseCharacterFile( const char *filename, bg_characterDef_t* characterDef ) {
	pc_token_t	token;
	int			handle = trap_PC_LoadSource( filename );

	if( !handle ) {
		return qfalse;
	}

	if( !trap_PC_ReadToken( handle, &token ) || Q_stricmp( token.string, "characterDef" ) ) {
		return BG_PCF_ParseError( handle, "expected 'characterDef'" );
	}

	if( !trap_PC_ReadToken( handle, &token ) || Q_stricmp( token.string, "{" ) ) {
		return BG_PCF_ParseError( handle, "expected '{'" );
	}

	while( 1 ) {
		if( !trap_PC_ReadToken( handle, &token ) ) {
			return BG_PCF_ParseError( handle, "unexpected EOF, expected '}'" );
		}

		if( !strcmp( token.string, "}" ) ) {
			break;
		}

		if( !Q_stricmp( token.string, "animationGroup" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->animationGroup, sizeof(characterDef->animationGroup) ) ) {
				return BG_PCF_ParseError( handle, "expected animationGroup filename" );
			}
		}
		else if( !Q_stricmp( token.string, "animationScript" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->animationScript, sizeof(characterDef->animationScript) ) ) {
				return BG_PCF_ParseError( handle, "expected animationScript filename" );
			}
		}
		else if( !Q_stricmp( token.string, "undressedModel" ) ) {
			/* Jaymod character files include a separate live-player model.
			 * NQ has no consumer for it; do not overwrite the corpse model. */
			char unusedModel[MAX_QPATH];
			if( !BG_PCF_ParseString( handle, unusedModel, sizeof(unusedModel) ) ) {
				return BG_PCF_ParseError( handle, "expected undressedModel filename" );
			}
		}
		else if( !Q_stricmp( token.string, "undressedCorpseModel" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->undressedCorpseModel, sizeof(characterDef->undressedCorpseModel) ) ) {
				return BG_PCF_ParseError( handle, "expected undressedCorpseModel filename" );
			}
		}
		else if( !Q_stricmp( token.string, "undressedCorpseSkin" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->undressedCorpseSkin, sizeof(characterDef->undressedCorpseSkin) ) ) {
				return BG_PCF_ParseError( handle, "expected undressedCorpseSkin filename" );
			}
		} 
		else if( !Q_stricmp( token.string, "mesh" ) ){
			if( !BG_PCF_ParseString( handle, characterDef->mesh, sizeof(characterDef->mesh) ) ) {
				return BG_PCF_ParseError( handle, "expected mesh filename" );
			}
		}
		else if( !Q_stricmp( token.string, "skin" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->skin, sizeof(characterDef->skin) ) ) {
				return BG_PCF_ParseError( handle, "expected skin filename" );
			}
		}
		else if( !Q_stricmp( token.string, "hudhead" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->hudhead, sizeof(characterDef->hudhead) ) ) {
				return BG_PCF_ParseError( handle, "expected hudhead filename" );
			}
		}
		else if( !Q_stricmp( token.string, "hudheadskin" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->hudheadskin, sizeof(characterDef->hudheadskin) ) ) {
				return BG_PCF_ParseError( handle, "expected hudheadskin filename" );
			}

		}
		else if( !Q_stricmp( token.string, "hudheadanims" ) ) {
			if( !BG_PCF_ParseString( handle, characterDef->hudheadanims, sizeof(characterDef->hudheadanims) ) ) {
				return BG_PCF_ParseError( handle, "expected hudheadanims filename" );
			}
		}
		else {
			return BG_PCF_ParseError( handle, "unknown token '%s'", token.string );
		}

	}

	trap_PC_FreeSource( handle );

	return qtrue;
}

bg_character_t *BG_GetCharacter( int team, int cls ) {
	if( cls < 0 || cls >= NUM_PLAYER_CLASSES ) {
		cls = PC_SOLDIER;
	}
	switch( team ) {
		default:
		case TEAM_AXIS:
			return &axisClassCharacters[cls];
		case TEAM_ALLIES:
			return &alliedClassCharacters[cls];
	}
}

bg_character_t *BG_GetCharacterForPlayerstate( playerState_t *ps ) {
	return BG_GetCharacter( ps->persistant[PERS_TEAM], ps->stats[STAT_PLAYER_CLASS] );
}

//
// Character Pool - used for custom characters
//

bg_character_t	bg_characterPool[MAX_CHARACTERS];
qboolean		bg_characterPoolInuse[MAX_CHARACTERS];

void BG_ClearCharacterPool( void ) {
	memset( &bg_characterPool, 0, sizeof(bg_characterPool) );
	memset( &bg_characterPoolInuse, 0, sizeof(bg_characterPoolInuse) );
}

bg_character_t *BG_FindFreeCharacter( const char *characterFile ) {
	int i;

	// see if we already got it
	for( i = 0; i < MAX_CHARACTERS; i++ ) {
		if( !bg_characterPoolInuse[i] ) {
			continue;
		}

		if( !Q_stricmp( characterFile, bg_characterPool[i].characterFile ) ) {
			return &bg_characterPool[i];
		}
	}

	// else get a free one
	for( i = 0; i < MAX_CHARACTERS; i++ ) {
		if( !bg_characterPoolInuse[i] ) {
			bg_characterPoolInuse[i] = qtrue;
			Q_strncpyz( bg_characterPool[i].characterFile, characterFile, sizeof(bg_characterPool[i].characterFile) );
			return &bg_characterPool[i];
		}
	}

	// should never get here
	return NULL;
}

bg_character_t *BG_FindCharacter( const char *characterFile ) {
	int i;

	// see if we already got it
	for( i = 0; i < MAX_CHARACTERS; i++ ) {
		if( !bg_characterPoolInuse[i] )
			continue;

		if( !Q_stricmp( characterFile, bg_characterPool[i].characterFile ) ) {
			return &bg_characterPool[i];
		}
	}

	// nope didn't find it
	return NULL;
}
