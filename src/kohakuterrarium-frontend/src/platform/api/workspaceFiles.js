/**
 * Files named in a conversation, read through the server on behalf of one
 * creature: on its machine, relative paths in its working directory, and the
 * artifacts of its session.
 * A `scope` is `{session, creature}`; the server resolves and checks the path.
 * `{machine}` instead stands for any file of that machine, by its whole path.
 */

import api from "@/platform/api/api"
import { nodeParams } from "@/platform/api/placeNode"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin } from "@/platform/hosts/pageOrigin"

const IMAGE_TYPES = /^image\/(?:png|jpe?g|gif|webp|avif|bmp|x-icon|vnd\.microsoft\.icon|svg\+xml)$/

export class WorkspaceFileError extends Error {
  /** `code` is the server's reason (`outside`, `missing`, …) or `failed`. */
  constructor(code, message = "") {
    super(message || code)
    this.code = code
  }
}

async function toFileError(error) {
  let body = error?.response?.data
  if (body instanceof Blob) {
    try {
      body = JSON.parse(await body.text())
    } catch {
      body = null
    }
  }
  const detail = typeof body?.detail === "string" ? body.detail : error?.message
  const code = body?.code ?? body?.detail?.error
  return new WorkspaceFileError(typeof code === "string" ? code : "failed", detail)
}

function query(scope, path) {
  if (scope?.machine) return { path, ...nodeParams(scope.machine) }
  if (!scope?.session || !scope?.creature) throw new WorkspaceFileError("not_running")
  return { path, session: scope.session, creature: scope.creature }
}

/** Read a text file: `{path, content, size, modified, tag, language}`, `path` being absolute; `tag` as of `fileTag`. */
export async function readWorkspaceText(scope, path, { signal } = {}) {
  const params = query(scope, path)
  try {
    return (await api.get("/files/read", { params, signal })).data
  } catch (error) {
    throw await toFileError(error)
  }
}

/** The mark of the state in which the answer with `headers` has its file; "" when it says none. */
const tagIn = (headers) => headers?.etag?.replace(/^W\/|"/g, "") || headers?.["last-modified"] || ""

/** `{blob, tag}`; `onProgress` hears `{loaded, size}`, and `size` is 0 when it is not known. */
async function readBytes(params, { signal, type = "", onProgress } = {}) {
  const onDownloadProgress =
    onProgress && (({ loaded, total }) => onProgress({ loaded, size: total }))
  try {
    const options = { params, signal, onDownloadProgress, responseType: "blob", timeout: 0 }
    const { data, headers } = await api.get("/files/raw", options)
    return { blob: type ? new Blob([data], { type }) : data, tag: tagIn(headers) }
  } catch (error) {
    throw await toFileError(error)
  }
}

const readBlob = async (params, options) => (await readBytes(params, options)).blob

/** What marks the file `path` as it is now: another one once it has changed, "" when the server does not say. */
export async function fileTag(scope, path, { signal } = {}) {
  const params = { ...query(scope, path), download: true }
  const headers = { Range: "bytes=0-0" }
  try {
    return tagIn(
      (await api.get("/files/raw", { params, signal, responseType: "blob", headers })).headers,
    )
  } catch (error) {
    // No byte of an empty file can be asked for.
    if (error?.response?.status === 416) return "empty"
    throw await toFileError(error)
  }
}

const folderOf = (path) => path.replace(/[^\\/]*$/, "")

/**
 * Let the page in the file `path` load what lies in its folder and below: `{folder, base, own}`.
 * `base` is the address of that `folder`, for this page alone, and `own` the name of the file
 * below it. `missed()` gives `{name, code}` of what could not be read, or null when the server
 * was started again and gives nothing at this address. `reach(paths)` opens files elsewhere too
 * and gives their names below `base`. The address ends with `close()` or with the window, once for
 * the view and for each time it was `share()`d. A page that another one led to keeps the `folder` of that one.
 * Null where a page cannot load from the server.
 */
export async function openPageFolder(scope, path, root = folderOf(path)) {
  // In VS Code only the extension reaches the server.
  if (inEditor() || !path.startsWith(root)) return null
  const { path: folder, session, creature, ...params } = query(scope, root)
  try {
    const { data } = await api.post("/files/page-folder", { folder, session, creature }, { params })
    const at = `/files/page-folder/${data.key}`
    const hosts = useHostsStore()
    const base = `${hosts.activeHost?.url || pageOrigin()}/api/files/beside/${data.key}/`
    const close = () => {
      window.removeEventListener("pagehide", onHide)
      navigator.sendBeacon?.(base)
    }
    const onHide = (event) => !event.persisted && close()
    window.addEventListener("pagehide", onHide)
    return {
      folder: root,
      base,
      own: path.slice(root.length).replace(/\\/g, "/"),
      missed: async () => {
        const { known, missed } = (await api.get(at)).data
        return known ? missed : null
      },
      reach: async (paths) => {
        const ask = async (some) => (await api.post(at, { paths: some })).data.names
        // One that is closed to the account leaves out itself, not the others.
        const alone = (path) =>
          ask([path]).then(
            ([name]) => name,
            () => "",
          )
        return ask(paths).catch(() => Promise.all(paths.map(alone)))
      },
      share: () => api.post(at, { views: 1 }),
      close,
    }
  } catch {
    // An older server.
    return null
  }
}

/**
 * An address from which a player loads the film or sound `path` in parts, whatever its size:
 * `{url, stamp, tag, missed, close}`, `tag` as of `fileTag`. `before` is given back when it still
 * shows the file as it is. Null where it cannot load from the server.
 */
export async function openMedia(scope, path, { signal, before = null } = {}) {
  if (inEditor()) return null
  const tag = await fileTag(scope, path, { signal })
  const stamp = `${path} ${tag}`
  if (before?.stamp === stamp) return before
  const folder = await openPageFolder(scope, path)
  const { base, own, missed, close } = folder || {}
  return folder && { url: base + encodeURIComponent(own), stamp, tag, missed, close }
}

/** Why the server does not give the file at its own address `url`: an error with its `code`, or null when it does. */
export async function fileRefusal(url) {
  try {
    const headers = { Range: "bytes=0-0" }
    await api.get(url.replace(/^\/api/, ""), { headers, responseType: "blob" })
    return null
  } catch (error) {
    const refusal = await toFileError(error)
    const isMissing = refusal.code === "failed" && error?.response?.status === 404
    return isMissing ? new WorkspaceFileError("missing", refusal.message) : refusal
  }
}

/** Read a file's bytes as a Blob typed `type`, or with the server's type. */
export async function readWorkspaceBlob(scope, path, options = {}) {
  return readBlob(query(scope, path), options)
}

/** Read a file's bytes to show them: `{blob, tag}`, typed as by `readWorkspaceBlob`, `tag` as of `fileTag`. `onProgress` hears `{loaded, size}`; `size` is 0 when it is not known. */
export async function readWorkspaceShown(scope, path, options = {}) {
  return readBytes(query(scope, path), options)
}

async function readParts(route, params, { signal, onText, onProgress = () => {} }) {
  const decoder = new TextDecoder()
  let tag = ""
  const onPart = ({ part, loaded, size, headers }) => {
    tag = tagIn(headers)
    onProgress({ loaded, size })
    onText(decoder.decode(part, { stream: true }), tag)
  }
  try {
    await api.get(route, { params, signal, onPart, timeout: 0 })
  } catch (error) {
    throw await toFileError(error)
  }
  onText(decoder.decode(), tag)
}

/**
 * Read a text of any size as it arrives: `onText(text, tag)` gets each part, `tag` as of
 * `fileTag`, and `onProgress` hears the same as for `readWorkspaceShown`.
 */
export const readWorkspaceParts = async (scope, path, options) =>
  readParts("/files/raw", { ...query(scope, path), download: true }, options)

/** The bytes of a file to keep, of any size. */
export async function downloadWorkspaceFile(scope, path, { signal } = {}) {
  const params = { ...query(scope, path), download: true }
  try {
    return (await api.get("/files/raw", { params, signal, responseType: "blob", timeout: 0 })).data
  } catch (error) {
    throw await toFileError(error)
  }
}

function onlyImage(blob) {
  if (!IMAGE_TYPES.test(blob.type)) throw new WorkspaceFileError("not_image")
  return blob
}

/** Read an image as a Blob; a file of any other type is refused. */
export async function readWorkspaceImage(scope, path, options = {}) {
  return onlyImage(await readWorkspaceBlob(scope, path, options))
}

/** Read a file the creature saw anywhere on its machine, whether its session runs or not. */
async function readSeen(scope, path, options) {
  const conversation = scope?.session && {
    conversation: scope.session,
    speaker: scope.creature || "",
  }
  return readBlob({ path, ...conversation }, options)
}

/** Read an image the creature saw (`file://` in the history) by its whole path. */
export async function readSeenImage(scope, path, options = {}) {
  return onlyImage(await readSeen(scope, path, options))
}

/** The text at an artifact address of a session (`/api/sessions/…/artifacts/…`). */
export async function readArtifactText(url, { signal } = {}) {
  try {
    const options = { signal, responseType: "blob" }
    return (await api.get(url.replace(/^\/api/, ""), options)).data.text()
  } catch (error) {
    throw await toFileError(error)
  }
}

/** Read the text at an artifact address as it arrives, whatever its size; `options` as for `readWorkspaceParts`. */
export const readArtifactParts = (url, options) =>
  readParts(url.replace(/^\/api/, ""), undefined, options)

/** Read a text file the creature saw by its whole path. */
export async function readSeenText(scope, path, options = {}) {
  return (await readSeen(scope, path, options)).text()
}

/**
 * A URL an `<img>` or player can load the bytes from; revoke it when it is a
 * `blob:` URL. SVG becomes a `data:` URL, which has no access to the app even
 * when someone opens the picture in its own tab.
 */
export async function imageUrl(blob) {
  if (!/^image\/svg/i.test(blob.type)) return URL.createObjectURL(blob)
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ""
  for (let i = 0; i < bytes.length; i += 8192)
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192))
  return `data:image/svg+xml;base64,${btoa(binary)}`
}

const MESSAGE_KEYS = {
  outside: "chat.file.outside",
  missing: "chat.file.missing",
  directory: "chat.file.directory",
  denied: "chat.file.denied",
  host_path_refused: "chat.file.denied",
  too_large: "chat.file.tooLarge",
  binary: "chat.file.binary",
  not_image: "chat.file.notImage",
  remote: "chat.file.remote",
  away: "chat.file.away",
  not_running: "chat.file.notRunning",
  invalid: "chat.file.invalid",
}

/** A readable sentence for a failed read, in the user's language. */
export function fileErrorText(error, t) {
  const key = MESSAGE_KEYS[error?.code]
  return key ? t(key) : t("chat.file.failed", { error: error?.message || String(error) })
}
