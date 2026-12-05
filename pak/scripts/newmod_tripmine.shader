// NewMod, 2026-12-05: engineer tripmine laser beam (RT_RAIL_CORE).
// Colour comes from the entity's shaderRGBA (team colour) via rgbGen vertex.
newmod/tripmineLaser
{
	nopicmip
	nomipmaps
	cull none
	surfaceparm nolightmap
	surfaceparm trans
	{
		map $whiteimage
		blendFunc GL_ONE GL_ONE
		rgbGen vertex
	}
}
