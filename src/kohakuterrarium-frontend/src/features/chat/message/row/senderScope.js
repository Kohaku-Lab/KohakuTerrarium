/**
 * Injection key for a component that wraps the text of one sender (prop `sender`),
 * so its file paths are read as the creature that wrote them.
 */
export const SENDER_SCOPE_KEY = "ktSenderScope"

/** Injection key for a ref of the names behind creature ids (`Map`), for messages that only have an id. */
export const CREATURE_NAMES_KEY = "ktCreatureNames"
