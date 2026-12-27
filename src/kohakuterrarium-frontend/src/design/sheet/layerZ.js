import { inject } from "vue"

/** Provided by a stack of sheets and pages: the z-index of the layer a sheet or a touch page is in. */
export const LAYER_Z = Symbol("kt-layer-z")

/** Provided by such a stack: whether a page lies over the sheet, which then is not drawn. */
export const LAYER_COVERED = Symbol("kt-layer-covered")

/** Provided by a sheet: the style that puts what opens from inside it above it. */
export const ABOVE_SHEET = Symbol("kt-above-sheet")

/** The style of a menu or window that is drawn on the page; none when it opens from no sheet. */
export const useAboveSheet = () => inject(ABOVE_SHEET, null)
