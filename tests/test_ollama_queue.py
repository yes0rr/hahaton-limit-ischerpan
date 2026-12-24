import os
import threading
import time
import unittest
from unittest import mock

from backend import llm_service, ollama_queue
from backend.ollama_queue import OllamaQueue, QueueCancelled


class MaxConcurrentParsingTest(unittest.TestCase):
    def test_parsing(self):
        cases = {None: 1, "": 1, "abc": 1, "0": 1, "-5": 1, "2": 2, "4": 4, " 3 ": 3, "2.5": 1}
        for raw, expected in cases.items():
            env = {} if raw is None else {"AGENT_MAX_CONCURRENT": raw}
            with mock.patch.dict(os.environ, env, clear=False):
                if raw is None:
                    os.environ.pop("AGENT_MAX_CONCURRENT", None)
                self.assertEqual(ollama_queue.max_concurrent(), expected, raw)


class QueueLimitTest(unittest.TestCase):
    def test_never_exceeds_limit_with_five_calls(self):
        q = OllamaQueue()
        active = 0
        peak = 0
        lock = threading.Lock()
        waited_flags = []

        def worker():
            nonlocal active, peak
            seen = {"w": False}
            def on_wait(*_):
                seen["w"] = True
            t = q.acquire(on_wait=on_wait)
            with lock:
                active += 1
                peak = max(peak, active)
                waited_flags.append(seen["w"])
            time.sleep(0.2)
            with lock:
                active -= 1
            q.release(t)

        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            threads = [threading.Thread(target=worker) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
        self.assertLessEqual(peak, 3)
        self.assertEqual(peak, 3)
        self.assertEqual(len(waited_flags), 5)
        self.assertEqual(sum(1 for w in waited_flags if w), 2)
        self.assertEqual(q.snapshot()["active"], 0)

    def test_slot_context_limits_chat_like_calls(self):
        peak = {"v": 0, "cur": 0}
        lock = threading.Lock()

        def worker():
            with ollama_queue.ollama_slot():
                with lock:
                    peak["cur"] += 1
                    peak["v"] = max(peak["v"], peak["cur"])
                time.sleep(0.15)
                with lock:
                    peak["cur"] -= 1

        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            ts = [threading.Thread(target=worker) for _ in range(5)]
            for t in ts: t.start()
            for t in ts: t.join(10)
        self.assertEqual(peak["v"], 3)
        self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 0)


def _hold_slots(n):
    release = threading.Event()
    entered = threading.Semaphore(0)

    def holder():
        with ollama_queue.ollama_slot():
            entered.release()
            release.wait(10)

    threads = [threading.Thread(target=holder, daemon=True) for _ in range(n)]
    for t in threads: t.start()
    for _ in range(n):
        assert entered.acquire(timeout=5)
    return release, threads


class FastRulesBypassQueueTest(unittest.TestCase):
    def test_fast_rules_and_demo_do_not_wait_for_ollama_slots(self):
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            release, holders = _hold_slots(3)
            try:
                self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 3)
                files = {
                    "index.html": "<html><head></head><body>" + "".join(
                        f'<button id="btn{i}" class="old">далее</button>' for i in range(1, 7)
                    ) + "</body></html>",
                    "styles.css": "",
                }
                source = "подключи styles.css к index.html. Измение цвета кнопок с id btn1, btn3, btn5 на синий"
                with mock.patch.object(llm_service, "read_workspace_files", return_value=files):
                    card = llm_service.clarify_task({"source_message": source}, mode="api")
                task = {"id": 1, "source_message": source, **card}
                results = {}

                def run(mode):
                    t0 = time.monotonic()
                    try:
                        res = llm_service.run_editor_agent(task=dict(task), workspace_files=dict(files), mode=mode)
                        results[mode + "_model"] = res.get("model_name")
                    except Exception as e:  # результат правил не важен, важно что не ждём очередь
                        results[mode + "_err"] = str(e)
                    results[mode] = time.monotonic() - t0

                for mode in ("demo", "api"):
                    th = threading.Thread(target=run, args=(mode,))
                    th.start()
                    th.join(5)
                    self.assertFalse(th.is_alive(), f"{mode} застрял в очереди Ollama")
                    self.assertLess(results[mode], 3)
                self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 3)
                self.assertEqual(ollama_queue.QUEUE.snapshot()["waiting"], 0)
                self.assertFalse([k for k in results if k.endswith("_err")], results)
                self.assertTrue(str(results.get("api_model", "")).startswith("Правила"), results)
            finally:
                release.set()
                for t in holders: t.join(5)

    def test_element_edit_rule_bypasses_queue(self):
        from backend import element_edits
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            release, holders = _hold_slots(3)
            try:
                done = threading.Event()
                def run():
                    try:
                        element_edits.apply({"kind": "color"}, {"index.html": "<p>a</p>"}, None)
                    except Exception:
                        pass
                    done.set()
                threading.Thread(target=run).start()
                self.assertTrue(done.wait(2))
            finally:
                release.set()
                for t in holders: t.join(5)


class CancelWhileQueuedTest(unittest.TestCase):
    def test_cancel_aborts_queued_waiter_immediately(self):
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            release, holders = _hold_slots(3)
            try:
                cancel = threading.Event()
                stages = []
                outcome = {}

                def waiter():
                    ollama_queue.bind_job(cancel_check=cancel.is_set, on_stage=stages.append)
                    try:
                        with ollama_queue.ollama_slot():
                            outcome["acquired"] = True
                    except QueueCancelled:
                        outcome["cancelled"] = True
                    finally:
                        ollama_queue.unbind_job()

                th = threading.Thread(target=waiter)
                th.start()
                deadline = time.monotonic() + 3
                while not stages and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(stages, "ожидающая задача не сообщила стадию очереди")
                self.assertTrue(stages[0].startswith("В очереди к ИИ: позиция 1 из 1"), stages[0])
                t0 = time.monotonic()
                cancel.set()
                th.join(3)
                self.assertFalse(th.is_alive())
                self.assertLess(time.monotonic() - t0, 1.0)
                self.assertTrue(outcome.get("cancelled"))
                self.assertFalse(release.is_set())
                self.assertEqual(ollama_queue.QUEUE.snapshot()["waiting"], 0)
            finally:
                release.set()
                for t in holders: t.join(5)
            self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 0)

    def test_refresh_after_wait(self):
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "1"}):
            release, holders = _hold_slots(1)
            got = {}
            def waiter():
                ollama_queue.bind_job(refresh_files=lambda: {"index.html": "fresh"})
                try:
                    with ollama_queue.ollama_slot():
                        got["fresh"] = ollama_queue.refresh_after_wait()
                        got["stored"] = ollama_queue.refreshed_files()
                finally:
                    ollama_queue.unbind_job()
            try:
                th = threading.Thread(target=waiter)
                th.start()
                time.sleep(0.4)
                self.assertTrue(th.is_alive())
            finally:
                release.set()
                for t in holders: t.join(5)
            th.join(5)
            self.assertEqual(got.get("fresh"), {"index.html": "fresh"})
            self.assertEqual(got.get("stored"), {"index.html": "fresh"})


if __name__ == "__main__":
    unittest.main()


class DefaultOneSlotTest(unittest.TestCase):
    def test_default_is_one(self):
        self.assertEqual(ollama_queue.DEFAULT_MAX_CONCURRENT, 1)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AGENT_MAX_CONCURRENT", None)
            self.assertEqual(ollama_queue.max_concurrent(), 1)

    def test_env_override_still_works(self):
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "3"}):
            self.assertEqual(ollama_queue.max_concurrent(), 3)


def _wait_until(pred, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return pred()


class StructuredQueueStateTest(unittest.TestCase):
    def _start_waiter(self, states, cancel=None, release_after=None):
        cancel = cancel or threading.Event()
        got = threading.Event()
        done = threading.Event()

        def waiter():
            ollama_queue.bind_job(
                cancel_check=cancel.is_set,
                on_queue=lambda info: states.append(dict(info)),
            )
            try:
                with ollama_queue.ollama_slot():
                    got.set()
                    if release_after is not None:
                        release_after.wait(10)
            except QueueCancelled:
                states.append({"cancelled": True})
            finally:
                ollama_queue.unbind_job()
                done.set()

        th = threading.Thread(target=waiter, daemon=True)
        th.start()
        return th, got, done

    def test_one_runs_others_queue_and_positions_shift(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AGENT_MAX_CONCURRENT", None)
            release, holders = _hold_slots(1)
            s2, s3 = [], []
            r2, r3 = threading.Event(), threading.Event()
            try:
                th2, got2, _ = self._start_waiter(s2, release_after=r2)
                self.assertTrue(_wait_until(lambda: s2 and s2[-1]["queued"]))
                th3, got3, _ = self._start_waiter(s3, release_after=r3)
                self.assertTrue(_wait_until(lambda: s3 and s3[-1]["queued"]))
                self.assertTrue(_wait_until(lambda: s2[-1]["queue_size"] == 2))
                self.assertEqual((s2[-1]["queue_position"], s2[-1]["queue_size"], s2[-1]["max_concurrent"]), (1, 2, 1))
                self.assertEqual((s3[-1]["queue_position"], s3[-1]["queue_size"]), (2, 2))
                self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 1)
                self.assertFalse(got2.is_set())
                self.assertFalse(got3.is_set())

                # Первая (выполняющаяся) задача завершилась: вторая получает слот, третья становится первой.
                release.set()
                self.assertTrue(got2.wait(3))
                self.assertFalse(s2[-1]["queued"])
                self.assertEqual(s2[-1]["queue_position"], 0)
                self.assertTrue(_wait_until(lambda: s3[-1]["queued"] and s3[-1]["queue_position"] == 1))
                self.assertEqual(s3[-1]["queue_size"], 1)
                self.assertFalse(got3.is_set())

                r2.set()
                self.assertTrue(got3.wait(3))
                self.assertFalse(s3[-1]["queued"])
                r3.set()
                th2.join(5)
                th3.join(5)
            finally:
                release.set(); r2.set(); r3.set()
                for t in holders:
                    t.join(5)
            self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 0)
            self.assertEqual(ollama_queue.QUEUE.snapshot()["waiting"], 0)

    def test_cancel_queued_task_shifts_following(self):
        with mock.patch.dict(os.environ, {"AGENT_MAX_CONCURRENT": "1"}):
            release, holders = _hold_slots(1)
            s2, s3 = [], []
            c2 = threading.Event()
            try:
                th2, got2, done2 = self._start_waiter(s2, cancel=c2)
                self.assertTrue(_wait_until(lambda: s2 and s2[-1]["queued"]))
                th3, got3, _ = self._start_waiter(s3)
                self.assertTrue(_wait_until(lambda: s3 and s3[-1]["queue_position"] == 2))
                c2.set()
                self.assertTrue(done2.wait(3))
                self.assertIn({"cancelled": True}, s2)
                self.assertFalse(got2.is_set())
                self.assertTrue(_wait_until(lambda: s3[-1]["queued"] and s3[-1]["queue_position"] == 1 and s3[-1]["queue_size"] == 1))
            finally:
                release.set()
                for t in holders:
                    t.join(5)
            th3.join(5)
            self.assertTrue(got3.is_set())
            self.assertFalse(s3[-1]["queued"])
            self.assertEqual(ollama_queue.QUEUE.snapshot()["active"], 0)
