"""Results of ``docularity verify`` (``verify.json``)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

CheckStatus = Literal["pass", "fail", "not-implemented"]

#: How many examples a finding lists before it says "and N more".
MAX_EXAMPLES = 5


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CheckResult(_Model):
    id: str
    title: str
    status: CheckStatus
    checked: str
    """What the check looked at, in one line. Empty unless the check ran."""
    findings: tuple[str, ...]
    """Why the check failed. Empty exactly when it passed or is not implemented."""


class VerifyReport(_Model):
    run_id: str | None
    results: tuple[CheckResult, ...]

    @property
    def failed(self) -> tuple[CheckResult, ...]:
        return tuple(result for result in self.results if result.status == "fail")

    @property
    def not_implemented(self) -> tuple[CheckResult, ...]:
        return tuple(result for result in self.results if result.status == "not-implemented")

    @property
    def passed(self) -> bool:
        """True if no implemented check failed. Says nothing about checks not implemented."""
        return not self.failed

    @property
    def failed_ids(self) -> tuple[str, ...]:
        return tuple(result.id for result in self.failed)


def summarize(label: str, items: list[str], *, total: int | None = None) -> str:
    """One finding for a list of offenders: a count and the first few of them.

    ``total`` is the number of offenders when ``items`` lists only the first
    few, because enumerating all of them would cost more than counting them.
    """
    count = len(items) if total is None else total
    shown = items[:MAX_EXAMPLES]
    more = f", and {count - len(shown)} more" if count > len(shown) else ""
    return f"{count} {label}: {', '.join(shown)}{more}"
