


from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Query
import psutil

from monitor import get_process_tree_stats


app = FastAPI(title="TachyonPulse")


# Store the latest 100 monitoring samples per target PID.
monitoring_history = defaultdict(
    lambda: deque(maxlen=100)
)


def save_monitoring_sample(pid, stats):
    """Save one monitoring sample in memory."""

    monitoring_history[pid].append(stats)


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


@app.get("/monitor/{pid}/live")
def live_monitor(
    pid: int,
    samples: int = Query(default=5, ge=1, le=30),
    interval: float = Query(default=1.0, ge=0.2, le=5.0)
):
    """Collect multiple monitoring samples."""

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


@app.get("/monitor/{pid}/history")
def monitor_history(
    pid: int,
    limit: int = Query(default=20, ge=1, le=100)
):
    """Return previously collected monitoring samples."""

    if pid <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid process ID"
        )

    history = list(monitoring_history.get(pid, []))

    return {
        "target_pid": pid,
        "total_samples": len(history),
        "samples": history[-limit:]
    }
