/** The files a saved session names: they are where its creatures worked, whether they still run or not. */

import { provideChangeHost } from "@/features/chat/tools/change/changeHost"
import { provideUiFiles } from "@/features/chat/widgets/ktui/uiFiles"
import { provideMediaResolver, safeArtifactUrl } from "@/features/chat/markdown/mediaResolver"
import { useAwayMedia } from "@/features/session/model/files/awayMedia"
import { fullPath, pathBelow } from "@/features/session/model/files/paths"
import {
  createConversationMedia,
  createUiFiles,
} from "@/features/session/model/files/workspaceMedia"
import { useI18n } from "@/platform/i18n/i18n"
import {
  imageUrl,
  readArtifactText,
  readSeenImage,
  readSeenText,
} from "@/platform/api/workspaceFiles"

/**
 * Let the messages below the calling component show the pictures, the data and the
 * changes of the creature `scope()` names, `{session, creature}`, which worked in `pwd()`.
 */
export function provideSavedFiles(scope, pwd) {
  const { t } = useI18n()
  const files = {
    ...createUiFiles(scope, t),
    image: async (path, options) =>
      safeArtifactUrl(path) ||
      imageUrl(await readSeenImage(scope(), fullPath(pwd(), path), options)),
    text: (path, options) =>
      safeArtifactUrl(path)
        ? readArtifactText(safeArtifactUrl(path), options)
        : readSeenText(scope(), fullPath(pwd(), path), options),
  }
  provideUiFiles(files)
  provideMediaResolver(createConversationMedia(files, t, scope, useAwayMedia()))
  provideChangeHost({
    pwd,
    shortPath: (path) => pathBelow(pwd(), fullPath("", path)),
    able: () => false,
    follow: () => {},
    isUndone: () => false,
  })
}
