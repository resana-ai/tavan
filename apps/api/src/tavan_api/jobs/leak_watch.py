"""CronJob entrypoint: `python -m tavan_api.jobs.leak_watch`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["leak_watch"].doc

if __name__ == "__main__":
    entrypoint("leak_watch")
