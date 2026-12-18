import os
import time
import redis

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
STREAM = "rentals"
GROUP = "notifier"
CONSUMER = "notifier-1"

r = redis.Redis.from_url(REDIS_URL)

try:
    r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
except redis.ResponseError:
    pass

print(f"[notifier] subscribed to {STREAM}", flush=True)

while True:
    try:
        msgs = r.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=10, block=1000)
        if msgs:
            for _stream, entries in msgs:
                for entry_id, fields in entries:
                    data = fields.get(b"event", b"").decode("utf-8", errors="replace")
                    ascii_data = data.encode("ascii", errors="ignore").decode("ascii")
                    print(f"[notifier] event: {ascii_data}", flush=True)
                    r.xack(STREAM, GROUP, entry_id)
    except Exception as e:
        print(f"[notifier] error: {e}", flush=True)
        time.sleep(1)