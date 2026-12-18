"""CronJob entrypoint: `python -m tavan_api.jobs.auto_submit`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["auto_submit"].doc

if __name__ == "__main__":
    entrypoint("auto_submit")
