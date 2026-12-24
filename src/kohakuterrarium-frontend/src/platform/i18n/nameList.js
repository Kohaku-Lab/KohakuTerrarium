/** `names` in one line: the first `shown` of them and how many more there are. */
export function nameList(names, shown = 6) {
  const more = names.length - shown
  return more > 0 ? `${names.slice(0, shown).join(", ")} +${more}` : names.join(", ")
}
