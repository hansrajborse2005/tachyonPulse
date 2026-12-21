




import psutil
import time
from datetime import datetime, timezone


def get_process_tree(root_pid):
    """Get the target process and all its child processes."""

    try:
        root = psutil.Process(root_pid)
        return [root] + root.children(recursive=True)

    except psutil.NoSuchProcess:
        return []


def get_process_tree_stats(root_pid, interval=1.0):
    """Measure CPU, memory and threads for a process tree."""

    processes = get_process_tree(root_pid)

    if not processes:
        raise psutil.NoSuchProcess(pid=root_pid)

    root_process = processes[0]
    valid_processes = []

    # Prime CPU measurements.
    for process in processes:
        try:
            process.cpu_percent(interval=None)
            valid_processes.append(process)

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    # Wait for the CPU measurement interval.
    time.sleep(interval)

    # Ensure the target process is still alive.
    if not root_process.is_running():
        raise psutil.NoSuchProcess(pid=root_pid)

    process_details = []

    total_cpu = 0.0
    total_memory = 0
    total_threads = 0

    for process in valid_processes:
        try:
            cpu = process.cpu_percent(interval=None)
            memory = process.memory_info().rss
            threads = process.num_threads()

            total_cpu += cpu
            total_memory += memory
            total_threads += threads

            process_details.append({
                "pid": process.pid,
                "cpu_usage": round(cpu, 2),
                "memory_mb": round(
                    memory / (1024 * 1024), 2
                ),
                "threads": threads,
                "status": process.status()
            })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if not process_details:
        raise psutil.NoSuchProcess(pid=root_pid)

    return {
        "target_pid": root_pid,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_cpu_usage": round(total_cpu, 2),
        "total_memory_mb": round(
            total_memory / (1024 * 1024), 2
        ),
        "total_threads": total_threads,
        "process_count": len(process_details),
        "processes": process_details
    }


def monitor_process(pid):
    """Continuously monitor a process from the terminal."""

    print("\n======================================")
    print("       TACHYONPULSE MONITOR")
    print("======================================")
    print("Target PID:", pid)
    print("Press CTRL+C to stop monitoring")

    try:
        while True:
            stats = get_process_tree_stats(pid, interval=1.0)

            print("\n======================================")
            print("       LIVE SYSTEM MONITOR")
            print("======================================")

            for process in stats["processes"]:
                print("\nPID:", process["pid"])
                print("CPU Usage:", process["cpu_usage"], "%")
                print("Memory:", process["memory_mb"], "MB")
                print("Threads:", process["threads"])
                print("Status:", process["status"])

            print("\nTOTAL CPU:", stats["total_cpu_usage"], "%")
            print("TOTAL MEMORY:", stats["total_memory_mb"], "MB")
            print("TOTAL THREADS:", stats["total_threads"])
            print("PROCESS COUNT:", stats["process_count"])

    except psutil.NoSuchProcess:
        print("Target process has stopped.")

    except KeyboardInterrupt:
        print("\nMonitoring stopped.")


if __name__ == "__main__":
    try:
        pid = int(input("Enter Target Process PID: "))
        monitor_process(pid)

    except ValueError:
        print("Please enter a valid PID.")
