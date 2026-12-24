/** The words that a `search` looks for, the longest first. Pure. */
export function wordsOf(search) {
  return search
    .split(/[\s"]+/)
    .filter((word) => /[\p{L}\p{N}]/u.test(word))
    .sort((a, b) => b.length - a.length)
}
