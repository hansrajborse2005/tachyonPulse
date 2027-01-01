

import threading
import time

import psutil

from monitor import get_process_tree_stats
from database import save_alert


class MonitoringManager:
    """Manage multiple background process-monitoring sessions and alerts."""

    CPU_WARNING = 80.0
    CPU_CRITICAL = 95.0

    MEMORY_WARNING = 1024.0
    MEMORY_CRITICAL = 2048.0

    ALERT_COOLDOWN = 60.0

    def __init__(self):
        self._sessions = {}
        self._lock = threading.Lock()
        self._last_alert_times = {}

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

    def _check_thresholds(self, pid, stats):
        """Check CPU and memory usage and save alerts when thresholds are exceeded."""

        metrics = [
            {
                "name": "cpu",
                "value": stats.get("total_cpu_usage", 0),
                "warning": self.CPU_WARNING,
                "critical": self.CPU_CRITICAL,
                "unit": "%"
            },
            {
                "name": "memory",
                "value": stats.get("total_memory_mb", 0),
                "warning": self.MEMORY_WARNING,
                "critical": self.MEMORY_CRITICAL,
                "unit": "MB"
            }
        ]

        now = time.monotonic()

        for metric in metrics:
            value = metric["value"]

            if value >= metric["critical"]:
                severity = "critical"
                threshold = metric["critical"]

            elif value >= metric["warning"]:
                severity = "warning"
                threshold = metric["warning"]

            else:
                continue

            alert_key = (pid, metric["name"])

            with self._lock:
                last_alert = self._last_alert_times.get(alert_key, 0)

                if now - last_alert < self.ALERT_COOLDOWN:
                    continue

                self._last_alert_times[alert_key] = now

            message = (
                f"{metric['name'].upper()} usage is {value:.2f}"
                f"{metric['unit']} ({severity}). "
                f"Threshold: {threshold:.2f}{metric['unit']}."
            )

            try:
                save_alert(
                    pid=pid,
                    metric=metric["name"],
                    severity=severity,
                    value=value,
                    threshold=threshold,
                    message=message
                )

            except Exception as exc:
                print(f"Failed to save performance alert for PID {pid}: {exc}")

    def _monitor_loop(self, pid, interval, stop_event, save_callback):
        """Collect samples, check thresholds, and save data until monitoring stops."""

        try:
            while not stop_event.is_set():
                stats = get_process_tree_stats(
                    pid,
                    interval=1.0
                )

                if stop_event.is_set():
                    break

                save_callback(pid, stats)

                self._check_thresholds(pid, stats)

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
