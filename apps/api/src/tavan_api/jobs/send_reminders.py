"""CronJob entrypoint: `python -m tavan_api.jobs.send_reminders`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["send_reminders"].doc

if __name__ == "__main__":
    entrypoint("send_reminders")
