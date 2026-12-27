/** The folders creatures write in, as the Files app of the phone shows them (`Folders.java`); only where KT runs in its app on this phone. */

import { ElMessage } from "element-plus"

import { onThisPhone } from "@/platform/device/phoneApp"
import { hand } from "@/platform/device/phoneHands"

/** Whether this KT shows its folders there; an app of before does not. */
export const phoneShowsFiles = () => onThisPhone() && hand("can").files === true

/** Whether the file or folder at `path` of this phone can be opened there. */
export const isInPhoneFiles = (path) =>
  Boolean(path) && onThisPhone() && hand("filesHave", { path }).ok === true

/** Open the folder at `path`, or the one a file lies in; without one, all of them. Says where they are when no app opens it. */
export function openPhoneFiles(t, path = "") {
  if (hand("filesShow", { path }).ok === true) return
  ElMessage({ message: t("phoneFiles.notOpened"), duration: 12000, showClose: true })
}
