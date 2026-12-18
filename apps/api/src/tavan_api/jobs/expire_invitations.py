"""CronJob entrypoint: `python -m tavan_api.jobs.expire_invitations`."""

from tavan_api.jobs.registry import BY_NAME, entrypoint

__doc__ = BY_NAME["expire_invitations"].doc

if __name__ == "__main__":
    entrypoint("expire_invitations")
