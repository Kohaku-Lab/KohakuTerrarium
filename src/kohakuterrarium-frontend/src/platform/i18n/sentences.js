const ENDS_WIDE = /[\u3000-\u303f\uff00-\uff65]$/

/** `parts` that are there as one text: a space stands between two of them, but not after a full-width stop. */
export const sentences = (...parts) =>
  parts
    .filter(Boolean)
    .reduce((said, next) => (!said || ENDS_WIDE.test(said) ? said + next : `${said} ${next}`), "")
