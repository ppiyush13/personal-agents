"""traceroot setup. Tracing is optional: without a key everything still runs."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable
from typing import Any, TypeVar

from .config import settings

_initialised = False

if not settings.traceroot_api_key:
    # Keep `@observe` from auto-initialising and printing a warning on every run.
    os.environ.setdefault("TRACEROOT_ENABLED", "false")

try:  # pragma: no cover - depends on the installed SDK
    import traceroot
    from traceroot import observe as _observe

    HAVE_TRACEROOT = True
except Exception:  # pragma: no cover
    traceroot = None  # type: ignore[assignment]
    _observe = None
    HAVE_TRACEROOT = False

T = TypeVar("T")


def init_tracing() -> bool:
    """Initialise traceroot once. Returns True when traces are being exported."""
    global _initialised
    if _initialised:
        return bool(settings.traceroot_api_key)
    _initialised = True
    if not HAVE_TRACEROOT:
        return False
    if not settings.traceroot_api_key:
        return False
    try:  # pragma: no cover
        traceroot.initialize(api_key=settings.traceroot_api_key)
        os.environ.setdefault("TRACEROOT_ENABLED", "true")
        _set_git_context()
        return True
    except Exception:
        return False


def _set_git_context() -> None:
    """traceroot links spans to source when it knows the repo and ref."""
    if os.environ.get("TRACEROOT_GIT_REPO"):
        return
    try:  # pragma: no cover
        import subprocess

        repo = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            capture_output=True, text=True, timeout=2, check=False,
        ).stdout.strip()
        ref = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=2, check=False,
        ).stdout.strip()
        if repo:
            name = repo.removesuffix(".git").split("/")[-2:]
            os.environ.setdefault("TRACEROOT_GIT_REPO", "/".join(name))
        if ref:
            os.environ.setdefault("TRACEROOT_GIT_REF", ref)
    except Exception:
        pass


def observe(*dargs: Any, **dkwargs: Any) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """`@observe()` that degrades to a no-op when traceroot is unavailable."""

    def wrap(fn: Callable[..., T]) -> Callable[..., T]:
        if HAVE_TRACEROOT and settings.traceroot_api_key and _observe is not None:
            try:
                return _observe(*dargs, **dkwargs)(fn)  # type: ignore[misc]
            except Exception:
                pass

        @functools.wraps(fn)
        def inner(*a: Any, **kw: Any) -> T:
            return fn(*a, **kw)

        return inner

    return wrap
