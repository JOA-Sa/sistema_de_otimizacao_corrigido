"""Shared background-task support for views that use Tkinter widgets."""

import logging
import queue
import threading

import customtkinter as ctk


LOGGER = logging.getLogger(__name__)


class AsyncCTkFrame(ctk.CTkFrame):
    """Run blocking work off the UI thread and deliver results on the UI thread."""

    _RESULT_POLL_MS = 100

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._async_closed = False
        self._async_lock = threading.Lock()
        self._async_tasks = queue.Queue()
        self._async_results = queue.Queue()
        self._async_running_keys = set()
        self._async_worker = None
        self._async_after_id = None

    def run_in_background(
        self,
        work,
        on_success=None,
        on_error=None,
        *,
        key=None,
    ) -> bool:
        """Queue one task; callbacks are always invoked by Tk's UI event loop."""
        task_key = key if key is not None else object()

        with self._async_lock:
            if self._async_closed or task_key in self._async_running_keys:
                return False

            self._async_running_keys.add(task_key)
            self._async_tasks.put((task_key, work, on_success, on_error))

            if self._async_worker is None or not self._async_worker.is_alive():
                self._async_worker = threading.Thread(
                    target=self._async_worker_loop,
                    name=f"{type(self).__name__}-worker",
                    daemon=True,
                )
                self._async_worker.start()

        self._ensure_async_poll()
        return True

    def _ensure_async_poll(self):
        if not self._async_closed and self._async_after_id is None:
            self._async_after_id = self.after(
                self._RESULT_POLL_MS, self._process_async_results
            )

    def _async_worker_loop(self):
        while True:
            with self._async_lock:
                if self._async_closed:
                    self._async_worker = None
                    return

                try:
                    task = self._async_tasks.get_nowait()
                except queue.Empty:
                    # Coordinate the idle exit with submissions so no task is
                    # left queued after the worker decides to stop.
                    self._async_worker = None
                    return

            task_key, work, on_success, on_error = task
            try:
                result = work()
            except Exception as exc:
                self._async_results.put(
                    (task_key, False, exc, on_success, on_error)
                )
            else:
                self._async_results.put(
                    (task_key, True, result, on_success, on_error)
                )

    def _process_async_results(self):
        if self._async_closed:
            return

        for _ in range(32):
            try:
                task_key, succeeded, value, on_success, on_error = (
                    self._async_results.get_nowait()
                )
            except queue.Empty:
                break

            with self._async_lock:
                self._async_running_keys.discard(task_key)

            callback = on_success if succeeded else on_error
            if callback is None:
                if not succeeded:
                    LOGGER.error(
                        "Background task failed in %s: %s",
                        type(self).__name__,
                        value,
                    )
                continue

            try:
                callback(value)
            except Exception:
                LOGGER.exception(
                    "Background task callback failed in %s",
                    type(self).__name__,
                )

        if self._async_closed:
            return

        with self._async_lock:
            has_pending_tasks = bool(self._async_running_keys)

        if has_pending_tasks:
            self._async_after_id = self.after(
                self._RESULT_POLL_MS, self._process_async_results
            )
        else:
            self._async_after_id = None

    def destroy(self):
        if self._async_closed:
            return

        self._async_closed = True
        with self._async_lock:
            while True:
                try:
                    self._async_tasks.get_nowait()
                except queue.Empty:
                    break
            self._async_running_keys.clear()

        if self._async_after_id is not None:
            try:
                self.after_cancel(self._async_after_id)
            except Exception:
                pass
            self._async_after_id = None

        super().destroy()
