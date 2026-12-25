/** Everything formulas need, in one file that is loaded with the first of them. */

import "katex/dist/katex.min.css"
import plugin from "@vscode/markdown-it-katex"
// The same file the plugin uses, so one copy is loaded.
import katex from "katex/dist/katex.js"

export const mathPlugin = typeof plugin === "function" ? plugin : plugin.default
export { katex }
