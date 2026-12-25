/** Pictures of the creature's folder that a page names, as `data:` URLs. */

import { isFilePath } from "@/features/chat/widgets/ktui/uiFiles"
import { wholePicture } from "@/platform/links/smallPicture"

const NAMED = /["'(=]\s*([^"'()<>\n]+?\.(?:png|jpe?g|gif|webp|svg|avif|bmp))(?=["')\s>])/gi

/** The bytes of a picture as a URL that a document without network can show. */
export function dataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

function decoded(path) {
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}

/** The paths of pictures that stand whole in `text`. */
export function picturesNamed(text) {
  const names = [...text.matchAll(NAMED)].map((found) => found[1])
  return [...new Set(names)].filter(isFilePath)
}

/** `text`, and again with what is escaped in it as in an address (`%20`) in plain letters. */
export const readable = (text) => `${text}\n${text.replace(/(?:%[0-9a-f]{2})+/gi, decoded)}`

/**
 * The pictures one page asks for. They load through `media`, the resolver of
 * the conversation around it, when `mentions(name)` says the page has the name
 * of the file, without its ending, in it.
 * `loaded` holds them by path.
 */
export function createPagePictures(media, mentions) {
  const loaded = {}
  const loading = new Map()

  async function load(path) {
    if (media.kind !== "conversation" || !isFilePath(path)) throw new Error("no such picture")
    const name = decoded(path)
      .split(/[\\/]/)
      .pop()
      .replace(/\.[^.]*$/, "")
    if (!name || !mentions(name))
      throw Object.assign(new Error("the page does not name this picture"), { code: "unnamed" })
    const found = await media.resolveImage(path)
    const { url, resourceId } = typeof found === "string" ? { url: found } : found
    try {
      loaded[path] = url.startsWith("data:")
        ? url
        : await dataUrl(await (await fetch(wholePicture(url))).blob())
    } finally {
      if (resourceId) media.release(resourceId)
    }
    return loaded[path]
  }

  return {
    loaded,
    get(path) {
      if (!loading.has(path)) {
        const one = load(path)
        loading.set(path, one)
        one.catch(() => loading.delete(path))
      }
      return loading.get(path)
    },
  }
}
