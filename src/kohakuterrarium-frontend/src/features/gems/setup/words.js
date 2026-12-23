/** The styles the parts of the setup share. */

export const LABEL = "kt-text-body font-medium text-warm-800 dark:text-warm-100"
export const HINT = "kt-text-caption text-warm-600 dark:text-warm-400"

export const LINK =
  "kt-tap-around whitespace-nowrap text-iolite dark:text-iolite-light hover:underline"

/** The place where KT gets its first model. */
export const CONNECT = "/?open=settings/setup/first-model"

/** What a Gem sees: everything here, or what its account may open. */
export const reachText = (everywhere) =>
  everywhere ? "gems.setup.reach" : "gems.setup.reachAccount"
