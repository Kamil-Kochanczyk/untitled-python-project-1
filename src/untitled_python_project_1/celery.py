from celery import Celery
from celery.utils.log import get_task_logger

from untitled_python_project_1.config import GlobalSettings

# this object registers tasks to communicate through a message broker to worker processes
# worker processes also use this object to know what files to import to find the code for their tasks
# when Python app starts runnning, this object can communicate registered tasks through the message broker to the workers
# if workers live on a different machine, they can still connect over network to the message broker
# but they still need their own local copy of the source code so that they know the code for the tasks

celery_app = Celery(
    "upp1",
    broker=GlobalSettings.get_global_settings().get_redis_url,
    include=[
        "untitled_python_project_1.tasks.cleanup",
        "untitled_python_project_1.tasks.healthcheck",
    ],
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "cleanup-expired_session_families-every_minute": {
            "task": "untitled_python_project_1.tasks.cleanup.clean_expired_session_families",
            "schedule": 60.0,
        },
        "cleanup-revoked_session_families-every_minute": {
            "task": "untitled_python_project_1.tasks.cleanup.clean_revoked_session_families",
            "schedule": 60.0,
        },
        "cleanup-successors_after_grace_period-every-10-seconds": {
            "task": "untitled_python_project_1.tasks.cleanup.clean_successors_after_grace_period",
            "schedule": 10.0,
        },
        "healthcheck-dummy_healthcheck_task-every-halfminute": {
            "task": "untitled_python_project_1.tasks.healthcheck.dummy_healthcheck_task",
            "schedule": 30.0,
        },
    },
)

celery_logger = get_task_logger(__name__)
