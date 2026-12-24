/** Where the views of a canvas find it, in a session or on the page of one pearl. */

import { provide } from "vue"

export const CANVAS = Symbol("kt-session-canvas")

export const provideCanvas = (canvas) => provide(CANVAS, canvas)
