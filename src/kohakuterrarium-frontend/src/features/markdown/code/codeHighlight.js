/**
 * Code highlighting shared by the Markdown renderer and the file view.
 *
 * The common languages load with the first code that has a language, the others
 * together the first time one of them is asked for; whoever read `codeLanguages`
 * renders again when they are there.
 */

import { shallowRef } from "vue"

/** Names and aliases of the languages that load on demand. */
export const ON_DEMAND = new Set(
  `
  1c abnf accesslog actionscript ada ado adoc ahk angelscript apache apacheconf
  applescript arcade arduino arm armasm as asc asciidoc aspectj autohotkey autoit avrasm
  awk axapta basic bat bf bind bnf brainfuck cal capnp capnproto ceylon clean clj
  clojure clojure-repl cls cmake cmake.in cmd coffee coffeescript coq cos cr craftcms
  crm crmsh crystal cson csp d dart dcl delphi dfm django dns do docker dockerfile dos
  dpr dsconfig dst dts dust ebnf edn elixir elm erb erl erlang erlang-repl ex excel exs
  f# f90 f95 feature fix flix fortran fs fsharp gams gauss gcode gherkin glsl gml gms
  golo gradle graph groovy gss haml handlebars haskell haxe hbs hs hsp html.handlebars
  html.hbs htmlbars http https hx hy hylang i7 iced icl inform7 ino instances irpf90
  isbl jboss-cli jinja jldoctest julia julia-repl k kdb lasso lassoscript latex ldif
  leaf lisp livecodeserver livescript llvm ls lsl m mathematica matlab maxima mel
  mercury mikrotik mips mipsasm mizar ml mma mojolicious monkey moo moon moonscript n1ql
  nc nestedtext nginx nginxconf nim nix nixos node-repl nsis nt ocaml openscad osascript
  oxygene p21 parser3 pas pascal pb pbi pcmk pde pf pf.conf pgsql pony postgres
  postgresql powershell pp processing profile prolog properties proto protobuf ps ps1
  puppet purebasic pwsh q qml qt re reasonml rib roboconf routeros rsl ruleslanguage sas
  scad scala scheme sci scilab scm smali smalltalk sml sqf st stan stanfuncs stata step
  step21 stp styl stylus subunit sv svh taggerscript tao tap tcl tex thrift tk tp twig v
  vala vbs vbscript vbscript-html verilog vhdl vim wildfly-cli wl wren x++ x86asm xl xls
  xlsx xpath xq xqm xquery zep zephir zone
  `
    .trim()
    .split(/\s+/),
)

/** Counts the loads of languages. */
export const codeLanguages = shallowRef(0)

let hljs = null
let loadingCommon = null
let loading = null

export function loadCommon() {
  loadingCommon ??= import("highlight.js/lib/common").then(
    (common) => {
      hljs ??= common.default
      codeLanguages.value++
    },
    () => (loadingCommon = null),
  )
  return loadingCommon
}

function loadOthers() {
  loading ??= import("highlight.js").then(
    (all) => {
      hljs = all.default
      codeLanguages.value++
    },
    () => (loading = null),
  )
}

/**
 * `code` as highlighted HTML, or null while the language is unknown or not loaded.
 * @param {string} code
 * @param {string} language  name or alias
 * @param {{ignoreIllegals?: boolean}} [opts]
 */
export function highlightCode(code, language, { ignoreIllegals = false } = {}) {
  if (!language) return null
  if (!hljs) {
    void loadCommon()
    return null
  }
  if (!hljs.getLanguage(language)) {
    if (ON_DEMAND.has(language.toLowerCase())) loadOthers()
    return null
  }
  return hljs.highlight(code, { language, ignoreIllegals }).value
}
