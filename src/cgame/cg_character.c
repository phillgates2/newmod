/*
 * name:	cg_character.c
 *
 * desc:	Character loading
 *
 * NQQS:
 *
 */
#include "cg_local.h"

char bigTextBuffer[100000];
/* NewMod, Arena.ai, 2026-12-14 (see CHANGES): the accessory mesh check needs
 * whole files and the largest backpack is 125 KB, so it cannot borrow
 * bigTextBuffer. Static to keep it off the VM stack. */
#define ACC_TEXT_BUFFER_SIZE 262144
static char accTextBuffer[ACC_TEXT_BUFFER_SIZE];

/*
======================
CG_ParseGibModels

Read a configuration file containing gib models for use with this character
======================
*/
static qboolean	CG_ParseGibModels( char *modelPath, bg_character_t *character ) {
	char		*text_p;
	int			len;
	int			i;
	char		*token;
	fileHandle_t	f;

	memset( character->gibModels, 0, sizeof(character->gibModels) );

	// load the file
	len = trap_FS_FOpenFile( va("%s.gibs", modelPath), &f, FS_READ );
	if ( len <= 0 ) {
		return qfalse;
	}
	if ( len >= sizeof( bigTextBuffer ) - 1 ) {
		CG_Printf( "File %s too long\n", va("%s.gibs", modelPath) );
		trap_FS_FCloseFile( f );
		return qfalse;
	}
	trap_FS_Read( bigTextBuffer, len, f );
	bigTextBuffer[len] = 0;
	trap_FS_FCloseFile( f );

	// parse the text
	text_p = bigTextBuffer;

	for (i=0; i<MAX_GIB_MODELS; i++) {
		token = COM_Parse( &text_p );
		if ( !token ) {
			break;
		}

		if (!token[0] ) { // IRATA: case empty token
#ifdef _DEBUG
			CG_Printf( "CG_ParseGibModels empty token for character %s and gibModel[%i] - skipping trap_R_RegisterModel()\n", modelPath, i);
#endif
			break;
		}

		// cache this model
		character->gibModels[i] = trap_R_RegisterModel( token );
#ifdef _DEBUG
		CG_Printf( "CG_ParseGibModels gibModel[%i] %s registered %s\n", i, token, modelPath);
#endif
	}

	return qtrue;
}

/*
======================
CG_ParseHudHeadConfig
======================
*/
static qboolean	CG_ParseHudHeadConfig( const char *filename, animation_t* hha ) {
	char		*text_p;
	fileHandle_t	f;
	// load the file
	int			len = trap_FS_FOpenFile( filename, &f, FS_READ );
	int			i;
	float		fps;
	char		*token;

	if( len <= 0 ) {
		return qfalse;
	}

	if( len >= sizeof( bigTextBuffer ) - 1 ) {
		CG_Printf( "File %s too long\n", filename );
		trap_FS_FCloseFile( f );
		return qfalse;
	}

	trap_FS_Read( bigTextBuffer, len, f );
	bigTextBuffer[len] = 0;
	trap_FS_FCloseFile( f );

	// parse the text
	text_p = bigTextBuffer;

	for ( i = 0 ; i < MAX_HD_ANIMATIONS ; i++ ) {
		token = COM_Parse( &text_p );	// first frame
		if( !token ) {
			break;
		}
		hha[i].firstFrame = atoi( token );

		token = COM_Parse( &text_p );	// length
		if( !token ) {
			break;
		}
		hha[i].numFrames = atoi( token );

		token = COM_Parse( &text_p );	// fps
		if( !token ) {
			break;
		}
		fps = atof( token );
		if ( fps == 0 ) {
			fps = 1;
		}

		hha[i].frameLerp = SECONDS_1 / fps;
		hha[i].initialLerp = SECONDS_1 / fps;

		token = COM_Parse( &text_p );	// looping frames
		if( !token ) {
			break;
		}
		hha[i].loopFrames = atoi( token );

		if( hha[i].loopFrames > hha[i].numFrames ) {
			hha[i].loopFrames = hha[i].numFrames;
		}
		else if( hha[i].loopFrames < 0 ) {
			hha[i].loopFrames = 0;
		}
	}

	if( i != MAX_HD_ANIMATIONS ) {
		CG_Printf( "Error parsing hud head animation file: %s", filename );
		return qfalse;
	}

	return qtrue;
}

/*
==================
CG_CalcMoveSpeeds
==================
*/
static void CG_CalcMoveSpeeds( bg_character_t *character ) {
	char			*tags[2] = {"tag_footleft", "tag_footright"};
	vec3_t			oldPos[2];
	refEntity_t		refent;
	animation_t		*anim;
	int				i, j, k;
	float			totalSpeed;
	int				numSpeed;
	int				lastLow, low;
	orientation_t	o[2];

	memset( &refent, 0, sizeof(refent) );

	refent.hModel = character->mesh;

	for( i = 0; i < character->animModelInfo->numAnimations; i++ ) {
		anim = character->animModelInfo->animations[i];

		if( anim->moveSpeed >= 0 ) {
			continue;
		}

		totalSpeed = 0;
		lastLow = -1;
		numSpeed = 0;

		// for each frame
		for( j = 0; j < anim->numFrames; j++ ) {

			refent.frame = anim->firstFrame + j;
			refent.oldframe = refent.frame;
			refent.torsoFrameModel = refent.oldTorsoFrameModel = refent.frameModel = refent.oldframeModel = anim->mdxFile;

			// for each foot
			for( k = 0; k < 2; k++ ) {
				if( trap_R_LerpTag( &o[k], &refent, tags[k], 0 ) < 0 ) {
					CG_Error( "CG_CalcMoveSpeeds: unable to find tag %s, cannot calculate movespeed", tags[k] );
				}
			}

			// find the contact foot
			if( anim->flags & ANIMFL_LADDERANIM ) {
				if( o[0].origin[0] > o[1].origin[0] ) {
					low = 0;
				}
				else {
					low = 1;
				}
				totalSpeed += fabs( oldPos[low][2] - o[low].origin[2] );
			}
			else {
				if( o[0].origin[2] < o[1].origin[2] ) {
					low = 0;
				}
				else {
					low = 1;
				}
				totalSpeed += fabs( oldPos[low][0] - o[low].origin[0] );
			}

			numSpeed++;

			// save the positions
			for( k = 0; k < 2; k++ ) {
				VectorCopy( o[k].origin, oldPos[k] );
			}
			lastLow = low;
		}

		// record the speed
		anim->moveSpeed = (int)((totalSpeed/numSpeed) * 1000.0 / anim->frameLerp);
	}
}

/*
======================
CG_ParseAnimationFiles

  Read in all the configuration and script files for this model.
======================
*/
static qboolean CG_ParseAnimationFiles( bg_character_t *character, const char *animationGroup, const char *animationScript ) {
	char			filename[MAX_QPATH];
	fileHandle_t	f;
	int				len;

	// set the name of the animationGroup and animationScript in the animModelInfo structure
	Q_strncpyz( character->animModelInfo->animationGroup, animationGroup, sizeof(character->animModelInfo->animationGroup) );
	Q_strncpyz( character->animModelInfo->animationScript, animationScript, sizeof(character->animModelInfo->animationScript) );

	BG_R_RegisterAnimationGroup( animationGroup, character->animModelInfo );

	// calc movespeed values if required
	CG_CalcMoveSpeeds( character );

	// load the script file
	len = trap_FS_FOpenFile( animationScript, &f, FS_READ );
	if( len <= 0 ) {
		return qfalse;
	}
	if ( len >= sizeof( bigTextBuffer ) - 1 ) {
		CG_Printf( "File %s is too long\n", filename );
		trap_FS_FCloseFile( f );
		return qfalse;
	}
	trap_FS_Read( bigTextBuffer, len, f );
	bigTextBuffer[len] = 0;
	trap_FS_FCloseFile( f );

	// parse the text
	BG_AnimParseAnimScript( character->animModelInfo, &cgs.animScriptData, animationScript, bigTextBuffer );

	return qtrue;
}

/*
==================
CG_CheckForExistingAnimModelInfo

  If this player model has already been parsed, then use the existing information.
  Otherwise, set the modelInfo pointer to the first free slot.

  returns qtrue if existing model found, qfalse otherwise
==================
*/
static qboolean CG_CheckForExistingAnimModelInfo( const char *animationGroup, const char *animationScript, animModelInfo_t **animModelInfo ) {
	int i;
	animModelInfo_t *trav, *firstFree = NULL;

	for( i = 0, trav = cgs.animScriptData.modelInfo; i < MAX_ANIMSCRIPT_MODELS; i++, trav++ ) {
		if( *trav->animationGroup && *trav->animationScript ) {
			if( !Q_stricmp( trav->animationGroup, animationGroup ) && !Q_stricmp( trav->animationScript, animationScript ) ) {
				// found a match, use this animModelInfo
				*animModelInfo = trav;
				return qtrue;
			}
		}
		else if( !firstFree ) {
			firstFree = trav;
		}
	}

	if( !firstFree ) {
		CG_Error( "unable to find a free modelinfo slot, cannot continue\n" );
	}
	else {
		*animModelInfo = firstFree;
		// clear the structure out ready for use
		memset( *animModelInfo, 0, sizeof(**animModelInfo) );
	}

	// qfalse signifies that we need to parse the information from the script files
	return qfalse;
}

/*
==============
CG_RegisterAcc

==============
*/
/*
==============
CG_AccessoryShaderIsShipped

  Returns qfalse when any surface of an accessory .md3 names a texture this
  mod does not carry. Accessory meshes without a companion .skin are coloured
  from the names baked into the mesh; when one is missing the engine draws its
  placeholder for that surface and says nothing.

  The cgame has no trap_FS_Seek, so the whole file is read into a buffer and
  parsed in memory. Accessory meshes are small (the largest is 125 KB) and
  each is registered once per character, at load time.
==============
*/
static qboolean CG_AccessoryShaderIsShipped( const char *modelName ) {
	fileHandle_t	f;
	int				len, numSurfaces, surfaceOfs, i;
	char			name[MAX_QPATH];
	qboolean		ok = qtrue;

	if( ( len = trap_FS_FOpenFile( modelName, &f, FS_READ ) ) < 108 ) {
		if( len >= 0 ) {
			trap_FS_FCloseFile( f );
		}
		return qtrue;	// not an md3 we understand; say nothing
	}

	/* Shader records are addressed by absolute offset, so the read has to cover
	 * the whole file; accessory meshes run to about 125 KB. Anything larger is
	 * not one of ours and is skipped rather than truncated, because a half-read
	 * file would produce a false warning. */
	if( len > (int)sizeof( accTextBuffer ) - 1 ) {
		trap_FS_FCloseFile( f );
		return qtrue;
	}

	trap_FS_Read( accTextBuffer, len, f );
	trap_FS_FCloseFile( f );
	accTextBuffer[len] = '\0';

	if( Q_strncmp( (char *)accTextBuffer, "IDP3", 4 ) ) {
		return qtrue;
	}

	numSurfaces = *(int *)&accTextBuffer[84];
	surfaceOfs  = *(int *)&accTextBuffer[100];

	for( i = 0; i < numSurfaces && ok; i++ ) {
		byte	surface[176];
		int		numShaders, shaderOfs, nextOfs;

		if( surfaceOfs <= 0 || surfaceOfs + (int)sizeof( surface ) > len ) {
			break;
		}
		memcpy( surface, accTextBuffer + surfaceOfs, sizeof( surface ) );

		if( Q_strncmp( (char *)surface, "IDP3", 4 ) ) {
			break;
		}

		/* Surface layout, counted from the start of this surface:
		 *   +72 numFrames  +76 numShaders  +80 numVerts  +84 numTris
		 *   +88 ofsTris    +92 ofsShaders  +96 ofsST     +104 ofsEnd
		 * ofsShaders and ofsEnd are both relative to the surface start. */
		numShaders = *(int *)&surface[76];
		nextOfs    = surfaceOfs + *(int *)&surface[104];

		if( numShaders > 0 ) {
			shaderOfs = surfaceOfs + *(int *)&surface[92];
			if( shaderOfs <= 0 || shaderOfs + MAX_QPATH > len ) {
				break;
			}

			memcpy( name, accTextBuffer + shaderOfs, MAX_QPATH );
			name[MAX_QPATH - 1] = '\0';

			if( name[0] ) {
				char	path[MAX_QPATH * 2];
				int		n;

				for( n = 0; name[n] && n < (int)sizeof( path ) - 5; n++ ) {
					path[n] = ( name[n] == '\\' ) ? '/' : name[n];
				}
				path[n] = '\0';

				if( strrchr( path, '.' ) == NULL ) {
					char	alt[MAX_QPATH * 2];

					Com_sprintf( alt, sizeof( alt ), "%s.tga", path );
					if( trap_FS_FOpenFile( alt, &f, FS_READ ) < 0 ) {
						Com_sprintf( alt, sizeof( alt ), "%s.jpg", path );
						if( trap_FS_FOpenFile( alt, &f, FS_READ ) < 0 ) {
							ok = qfalse;
						} else {
							trap_FS_FCloseFile( f );
						}
					} else {
						trap_FS_FCloseFile( f );
					}
				} else if( trap_FS_FOpenFile( path, &f, FS_READ ) < 0 ) {
					ok = qfalse;
				} else {
					trap_FS_FCloseFile( f );
				}
			}
		}

		if( nextOfs <= surfaceOfs ) {
			break;	// guard against a malformed mesh looping forever
		}
		surfaceOfs = nextOfs;
	}

	return ok;
}

static qboolean CG_RegisterAcc( const char *modelName, int *model, const char* skinname, qhandle_t* skin ) {
	char	filename[MAX_QPATH];
	int		filenameLen, skinLen;

	*model = trap_R_RegisterModel( modelName );

	if( !*model ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register accessory '%s'\n", modelName );
		return qfalse;
	}

	COM_StripExtensionSafe( modelName, filename, sizeof(filename) );
	filenameLen = strlen( filename );
	skinLen = skinname ? strlen( skinname ) : 0;
	/* MAX_QPATH includes the NUL byte. Long model/skin pairs cannot use the
	 * usual <mesh>_<skin>.skin name; use a mesh-local <mesh>.skin instead. */
	if( skinname && filenameLen + skinLen + 6 < sizeof( filename ) ) {
		Q_strcat( filename, sizeof(filename), va( "_%s.skin", skinname ) );
	} else {
		Q_strcat( filename, sizeof(filename), ".skin" );
	}
	*skin = trap_R_RegisterSkin( filename );

	/* NewMod, Arena.ai, 2026-12-14 (see CHANGES): an accessory mesh with no
	 * companion .skin file is coloured by the shader name baked into the mesh.
	 * If that texture is not shipped the engine silently paints its
	 * yellow-and-black placeholder, which is indistinguishable from a bad
	 * install. Backpacks use the suffixed skin when its path fits MAX_QPATH and
	 * the shorter <mesh>.skin name otherwise. */
	if( !*skin && !CG_AccessoryShaderIsShipped( modelName ) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: accessory '%s' could not load skin '%s' and refers to a texture this mod does not ship; it will draw the placeholder.\n", modelName, filename );
	}

	if (!*skin) {
		// uncomment this and you'll see some skin files are missing (...and probably not needed, skin is defined in model ?!)
		// CG_Printf( S_COLOR_YELLOW "WARNING: failed to register skin accessory of '%s' referenced from '%s'->'%s'\n", modelName, skinname, filename );
		
		// IRATA: return also qfalse if skin isn't loaded ????
		// return qfalse;
	}

	return qtrue;
}

typedef struct {
	char		*type;
	accType_t	index;
} acc_t;

static acc_t cg_accessories[] = {
	{ "md3_beltr",		ACC_BELT_LEFT },
	{ "md3_beltl",		ACC_BELT_RIGHT },
	{ "md3_belt",		ACC_BELT },
	{ "md3_back",		ACC_BACK },
	{ "md3_weapon",		ACC_WEAPON },
	{ "md3_weapon2",	ACC_WEAPON2 },
};
static int cg_numAccessories = sizeof(cg_accessories) / sizeof(cg_accessories[0]);

static acc_t cg_headAccessories[] = {
	{ "md3_hat",		ACC_HAT },
	{ "md3_rank",		ACC_RANK },
	{ "md3_hat2",		ACC_MOUTH2 },
	{ "md3_hat3",		ACC_MOUTH3 },
	{ "md3_shield",		ACC_SHIELD },
};

static int cg_numHeadAccessories = sizeof(cg_headAccessories) / sizeof(cg_headAccessories[0]);


/*
====================
CG_RegisterCharacter
====================
*/
qboolean CG_RegisterCharacter( const char *characterFile, bg_character_t *character ) {
	static const char *const seasonSuffix[NM_SEASON_COUNT] = {
		"", "c", "e", "h", "n"
	};
	bg_characterDef_t	characterDef;
	char *filename;
	char buf[MAX_QPATH];
	char skinPath[MAX_QPATH];
	const char *seasonTeam;
	int season;

	memset( character->seasonSkins, 0, sizeof(character->seasonSkins) );
	memset( character->seasonUndressedCorpseSkins, 0, sizeof(character->seasonUndressedCorpseSkins) );
	memset( character->seasonHudheadSkins, 0, sizeof(character->seasonHudheadSkins) );
	memset( character->seasonAccSkins, 0, sizeof(character->seasonAccSkins) );
	memset( &characterDef, 0, sizeof(characterDef) );

	if( !BG_ParseCharacterFile( characterFile, &characterDef ) ) {
		return qfalse;	// the parser will provide the error message
	}
	seasonTeam = strstr( characterDef.mesh, "/axis/" ) ? "axis" : "allied";

	// Register Mesh
	character->mesh = trap_R_RegisterModel( characterDef.mesh );
	if( !(character->mesh) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register mesh '%s' referenced from '%s'\n", characterDef.mesh, characterFile );
	}

	// Register Skin
	COM_StripExtensionSafe( characterDef.mesh, buf, sizeof(buf) );
	filename = va( "%s_%s.skin", buf, characterDef.skin );

	character->skin = trap_R_RegisterSkin( filename );
	if( !(character->skin) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register skin '%s' referenced from '%s'\n", filename, characterFile );
	}
	else {
		char accessoryname[MAX_QPATH];
		int	i;

		for( i = 0; i < cg_numAccessories; i++ ) {
			if( trap_R_GetSkinModel( character->skin, cg_accessories[i].type, accessoryname ) ) {
				if( !CG_RegisterAcc( accessoryname, &character->accModels[cg_accessories[i].index], characterDef.skin, &character->accSkins[cg_accessories[i].index] ) ) {
					// move this to CG_RegisterAcc
					CG_Printf( S_COLOR_YELLOW "WARNING: failed to register accessory '%s' referenced from '%s'->'%s'\n", accessoryname, characterFile, filename );
				}
			}
		}

		for( i = 0; i < cg_numHeadAccessories; i++ ) {
			if( trap_R_GetSkinModel( character->skin, cg_headAccessories[i].type, accessoryname ) ) {
				if( !CG_RegisterAcc( accessoryname, &character->accModels[cg_headAccessories[i].index], characterDef.skin, &character->accSkins[cg_headAccessories[i].index] ) ) {
					// move this to CG_RegisterAcc
					CG_Printf( S_COLOR_YELLOW "WARNING: failed to register accessory '%s' referenced from '%s'->'%s'\n", accessoryname, characterFile, filename );
				}
				if( cg_headAccessories[i].index == ACC_HAT || cg_headAccessories[i].index == ACC_MOUTH2 ) {
					const char *accessoryKind = cg_headAccessories[i].index == ACC_HAT ? "hat" : "hat2";
					for( season = NM_SEASON_CHRISTMAS; season < NM_SEASON_COUNT; ++season ) {
						Com_sprintf( skinPath, sizeof(skinPath),
							"models/players/temperate/seasonal/%s/%s_%s_%s.skin",
							seasonTeam, characterDef.skin, seasonSuffix[season], accessoryKind );
						character->seasonAccSkins[season][cg_headAccessories[i].index] = trap_R_RegisterSkin( skinPath );
						if( !character->seasonAccSkins[season][cg_headAccessories[i].index] ) {
							CG_Printf( S_COLOR_YELLOW "WARNING: failed to register seasonal head accessory skin '%s' referenced from '%s'\n",
								skinPath, characterFile );
						}
					}
				}
			}
		}
	}

	COM_StripExtensionSafe( characterDef.mesh, buf, sizeof(buf) );
	for( season = NM_SEASON_CHRISTMAS; season < NM_SEASON_COUNT; ++season ) {
		Com_sprintf( skinPath, sizeof(skinPath), "%s_%s_%s.skin", buf,
			characterDef.skin, seasonSuffix[season] );
		character->seasonSkins[season] = trap_R_RegisterSkin( skinPath );
		if( !character->seasonSkins[season] ) {
			CG_Printf( S_COLOR_YELLOW "WARNING: failed to register seasonal character skin '%s' referenced from '%s'\n",
				skinPath, characterFile );
		}
	}

	// jaquboss - gib models
	CG_ParseGibModels( buf, character ); // it is here so we can use modelpath from above

	// Register Undressed Corpse Media
	if( *characterDef.undressedCorpseModel ) {
		// Register Undressed Corpse Model
		if( !(character->undressedCorpseModel = trap_R_RegisterModel( characterDef.undressedCorpseModel )) )
			CG_Printf( S_COLOR_YELLOW "WARNING: failed to register undressed corpse model '%s' referenced from '%s'\n", characterDef.undressedCorpseModel, characterFile );

		// Register Undressed Corpse Skin
		COM_StripExtensionSafe( characterDef.undressedCorpseModel, buf, sizeof(buf) );
		filename = va( "%s_%s.skin", buf, characterDef.undressedCorpseSkin );
		if( !(character->undressedCorpseSkin = trap_R_RegisterSkin( filename )) )
			CG_Printf( S_COLOR_YELLOW "WARNING: failed to register undressed corpse skin '%s' referenced from '%s'\n", filename, characterFile );
		for( season = NM_SEASON_CHRISTMAS; season < NM_SEASON_COUNT; ++season ) {
			Com_sprintf( skinPath, sizeof(skinPath), "%s_%s_%s.skin", buf,
				characterDef.undressedCorpseSkin, seasonSuffix[season] );
			character->seasonUndressedCorpseSkins[season] = trap_R_RegisterSkin( skinPath );
			if( !character->seasonUndressedCorpseSkins[season] ) {
				CG_Printf( S_COLOR_YELLOW "WARNING: failed to register seasonal corpse skin '%s' referenced from '%s'\n",
					skinPath, characterFile );
			}
		}
	}

	// Register the head for the hud
	if( !(character->hudhead = trap_R_RegisterModel( characterDef.hudhead )) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register hud head model '%s' referenced from '%s'\n", characterDef.hudhead, characterFile );
	}

	if( !(character->hudheadskin = trap_R_RegisterSkin( characterDef.hudheadskin )) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register hud head skin '%s' referenced from '%s'\n", characterDef.hudheadskin, characterFile );
	}
	COM_StripExtensionSafe( characterDef.hudheadskin, buf, sizeof(buf) );
	for( season = NM_SEASON_CHRISTMAS; season < NM_SEASON_COUNT; ++season ) {
		Com_sprintf( skinPath, sizeof(skinPath), "%s_%s.skin", buf, seasonSuffix[season] );
		character->seasonHudheadSkins[season] = trap_R_RegisterSkin( skinPath );
		if( !character->seasonHudheadSkins[season] ) {
			CG_Printf( S_COLOR_YELLOW "WARNING: failed to register seasonal hud head skin '%s' referenced from '%s'\n",
				skinPath, characterFile );
		}
	}

	if( !CG_ParseHudHeadConfig( characterDef.hudheadanims, character->hudheadanimations ) ) {
		CG_Printf( S_COLOR_YELLOW "WARNING: failed to register hud head animations '%s' referenced from '%s'\n", characterDef.hudheadanims, characterFile );
	}
	// Parse Animation Files
	if( !CG_CheckForExistingAnimModelInfo( characterDef.animationGroup, characterDef.animationScript, &character->animModelInfo ) ) {
		if( !CG_ParseAnimationFiles( character, characterDef.animationGroup, characterDef.animationScript ) ) {
			CG_Printf( S_COLOR_YELLOW "WARNING: failed to load animation files referenced from '%s'\n", characterFile );
			return qfalse;
		}
	}

	return qtrue;
}

bg_character_t *CG_CharacterForClientinfo( clientInfo_t *ci, centity_t *cent ) {
	if( cent && cent->currentState.eType == ET_CORPSE ) {
		if( cent->currentState.onFireStart >= 0 ) {
			return cgs.gameCharacters[ cent->currentState.onFireStart ];
		}
		else {
			if( cent->currentState.modelindex < 4 ) {
				return BG_GetCharacter( cent->currentState.modelindex, cent->currentState.modelindex2 );
			}
			else {
				return BG_GetCharacter( cent->currentState.modelindex - 4, cent->currentState.modelindex2 );
			}
		}
	}

	if( cent && cent->currentState.powerups & (1 << PW_OPS_DISGUISED) ) {
		int		team = ci->team == TEAM_AXIS ? TEAM_ALLIES : TEAM_AXIS;
		int 	cls = ( cent->currentState.powerups >> PW_OPS_CLASS_1 ) & 7;

		return BG_GetCharacter( team, cls );
	}

	if( ci->character ) {
		return ci->character;
	}

    return BG_GetCharacter( ci->team, ci->cls );
}

bg_character_t *CG_CharacterForPlayerstate( playerState_t* ps ) {
	if( ps->powerups[PW_OPS_DISGUISED] ) {
		int	team = cgs.clientinfo[ps->clientNum].team == TEAM_AXIS ? TEAM_ALLIES : TEAM_AXIS;
		int cls = 0;

		if( ps->powerups[PW_OPS_CLASS_1] ) {
			cls |= 1;
		}
		if( ps->powerups[PW_OPS_CLASS_2] ) {
			cls |= 2;
		}
		if( ps->powerups[PW_OPS_CLASS_3] ) {
			cls |= 4;
		}

		return BG_GetCharacter( team, cls );
	}

	return BG_GetCharacter( cgs.clientinfo[ps->clientNum].team, cgs.clientinfo[ps->clientNum].cls );
}

/*
========================
CG_RegisterPlayerClasses
========================
*/
void CG_RegisterPlayerClasses( void )
{
	bg_playerclass_t	*classInfo;
	bg_character_t		*character;
	int					team, cls;

	for( team = TEAM_AXIS; team <= TEAM_ALLIES; team++ ) {
		for( cls = PC_SOLDIER; cls < NUM_PLAYER_CLASSES; cls++ ) {
			classInfo = BG_GetPlayerClassInfo( team, cls );
			character = BG_GetCharacter( team, cls );

			Q_strncpyz( character->characterFile, classInfo->characterFile, sizeof(character->characterFile) );

			if( !CG_RegisterCharacter( character->characterFile, character ) ) {
				CG_Error( "ERROR: CG_RegisterPlayerClasses: failed to load character file '%s' for the %s %s\n", character->characterFile, (team == TEAM_AXIS ? "Axis" : "Allied"), BG_ClassnameForNumber( classInfo->classNum ) );
			}

			if( !(classInfo->icon = trap_R_RegisterShaderNoMip( classInfo->iconName )) ) {
				CG_Printf( S_COLOR_YELLOW "WARNING: failed to load class icon '%s' for the %s %s\n", classInfo->iconName, (team == TEAM_AXIS ? "Axis" : "Allied"), BG_ClassnameForNumber( classInfo->classNum ) );
			}

			if( !(classInfo->arrow = trap_R_RegisterShaderNoMip( classInfo->iconArrow ))) {
				CG_Printf( S_COLOR_YELLOW "WARNING: failed to load icon arrow '%s' for the %s %s\n", classInfo->iconArrow, (team == TEAM_AXIS ? "Axis" : "Allied"), BG_ClassnameForNumber( classInfo->classNum ) );
			}
		}
	}
}
