/** One version of a pearl as a file of its own, to download or to save in a folder. */

import { pearlFileName } from "@/features/canvas/cards/pearlText"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { buildPageFile, readTheme } from "@/features/chat/widgets/app/appDocument"
import { gemsReady } from "@/features/chat/widgets/app/page/gems/gems"
import { usePageHostsStore } from "@/features/chat/widgets/app/page/pageHosts"
import { dataUrl, picturesNamed } from "@/features/chat/widgets/app/page/pagePictures"
import { readWorkspaceImage } from "@/platform/api/workspaceFiles"

/** The pictures `page` names, by path: those in `shown`, and the rest read as `from`. */
async function picturesOf({ html, data }, { from, shown = {} }) {
  const files = { ...shown }
  const missing = picturesNamed(`${html}${JSON.stringify(data ?? "")}`).filter((p) => !files[p])
  await Promise.all(
    missing.map(async (path) => {
      try {
        files[path] = await dataUrl(await readWorkspaceImage(from, path))
      } catch {
        // The page shows it as missing, as it does in the canvas.
      }
    }),
  )
  return files
}

/**
 * `{name, blob}` of a version. A page brings its data, its saved state and the
 * colours it has now, and works without KohakuTerrarium. Pictures of the
 * working folder come with it, see `picturesOf`.
 */
export async function pearlFile({ scope, pearl_id, kind, title }, version, pictures = {}) {
  const name = pearlFileName(version.title || title, version.media_type)
  if (kind !== "page")
    return { name, blob: await pearlsAPI.blob(scope, pearl_id, version.version_id) }
  const page = await pearlsAPI.version(scope, pearl_id, version.version_id)
  const hosts = usePageHostsStore()
  await Promise.all([hosts.ready(), gemsReady(page.html)])
  const html = buildPageFile({
    html: page.html,
    hosts: [...(page.allowed_hosts || []), ...hosts.of(pearl_id)],
    title: page.title,
    init: {
      widgetId: pearl_id,
      title: page.title,
      data: page.data ?? null,
      state: page.state || {},
      files: await picturesOf(page, { from: scope, ...pictures }),
      theme: readTheme(),
      locale: globalThis.navigator?.language || "en",
    },
  })
  return { name, blob: new Blob([html], { type: "text/html" }) }
}
