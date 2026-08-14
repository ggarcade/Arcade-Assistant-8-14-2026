import threading

import pytest

from backend.services.pygame_runtime import SDLThreadDispatcher


def test_dispatcher_initializes_once_and_uses_one_owner_thread():
    initializer_threads = []
    callback_threads = []
    caller_threads = []
    dispatcher = SDLThreadDispatcher(
        lambda: initializer_threads.append(threading.get_ident()),
        thread_name="TestSDLOwner",
    )

    def submit(label):
        caller_threads.append(threading.get_ident())
        return dispatcher.call(
            lambda: (callback_threads.append(threading.get_ident()), label)[1]
        )

    results = []
    threads = [
        threading.Thread(target=lambda value=value: results.append(submit(value)))
        for value in ("scanner", "listener")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=1.0)

    try:
        assert results == ["scanner", "listener"] or results == ["listener", "scanner"]
        assert initializer_threads == [dispatcher.owner_ident]
        assert set(callback_threads) == {dispatcher.owner_ident}
        assert dispatcher.owner_ident not in caller_threads
    finally:
        dispatcher.close()


def test_dispatcher_reentrant_call_executes_inline_without_deadlock():
    dispatcher = SDLThreadDispatcher(thread_name="TestSDLReentrant")
    order = []

    def outer():
        order.append(("outer-before", threading.get_ident()))
        result = dispatcher.call(
            lambda: order.append(("inner", threading.get_ident())) or "ok"
        )
        order.append(("outer-after", threading.get_ident()))
        return result

    try:
        assert dispatcher.call(outer) == "ok"
        assert [label for label, _ in order] == [
            "outer-before",
            "inner",
            "outer-after",
        ]
        assert {thread_id for _, thread_id in order} == {dispatcher.owner_ident}
    finally:
        dispatcher.close()


def test_dispatcher_propagates_callback_error_and_owner_recovers():
    dispatcher = SDLThreadDispatcher(thread_name="TestSDLError")

    def fail():
        raise ValueError("sentinel")

    try:
        with pytest.raises(ValueError, match="sentinel"):
            dispatcher.call(fail)
        assert dispatcher.call(lambda: "recovered") == "recovered"
    finally:
        dispatcher.close()


def test_dispatcher_close_is_idempotent_and_rejects_new_work():
    dispatcher = SDLThreadDispatcher(thread_name="TestSDLClosed")
    assert dispatcher.call(lambda: True) is True
    dispatcher.close()
    dispatcher.close()

    with pytest.raises(RuntimeError, match="closed"):
        dispatcher.call(lambda: None)
