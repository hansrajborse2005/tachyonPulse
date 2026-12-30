
import threading

import psutil

from monitor import get_process_tree_stats


class MonitoringManager:
    """Manage multiple background process-monitoring sessions."""

    def __init__(self):
        self._sessions = {}
        self._lock = threading.Lock()

    def start(self, pid, interval, save_callback):
        """Start monitoring a process in its own background thread."""

        try:
            process = psutil.Process(pid)

            if not process.is_running() or process.status() == psutil.STATUS_ZOMBIE:
                raise psutil.NoSuchProcess(pid)

        except psutil.NoSuchProcess:
            raise

        with self._lock:
            existing = self._sessions.get(pid)

            if existing and existing["thread"].is_alive():
                return False, existing["status"]

            stop_event = threading.Event()

            session = {
                "status": "running",
                "interval": interval,
                "error": None,
                "stop_event": stop_event,
                "thread": None
            }

            thread = threading.Thread(
                target=self._monitor_loop,
                args=(pid, interval, stop_event, save_callback),
                daemon=True,
                name=f"TachyonPulse-Monitor-{pid}"
            )

            session["thread"] = thread
            self._sessions[pid] = session

            thread.start()

            return True, "running"

    def _monitor_loop(self, pid, interval, stop_event, save_callback):
        """Collect and save samples until monitoring stops."""

        try:
            while not stop_event.is_set():
                stats = get_process_tree_stats(
                    pid,
                    interval=1.0
                )

                if stop_event.is_set():
                    break

                save_callback(pid, stats)

                if stop_event.wait(max(0.0, interval - 1.0)):
                    break

        except psutil.NoSuchProcess:
            with self._lock:
                session = self._sessions.get(pid)
                if session:
                    session["status"] = "stopped"
                    session["error"] = "Target process not found"

        except psutil.AccessDenied:
            with self._lock:
                session = self._sessions.get(pid)
                if session:
                    session["status"] = "error"
                    session["error"] = "Access denied to target process"

        except Exception as exc:
            with self._lock:
                session = self._sessions.get(pid)
                if session:
                    session["status"] = "error"
                    session["error"] = str(exc)

        finally:
            with self._lock:
                session = self._sessions.get(pid)

                if session and session["status"] in ("running", "stopping"):
                    session["status"] = "stopped"

    def stop(self, pid):
        """Request a monitoring session to stop."""

        with self._lock:
            session = self._sessions.get(pid)

            if not session:
                return False, "not_found"

            if session["status"] in ("stopped", "error"):
                return True, session["status"]

            session["status"] = "stopping"
            session["stop_event"].set()
            thread = session["thread"]

        thread.join(timeout=3)

        with self._lock:
            if not thread.is_alive():
                if session["status"] == "stopping":
                    session["status"] = "stopped"

            return True, session["status"]

    def get_status(self, pid):
        """Return the status of one monitoring session."""

        with self._lock:
            session = self._sessions.get(pid)

            if not session:
                return {
                    "target_pid": pid,
                    "status": "not_found",
                    "interval_seconds": None,
                    "error": None
                }

            return {
                "target_pid": pid,
                "status": session["status"],
                "interval_seconds": session["interval"],
                "error": session["error"]
            }

    def get_all_statuses(self):
        """Return the status of every known monitoring session."""

        with self._lock:
            return [
                {
                    "target_pid": pid,
                    "status": session["status"],
                    "interval_seconds": session["interval"],
                    "error": session["error"]
                }
                for pid, session in self._sessions.items()
            ]


monitoring_manager = MonitoringManager()