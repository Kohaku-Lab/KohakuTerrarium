/** The extension host supplies the browser recognizers when it starts. */
import { shallowReactive } from "vue"

export const browserRecognizers = shallowReactive({
  list: () => [],
  load: async () => null,
})
