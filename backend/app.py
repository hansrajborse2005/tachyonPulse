





from collections import defaultdict, deque
from threading import Lock
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import psutil

from monitor import get_process_tree_stats
from monitoring_service import monitoring_manager
from database import initialize_database, save_sample, get_samples


# ------------------------------------------
# APPLICATION INITIALIZATION
# ------------------------------------------

app = FastAPI(title="TachyonPulse")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

# ------------------------------------------
# DASHBOARD STATIC FILES
# ------------------------------------------

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)

# ------------------------------------------
# DATABASE INITIALIZATION
# ------------------------------------------

initialize_database()


# ------------------------------------------
# IN-MEMORY MONITORING HISTORY
# ------------------------------------------

monitoring_history = defaultdict(
    lambda: deque(maxlen=100)
)

history_lock = Lock()


def save_monitoring_sample(pid, stats):
    """Save monitoring samples in memory and SQLite."""

    save_sample(pid, stats)

    with history_lock:
        monitoring_history[pid].append(stats)


# ------------------------------------------
# BASIC API ENDPOINTS
# ------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to TachyonPulse",
        "status": "Running successfully"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/system")
def system_info():
    return {
        "cpu_usage": psutil.cpu_percent(interval=1),
        "memory_usage": psutil.virtual_memory().percent,
        "cpu_cores": psutil.cpu_count()
    }

@app.get("/processes")
def list_processes():
    processes = []

    for process in psutil.process_iter(
        ["pid", "name", "status", "username"]
    ):
        try:
            info = process.info

            memory_mb = process.memory_info().rss / (1024 * 1024)

            processes.append({
                "pid": info["pid"],
                "name": info["name"] or "Unknown",
                "status": info["status"],
                "username": info["username"],
                "memory_mb": round(memory_mb, 2)
            })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    processes.sort(key=lambda item: (item["name"] or "").lower())

    return {
        "total_processes": len(processes),
        "processes": processes
    }



# ------------------------------------------
# DASHBOARD ROUTE
# ------------------------------------------

@app.get("/dashboard")
def dashboard():
    dashboard_file = STATIC_DIR / "index.html"

    if not dashboard_file.is_file():
        raise HTTPException(
            status_code=404,
            detail="Dashboard HTML file not found"
        )

    return FileResponse(dashboard_file)


# ------------------------------------------
# PROCESS MONITORING
# ------------------------------------------

@app.get("/monitor/{pid}")
def monitor_target(pid: int):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    try:
        stats = get_process_tree_stats(pid, interval=1.0)
        save_monitoring_sample(pid, stats)
        return stats

    except psutil.NoSuchProcess:
        raise HTTPException(
            status_code=404,
            detail="Target process not found"
        )

    except psutil.AccessDenied:
        raise HTTPException(
            status_code=403,
            detail="Access denied to target process"
        )


# ------------------------------------------
# LIVE MONITORING
# ------------------------------------------

@app.get("/monitor/{pid}/live")
def live_monitor(
    pid: int,
    samples: int = Query(default=5, ge=1, le=30),
    interval: float = Query(default=1.0, ge=0.2, le=5.0)
):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    collected_samples = []
    process_status = "running"

    for _ in range(samples):
        try:
            stats = get_process_tree_stats(
                pid,
                interval=interval
            )

            save_monitoring_sample(pid, stats)
            collected_samples.append(stats)

        except psutil.NoSuchProcess:
            process_status = "stopped"
            break

        except psutil.AccessDenied:
            raise HTTPException(
                status_code=403,
                detail="Access denied to target process"
            )

    if not collected_samples:
        raise HTTPException(
            status_code=404,
            detail="Target process not found or has stopped"
        )

    return {
        "target_pid": pid,
        "status": process_status,
        "samples_collected": len(collected_samples),
        "interval_seconds": interval,
        "samples": collected_samples
    }


# ------------------------------------------
# PERSISTENT MONITORING HISTORY
# ------------------------------------------

@app.get("/monitor/{pid}/history")
def monitor_history(
    pid: int,
    limit: int = Query(default=20, ge=1, le=100)
):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    total, samples = get_samples(pid, limit)

    return {
        "target_pid": pid,
        "total_samples": total,
        "samples": samples
    }


# ------------------------------------------
# BACKGROUND MONITORING
# ------------------------------------------

@app.post("/monitor/{pid}/start")
def start_background_monitor(
    pid: int,
    interval: float = Query(default=2.0, ge=1.0, le=60.0)
):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    try:
        started, status = monitoring_manager.start(
            pid,
            interval,
            save_monitoring_sample
        )

        return {
            "target_pid": pid,
            "started": started,
            "status": status,
            "interval_seconds": interval
        }

    except psutil.NoSuchProcess:
        raise HTTPException(
            status_code=404,
            detail="Target process not found"
        )

    except psutil.AccessDenied:
        raise HTTPException(
            status_code=403,
            detail="Access denied to target process"
        )


@app.post("/monitor/{pid}/stop")
def stop_background_monitor(pid: int):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    found, status = monitoring_manager.stop(pid)

    if not found:
        raise HTTPException(
            status_code=404,
            detail="No monitoring session found for this PID"
        )

    return {
        "target_pid": pid,
        "status": status,
        "message": "Stop request processed"
    }


@app.get("/monitor/{pid}/status")
def background_monitor_status(pid: int):

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    return monitoring_manager.get_status(pid)
