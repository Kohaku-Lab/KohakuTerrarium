import { ElMessageBox } from "element-plus"

/** Ask for another name than `now`, `message` saying of what; null when it stays. */
export async function askName(t, now, message) {
  const buttons = { confirmButtonText: t("common.save"), cancelButtonText: t("common.cancel") }
  const title = t("lab.history.rename").replace(/…$/, "")
  const asked = ElMessageBox.prompt(message, title, { ...buttons, inputValue: now })
  const name = (await asked.catch(() => null))?.value?.trim()
  return name && name !== now ? name : null
}
