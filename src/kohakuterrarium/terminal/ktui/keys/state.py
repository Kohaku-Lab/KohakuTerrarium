"""What decides which keys work right now, as plain data."""

from dataclasses import dataclass


@dataclass(frozen=True)
class KeyState:
    """The shell's situation as the key line and esc / ctrl+c see it."""

    fullscreen: bool = True
    page: str = "chat"
    # a dialog has the keys (it names them itself), or a form page has
    dialog: bool = False
    form: bool = False
    # a page's own text field has the keys
    writing: bool = False
    # the kind of the control in an inline block that has the keys (``table.BLOCK``)
    block: str = ""
    # the palette is open; ``covered``: in place of the input box, not under it
    picking: bool = False
    covered: bool = False
    # what completes the word being typed (``@``) is listed under the input box
    completing: bool = False
    # a page is open over the conversation
    opened: bool = False
    draft: bool = False
    # a sent message is being edited in the input
    editing: bool = False
    # the next message answers one of the channel
    answering: bool = False
    # the creature whose conversation is shown works; empty: none does (or a channel is shown)
    working: str = ""
    # the channel that is shown, while one of its members works
    team: str = ""
    # the ``!`` command there that runs last, after what the creature does
    command: str = ""
    # the service of a model does not answer that creature or one of its sub-agents
    outage: bool = False
    # a limit ended the last turn of that creature, and the user can let it go on
    more: bool = False
    # the process of the creatures ``hangs`` or is ``stopped``, and can be started again
    node: str = ""
    # a file here was not played, and what opens it can be downloaded
    converter: bool = False
    # conversations to switch between, approvals waiting, queued messages, active-row entries
    chats: int = 1
    waiting: int = 0
    # drives of this session that stopped and need the user
    stopped: int = 0
    # what waits in other sessions of the server
    elsewhere: int = 0
    queued: int = 0
    active: int = 0
    # what the keys of the shown page do where it is (its ``can``)
    can: frozenset[str] = frozenset()

    @property
    def stops(self) -> str:
        """What esc twice and ctrl+c stop."""
        return self.command or self.working or self.team

    @property
    def typing(self) -> bool:
        """The input box has the keys."""
        taken = self.dialog or self.form or self.covered or self.block
        return self.page == "chat" and not taken

    @property
    def empty(self) -> bool:
        """The input box has the keys and nothing is written in it."""
        return self.typing and not (self.draft or self.picking)

    @property
    def inside(self) -> bool:
        """A control of an inline block has the keys."""
        return bool(self.block) and not (self.dialog or self.form or self.picking)

    @property
    def paging(self) -> bool:
        """A page has the keys."""
        taken = self.dialog or self.form or self.covered or self.writing or self.block
        return self.page != "chat" and not taken
