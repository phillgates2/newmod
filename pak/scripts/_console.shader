// Overzealous Gamers shaders

//Console Shader Fix

console-16bit
{
	nopicmip
	{
		map ui/assets/overzealous_bg.tga
		rgbGen const ( .22 .30 .24 )
		tcMod scale 1 .5
		tcMod transform 1 0 0 1 0 0.25
		tcMod stretch sin 1.15 0.125 0 0.01
	}
	{
		clampmap ui/assets/background_mask.tga
		blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
		rgbGen identity
		tcMod stretch sin 1.1 0.05 0 0.01
		tcMod scale 1 .5
		tcMod transform 1 0 0 1 0 0.25
	}
	{
		clampmap textures/skies_sd/colditz_mask.tga
		blendFunc GL_ZERO GL_ONE_MINUS_SRC_ALPHA
		rgbGen lightingDiffuse
		tcMod scale 0.85 0.5
		tcMod transform 1 0 0 1 0 0.42
	}
}

// Overzealous Gamers menu art
ui/assets/overzealous_bg
{
	nopicmip
	{
		map ui/assets/overzealous_bg.tga
		rgbGen identity
	}
}

ui/assets/overzealous_title
{
	nomipmaps
	nopicmip
	{
		clampmap ui/assets/overzealous_title.tga
		blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
		rgbGen identity
	}
}

ui/assets/overzealous_logo
{
	nomipmaps
	nopicmip
	{
		clampmap ui/assets/overzealous_logo.tga
		blendFunc GL_SRC_ALPHA GL_ONE_MINUS_SRC_ALPHA
		rgbGen identity
	}
}

ui/assets/menu_backdrop
{
	{
		map ui/assets/menu_backdrop.tga
		rgbGen identity
	}
}

ui/assets/oz_bar
{
	nomipmaps
	nopicmip
	{
		map ui/assets/oz_bar.tga
		rgbGen identity
	}
}
