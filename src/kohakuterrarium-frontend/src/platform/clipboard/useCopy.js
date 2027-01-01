import { ElMessage } from "element-plus"
import { onScopeDispose, ref } from "vue"

import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"

const SHOWN_MS = 2000

/**
 * What a copy button needs: `copy(text)`, and in `copied` the text it copied for as long
 * as the button shows it. A refusal is told to the user. `write` replaces the clipboard.
 */
export function useCopy({ write = copyText } = {}) {
  const { t } = useI18n()
  const copied = ref("")
  let timer = 0

  /** Copy `text`, or what a promise of it gives; resolves to whether it is in the clipboard. */
  async function copy(text) {
    const later = typeof text?.then === "function"
    let value = later ? text : String(text ?? "")
    clearTimeout(timer)
    copied.value = ""
    try {
      await write(value)
      value = await value
    } catch {
      ElMessage.error(t("chat.copyFailed"))
      return false
    }
    copied.value = value
    timer = setTimeout(() => (copied.value = ""), SHOWN_MS)
    return true
  }

  onScopeDispose(() => clearTimeout(timer))
  return { copied, copy }
}
