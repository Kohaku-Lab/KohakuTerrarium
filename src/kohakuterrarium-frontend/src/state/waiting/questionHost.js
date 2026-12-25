import { inject, provide } from "vue"

const KEY = Symbol("kt-question-host")

/**
 * What a question can do where it is drawn: `open(id, shownKey)` shows all of the version `id`
 * at the thing with that key, `openPearl(item)` shows a pearl of it. `reading` says that the
 * conversation is only read there, so nothing can be answered.
 */
export const provideQuestionHost = (host) => provide(KEY, host)

export const useQuestionHost = () => inject(KEY, null)
