"""Очередь обращений к локальной Ollama: не больше AGENT_MAX_CONCURRENT одновременных запросов.

Очередь стоит только вокруг реальных HTTP-запросов к Ollama (ollama_agent.chat и вызов
конструктора). Быстрые детерминированные правила сюда не попадают.
"""

import os
import threading
import time
from collections import deque

DEFAULT_MAX_CONCURRENT = 1
WAIT_POLL_SEC = 0.15
QUEUED_STAGE_PREFIX = "В очереди к ИИ"
RUNNING_STAGE = "Агент готовит правку в песочнице..."


class QueueCancelled(Exception):
    """Задача отменена пользователем, пока ждала свободный слот Ollama."""


def max_concurrent() -> int:
    raw = os.environ.get("AGENT_MAX_CONCURRENT", "")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_MAX_CONCURRENT
    return max(1, value)


class _Ticket:
    __slots__ = ("granted", "listener")

    def __init__(self):
        self.granted = False
        self.listener = None  # задача, которой сообщаем позицию в очереди


class OllamaQueue:
    def __init__(self):
        self._cond = threading.Condition()
        self._active = 0
        self._waiters = deque()

    def _grant_locked(self):
        limit = max_concurrent()
        while self._waiters and self._active < limit:
            ticket = self._waiters.popleft()
            ticket.granted = True
            self._active += 1

    def snapshot(self):
        with self._cond:
            limit = max_concurrent()
            return {
                "active": self._active,
                "waiting": len(self._waiters),
                "limit": limit,
                "free": max(0, limit - self._active),
            }

    def _snapshot_locked(self):
        """Состояние очереди для каждой ожидающей задачи: (listener, position, total, limit)."""
        limit = max_concurrent()
        total = len(self._waiters)
        return [
            (t.listener, i + 1, total, limit)
            for i, t in enumerate(self._waiters)
            if t.listener is not None
        ]

    def _notify(self, items):
        for listener, position, total, limit in items:
            try:
                listener(True, position, total, limit)
            except Exception:
                pass

    def _drop_waiter_locked(self, ticket):
        try:
            self._waiters.remove(ticket)
        except ValueError:
            pass

    def acquire(self, cancel_check=None, on_wait=None, listener=None):
        """Ждёт свободный слот. Возвращает тикет. Бросает QueueCancelled при отмене.

        listener(queued, position, total, limit) получает структурированное состояние очереди:
        при постановке в очередь и при каждом изменении позиций ожидающих, а после получения
        слота — (False, 0, ...).
        """
        with self._cond:
            self._grant_locked()
            if not self._waiters and self._active < max_concurrent():
                self._active += 1
                ticket = _Ticket()
                ticket.granted = True
                return ticket
            ticket = _Ticket()
            ticket.listener = listener
            self._waiters.append(ticket)
            items = self._snapshot_locked()
        # Новый ожидающий встал в конец: размер очереди вырос.
        self._notify(items)

        last_report = None
        while True:
            if cancel_check is not None and cancel_check():
                with self._cond:
                    if ticket.granted:
                        # Слот успел достаться нам одновременно с отменой: отдаём его дальше.
                        self._active = max(0, self._active - 1)
                    else:
                        self._drop_waiter_locked(ticket)
                    ticket.listener = None
                    self._grant_locked()
                    self._cond.notify_all()
                    items = self._snapshot_locked()
                # Задача ушла из очереди: стоявшие за ней сдвигаются вперёд.
                self._notify(items)
                if listener is not None:
                    try:
                        listener(False, 0, 0, max_concurrent())
                    except Exception:
                        pass
                raise QueueCancelled("Запрос к ИИ отменён во время ожидания в очереди.")
            with self._cond:
                self._grant_locked()
                if ticket.granted:
                    ticket.listener = None
                    self._cond.notify_all()
                    items = self._snapshot_locked()
                    granted = True
                else:
                    granted = False
            if granted:
                if listener is not None:
                    try:
                        listener(False, 0, 0, max_concurrent())
                    except Exception:
                        pass
                # Слот получен: оставшиеся в очереди сдвигаются вперёд.
                self._notify(items)
                return ticket
            with self._cond:
                try:
                    position = list(self._waiters).index(ticket) + 1
                except ValueError:
                    position = 1
                total = len(self._waiters)
                limit = max_concurrent()
                free = max(0, limit - self._active)
            if on_wait is not None:
                report = (position, total, free, limit)
                if report != last_report:
                    last_report = report
                    try:
                        on_wait(position, total, free, limit)
                    except Exception:
                        pass
            with self._cond:
                if not ticket.granted:
                    self._cond.wait(timeout=WAIT_POLL_SEC)

    def release(self, ticket=None):
        with self._cond:
            self._active = max(0, self._active - 1)
            self._grant_locked()
            self._cond.notify_all()
            items = self._snapshot_locked()
        # Слот освободился: ожидающие сдвигаются вперёд.
        self._notify(items)


QUEUE = OllamaQueue()

_tls = threading.local()


def bind_job(cancel_check=None, on_stage=None, refresh_files=None, on_queue=None):
    """Привязывает текущий поток агента к задаче: отмена, стадия и перечитывание файлов.

    on_queue(info) получает структурированное состояние очереди:
    {"queued": bool, "queue_position": int, "queue_size": int, "max_concurrent": int}.
    """
    _tls.cancel_check = cancel_check
    _tls.on_stage = on_stage
    _tls.on_queue = on_queue
    _tls.refresh_files = refresh_files
    _tls.refreshed = None
    _tls.depth = 0
    _tls.waited = False


def unbind_job():
    for name in ("cancel_check", "on_stage", "refresh_files", "on_queue"):
        if hasattr(_tls, name):
            setattr(_tls, name, None)
    _tls.depth = 0


def queued_stage_text(position: int, total: int) -> str:
    position = max(1, int(position or 1))
    total = max(position, int(total or position))
    return f"{QUEUED_STAGE_PREFIX}: позиция {position} из {total}..."


def job_waited() -> bool:
    return bool(getattr(_tls, "waited", False))


def refreshed_files():
    """Файлы сайта, перечитанные после ожидания в очереди (или None, если ожидания не было)."""
    return getattr(_tls, "refreshed", None)


def refresh_after_wait():
    """Вызывается сразу после получения слота: если задача ждала, перечитывает файлы сайта."""
    if not getattr(_tls, "waited", False):
        return None
    refresh = getattr(_tls, "refresh_files", None)
    if refresh is None:
        return None
    try:
        files = refresh()
    except Exception:
        return None
    if isinstance(files, dict):
        _tls.refreshed = files
        return files
    return None


class ollama_slot:
    """Контекстный менеджер одного слота Ollama. Повторный вход в том же потоке не занимает второй слот."""

    def __enter__(self):
        depth = getattr(_tls, "depth", 0)
        if depth:
            _tls.depth = depth + 1
            self._outer = False
            return self
        self._outer = True
        cancel_check = getattr(_tls, "cancel_check", None)
        on_stage = getattr(_tls, "on_stage", None)
        on_queue = getattr(_tls, "on_queue", None)
        waited = {"v": False}
        state_lock = threading.Lock()
        finished_wait = {"v": False}

        def _report_queue(queued, position, total, limit):
            if on_queue is None:
                return
            try:
                on_queue({
                    "queued": bool(queued),
                    "queue_position": int(position) if queued else 0,
                    "queue_size": int(total) if queued else 0,
                    "max_concurrent": int(limit),
                })
            except Exception:
                pass

        def _on_wait(position, total, free, limit):
            with state_lock:
                if finished_wait["v"]:
                    return
                waited["v"] = True
                _tls.waited = True
                if on_stage is not None:
                    try:
                        on_stage(queued_stage_text(position, total))
                    except Exception:
                        pass

        def _listener(queued, position, total, limit):
            with state_lock:
                if finished_wait["v"]:
                    return
                if queued:
                    waited["v"] = True
                    _tls.waited = True
                    if on_stage is not None:
                        try:
                            on_stage(queued_stage_text(position, total))
                        except Exception:
                            pass
                _report_queue(queued, position, total, limit)

        try:
            self._ticket = QUEUE.acquire(
                cancel_check=cancel_check,
                on_wait=_on_wait,
                listener=_listener if on_queue is not None else None,
            )
        except QueueCancelled:
            with state_lock:
                finished_wait["v"] = True
            raise
        _tls.depth = 1
        with state_lock:
            finished_wait["v"] = True
            if waited["v"]:
                # Слот получен: UI сразу переходит в обычный рабочий статус.
                _report_queue(False, 0, 0, max_concurrent())
                if on_stage is not None:
                    try:
                        on_stage(RUNNING_STAGE)
                    except Exception:
                        pass
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self._outer:
            _tls.depth = max(0, getattr(_tls, "depth", 1) - 1)
            return False
        _tls.depth = 0
        QUEUE.release(getattr(self, "_ticket", None))
        return False
