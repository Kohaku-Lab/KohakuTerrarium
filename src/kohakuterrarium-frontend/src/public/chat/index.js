/** The parts of the chat that the other pages of the app draw. */
export { default as MarkdownRenderer } from "../../features/markdown/MarkdownRenderer.vue"
export { default as ChatComposer } from "../../features/chat/composer/ChatComposer.vue"
export { isSendKey as shouldSendOnEnter } from "../../platform/keyboard/send/useSendKey.js"
export {
  buildEditedMessageParts,
  buildMessageParts,
  contentToEditableDraft,
  detectAttachmentKind,
  genericFileToPart,
  imageFileToPart,
  validateAttachment,
  validateAttachments,
} from "../../features/chat/composer/chatAttachments.js"
export { handleSlashKeydown } from "../../features/chat/composer/slash/slashKeyboard.js"
export { default as ChatTranscriptSection } from "../../features/chat/message/row/ChatTranscriptSection.js"
export { default as ConversationMessage } from "../../features/chat/message/row/ConversationMessage.js"
export { default as MessageRow } from "../../features/chat/message/row/MessageRow.vue"
// One message or event that waits for its turn.
export { default as WaitingEventRow } from "../../features/chat/message/row/WaitingEventRow.vue"
export { provideMessageActions } from "../../features/chat/message/messageActions.js"
export {
  DEFAULT_TOOL_BATCH_THRESHOLD,
  computeRenderGroups,
  summarizeBatch,
} from "../../features/chat/tools/chatToolGrouping.js"
export { default as ModelSwitcher } from "../../features/models/switcher/ModelSwitcherShared.vue"
export { MODEL_SWITCHER_CONTEXT } from "../../features/models/switcher/modelSwitcherContext.js"
export { createModelInventory } from "../../features/models/inventory/modelInventory.js"
