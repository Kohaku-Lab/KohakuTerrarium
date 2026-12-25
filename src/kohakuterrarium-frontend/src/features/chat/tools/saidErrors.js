/**
 * The sentences KT itself writes when a tool call fails, so that a page can say them in
 * its language. What a program or a service says stays as it is.
 */

/**
 * `[key, sentence, values?]`: `sentence` begins the error as the tools write it, `{…}` stands
 * for what differs. The first that fits is taken; its text is `chat.said.<key>`.
 */
export const SENTENCES = [
  ["timedOut", "{what} timed out after {time}"],
  ["failed", "The call failed."],
  ["toolGone", "'{name}' is not available to this agent now"],
  ["toolGone", "You have no tool '{name}'."],
  ["toolOff", "The user turned '{name}' off."],
  ["budget", "Budget exhausted: the limit of "],
  ["repeated", "This exact call to {name} failed {count} times in a row"],
  ["sandbox.{axis}", "SandboxViolation[{axis}]: "],
  ["sandbox.start", "SandboxError[spawn]: "],

  ["pathMissing", "File not found: {path}"],
  ["pathMissing", "Path not found: {path}"],
  ["pathMissing", "The folder to run in is not there: {path}"],
  ["notFile", "Not a file: {path}"],
  ["notFolder", "Not a directory: {path}"],
  ["computer.no_space", "The disk is full, so {path} could not be written."],
  ["computer.denied", "This computer does not let KT use {path}. It may be "],
  ["computer.held", "Another program is using {path}, such as "],
  ["computer.read_only", "{path} is on a disk that can only be read."],
  ["computer.no_drive", "{path} cannot be reached, because {drive} is not there."],
  ["computer.broken", "The disk of {path} gave an error."],
  ["computer.gone", "{path} is not there. It was moved or deleted"],
  ["computer.in_cloud", "{path} is only in the cloud and could not be fetched."],
  ["computer.too_long", "The name of {path} is too long for this disk."],
  ["computer.bad_name", "Windows does not take the name of {path}. Leave out "],
  ["refused", "Permission denied"],
  ["outside", "Access denied: '{path}' is outside "],
  ["notText", "Binary file: {path}"],
  ["notRead", "Cannot write to '{path}': file has not been read yet."],
  ["changedSince", "Cannot write to '{path}': file was modified since last read."],
  ["textMissing", "{what} is not in the file"],
  ["textTwice", "old is in the file {count} times"],
  ["diffUnfit", "The diff does not fit"],
  ["diffUnfit", "Invalid diff format"],
  ["editsNone", "Nothing was changed.\n"],
  ["editsNone", "notebook_edit failed in strict mode"],
  ["editsSome", "Not all edits were made."],
  ["editsSome", "notebook_edit completed with {count} failed edit"],
  ["notNotebook", "File must be a Jupyter notebook"],
  ["badPattern", "Invalid regex: "],

  ["pictureLarge", "Image too large ({size}). Max: {most}."],
  ["badPicture", "Unsupported image format"],
  ["badPicture", "File {path} is not a valid image"],
  ["badPicture", "Image decoded as "],
  ["badPicture", "Failed to read image: "],
  ["pdfPages", "The PDF has only {count} pages."],
  ["pdfLong", "This PDF has {count} pages, a lot to read at once."],
  ["pdfNever", "PDF reading requires "],
  ["pdfNever", "PDF reading does not work here."],
  ["badPdf", "Failed to open PDF: "],

  ["noShell", "Unknown shell type: {name}. "],
  ["noShell", "Shell '{name}' ("],
  ["noShell", "Shell not found: {name}"],
  ["noHelp", "No documentation found for '{name}'."],
  ["noTask", "Task not found: {name}"],
  ["noTrigger", "Trigger not found: {name}"],
  ["noQuestion", "There is no question '{name}'"],
  ["searchFailed", "Search failed: "],

  ["mcpOff", "MCP server '{name}' is not connected"],
  ["mcpNoServer", "MCP server not found: {name}"],
  ["mcpNoServer", "Server not found: {name}"],
  ["mcpNoTool", "Tool '{tool}' not found on server '{name}'"],
  ["mcpNever", "MCP SDK not installed."],
  ["mcpUnreached", "Failed to connect to {name}: "],
  ["mcpFailed", "MCP call failed: "],

  ["notInTeam", "`{name}` is not in your team"],
  ["onlyYou", "`{name}` is privileged; only the user can "],
  ["notRunning", "target '{name}' is not running"],
  ["teamFull", "The group has {count} of {most} creatures"],
  ["teamFull", "You have {count} of {most} creatures below you"],
  ["noTeam", "You may not have creatures below you."],
  ["noChannel", "channel '{name}' does not exist in your graph"],
  ["noChannel", "channel '{name}' not in your graph"],
  ["noChannel", "Channel '{name}' does not exist."],
  ["channelThere", "channel '{name}' already exists in your graph"],
  ["channelClosed", "Channel `{name}` is closed."],
  ["channelNotSender", "you are not wired as sender on '{name}'"],
  ["channelNotSender", "You are not wired as sender on channel '{name}'"],
  ["hostAway", "The host does not answer now"],

  ["missing", "No {name} provided"],
  ["missing", "missing required argument: {name}"],
  ["missing", "Missing required arg(s) for {tool}: {names}"],
  ["missing", "Missing '{name}' argument"],
  ["missing", "Missing edit content.", { name: "diff / old + new" }],
  ["missing", "'{name}' and '{other}' are required"],
  ["missing", "'{name}' and integer '{other}' are required"],
  ["missing", "'{name}' and string '{other}' are required"],
  ["missing", "{name} and {other} are required"],
  ["missing", "`{name}` is required"],
  ["missing", "'{name}' is required"],
  ["missing", "{name} is required"],
  ["missing", "{name} is empty."],
  ["wrong", "field '{name}' must "],
  ["missing", "Nothing was changed: `{name}` is missing"],
  ["missing", "Nothing was written: `{name}` is missing"],
  ["missing", "Nothing was set: `{name}` is missing"],
  ["wrong", "'{name}' must be "],
  ["wrong", "{name} must be "],
  ["wrong", "Unknown action", { name: "action" }],
  ["wrong", "unknown action", { name: "action" }],
  ["wrong", "Invalid JSON in 'args'", { name: "args" }],
]

/** The same for the tools of Drives, whose words another tool may use for something else. */
export const OF_DRIVES = [
  ["driveDenied", "permission denied: "],
  ["driveChanged", "conflict: "],
  ["driveMissing", "not found: {what}; drive_status "],
]

/** Values that are one word; any other may be a path or a name with spaces. */
const WORDS = { name: "[\\w.-]+", other: "[\\w.-]+", count: "\\d+", most: "[\\d.,\\w]+" }
/** Keys whose name is that of an argument, not of a thing. */
const OF_ARGUMENTS = new Set(["missing", "wrong"])
/** Where a value at the end of a sentence ends: before the next sentence, note or line. */
const END = "(?=\\. (?:[A-Z`]|$)|; | \\((?:working|Python|line) |\\.?\\s*(?:\\n|$))"

const literal = (text) => text.replace(/[.*+?^$()|[\]\\]/g, "\\$&")

/** The expression for a sentence; `slot(name, atEnd)` gives that for what differs. */
export function expressionOf(sentence, slot) {
  const pieces = sentence.split(/\{(\w+)\}/)
  return pieces
    .map((piece, at) =>
      at % 2 ? slot(piece, at === pieces.length - 2 && !pieces.at(-1)) : literal(piece),
    )
    .join("")
}

const compiled = ([key, sentence, values]) => {
  const word = (name) => (OF_ARGUMENTS.has(key) || name !== "name" ? WORDS[name] : null)
  const slot = (name, atEnd) =>
    `(?<${name}>${word(name) || ".+?"})${atEnd && !word(name) ? END : ""}`
  return { key, values, pattern: new RegExp(`^${expressionOf(sentence, slot)}`) }
}
const PATTERNS = SENTENCES.map(compiled)
const DRIVES = OF_DRIVES.map(compiled)

/**
 * What the error `result` of the tool `name` says when KT wrote it: `{key, values}` of a text, or null
 * for words of somebody else.
 */
export function saidError(result, name = "") {
  if (typeof result !== "string") return null
  const said = result.trim().replace(/^(?:ERROR|Error): /, "")
  for (const { key, values, pattern } of name.startsWith("drive_")
    ? DRIVES.concat(PATTERNS)
    : PATTERNS) {
    const found = pattern.exec(said)
    if (!found) continue
    const { axis, other, names, ...rest } = { ...found.groups, ...values }
    if (names) rest.name = names
    if (other) rest.name = `${rest.name}, ${other}`
    return { key: `chat.said.${key.replace("{axis}", axis)}`, values: rest }
  }
  return null
}
