/** What was pressed on a question, as the answer of the user says it. Pure functions. */

// What the creature is told of its calls stands behind the yes, up to the end of the line.
const PRESSED =
  /^(?:(yes)(?:(?:\. (?:The calls|Now run the commands|Now make each call) you listed|, with what is said below\. )[^\n]*)?|(no), or not now|picked "([^\n]*)")(?=\n|$)/

/** `{word, rest}` of an answer: a yes, a no or the picked option in the words of `t`, and what was typed. */
export function pressedIn(said, t) {
  const [pressed, yes, no, picked] = PRESSED.exec(said) || [""]
  const word = (yes && t("question.saidYes")) || (no && t("question.saidNo")) || picked
  return { word, rest: said.slice(pressed.length).trim() }
}

/** `said`, as a list of sessions quotes the user, with a pressed yes or no in the words of `t`. */
export function quotedAnswer(said, t) {
  const { word, rest } = pressedIn(said, t)
  return word ? [word, rest].filter(Boolean).join(" · ") : said
}
