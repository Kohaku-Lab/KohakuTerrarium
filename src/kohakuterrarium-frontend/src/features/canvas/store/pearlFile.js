/** One version of a pearl as a file of its own, to download or to save in a folder. */

import { pearlFileName } from "@/features/canvas/cards/pearlText"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { buildPageFile, readTheme } from "@/features/chat/widgets/app/appDocument"

/**
 * `{name, blob}` of a version. A page brings its data, its saved state and the
 * colours it has now, and works without KohakuTerrarium.
 */
export async function pearlFile({ scope, pearl_id, kind, title }, version) {
  const name = pearlFileName(version.title || title, version.media_type)
  if (kind !== "page")
    return { name, blob: await pearlsAPI.blob(scope, pearl_id, version.version_id) }
  const page = await pearlsAPI.version(scope, pearl_id, version.version_id)
  const html = buildPageFile({
    html: page.html,
    hosts: page.allowed_hosts,
    title: page.title,
    init: {
      widgetId: pearl_id,
      title: page.title,
      data: page.data ?? null,
      state: page.state || {},
      theme: readTheme(),
      locale: globalThis.navigator?.language || "en",
    },
  })
  return { name, blob: new Blob([html], { type: "text/html" }) }
}
