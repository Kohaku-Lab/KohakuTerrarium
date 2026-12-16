/** Readable message for an axios (or plain) error, preferring the
 * backend's ``response.data.detail`` over axios's generic
 * "Request failed with status code NNN" text. A string detail is used
 * as-is; a FastAPI validation detail (array of ``{loc,msg,type}``)
 * joins the ``msg`` values; an object detail falls back to its
 * ``message`` (or ``error``/``code``) fields when they are non-empty
 * strings; anything else falls back to the thrown error's own message
 * or the ``fallback``. */
export function apiErrorDetail(err, fallback = "Request failed") {
  const detail = err?.response?.data?.detail
  if (typeof detail === "string" && detail.trim()) return detail
  if (Array.isArray(detail)) {
    const msgs = detail.filter((d) => typeof d?.msg === "string" && d.msg.trim()).map((d) => d.msg)
    if (msgs.length) return msgs.join("; ")
  }
  if (detail && typeof detail === "object") {
    const nested = detail.message ?? detail.error ?? detail.code
    if (typeof nested === "string" && nested.trim()) return nested
  }
  if (err instanceof Error) return err.message
  if (typeof err === "string" && err.trim()) return err
  return fallback
}
