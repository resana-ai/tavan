"""CronJob entrypoint: `python -m tavan_api.jobs.purge_previews`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["purge_previews"].doc

if __name__ == "__main__":
    entrypoint("purge_previews")
