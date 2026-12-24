"""Очередь обращений к локальной Ollama: не больше AGENT_MAX_CONCURRENT одновременных запросов.

Очередь стоит только вокруг реальных HTTP-запросов к Ollama (ollama_agent.chat и вызов
конструктора). Быстрые детерминированные правила сюда не попадают.
"""

import os
import threading
import time
from collections import deque

DEFAULT_MAX_CONCURRENT = 3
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
    __slots__ = ("granted",)

    def __init__(self):
        self.granted = False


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

    def _drop_waiter_locked(self, ticket):
        try:
            self._waiters.remove(ticket)
        except ValueError:
            pass

    def acquire(self, cancel_check=None, on_wait=None):
        """Ждёт свободный слот. Возвращает тикет. Бросает QueueCancelled при отмене."""
        with self._cond:
            self._grant_locked()
            if not self._waiters and self._active < max_concurrent():
                self._active += 1
                ticket = _Ticket()
                ticket.granted = True
                return ticket
            ticket = _Ticket()
            self._waiters.append(ticket)

        last_report = None
        while True:
            if cancel_check is not None and cancel_check():
                with self._cond:
                    if ticket.granted:
                        # Слот успел достаться нам одновременно с отменой: отдаём его дальше.
                        self._active = max(0, self._active - 1)
                    else:
                        self._drop_waiter_locked(ticket)
                    self._grant_locked()
                    self._cond.notify_all()
                raise QueueCancelled("Запрос к ИИ отменён во время ожидания в очереди.")
            with self._cond:
                self._grant_locked()
                if ticket.granted:
                    self._cond.notify_all()
                    return ticket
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


QUEUE = OllamaQueue()

_tls = threading.local()


def bind_job(cancel_check=None, on_stage=None, refresh_files=None):
    """Привязывает текущий поток агента к задаче: отмена, стадия и перечитывание файлов."""
    _tls.cancel_check = cancel_check
    _tls.on_stage = on_stage
    _tls.refresh_files = refresh_files
    _tls.refreshed = None
    _tls.depth = 0
    _tls.waited = False


def unbind_job():
    for name in ("cancel_check", "on_stage", "refresh_files"):
        if hasattr(_tls, name):
            setattr(_tls, name, None)
    _tls.depth = 0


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
        waited = {"v": False}

        def _on_wait(position, total, free, limit):
            waited["v"] = True
            _tls.waited = True
            if on_stage is not None:
                on_stage(f"{QUEUED_STAGE_PREFIX} (позиция {position} из {total}, свободно {free} из {limit})...")

        try:
            self._ticket = QUEUE.acquire(cancel_check=cancel_check, on_wait=_on_wait)
        except QueueCancelled:
            raise
        _tls.depth = 1
        if waited["v"]:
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
