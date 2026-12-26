/** What the server or the way to it said when a recording was not written down, as a word of `voice.failed.*`. */
export const failureOf = (error) =>
  error?.response?.data?.detail?.code || (error?.response ? "failed" : "unreachable")

/** What another model or a key would repair. */
export const OF_MODEL = new Set(["no_model", "no_key", "bad_key", "too_long"])
