/** The microphone of this device: that of the KT app on a phone, else that of the browser. */

import { openAppMicrophone, appHasMicrophone } from "@/features/voice/microphone/appMicrophone"
import { openBrowserMicrophone } from "@/features/voice/microphone/browserMicrophone"

/** Why nothing can be recorded here: "insecure", "missing", or "" when it can be tried. */
export function microphoneProblem() {
  if (appHasMicrophone()) return ""
  if (navigator.mediaDevices?.getUserMedia && typeof AudioWorkletNode !== "undefined") return ""
  return window.isSecureContext ? "missing" : "insecure"
}

const REASONS = {
  NotAllowedError: "denied",
  SecurityError: "denied",
  NotFoundError: "missing",
  OverconstrainedError: "missing",
  NotReadableError: "taken",
  AbortError: "taken",
}
/** Why `error` kept the microphone shut: "denied", "missing", "taken" or "failed". */
export const reasonOf = (error) => error?.reason || REASONS[error?.name] || "failed"

/** Open it; see `openBrowserMicrophone`. */
export const openMicrophone = (tell) =>
  appHasMicrophone() ? openAppMicrophone(tell) : openBrowserMicrophone(tell)
