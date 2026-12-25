import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { fileDragOutSupported, startFileDrag } from "@/platform/desktop/hostBridge"

import { safeArtifactUrl } from "@/features/markdown/media/mediaRefs.js"

const ARTIFACT_ROUTE_RE = /^(\/api\/sessions\/[^/]+)\/artifacts\//
const CANCEL_EVENTS = ["pointerup", "mouseup", "pointercancel", "blur", "mousedown"]
let cancelPending = null

/** The local path of the session artifact served at `url`, or "" when the backend cannot name one. */
async function artifactPath(url) {
  const response = await fetch(url.replace(ARTIFACT_ROUTE_RE, "$1/artifact-path/"))
  if (!response.ok) return ""
  const { path } = await response.json()
  return typeof path === "string" ? path : ""
}

/** Hand a dragged tool image that is a session artifact to the desktop shell as its file. */
export function dragToolImageOut(event, src) {
  cancelPending?.()
  const url = safeArtifactUrl(src)
  if (!url || !fileDragOutSupported()) return
  const hosts = useHostsStore()
  if (hosts.activeHostId !== null) return
  const auth = useAuthStore()
  const user = auth.sameOriginUser
  event.preventDefault()
  let active = true
  const cancel = () => {
    active = false
    for (const type of CANCEL_EVENTS) window.removeEventListener(type, cancel, true)
    if (cancelPending === cancel) cancelPending = null
  }
  cancelPending = cancel
  for (const type of CANCEL_EVENTS) window.addEventListener(type, cancel, true)
  void artifactPath(url)
    .then((path) => {
      if (active && path && hosts.activeHostId === null && auth.sameOriginUser === user)
        return startFileDrag([path])
    })
    .catch(() => false)
    .finally(cancel)
}
