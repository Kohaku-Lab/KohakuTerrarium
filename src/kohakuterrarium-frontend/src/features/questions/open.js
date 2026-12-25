/** Which messages are questions that still wait, and which of them hold their creature up. */

import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { goesOn } from "@/features/questions/model"

const PROMPTS = new Set(["confirm", "ask_text", "selection", "card"])

/** Whether `message` is a question that still waits for its answer. */
export function isOpenPrompt(message) {
  return !!message && PROMPTS.has(message.uiEventType) && isOpenQuestion(message)
}

/** Whether the turn stands still until `message` is answered; a card only offers something, and some questions are left open. */
export const holdsTurn = (message) =>
  isOpenPrompt(message) && message.uiEventType !== "card" && !goesOn(message)
