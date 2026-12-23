/**
 * The arguments of a command as one line of text and back. They stand apart by
 * spaces; one in double quotes may hold spaces, and a quote written twice in it
 * is a quote. Any other quote or backslash is an ordinary character.
 */

export function argsText(args) {
  return (args || []).map((arg) => (/^$|^"|\s/.test(arg) ? quoted(arg) : arg)).join(" ")
}

export function argsOf(text) {
  const found = (text || "").match(/"(?:[^"]|"")*"(?=\s|$)|\S+/g) || []
  return found.map((arg) =>
    /^".*"$/s.test(arg) && arg.length > 1 ? arg.slice(1, -1).replaceAll('""', '"') : arg,
  )
}

const quoted = (arg) => `"${arg.replaceAll('"', '""')}"`
