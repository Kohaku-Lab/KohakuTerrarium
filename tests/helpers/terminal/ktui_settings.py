"""A real engine-hosted creature under the parts of ``KtuiShell`` the Settings page touches."""

from types import SimpleNamespace

import kohakuterrarium as kt
from kohakuterrarium.terminal.ktui.asks import Asks
from kohakuterrarium.terminal.ktui.history.gone import Gone
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.settings.kept import Kept
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, Place
from kohakuterrarium.terminal.ktui.models.book import ModelBook
from kohakuterrarium.terminal.ktui.models.items import model_id
from kohakuterrarium.terminal.ktui.models.pictures import Draws
from kohakuterrarium.terminal.ktui.pages.settings.settings import SettingsPage
from kohakuterrarium.terminal.ktui.settings.settings import Settings
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


class Probe(BaseTool):
    def __init__(self, name):
        super().__init__()
        self._name = name

    @property
    def tool_name(self):
        return self._name

    @property
    def description(self):
        return f"{self._name} tool"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output="ran")


class Limiter(BasePlugin):
    name = "limiter"
    description = "Stops after ``limit`` calls."

    def __init__(self):
        super().__init__()
        self.options = {"limit": 3, "names": ["a", "b"]}

    @classmethod
    def option_schema(cls):
        return {
            "limit": {"type": "int", "min": 0, "max": 9, "default": 3},
            "names": {"type": "list", "item_type": "string", "default": []},
        }


class Node:
    """A drawn node: its last properties, and what is inside it."""

    count = 0

    def __init__(self, spec=None):
        Node.count += 1
        self.id = Node.count
        self.props = {}
        self.inside = []

    def add(self, spec):
        self.inside.append(Node(spec))
        return self.inside[-1]

    def update(self, **props):
        self.props.update(props)

    def focus(self):
        pass

    def remove(self):
        pass


class Frame:
    """The list and the detail without a terminal; ``at`` and ``values`` are what the list
    says."""

    def __init__(self):
        self.shown = self.inside = self.narrow = False
        self.at, self.values, self.said = "", {}, ""

    @property
    def reading(self):
        return self.shown

    def show(self, inside):
        self.shown, self.inside = True, inside

    def hide(self):
        self.shown = False

    def rows(self, groups, at):
        self.at = at
        self.values = {e.action: e.kind for _, entries in groups for e in entries}

    def facts(self, text):
        self.said = text

    def detail(self, doc, top=True):
        pass

    def focus(self):
        pass

    def is_list(self, node_id):
        return node_id == 0


class Batch:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Shell:
    """``choices`` answers the lists it is asked with, ``answers`` the forms (one dict a try);
    ``wrong`` collects why a try was refused."""

    multi = False
    size = (120, 40)
    mode = "fullscreen"

    def __init__(self, engine, choices=(), answers=()):
        self.engine = engine
        self.choices, self.answers = list(choices), list(answers)
        self.notices, self.menus, self.wrong, self.tasks = [], [], [], []
        self.commands = []
        self.app = SimpleNamespace(
            notify=lambda text, tone: self.notices.append((text, tone)),
            add_document=Node,
            batch=Batch,
        )
        self.forms = SimpleNamespace(is_open=False, ask=self._ask)
        self.config = KtuiConfig(theme="terminal")
        self.kept = Kept(self)
        self.settings = Settings(self)
        self.entries = {}
        self.gone = Gone(self)
        self.asks = Asks(self)
        self.draws = Draws(self)
        self.focus_id = "alice"
        self.models = ModelBook(self, lambda: self.page.models_changed())
        self.page = SettingsPage(self)
        self.page.frame = Frame()
        self.chrome = SimpleNamespace(
            pages=SimpleNamespace(settings=self.page),
            page="settings",
            go=self.page.show,
            columns=lambda page="": 78,
        )

    @property
    def focused(self):
        return self.entries[self.focus_id]

    def host(self, creature):
        usage = Usage(model=model_id(creature.agent))
        view = SimpleNamespace(name=creature.name, usage=usage)
        self.entries[creature.creature_id] = SimpleNamespace(
            creature=creature, agent=creature.agent, view=view
        )

    def is_busy(self, entry):
        return False

    def refresh(self):
        self.page.refresh()

    def spawn(self, coro):
        self.tasks.append(coro)

    def drop_unrun(self):
        """Forgets what was started and never settled."""
        while self.tasks:
            self.tasks.pop().close()

    async def settle(self):
        """Runs what was started, and what that started."""
        while self.tasks:
            await self.tasks.pop(0)

    async def panel(self, picker, on_open=None):
        items = getattr(picker, "items", ())  # A prompt has none.
        self.menus.append([item["value"] for item in items])
        return self.choices.pop(0)

    async def command(self, text):
        self.commands.append(text)

    async def _ask(self, title, fields, save=None):
        self.form = (title, fields)
        while self.answers:
            values = {f["name"]: f["value"] for f in fields} | self.answers.pop(0)
            wrong = await save(values) if save is not None else {}
            if not wrong:
                return values
            self.wrong.append(wrong)
        return None


# The shells of the running test.
made_shells: list[Shell] = []


async def hosted(tmp_path, names=("alice",), **shell):
    """An engine with a creature per name, and the shell over it."""
    engine = Terrarium()
    made = Shell(engine, **shell)
    made_shells.append(made)
    for name in names:
        folder = tmp_path / name
        folder.mkdir()
        cfg = AgentConfig(
            name=name,
            system_prompt="Test.",
            include_hints_in_prompt=False,
            agent_path=folder,
            input=InputConfig(type="none"),
            output=OutputConfig(type="none"),
        )
        agent = await kt.Agent.build(
            cfg,
            llm=ScriptedLLM(["ok"]),
            tools=[Probe("info")],
            plugins=[Limiter()],
        )
        agent.add_tool(Probe("lab_query"), origin=ToolOrigin("mcp", "sandbox-lab"))
        creature = Creature(creature_id=name, name=name, agent=agent)
        await engine.add_creature(creature, start=False)
        made.host(creature)
    made.multi = len(names) > 1
    return engine, made


def inside(section, row=""):
    """The place with the keys on a section's rows."""
    return Place(page="settings", area=DETAIL, item=f"{section}/{row}")
