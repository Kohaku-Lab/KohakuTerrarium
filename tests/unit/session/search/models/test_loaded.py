"""One model for everybody who searches with it, and none once nobody does."""

import gc
import threading
import time
import weakref

import pytest

from kohakuterrarium.session.search.models.loaded import LoadedModels


class _Model:
    pass


def _until(true) -> None:
    end = time.monotonic() + 10
    while not true():
        assert time.monotonic() < end
        time.sleep(0.005)


def test_a_model_is_shared_while_it_is_used_and_goes_after_that():
    models = LoadedModels(keep=0.5)
    seen: list[weakref.ref] = []
    begun = threading.Semaphore(0)

    def load():
        model = _Model()
        seen.append(weakref.ref(model))
        return model

    def work():
        begun.release()
        with models.use("a", load):
            pass

    with models.use("a", load):
        searches = [threading.Thread(target=work) for _ in range(4)]
        for search in searches:
            search.start()
        for _ in searches:
            assert begun.acquire(timeout=30)
        # Longer than it is kept: one at work stays.
        time.sleep(0.6)
        assert seen[0]() is not None
    for search in searches:
        search.join(30)
    assert len(seen) == 1
    _until(lambda: seen[0]() is None)
    work()
    assert len(seen) == 2


@pytest.fixture
def no_collector():
    """A process at rest: the collector does not run by itself."""
    gc.disable()
    yield
    gc.enable()


def _in_a_cycle(seen: list[weakref.ref]) -> _Model:
    one = _Model()
    one.itself = one
    seen.append(weakref.ref(one))
    return one


def test_what_a_load_leaves_and_a_model_in_a_cycle_stay_nowhere(no_collector):
    models = LoadedModels(keep=0.05)
    left: list[weakref.ref] = []
    loaded: list[weakref.ref] = []

    def load():
        _in_a_cycle(left)
        return _in_a_cycle(loaded)

    with models.use("a", load) as model:
        assert left[0]() is None
        assert loaded[0]() is model
    del model
    _until(lambda: loaded[0]() is None)


def test_one_that_does_not_load_is_asked_for_again():
    models = LoadedModels()

    def fails():
        raise OSError("not on this computer")

    for _ in range(2):
        try:
            with models.use("a", fails):
                raise AssertionError("there is no model")
        except OSError:
            pass
    with models.use("a", _Model) as model:
        assert isinstance(model, _Model)
