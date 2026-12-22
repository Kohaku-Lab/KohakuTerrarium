/** Provided by a stack of sheets and pages: the z-index of the layer a sheet or a touch page is in. */
export const LAYER_Z = Symbol("kt-layer-z")

/** Provided by such a stack: whether a page lies over the sheet, which then is not drawn. */
export const LAYER_COVERED = Symbol("kt-layer-covered")
