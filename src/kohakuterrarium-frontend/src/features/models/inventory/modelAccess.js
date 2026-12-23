/**
 * The model-selection rule package backends declare, applied to picker rows.
 * Listing rows (saved presets, backend records, provider-model rows) carry
 * `exclusive_to` (a creature class id or null) and `backend_type`; creature
 * status carries `creature_class` and `locked_backend`. No backend or class
 * name is known here: every decision reads those fields.
 */

/** {creatureClass, lockedBackend} of a creature status record. */
export function accessOf(creature) {
  return {
    creatureClass: creature?.creature_class || null,
    lockedBackend: creature?.locked_backend || null,
  }
}

/** Whether a row of backend `row.backend_type` may be selected under `access`. */
export function rowSelectable(row, access) {
  const owner = row?.exclusive_to || null
  if (owner && owner !== (access?.creatureClass || null)) return false
  const locked = access?.lockedBackend || null
  return !locked || (row?.backend_type || "") === locked
}

/** The rows of `rows` selectable under `access`; every row when `access` is empty. */
export function selectableRows(rows, access) {
  return (rows || []).filter((row) => rowSelectable(row, access))
}
