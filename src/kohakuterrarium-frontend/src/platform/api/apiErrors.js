const filled = (value) => typeof value === "string" && !!value.trim()

/** The server's reason in an error answer's `detail`, "" without one: a text, a list of FastAPI
 * validation entries, or an object with `message`, `error` or `code`. */
export function detailText(detail) {
  if (filled(detail)) return detail
  if (Array.isArray(detail))
    return detail
      .map((entry) => entry?.msg)
      .filter(filled)
      .join("; ")
  const nested = detail?.message ?? detail?.error ?? detail?.code
  return filled(nested) ? nested : ""
}

/** The readable text of a failed request or any other error; `fallback` when it has none. */
export function apiErrorDetail(err, fallback = "Request failed") {
  const said = detailText(err?.response?.data?.detail)
  if (said) return said
  if (filled(err?.message)) return err.message
  return filled(err) ? err : fallback
}
