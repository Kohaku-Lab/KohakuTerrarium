"""The frames between a host and its workers: their bytes, and damaged ones refused.

An older or newer machine on the other end reads the same bytes, so one frame is
written out here by hand. A damaged one raises the error its reader waits for.
"""

import pytest
from kohakuvault import DataPacker

from kohakuterrarium.laboratory._internal.app.app import (
    AppMessageError,
    parse_app_envelope,
)
from kohakuterrarium.laboratory._internal.control import ControlError, parse_control
from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeDecodeError,
    EnvelopeKind as Kind,
)
from kohakuterrarium.laboratory._internal.protocol import (
    HelloPayload,
    ProtocolError,
    RejectPayload,
    WelcomePayload,
    build_hello,
    build_reject,
    build_welcome,
    parse_hello,
    parse_reject,
    parse_welcome,
)

_PACK = DataPacker("msgpack").pack

_SENT = (
    b"\x88\xa5flags\x81\xacack_required\xc3\xa4from\xa1a\xa4kind\xa4send"
    b"\xabpayload_len\x02\xa3seq\x07\xa7sig_len\x03\xa9stream_id\x00\xa2to\xa1b"
)
_IN_ANOTHER_ORDER = (
    b"\x88\xa4from\xa1a\xa2to\xa1b\xa4kind\xa4send\xa9stream_id\x00\xa3seq\x07"
    b"\xa5flags\x81\xacack_required\xc3\xabpayload_len\x02\xa7sig_len\x03"
)


def test_a_frame_is_its_length_its_header_the_payload_and_the_signature():
    envelope = Envelope(
        from_node="a",
        to_node="b",
        kind=Kind.SEND,
        stream_id=0,
        seq=7,
        flags={"ack_required": True},
        payload=b"hi",
        sig=b"sig",
    )
    assert envelope.encode() == _framed(_SENT) + b"hisig"
    for header in (_SENT, _IN_ANOTHER_ORDER):
        assert Envelope.decode(_framed(header) + b"hisig") == envelope


def _framed(header: bytes) -> bytes:
    return len(header).to_bytes(4, "big") + header


def _header(**changed) -> bytes:
    fields = {"from": "a", "to": "b", "kind": "send", "stream_id": 0, "seq": 0}
    return _framed(_PACK({**fields, **changed}))


def test_a_field_of_a_newer_version_is_passed_over():
    known = _header(request_id="q", in_reply_to="p", from_the_future=1)
    read = Envelope.decode(known)
    assert (read.from_node, read.request_id, read.in_reply_to) == ("a", "q", "p")


@pytest.mark.parametrize(
    "raw",
    [
        b"\x00",
        (100).to_bytes(4, "big"),
        _framed(b"\xff\xff\xff\xff\xff"),
        # A marker msgpack reserves: its reader raises an error of its own.
        _framed(b"\xc1"),
        _framed(_PACK([1, 2, 3])),
        _framed(_PACK({"from": "a"})),
        _header(kind="not-a-kind"),
        _header(stream_id="not-int"),
        _header(payload_len=-1),
        _header(payload_len=10, sig_len=0),
        _header(flags=[1, 2, 3]),
        _header(request_id=123),
    ],
)
def test_a_damaged_frame_is_refused(raw):
    with pytest.raises(EnvelopeDecodeError):
        Envelope.decode(raw)


_READERS = {
    "hello": (parse_hello, Kind.HELLO, ProtocolError),
    "welcome": (parse_welcome, Kind.WELCOME, ProtocolError),
    "reject": (parse_reject, Kind.CONTROL, ProtocolError),
    "control": (parse_control, Kind.CONTROL, ControlError),
    "app": (parse_app_envelope, Kind.APP, AppMessageError),
}
_HELLO = {
    "protocol_version": "1.0",
    "framework_version": "1.5.0",
    "client_name": "n",
    "token": "t",
}
_WELCOME = {
    "protocol_version": "1.0",
    "framework_version": "1.5.0",
    "host_node_id": "h",
    "assigned_client_id": "c",
}


def _carrying(kind: Kind, payload: bytes) -> Envelope:
    return Envelope(
        from_node="c", to_node="h", kind=kind, stream_id=0, seq=0, payload=payload
    )


@pytest.mark.parametrize("name", _READERS)
def test_a_payload_of_another_kind_or_none_at_all_is_refused(name):
    read, kind, error = _READERS[name]
    for payload in (b"\xc1", b"\xff\xfe\xfd", _PACK([1, 2, 3]), _PACK({})):
        with pytest.raises(error):
            read(_carrying(kind, payload))
    with pytest.raises(error):
        read(_carrying(Kind.SEND, b""))


@pytest.mark.parametrize(
    "name, body, named",
    [
        ("hello", {**_HELLO, "protocol_version": 1}, "protocol_version"),
        ("hello", {**_HELLO, "capabilities": "no list"}, "capabilities"),
        ("welcome", {**_WELCOME, "protocol_version": 1}, "protocol_version"),
        ("welcome", {**_WELCOME, "supported_verbs": "no list"}, "supported_verbs"),
        ("welcome", {**_WELCOME, "cluster_info": []}, "cluster_info"),
        ("reject", {"control": "other"}, "other"),
        ("reject", {"control": "reject"}, "reason"),
        ("reject", {"control": "reject", "reason": 1}, "reason"),
        ("reject", {"control": "reject", "reason": "r", "detail": 1}, "detail"),
        ("control", {"control": 1}, "control"),
        ("app", {"type": "t"}, "namespace"),
        ("app", {"namespace": 123, "type": "t"}, "namespace"),
    ],
)
def test_a_wrong_field_is_refused_by_name(name, body, named):
    read, kind, error = _READERS[name]
    with pytest.raises(error, match=named):
        read(_carrying(kind, _PACK(body)))


def test_the_words_of_a_handshake_arrive():
    hello = HelloPayload(**_HELLO, capabilities=("gpu",))
    welcome = WelcomePayload(
        **_WELCOME, supported_verbs=("send",), cluster_info={"size": 1}
    )
    reject = RejectPayload(reason="auth_failed", detail="why")
    sent = [
        (parse_hello, build_hello(hello), hello),
        (parse_welcome, build_welcome(welcome, to_node="c"), welcome),
        (parse_reject, build_reject(reject, to_node="c"), reject),
    ]
    for read, envelope, said in sent:
        assert read(Envelope.decode(envelope.encode())) == said
