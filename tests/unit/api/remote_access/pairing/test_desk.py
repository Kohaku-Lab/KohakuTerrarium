from kohakuterrarium.api.remote_access.pairing.desk import (
    CODE_SECONDS,
    MAX_WRONG_CODES,
    REQUEST_SECONDS,
    PairingDesk,
)


class _Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def _desk():
    clock, changes = _Clock(), []
    return PairingDesk(lambda: changes.append(1), clock), clock, changes


def test_a_code_brings_one_device_to_the_question_and_its_answer_back_once():
    desk, _, changes = _desk()
    code = desk.new_code()
    request = desk.claim(code, "iPhone, Safari")
    assert request.number.isdigit() and len(request.number) == 4
    assert desk.request is request and desk.code is None
    # The code is used up, also for somebody who photographed it.
    assert desk.claim(code, "Android, Chrome") is None
    assert desk.look("another ticket") is None
    assert desk.look(request.ticket).answer == "waiting"

    before = len(changes)
    assert desk.answer(request.id, True)
    assert len(changes) == before + 1
    assert desk.look(request.ticket).answer == "allowed"
    assert desk.look(request.ticket) is None and desk.request is None


def test_only_the_waiting_device_can_be_answered_and_only_once():
    desk, _, _ = _desk()
    first = desk.claim(desk.new_code(), "")
    assert not desk.answer("another", True)
    second = desk.claim(desk.new_code(), "")
    # A newer code drops the earlier device: a late click cannot let it in.
    assert not desk.answer(first.id, True)
    assert desk.look(first.ticket) is None
    assert desk.answer(second.id, False)
    assert not desk.answer(second.id, True)
    assert desk.look(second.ticket).answer == "refused"


def test_only_very_many_wrong_codes_void_the_right_one():
    desk, _, _ = _desk()
    code = desk.new_code()
    for _ in range(MAX_WRONG_CODES - 1):
        assert desk.claim("wrong", "") is None
    assert desk.code == code and not desk.voided
    assert desk.claim("wrong", "") is None
    assert desk.voided and desk.claim(code, "") is None
    desk.new_code()
    assert not desk.voided


def test_code_and_waiting_device_run_out():
    desk, clock, changes = _desk()
    code = desk.new_code()
    assert desk.seconds_left() == CODE_SECONDS
    clock.now += CODE_SECONDS
    before = len(changes)
    assert desk.claim(code, "") is None and desk.seconds_left() == 0
    assert len(changes) > before

    request = desk.claim(desk.new_code(), "")
    clock.now += REQUEST_SECONDS - 1
    assert desk.seconds_left() == 1
    clock.now += 1
    assert not desk.answer(request.id, True)
    assert desk.look(request.ticket) is None


def test_clearing_drops_code_and_device():
    desk, _, _ = _desk()
    code = desk.new_code()
    desk.clear()
    assert desk.claim(code, "") is None
    request = desk.claim(desk.new_code(), "")
    desk.clear()
    assert desk.look(request.ticket) is None


def test_text_that_is_no_text_is_a_wrong_code():
    desk, _, _ = _desk()
    desk.new_code()
    assert desk.claim("\ud800é", "") is None
    assert desk.look("\ud800") is None
