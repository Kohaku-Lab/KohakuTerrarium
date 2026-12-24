/** `projects`, the one used last first: a new one that runs has no time yet and stands before all. */
export function lastUsed(projects) {
  const at = (p) =>
    p.last_active ? Date.parse(p.last_active) || 0 : p.running_count ? Infinity : 0
  // `Infinity - Infinity` is not a number, so they are compared instead.
  return [...projects].sort((a, b) => (at(a) === at(b) ? 0 : at(a) < at(b) ? 1 : -1))
}
