import os

import pytest

from tavan_sandbox.jail import UidPool, namespaces_available
from tavan_sandbox.languages import warm_go_cache
from tavan_sandbox.settings import Settings


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    if os.geteuid() != 0 or not namespaces_available():
        # where the jail has to be proven, a skip is a failure
        if os.environ.get("TAVAN_JAIL_REQUIRED"):
            pytest.fail("TAVAN_JAIL_REQUIRED is set, but no jail can be built here")
        pytest.skip("the namespace jail needs root and unshare (see ADR 0002)")
    base = tmp_path_factory.mktemp("sandbox")
    cfg = Settings(work_dir=str(base / "work"), go_cache_dir=str(base / "gocache"))
    warm_go_cache(cfg.go_cache_dir)
    return cfg


@pytest.fixture(scope="session")
def uids() -> UidPool:
    return UidPool(210_000, 16)
