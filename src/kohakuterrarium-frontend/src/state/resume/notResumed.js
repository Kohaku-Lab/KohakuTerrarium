import { ElMessage } from "element-plus"

import { apiErrorDetail } from "@/platform/api/apiErrors"

// Long enough to read where it is open instead.
const READ_MS = 10000

/** Says why a saved session was not resumed; `t` puts it into the language of the page. */
export function tellNotResumed(t, err) {
  ElMessage.error({
    message: t("sessions.resumeFailed", { message: apiErrorDetail(err) }),
    duration: READ_MS,
    showClose: true,
  })
}
