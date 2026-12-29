import { apiErrorDetail } from "@/platform/api/apiErrors"
import { changeKey, chooseModel } from "@/features/voice/hearing/model"
import { clearClient } from "@/features/voice/hearing/client"

/** What the server or the way to it said when a recording was not written down, as a word of `voice.failed.*`. */
export const failureOf = (error) =>
  error?.response?.data?.detail?.code || (error?.response ? "failed" : "unreachable")

/** What else a text of `voice.failed.*` tells: the words of the server, and in how many minutes the service hears again. */
export const aboutFailure = (error) => ({
  detail: apiErrorDetail(error),
  minutes: Math.ceil((error?.response?.data?.detail?.wait || 0) / 60),
})

const OF_MODEL = new Set(["no_model", "too_long"])
const OF_KEY = new Set(["no_key", "bad_key"])

/** What repairs the failure `code`, as `{ label, go }`; null when only another try does. */
export function repairOf(code) {
  if (OF_MODEL.has(code)) return { label: "voice.choose", go: chooseModel }
  if (OF_KEY.has(code)) return { label: "settings.providers.changeKey", go: changeKey }
  if (code === "model_changed") return { label: "voice.failed.useKt", go: clearClient }
  return null
}
