import { computed } from "vue"
import { ElMessage } from "element-plus"

import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/** Whether a row tells something newer than a limit; a turn that the limit let do nothing leaves an answer without a word. */
function isNews(row) {
  if (row.role === "assistant")
    return Boolean(row.content || row.parts?.length || row.tool_calls?.length)
  return row.role === "user" || row.role === "error"
}

/** Which ended turn of a conversation can go on beyond its limit (its row's id), and what has it go on. */
export function useMoreAllowed({ messages, processing, sessionId, creature }) {
  const last = computed(() => {
    if (processing.value || !creature.value) return null
    const row = messages.value?.findLast(isNews)
    return row?.stopParts?.more ? row.id : null
  })
  async function goOn() {
    try {
      await terrariumAPI.goOn(sessionId(), creature.value.creature_id, { more: true })
    } catch (err) {
      ElMessage.error(apiErrorDetail(err))
    }
  }
  return { last, goOn }
}
