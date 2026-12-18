"""CronJob entrypoint: `python -m tavan_api.jobs.review_deadlines`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["review_deadlines"].doc

if __name__ == "__main__":
    entrypoint("review_deadlines")
