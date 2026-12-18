"""CronJob entrypoint: `python -m tavan_api.jobs.badge_expiry`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["badge_expiry"].doc

if __name__ == "__main__":
    entrypoint("badge_expiry")
