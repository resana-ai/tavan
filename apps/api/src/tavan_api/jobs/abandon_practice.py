"""CronJob entrypoint: `python -m tavan_api.jobs.abandon_practice`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["abandon_practice"].doc

if __name__ == "__main__":
    entrypoint("abandon_practice")
