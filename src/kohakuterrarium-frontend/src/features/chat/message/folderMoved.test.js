// @vitest-environment node
import { expect, it } from "vitest"

import { folderMoved, systemText } from "@/features/chat/message/folderMoved"
import words from "@/platform/i18n/locales/chat/messageRow"

// Without it a German or English page shows the sentence as the file has it, in Chinese too.
it.each([
  [
    "The working folder was changed from /a b to /c",
    "Der Arbeitsordner wurde von /a b zu /c geändert",
  ],
  ["The working folder was changed from (none) to /c", "Der Arbeitsordner ist jetzt /c"],
  ["工作目录已从 C:\\a 改为 C:\\b", "Der Arbeitsordner wurde von C:\\a zu C:\\b geändert"],
  [
    "This is a copy. The files of its folder /a are not here; the working folder is now /b",
    "Der Arbeitsordner ist jetzt /b",
  ],
  [
    "The messages before this one were made on the machine 'bay', in /a. Files changed there are not in the folder used now: /b.",
    "Die Nachrichten darüber entstanden auf bay, in /a. Die dort geänderten Dateien liegen nicht in /b.",
  ],
  [
    "Files changed there are not in the folder used now",
    "Files changed there are not in the folder used now",
  ],
])("a change of the working folder is said in the language of the page: %s", (content, said) => {
  const t = (key, values) => words.de[key].replace(/\{(\w+)\}/g, (_, name) => values[name])
  expect(systemText({ content, moved: folderMoved(content) }, t)).toBe(said)
})
