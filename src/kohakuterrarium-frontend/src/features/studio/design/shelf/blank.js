/** The first text of a part one writes oneself, as files of the creature. */

import { skillFile } from "@/features/studio/design/kinds"
import { writeSkill } from "@/features/studio/design/creature/skillText"

const said = (text) => JSON.stringify(text)
const doc = (text) => text.replace(/\\/g, "\\\\").replace(/"/g, "'")

/** A name as code has it: `rain_tomorrow`, `RainTomorrow`. */
export const codeName = (name) =>
  name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .replace(/^(\d)/, "_$1")
const className = (name) =>
  name
    .split("_")
    .filter(Boolean)
    .map((one) => one[0].toUpperCase() + one.slice(1))
    .join("")
    .replace(/^(\d)/, "_$1")

const tool = (name, about) => `"""${doc(about)}"""

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class ${className(name)}(BaseTool):
    """${doc(about)}"""

    @property
    def tool_name(self) -> str:
        return ${said(name)}

    @property
    def description(self) -> str:
        return ${said(about)}

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": ""},
            },
            "required": ["text"],
        }

    async def _execute(self, args: dict, **kwargs) -> ToolResult:
        return ToolResult(output=args["text"])
`

const plugin = (name, about) => `"""${doc(about)}"""

from kohakuterrarium.modules.plugin.base import BasePlugin


class ${className(name)}(BasePlugin):
    """${doc(about)}"""

    name = ${said(name)}
    description = ${said(about)}

    def __init__(self, options: dict | None = None, **kwargs):
        super().__init__()
        self.options = {**(options or {}), **kwargs}

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        return None
`

const subagent = (name, about) => `"""${doc(about)}"""

from kohakuterrarium.modules.subagent.config import SubAgentConfig

${name.toUpperCase()} = SubAgentConfig(
    name=${said(name)},
    description=${said(about)},
    tools=["read", "glob", "grep"],
    system_prompt=${said(about)},
)
`

const WRITES = {
  tools: (name, about) => ({ text: tool(name, about), entry: { class: className(name) } }),
  plugins: (name, about) => ({ text: plugin(name, about), entry: { class: className(name) } }),
  subagents: (name, about) => ({
    text: subagent(name, about),
    entry: { config: name.toUpperCase() },
  }),
}

/** `{ file, text, entry }` of a new part; a skill has no entry. */
export function blankPart(kind, name, about) {
  if (kind === "skills")
    return { file: skillFile(name), text: writeSkill("", { name, description: about, body: "" }) }
  const { text, entry } = WRITES[kind](name, about)
  const file = `${kind}/${name}.py`
  return { file, text, entry: { type: "custom", module: `./${file}`, ...entry } }
}
