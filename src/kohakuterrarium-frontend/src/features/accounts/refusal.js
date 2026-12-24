import "@/platform/i18n/accountsTexts"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { withContact } from "@/platform/hosts/contact"
import { messages } from "@/platform/i18n/locales"

/** Codes with the text of another one. */
const SAME = { invitation_race: "invitation_invalid" }

/** What only an administrator can do something about. */
const ASK = new Set(["refusal.admin_only", "refusal.account_off"])

function codeOf(detail) {
  if (Array.isArray(detail))
    return detail.some((entry) => entry?.loc?.includes("username")) ? "username_invalid" : ""
  return SAME[detail?.error] || detail?.error || ""
}

/** Why the server refused something about accounts, in the reader's language where it says so with a known code. */
export function refusalText(err, t, fallback) {
  const detail = err?.response?.data?.detail
  const key = `refusal.${codeOf(detail)}`
  if (!(key in messages.en)) return apiErrorDetail(err, fallback)
  return ASK.has(key) ? withContact(t(key, detail)) : t(key, detail)
}
