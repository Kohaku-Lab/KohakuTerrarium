import "@/platform/i18n/accountsTexts"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { messages } from "@/platform/i18n/locales"

/** Codes with the text of another one. */
const SAME = { invitation_race: "invitation_invalid" }

function codeOf(detail) {
  if (Array.isArray(detail))
    return detail.some((entry) => entry?.loc?.includes("username")) ? "username_invalid" : ""
  return SAME[detail?.error] || detail?.error || ""
}

/** Why the server refused something about accounts, in the reader's language where it says so with a known code. */
export function refusalText(err, t, fallback) {
  const detail = err?.response?.data?.detail
  const key = `refusal.${codeOf(detail)}`
  return key in messages.en ? t(key, detail) : apiErrorDetail(err, fallback)
}
