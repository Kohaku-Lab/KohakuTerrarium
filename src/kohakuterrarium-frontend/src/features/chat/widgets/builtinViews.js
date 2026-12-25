/** Provides the components of the built-in widget renderers; imported by what draws widgets. */

import AppFrame from "@/features/pageFrame/AppFrame.vue"
import { provideBuiltinViews } from "./builtin.js"
import UiTree from "./ktui/elements/UiTree.vue"
import AskTextRenderer from "./legacy/AskTextRenderer.vue"
import CardRenderer from "./legacy/CardRenderer.vue"
import ConfirmRenderer from "./legacy/ConfirmRenderer.vue"
import NotificationRenderer from "./legacy/NotificationRenderer.vue"
import ProgressRenderer from "./legacy/ProgressRenderer.vue"
import QuestionCard from "@/features/questions/QuestionCard.vue"
import SelectionRenderer from "./legacy/SelectionRenderer.vue"

provideBuiltinViews({
  "kt.app": AppFrame,
  "kt.ui": UiTree,
  "kt.card": CardRenderer,
  "kt.ask_text": AskTextRenderer,
  "kt.confirm": ConfirmRenderer,
  "kt.selection": SelectionRenderer,
  "kt.question": QuestionCard,
  "kt.progress": ProgressRenderer,
  "kt.notification": NotificationRenderer,
})
