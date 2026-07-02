"""
Load Test — ISP OTP Platform
Run: locust -f tests/load/locustfile.py --host=http://localhost:8000 --users=100 --spawn-rate=10

Tests realistic ISP workload:
- 70% customer OTP flows
- 20% admin dashboard polling
- 10% API health checks
"""
from locust import HttpUser, TaskSet, task, between, events
import random
import string
import json


def random_email():
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    return f"loadtest_{suffix}@example.com"


def random_phone():
    number = "".join(random.choices(string.digits, k=9))
    return f"+254{number}"


class CustomerOTPFlow(TaskSet):
    """Simulate complete customer OTP authentication flow."""

    def on_start(self):
        """Register a test user before running tasks."""
        email = random_email()
        phone = random_phone()
        self.email = email
        self.phone = phone
        self.access_token = None

        # Register
        resp = self.client.post("/api/v1/users/register", json={
            "email": email,
            "phone": phone,
            "first_name": "Load",
            "last_name": "Test",
            "password": "LoadTest@12345!",
        }, catch_response=True)

        if resp.status_code not in (200, 201, 409):
            resp.failure(f"Registration failed: {resp.status_code}")

    @task(5)
    def initiate_login(self):
        """Step 1: initiate login and receive OTP."""
        with self.client.post(
            "/api/v1/auth/login/initiate",
            json={
                "identifier": self.email,
                "password": "LoadTest@12345!",
                "channel": "email",
            },
            catch_response=True,
            name="/api/v1/auth/login/initiate",
        ) as resp:
            if resp.status_code == 200:
                data = resp.json()
                self.otp_request_id = data.get("otp_request_id")
                resp.success()
            elif resp.status_code == 429:
                resp.success()  # Expected under load
            else:
                resp.failure(f"Login initiate failed: {resp.status_code}")

    @task(2)
    def health_check(self):
        """Health probe."""
        self.client.get("/health/live", name="/health/live")

    @task(1)
    def get_user_profile(self):
        """Get user profile (requires auth)."""
        if not self.access_token:
            return
        with self.client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {self.access_token}"},
            catch_response=True,
            name="/api/v1/users/me",
        ) as resp:
            if resp.status_code in (200, 401):
                resp.success()
            else:
                resp.failure(f"Profile failed: {resp.status_code}")


class AdminDashboardUser(TaskSet):
    """Simulate admin polling dashboard."""

    def on_start(self):
        self.access_token = None
        # Admin would normally authenticate here
        # Simulated for load test
        self.headers = {}

    @task(3)
    def check_dashboard(self):
        self.client.get(
            "/api/v1/admin/dashboard",
            headers=self.headers,
            name="/api/v1/admin/dashboard",
        )

    @task(2)
    def check_audit_logs(self):
        self.client.get(
            "/api/v1/admin/audit-logs?page=1",
            headers=self.headers,
            name="/api/v1/admin/audit-logs",
        )

    @task(1)
    def check_users(self):
        self.client.get(
            "/api/v1/admin/users?page=1",
            headers=self.headers,
            name="/api/v1/admin/users",
        )


class CustomerUser(HttpUser):
    tasks = [CustomerOTPFlow]
    wait_time = between(1, 5)
    weight = 70


class AdminUser(HttpUser):
    tasks = [AdminDashboardUser]
    wait_time = between(5, 15)
    weight = 20


class HealthCheckUser(HttpUser):
    """Simulates monitoring probes."""
    wait_time = between(15, 30)
    weight = 10

    @task
    def health(self):
        self.client.get("/health")

    @task
    def liveness(self):
        self.client.get("/health/live")


# Custom event handlers for tracking
@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    if exception:
        print(f"[FAIL] {request_type} {name}: {exception}")


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    print("=" * 60)
    print("ISP OTP Platform Load Test Started")
    print(f"Target: {environment.host}")
    print("=" * 60)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    print("\n" + "=" * 60)
    print("Load Test Completed")
    stats = environment.stats.total
    print(f"Total Requests: {stats.num_requests}")
    print(f"Total Failures: {stats.num_failures}")
    print(f"Failure Rate:   {stats.fail_ratio * 100:.1f}%")
    print(f"Avg Response:   {stats.avg_response_time:.0f}ms")
    print(f"P95 Response:   {stats.get_response_time_percentile(0.95):.0f}ms")
    print("=" * 60)
