/**
 * Pictures and data named in a conversation, loaded as files of the creature
 * that named them (its working directory and its session's artifacts).
 */

import { isFilePath, provideUiFiles } from "@/components/chat/widgets/ktui/fileSource"
import { besideFile } from "@/components/session-v2/model/files/fileKind"
import {
  createBrowserMediaResolver,
  provideMediaResolver,
  safeArtifactUrl,
} from "@/public/chat/mediaResolver"
import { useI18n } from "@/utils/i18n"
import {
  fileErrorText,
  imageUrl,
  readWorkspaceImage,
  readWorkspaceText,
} from "@/utils/workspaceFiles"

const release = (url) => {
  if (url?.startsWith("blob:")) URL.revokeObjectURL(url)
}

/** Run `read(path)` beside the file `from` first, then from the working directory: `{path, value}`. */
export async function readBeside(from, path, read) {
  const beside = besideFile(from, path)
  try {
    return { path: beside, value: await read(beside) }
  } catch (cause) {
    if (beside === path || !["missing", "outside"].includes(cause.code)) throw cause
    return { path, value: await read(path) }
  }
}

/** The file reader of kt.ui blocks (`provideUiFiles`): `scope()` names the creature, `from()` the file that names them. */
export function createUiFiles(scope, t, from = () => "") {
  const read = async (path, one) => (await readBeside(from(), path, one)).value
  return {
    image: async (path, options) =>
      imageUrl(await read(path, (p) => readWorkspaceImage(scope(), p, options))),
    text: async (path, options) =>
      (await read(path, (p) => readWorkspaceText(scope(), p, options))).content,
    release,
    errorText: (error) => fileErrorText(error, t),
  }
}

/** Let the Markdown and kt.ui blocks below the calling component show files of `scope()`. */
export function provideFileMedia(scope, from) {
  const { t } = useI18n()
  const files = createUiFiles(scope, t, from)
  provideUiFiles(files)
  provideMediaResolver(createConversationMedia(files, t))
}

function decoded(path) {
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}

/**
 * The media resolver of a conversation: file paths in Markdown images load
 * through `files`; artifact URLs, data: URLs and web images keep the browser's.
 */
export function createConversationMedia(files, t) {
  const browser = createBrowserMediaResolver()
  return {
    ...browser,
    kind: "conversation",
    translate: t,
    resolveImage(value, { signal } = {}) {
      if (safeArtifactUrl(value) || !isFilePath(value)) return browser.resolveImage(value)
      const request = new AbortController()
      if (signal) signal.onCancel = () => request.abort()
      return files.image(decoded(value), { signal: request.signal }).then(
        (url) => ({ url, resourceId: url }),
        (error) => {
          const text = files.errorText(error)
          throw Object.assign(new Error(text), { userText: text })
        },
      )
    },
    release,
  }
}
