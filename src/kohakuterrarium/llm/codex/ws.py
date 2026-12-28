"""WebSocket session ownership for the Codex provider: one session per conversation."""

from typing import Any

from kohakuterrarium.llm.responses.outcome import ResponsesOutcome
from kohakuterrarium.llm.responses.reasoning import ResponsesReasoningCollector
from kohakuterrarium.llm.responses.ws import ResponsesWSSession
from kohakuterrarium.llm.responses.ws_options import on_the_way


class CodexWSMixin:
    """Create, reuse, reset and close the provider's Responses WebSocket session.

    A fork resets all of it, so each conversation owns its socket while the
    SDK client stays with the provider that built it.
    """

    _client: Any
    _ws_session: ResponsesWSSession | None
    _ws_headers: dict[str, str]
    _ws_connection_options: dict[str, Any]
    _ws_session_options: dict[str, Any]
    _borrowed_client: bool
    keys: Any
    _address: str
    _api_key: str | None

    def _ws_session_for_turn(
        self, session_headers: dict[str, str]
    ) -> ResponsesWSSession | None:
        """Return the WS session, or ``None`` when busy or moved to HTTP."""
        self._ws_headers = dict(session_headers)
        if self._ws_session is None:

            def _factory() -> Any:
                # Late-bound so credential reloads and header updates apply.
                return self._client.responses.connect(
                    max_retries=0,
                    extra_headers=dict(self._ws_headers),
                    websocket_connection_options=on_the_way(
                        self._ws_connection_options, self._address
                    ),
                )

            self._ws_session = ResponsesWSSession(_factory, **self._ws_session_options)
            self._ws_session.asks = self._address, self._api_key
        if self._ws_session.busy or self._ws_session.disabled:
            return None
        return self._ws_session

    async def _reset_ws_session(self) -> None:
        """Drop the WebSocket session so the next turn reconnects with fresh auth."""
        session = self._ws_session
        self._ws_session = None
        if session is not None:
            await session.close()

    def _reset_fork_state(self) -> None:
        self._ws_session = None
        self._ws_headers = {}
        self._reasoning = ResponsesReasoningCollector()
        self._outcome = ResponsesOutcome()

    async def close(self) -> None:
        """Close the WebSocket session and the SDK client unless a fork borrows it."""
        await self._reset_ws_session()
        if self._borrowed_client:
            return
        others = self.keys.clients.values() if self.keys is not None else ()
        for client in dict.fromkeys((self._client, *others)):
            if client:
                await client.close()
        self._client = None
