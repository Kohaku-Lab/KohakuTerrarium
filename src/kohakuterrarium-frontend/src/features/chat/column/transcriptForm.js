/**
 * Another form for the rows of a conversation, from the page around it.
 *
 * `make(view)` is called once by the column. `view` has `messages` (a ref), `working()`,
 * `whole()`, whether its beginning is loaded, and `show(id)`, which opens the
 * conversation at a message, `follows()`, whether the reader is at its end and writes nothing there, `beside()`, whether something is open beside it, and `focus()`, which
 * puts the cursor into the message box, `say(text)`, which sends it for the user, and
 * `uiOf(message)`, where the choices in its words are kept. It gives `draw(parts, message)`, the row for the drawn `parts` of a message, and
 * `End`, a component that follows the newest one. Without a form a conversation looks as
 * everywhere else.
 */

import { inject, provide } from "vue"

const FORM = "ktTranscriptForm"

export const provideTranscriptForm = (make) => provide(FORM, make)

export const useTranscriptForm = (view) => inject(FORM, null)?.(view) ?? null
