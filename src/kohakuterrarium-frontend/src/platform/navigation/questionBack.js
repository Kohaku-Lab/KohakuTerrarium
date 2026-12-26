/**
 * Lets Back close Element Plus's message boxes. The build imports this into every file that
 * uses them (`scripts/vite-element-parts.mjs`), so it is there before the first question.
 */

import { ElMessageBox } from "element-plus"

import { closeQuestionsOnBack } from "@/platform/navigation/windowBack"

closeQuestionsOnBack(ElMessageBox)
