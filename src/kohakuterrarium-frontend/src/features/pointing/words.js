/**
 * What stands on the controls, in the language of this page, for the managers that tell the
 * user what to press. A control that can be seen is read; the others are known by the keys
 * of their texts. It is loaded with the first question for them.
 */

import { controlsInView } from "@/features/pointing/pointing"
import { translate } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"
import "@/platform/i18n/gemsTexts"
import "@/platform/i18n/settingsTexts"
import "@/platform/i18n/studioTexts"

const LONGEST = 80

/**
 * Control → the key of its text; a list where the text depends on something, which only the
 * page knows once it shows the control. An empty list: the server or the user named it.
 */
export const WORDS = {
  "setting:": [],
  "session.new": "lab.new.title",
  "session.model": [],
  "session.screen": [],
  "session.folder": "touch.session.actions",
  "session.inside": "touch.session.inside",
  "session.graph": [],
  "session.canvas": [],
  "session.add-creature": ["touch.session.add", "touch.graph.add"],
  "session.add-channel": ["touch.session.add"],
  "session.create": [],
  "channel.open:": [],
  "session.say": [],
  "history.search": "history.search",
  "history.filter": "history.filter",
  "history.hidden": ["marks.show", "marks.stopShowing"],
  "history.deleted": ["recentlyDeleted.title"],
  "history.choose": "history.choose",
  "history.more:": "common.more",
  "history.give": "give.action",
  "history.delete": "common.delete",
  "pearls.search": "pearl.list.search",
  "pearl.open:": [],
  "canvas.session": ["pearl.openSession"],
  "canvas.point": ["pearl.point.title", "pearl.point.short"],
  "canvas.page": [],
  "canvas.entry": [],
  "canvas.versions": ["pearl.version", "pearl.versions"],
  "creature.new": "studioApp.nav.new",
  "agent.connect:": ["programs.creature", "programs.session", "programs.manage"],
  "agent.invite": ["guests.create", "guests.again"],
  "program.pick:": [],
  "program.sign-in": "programs.signIn",
  "program.use": ["programs.use"],
  "program.add": ["programs.add", "programs.begin"],
  "studio.sentence": "raise.start.title",
  "studio.begin": "raise.start.begin",
  "studio.wakes": "design.wakes.add",
  "studio.who": "raise.part.who",
  "studio.made": "design.made.title",
  "studio.add:": [
    "design.tools.add",
    "design.subagents.add",
    "design.skills.add",
    "design.plugins.add",
  ],
  "studio.put:": [],
  "studio.more": "more.title",
  "studio.keeper": "raise.talk.keeper.name",
  "studio.say": [],
  "studio.try": "raise.side.try",
  "studio.try-say": [],
  "studio.back": "raise.change.back",
  "studio.run": ["studioApp.run.label", "studioApp.run.short"],
  "studio.past": "design.past.title",
  "studio.design": "design.tab",
  "graph.add": "graph.toolbar.add",
  "graph.add-creature": "graph.action.addCreature",
  "graph.create": "graph.action.create",
  "graph.port:": [],
  "graph.node:": [],
  "graph.pick:": [],
  "graph.links": "touch.graph.linksOf",
  "graph.gets:": "touch.graph.gets",
  "setup.way:": [],
  "setup.use:": [],
  "setup.value:": ["setup.value.address", "setup.value.key"],
  "setup.api": [],
  "setup.send": "setup.value.send",
  "setup.key-page:": [],
  "setup.install": "connect.install.open",
  "setup.command": "setup.copy",
  "setup.search": "setup.search",
  "setup.elsewhere": [],
  "setup.keep": ["kept.install", "kept.goOn"],
  "setup.keep.sign-in": "kept.signIn",
  "setup.installed": "setup.goOn",
  "setup.sign-in": "setup.signIn.open",
  "setup.models": [],
  "setup.problem": [],
  "setup.done": [],
  "lessons.begin": "setup.startTutorial",
  "subscription.sign-in:": ["settings.oauth.login", "settings.oauth.relogin"],
  "key.edit:": ["settings.keys.setKey", "settings.providers.changeKey"],
  "key.field:": "settings.keys.enterKey",
  "key.save:": "common.save",
  "provider.add": "settings.providers.addCustom",
  "provider.name": "settings.backends.name",
  "provider.kind": "settings.backends.backendType",
  "provider.address": "settings.backends.baseUrl",
  "provider.save": "common.save",
  "provider.key": ["settings.keys.setKey"],
  "provider.key-field": "settings.keys.enterKey",
  "provider.key-save": "common.save",
  "model.new": "settings.models.add",
  "model.blank": "settings.models.byHand",
  "model.from": "settings.models.field.provider",
  "model.found": "settings.models.add",
  "model.name": "settings.models.field.name",
  "model.id": "settings.models.field.model",
  "model.provider": "settings.models.field.provider",
  "model.save": ["settings.models.create", "common.save"],
  "model.search": "settings.models.search",
  "model.pick:": [],
  "model.default": "settings.models.setAsDefault",
  "mcp.paste": "settings.mcp.paste",
  "mcp.addPasted": "settings.mcp.addPasted",
  "mcp.name": "settings.mcp.name",
  "mcp.transport": "settings.mcp.transport",
  "mcp.command": "settings.mcp.command",
  "mcp.args": "settings.mcp.args",
  "mcp.url": "settings.mcp.url",
  "mcp.add": "settings.mcp.addServerButton",
  "place.choose": ["appPlace.change", "appPlace.here", "appPlace.at"],
  "place.add": ["appPlace.computer", "appPlace.another"],
  "place.scan": "appPlace.scan.start",
  "place.type": "appPlace.direct",
  "way.open:": "remote.open",
  "way.download:": "remote.download",
  "way.set-up:": "remote.setup.start",
  "way.name": ["remote.setup.name.label", "remote.setup.key.name", "remote.setup.tunnel.id"],
  "way.key": "remote.setup.key.label",
  "way.send": [
    "remote.setup.login.do",
    "remote.setup.name.do",
    "remote.setup.key.do",
    "remote.setup.tunnel.do",
  ],
  "way.close:": "remote.close",
  "pair.show": "remote.pair.show",
  "pair.code": "remote.pair.qr",
  "device.remove:": "common.remove",
  "agents.part": "remote.part.agents",
  "agents.folder:": [],
  "agents.folder-other": "remote.agents.folders.other",
  "agents.way:": [],
  "agents.set-up-again:": "remote.agents.setupAgain",
  "way.program": "remote.setup.tunnel.program",
  "agents.open": "remote.open",
  "agents.close:": "remote.close",
  "agents.add": "remote.agents.add.do",
  "agents.more:": "remote.agents.more",
  "agents.screen:": "remote.agents.screen",
  "agents.manage:": "remote.agents.manage",
  "agents.remove:": "common.remove",
  "ssh.login": "bySsh.login",
  "ssh.add": "bySsh.add",
  "ssh.more": "joining.more",
  "ssh.folder": "bySsh.folder",
  "ssh.account": "joining.add.for",
  "ssh.again:": "bySsh.again",
  "ssh.remove:": "common.remove",
  "ssh.remove-all": "bySsh.remove.all",
  "ssh.remove-only": "bySsh.remove.only",
  "ssh.remove-anyway": "bySsh.remove.anyway",
  "machine.switch": "joining.title",
  "machine.place:": ["joining.place.home", "joining.place.here"],
  "machine.add": "joining.add.copy",
  "machine.account": "joining.add.for",
  "machine.name": "joining.add.more",
  "machine.command": "cluster.wizard.command",
  "afar.open:": "remote.open",
  "afar.close:": "remote.close",
  "afar.code": "afar.pair.show",
  "afar.account": "joining.add.for",
  "afar.login": "cluster.login.choose",
  "afar.new-code": "joining.code.renew",
  "afar.remove:": "common.remove",
  "joined.start": "joined.join.start",
  "joined.typed": "afar.address",
  "joined.ask": "joined.join.do",
  "joined.address": "joined.move",
  "joined.leave": "joined.leave",
  "joined.login": "joined.login",
  "machine.menu:": ["cluster.settings.headers.actions"],
  "machine.disconnect": "cluster.settings.disconnect",
  "machine.block": "cluster.settings.block",
  "browser.switch": "browser.open",
  "browser.program": [],
  "browser.sign-in": ["browser.logins.signIn", "browser.logins.here"],
  "seat.open": "computer.seat.open",
  "seat.sound": "computer.seat.sound",
  "seat.sign-out": "computer.seat.signOut",
  "mac.allow:": "computer.mac.open",
  "people.name": "hosts.login.username",
  "people.password": "hosts.login.password",
  "people.on": "people.button",
  "people.accounts": "people.accounts.open",
  "people.off": "people.off.button",
  "account.new": "admin.users.create",
  "account.name": "admin.users.username",
  "account.password": "admin.users.password",
  "account.create": "admin.users.create",
  "library.search": ["library.search.browse"],
  "package.install:": "library.install",
  "package.confirm": "library.install",
  "package.done": "library.close",
  "library.from-source": "library.fromSource",
  "source.address": "library.source.label",
  "source.install": "library.install",
  "gem.settings": "gems.page.settings",
  "chat.add": ["gems.chat.connect", "gems.chat.another"],
  "chat.token": "gems.chat.token",
  "chat.connect": "gems.chat.connect",
}

const PRESSED = "button, a, [role=button], [role=menuitem], [role=tab]"
const FIELD = "input, select, textarea, button, [aria-label]"

const firstLine = (text) =>
  (text || "")
    .split("\n")
    .map((line) => line.trim())
    .find(Boolean) || ""

/** The name a screen reader says for a control that shows no text of its own. */
function accessibleName(element) {
  const one = element.matches(FIELD) ? element : element.querySelector(FIELD) || element
  const label = one.labels?.[0] || document.getElementById(one.getAttribute("aria-labelledby"))
  return (
    one.getAttribute("aria-label") ||
    firstLine(label?.innerText) ||
    one.getAttribute("placeholder") ||
    one.getAttribute("title") ||
    ""
  )
}

/** The text of `keys`; what only the page fills in, such as a number, is left open. */
const known = (keys, locale) =>
  [keys]
    .flat()
    .map((key) => translate(locale, key).replace(/\{\w+\}/g, "…"))
    .join(" / ")

/** `{control: text}` in `locale`: for every kind of control, and for each one in view. */
export function wordsOfControls(locale) {
  const words = {}
  for (const [name, keys] of Object.entries(WORDS)) words[name] = known(keys, locale)
  for (const [name, element] of controlsInView()) {
    const at = name.indexOf(":")
    const keys = WORDS[at < 0 ? name : name.slice(0, at + 1)] ?? []
    const shown = firstLine(element.innerText)
    words[name] =
      (element.matches(PRESSED) && shown) ||
      (typeof keys === "string" && known(keys, locale)) ||
      shown ||
      accessibleName(element) ||
      known(keys, locale)
  }
  const filled = Object.entries(words).filter(([, text]) => text)
  return Object.fromEntries(filled.map(([name, text]) => [name, text.slice(0, LONGEST)]))
}
