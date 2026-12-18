"""CronJob entrypoint: `python -m tavan_api.jobs.retention`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["retention"].doc

if __name__ == "__main__":
    entrypoint("retention")
