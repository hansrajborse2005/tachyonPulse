


from fastapi import FastAPI, Query
import time
import math

app = FastAPI(title="Target Application")


@app.get("/")
def home():
    return {"message": "Target application is running"}


@app.get("/slow")
def slow_task():
    time.sleep(5)

    return {
        "task": "Slow task",
        "message": "Completed after 5 seconds"
    }


@app.get("/cpu")
def cpu_task(duration: int = Query(default=5, ge=1, le=15)):
    start_time = time.perf_counter()
    iterations = 0

    while time.perf_counter() - start_time < duration:
        for i in range(10000):
            math.sqrt(i * i + 1)
            iterations += 1

    elapsed = time.perf_counter() - start_time

    return {
        "task": "CPU intensive task",
        "duration_seconds": round(elapsed, 2),
        "iterations": iterations,
        "message": "CPU workload completed"
    }
