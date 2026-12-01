"""Web performance load tests for the BLE Passive Identifier web UI.

Scenario (mirrors web/static/index.html user flows):

    Observer  - opens the main screen, polls /api/stats and /api/devices,
                then opens a device screen and loads its packets with I/Q
                plots (the heaviest endpoint).
    Operator  - occasionally pauses/resumes the capture and exports a
                dataset ZIP (write/control endpoints).

Load profile is defined by BleLoadShape (staged ramp), every parameter can
be overridden from the CLI, e.g.:

    locust -f perf/locustfile.py --headless -u 100 -r 10 -t 2m \
        --host http://localhost:5000 --csv perf/results/run1
"""

import random

from locust import HttpUser, LoadTestShape, between, task


class BleObserver(HttpUser):
    """Typical viewer of the capture dashboard."""

    weight = 9
    wait_time = between(1, 3)  # think time between actions, seconds

    @task(3)
    def main_screen(self):
        self.client.get("/", name="GET / (index.html)")
        self.client.get("/api/stats", name="GET /api/stats")
        self.client.get("/api/devices", name="GET /api/devices")

    @task(1)
    def device_screen(self):
        with self.client.get(
            "/api/devices", name="GET /api/devices", catch_response=True
        ) as resp:
            if resp.status_code != 200:
                return
            devices = resp.json()
        if not devices:
            return
        mac = random.choice(devices)["mac"]
        with self.client.get(
            f"/api/devices/{mac}/packets?with_iq=true",
            name="GET /api/devices/{mac}/packets?with_iq=true",
            catch_response=True,
        ) as resp:
            if resp.status_code == 404:
                # device rolled out of the capped store between the list and
                # detail requests (expected in live capture, not a server bug)
                resp.success()


class BleOperator(HttpUser):
    """Occasional control actions: pause/resume, dataset export."""

    weight = 1
    wait_time = between(5, 15)

    @task(1)
    def pause_resume(self):
        self.client.post("/api/control/pause", name="POST /api/control/pause")
        self.client.post("/api/control/resume", name="POST /api/control/resume")

    @task(1)
    def export_dataset(self):
        with self.client.get(
            "/api/devices", name="GET /api/devices", catch_response=True
        ) as resp:
            if resp.status_code != 200:
                return
            devices = resp.json()
        if not devices:
            return
        macs = [d["mac"] for d in random.sample(devices, min(2, len(devices)))]
        with self.client.post(
            "/api/export",
            json={"macs": macs},
            name="POST /api/export",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                if resp.headers.get("content-type", "").startswith("application/zip"):
                    resp.success()
                else:
                    resp.failure("export did not return a ZIP")


class BleLoadShape(LoadTestShape):
    """Staged load: warm-up -> ramp -> peak -> drain.

    Time is in seconds, users is the concurrent user count (spawn rate is
    implicit in the stage durations). Override with CLI flags when needed.
    """

    stages = [
        {"duration": 20, "users": 5, "spawn_rate": 1},    # warm-up
        {"duration": 60, "users": 30, "spawn_rate": 2},   # ramp
        {"duration": 60, "users": 60, "spawn_rate": 5},   # peak
        {"duration": 30, "users": 0, "spawn_rate": 5},    # drain
    ]

    def tick(self):
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time < stage["duration"]:
                return stage["users"], stage["spawn_rate"]
            run_time -= stage["duration"]
        return None
