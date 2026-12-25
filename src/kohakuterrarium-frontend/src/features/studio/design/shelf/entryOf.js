/** What an entry of the config needs besides its name to load `row` of the catalog. */
export function entryOf(row) {
  if (!row.source || row.source === "builtin") return {}
  const entry = { type: row.type || "package" }
  if (row.module) entry.module = row.module
  if (row.class_name) entry.class = row.class_name
  return entry
}
