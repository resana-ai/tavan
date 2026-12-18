"""CronJob entrypoint: `python -m tavan_api.jobs.warm_cache`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["warm_cache"].doc

if __name__ == "__main__":
    entrypoint("warm_cache")
