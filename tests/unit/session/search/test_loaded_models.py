"""One model for everybody who searches with it, and none once nobody does."""

import threading
import time
import weakref

from kohakuterrarium.session.search.loaded_models import LoadedModels


class _Model:
    pass


def _until(true) -> None:
    end = time.monotonic() + 10
    while not true():
        assert time.monotonic() < end
        time.sleep(0.005)


def test_a_model_is_shared_while_it_is_used_and_goes_after_that():
    models = LoadedModels(keep=0.05)
    seen: list[weakref.ref] = []

    def load():
        model = _Model()
        seen.append(weakref.ref(model))
        return model

    def work():
        with models.use("a", load):
            pass

    with models.use("a", load):
        searches = [threading.Thread(target=work) for _ in range(4)]
        for search in searches:
            search.start()
        # Longer than it is kept: one at work stays.
        time.sleep(0.1)
        assert seen[0]() is not None
    for search in searches:
        search.join()
    assert len(seen) == 1
    _until(lambda: seen[0]() is None)
    work()
    assert len(seen) == 2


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
