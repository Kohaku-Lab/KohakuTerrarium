/**
 * Files named in a conversation, read through the server on behalf of one
 * creature: its working directory and its session's artifacts, nothing else.
 * A `scope` is `{session, creature}`; the server resolves and checks the path.
 */

import api from "@/utils/api"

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
  return new WorkspaceFileError(typeof body?.code === "string" ? body.code : "failed", detail)
}

function query(scope, path) {
  if (!scope?.session || !scope?.creature) throw new WorkspaceFileError("not_running")
  return { path, session: scope.session, creature: scope.creature }
}

/** Read a text file: `{path, content, size, modified, language}`, `path` being absolute. */
export async function readWorkspaceText(scope, path, { signal } = {}) {
  const params = query(scope, path)
  try {
    return (await api.get("/files/read", { params, signal })).data
  } catch (error) {
    throw await toFileError(error)
  }
}

/** Read a file's bytes as a Blob typed `type`, or with the server's type. */
export async function readWorkspaceBlob(scope, path, { signal, type = "" } = {}) {
  const params = query(scope, path)
  try {
    const { data } = await api.get("/files/raw", { params, signal, responseType: "blob" })
    return type ? new Blob([data], { type }) : data
  } catch (error) {
    throw await toFileError(error)
  }
}

/** Read an image as a Blob; a file of any other type is refused. */
export async function readWorkspaceImage(scope, path, options = {}) {
  const blob = await readWorkspaceBlob(scope, path, options)
  if (!IMAGE_TYPES.test(blob.type)) throw new WorkspaceFileError("not_image")
  return blob
}

const MESSAGE_KEYS = {
  outside: "chat.file.outside",
  missing: "chat.file.missing",
  directory: "chat.file.directory",
  denied: "chat.file.denied",
  too_large: "chat.file.tooLarge",
  binary: "chat.file.binary",
  not_image: "chat.file.notImage",
  remote: "chat.file.remote",
  not_running: "chat.file.notRunning",
  invalid: "chat.file.invalid",
}

/** A readable sentence for a failed read, in the user's language. */
export function fileErrorText(error, t) {
  const key = MESSAGE_KEYS[error?.code]
  return key ? t(key) : t("chat.file.failed", { error: error?.message || String(error) })
}
