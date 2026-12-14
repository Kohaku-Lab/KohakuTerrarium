// Shared message-action strings for the one production message row
// (``MessageRow.vue``) that both hosts render. Merged into each locale by
// ``./index.js`` so a copy failure is surfaced in the reader's language rather
// than as an English-only toast, and the English table remains the fallback.
//
// ``CONFLICT_CODE_TEXT`` maps the PR2 "clear the way" 409 detail codes to
// user-facing lines; ``conflictCodeText`` resolves one for a locale and
// returns null for unknown codes (callers then use ``apiErrorDetail``).
export const CONFLICT_CODE_TEXT = {
  en: {
    "chat.conflict.turn_active": "A reply is still streaming in this conversation.",
    "chat.conflict.input_queued": "Queued input is waiting ahead of this edit.",
    "chat.conflict.compaction_running": "A compaction is currently running.",
    "chat.conflict.jobs_running": "Background jobs are still running for this conversation.",
    "chat.conflict.interrupt_settling": "The current reply is still stopping.",
    "chat.conflict.turn_finishing": "The current turn is finishing up.",
    "chat.conflict.paused": "This conversation is paused.",
    "chat.conflict.not_running": "This conversation is not running.",
  },
  "zh-CN": {
    "chat.conflict.turn_active": "此对话仍在生成回复。",
    "chat.conflict.input_queued": "有排队的输入在这条编辑之前。",
    "chat.conflict.compaction_running": "当前正在进行上下文压缩。",
    "chat.conflict.jobs_running": "此对话仍有后台任务在运行。",
    "chat.conflict.interrupt_settling": "当前回复仍在停止中。",
    "chat.conflict.turn_finishing": "当前回合即将结束。",
    "chat.conflict.paused": "此对话已暂停。",
    "chat.conflict.not_running": "此对话未在运行。",
  },
  "zh-TW": {
    "chat.conflict.turn_active": "此對話仍在生成回覆。",
    "chat.conflict.input_queued": "有排隊的輸入在這次編輯之前。",
    "chat.conflict.compaction_running": "目前正在進行上下文壓縮。",
    "chat.conflict.jobs_running": "此對話仍有背景工作正在執行。",
    "chat.conflict.interrupt_settling": "目前的回覆仍在停止中。",
    "chat.conflict.turn_finishing": "目前的回合即將結束。",
    "chat.conflict.paused": "此對話已暫停。",
    "chat.conflict.not_running": "此對話未在執行。",
  },
}

export function conflictCodeText(locale, code) {
  if (!code) return null
  const table = CONFLICT_CODE_TEXT[locale] || CONFLICT_CODE_TEXT.en
  return table[`chat.conflict.${code}`] ?? CONFLICT_CODE_TEXT.en[`chat.conflict.${code}`] ?? null
}

export default {
  en: {
    "chat.editUnsupportedParts":
      "This message contains unsupported content blocks and cannot be edited. The original history is unchanged.",
    "chat.copyFailed": "Copy failed — the clipboard is not available.",
    "chat.copied": "Copied to clipboard",
    "chat.replaceAttachment": ({ name }) => `Replace ${name}`,
    "chat.removeAttachment": ({ name }) => `Remove ${name}`,
    "chat.editMergedTextDisabled":
      "This message has multiple interleaved text blocks. Merged text editing is disabled; you can still change attachments or save unchanged.",
    "chat.phase.stopping": "Stopping the current reply…",
  },
  "zh-CN": {
    "chat.editUnsupportedParts": "此消息含有尚不支持的内容块，无法编辑。原始历史保持不变。",
    "chat.copyFailed": "复制失败 — 剪贴板不可用。",
    "chat.copied": "已复制到剪贴板",
    "chat.replaceAttachment": ({ name }) => `替换 ${name}`,
    "chat.removeAttachment": ({ name }) => `移除 ${name}`,
    "chat.editMergedTextDisabled":
      "此消息含有多段交错文本。已禁用合并文本编辑；仍可修改附件或原样保存。",
    "chat.phase.stopping": "正在停止当前回复…",
  },
  "zh-TW": {
    "chat.editUnsupportedParts": "此訊息含有尚未支援的內容區塊，無法編輯。原始歷史保持不變。",
    "chat.copyFailed": "複製失敗 — 剪貼簿無法使用。",
    "chat.copied": "已複製到剪貼簿",
    "chat.replaceAttachment": ({ name }) => `取代 ${name}`,
    "chat.removeAttachment": ({ name }) => `移除 ${name}`,
    "chat.editMergedTextDisabled":
      "此訊息含有多段交錯文字。已停用合併文字編輯；仍可修改附件或原樣儲存。",
    "chat.phase.stopping": "正在停止目前的回覆…",
  },
}
