"""Unit tests for the Laboratory transport → HTTP status mapping."""

import json

from kohakuterrarium.api.errors import lab_transport_error_handler
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestFailedError,
    RequestRefusedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)


class TestLabTransportErrorHandler:
    async def test_timeout_maps_to_504(self):
        resp = await lab_transport_error_handler(
            None, RequestTimeoutError("deadline expired")
        )
        assert resp.status_code == 504
        assert json.loads(resp.body)["detail"] == "deadline expired"

    async def test_abort_maps_to_502(self):
        resp = await lab_transport_error_handler(
            None, RequestAbortedError("client disconnected")
        )
        assert resp.status_code == 502
        assert json.loads(resp.body)["detail"] == "client disconnected"

    async def test_an_answer_without_a_result_maps_to_502(self):
        for error in (
            ServiceNotAvailableError,
            RequestFailedError,
            RequestRefusedError,
        ):
            resp = await lab_transport_error_handler(None, error("says why"))
            assert resp.status_code == 502, error
            assert json.loads(resp.body)["detail"] == "says why"

    async def test_empty_message_falls_back_to_type_name(self):
        resp = await lab_transport_error_handler(None, RequestTimeoutError())
        assert json.loads(resp.body)["detail"] == "RequestTimeoutError"

    def test_registered_on_app(self):
        from kohakuterrarium.api.app import create_app

        app = create_app()
        assert app.exception_handlers.get(RequestTimeoutError) is not None
        # RequestAbortedError resolves through the MRO to the same
        # handler — Starlette walks type(exc).__mro__ on dispatch.
        assert issubclass(RequestAbortedError, RequestTimeoutError)
