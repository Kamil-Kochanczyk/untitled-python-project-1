import time

import redis

from untitled_python_project_1.celery import celery_app
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.redis import RedisClientWrapper

global_settings = GlobalSettings.get_global_settings()

r = redis.Redis(**RedisClientWrapper.get_redis_client_config())

KEY = "CELERYBEAT_HEALTHCHECK_TIMESTAMP"
TTL = 45


# celerybeat should make one of the workers update this key before it expires
# if it disappears, then it means that celerybeat isn't working or that workers aren't working
@celery_app.task
def dummy_healthcheck_task() -> None:
    r.set(KEY, str(int(time.time())), ex=TTL)
