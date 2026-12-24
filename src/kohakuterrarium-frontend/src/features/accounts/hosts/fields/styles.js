/** Classes shared by the fields and buttons of the server pages. */

export const INPUT =
  "kt-v2-edge bg-[var(--v2-card)] w-full min-w-0 h-11 sm:h-10 px-3 rounded-lg border kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite"
const ACTION =
  "kt-v2-b min-h-11 sm:min-h-9 px-4 rounded-lg kt-text-body font-medium flex items-center justify-center gap-2 whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed"
export const PRIMARY = `${ACTION} border-none bg-iolite text-white hover:bg-iolite-shadow`
export const SECONDARY = `${ACTION} kt-v2-edge border bg-transparent text-warm-700 dark:text-warm-200 hover:border-iolite/60`
export const LINK =
  "min-h-11 sm:min-h-8 bg-transparent border-none px-1 kt-text-body text-iolite dark:text-iolite-light hover:underline whitespace-nowrap"
export const LABEL = "block mb-1.5 kt-text-body font-medium text-warm-700 dark:text-warm-200"
export const HINT = "m-0 kt-text-caption leading-5 text-warm-500"
export const ERROR = "m-0 kt-text-body leading-5 text-[var(--kg-ink-coral)]"

/** Prints the token on the computer that runs the server. */
export const TOKEN_COMMAND = "kt admin show-host-token --yes"
/** Makes an administrator on the computer that runs the server. */
export const ADMIN_COMMAND = "kt admin users add NAME --role admin"
