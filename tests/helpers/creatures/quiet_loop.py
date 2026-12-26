"""A loop whose turns ask no model, for what is tested without a creature."""

from kohakuterrarium.core.loop.host import Loop, Written


class QuietTurns:
    """An agent for a :class:`Loop`: takes all that waits, and says nothing to it."""

    async def before_choice(self, at) -> None:
        """Nothing has to be done before."""

    def choose_events(self, at, offered) -> list:
        return offered

    async def write_messages(self, heard) -> Written:
        return Written([], [])

    async def ask_model(self, request) -> None:
        request.not_asked()

    async def end_turn(self, how) -> None:
        """Nobody hears of it."""

    def stopped_answer(self, text, call_ids) -> None:
        """No answer is ever begun."""

    def turn_began(self) -> None:
        """Nobody hears of it."""

    def let_go_of_turn(self, how) -> None:
        """Nobody hears of it."""

    def event_settled(self, env, how) -> None:
        env.resolve("ok")

    def queue_changed(self) -> None:
        """Nobody hears of it."""


def held_loop(conversation) -> Loop:
    """A loop in which events wait and no turn opens."""
    loop = Loop(QuietTurns(), conversation, choose=True)
    loop.hold("test")
    return loop
