/**
 * Pictures and data named in a conversation, loaded as files of the creature
 * that named them (its working directory and its session's artifacts).
 */

import { isFilePath, provideUiFiles } from "@/features/chat/widgets/ktui/fileSource"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import { besideFile } from "@/features/session/model/files/fileKind"
import {
  createBrowserMediaResolver,
  fileReferencePath,
  provideMediaResolver,
  safeArtifactUrl,
} from "@/features/chat/markdown/mediaResolver"
import { useI18n } from "@/platform/i18n/i18n"
import {
  fileErrorText,
  imageUrl,
  readSeenImage,
  readWorkspaceImage,
  readWorkspaceText,
} from "@/platform/api/workspaceFiles"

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
  provideMediaResolver(createConversationMedia(files, t, scope, useAwayMedia()))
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
 * through `files`, `file://` ones from the machine of the creature `scope()` names;
 * artifact URLs, data: URLs and web images keep the browser's. `away`: see `useAwayMedia`.
 */
export function createConversationMedia(files, t, scope, away) {
  const browser = createBrowserMediaResolver(scope, away)
  return {
    ...browser,
    kind: "conversation",
    translate: t,
    resolveImage(value, { signal } = {}) {
      const seen = fileReferencePath(value)
      if (!seen && (safeArtifactUrl(value) || !isFilePath(value)))
        return browser.resolveImage(value)
      const request = new AbortController()
      if (signal) signal.onCancel = () => request.abort()
      const options = { signal: request.signal }
      const read = seen
        ? readSeenImage(scope(), seen, options).then(imageUrl)
        : files.image(decoded(value), options)
      return read.then(
        (url) => ({ url, resourceId: url }),
        (error) => {
          const text = files.errorText(error)
          throw Object.assign(new Error(text), { userText: text, code: error.code })
        },
      )
    },
    release,
  }
}
