import { inject } from "vue"

/** Under this key the host of Studio's pages provides how one page opens another. */
export const STUDIO_NAV_INJECT_KEY = "studioNav"

/** `{openHome, openWorkspace, openCreature, openTeam, goOnAsCreature, openModule}` of the host. */
export const useStudioNav = () => inject(STUDIO_NAV_INJECT_KEY)
