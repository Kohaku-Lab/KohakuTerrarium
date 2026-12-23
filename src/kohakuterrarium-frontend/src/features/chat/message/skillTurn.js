/**
 * A user turn that a typed skill made: the server puts the skill's instructions
 * in place of the line (`skills/user_slash.py`). Reads the line back.
 */

const HEADER = /^Please follow the "([^"\n]+)" skill:\n\n/
const ARGUMENTS = "\n\nArguments the user provided: "

/** `{ line, instructions }` of a skill turn, or null for any other text. */
export function readSkillTurn(text) {
  const header = typeof text === "string" ? HEADER.exec(text) : null
  if (!header) return null
  const rest = text.slice(header[0].length)
  const at = rest.lastIndexOf(ARGUMENTS)
  const args = at < 0 ? "" : ` ${rest.slice(at + ARGUMENTS.length)}`
  return { line: `/${header[1]}${args}`, instructions: at < 0 ? rest : rest.slice(0, at) }
}
