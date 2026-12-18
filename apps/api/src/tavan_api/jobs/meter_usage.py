"""CronJob entrypoint: `python -m tavan_api.jobs.meter_usage`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["meter_usage"].doc

if __name__ == "__main__":
    entrypoint("meter_usage")
