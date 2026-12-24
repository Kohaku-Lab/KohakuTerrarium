/** A sheet of touch screens that loads after the first screen; its frame is there at once. */

import AppSheet from "@/design/sheet/AppSheet.vue"
import { lazyTouch } from "@/platform/pageVersion/lazyTouch"

export const lazySheet = (loader, frameProps) => lazyTouch(loader, { frame: AppSheet, frameProps })
