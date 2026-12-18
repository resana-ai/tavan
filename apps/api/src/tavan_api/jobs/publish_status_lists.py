"""CronJob entrypoint: `python -m tavan_api.jobs.publish_status_lists`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["publish_status_lists"].doc

if __name__ == "__main__":
    entrypoint("publish_status_lists")
