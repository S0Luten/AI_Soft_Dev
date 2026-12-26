from dataclasses import dataclass
from math import ceil


@dataclass
class StepEstimate:
    step: int = 0
    total: int = 0
    last_update: float | None = None
    seconds_per_step: float | None = None

    def observe(self, step: int, total: int, now: float) -> None:
        if not 0 <= step <= total or total <= 0:
            return
        if total != self.total or step < self.step:
            self.seconds_per_step = None
            self.last_update = None
        if self.last_update is not None and step > self.step and now > self.last_update:
            measured = (now - self.last_update) / (step - self.step)
            previous = self.seconds_per_step
            self.seconds_per_step = (
                measured if previous is None else 0.65 * previous + 0.35 * measured
            )
        if self.last_update is None or step != self.step:
            self.last_update = now
        self.step, self.total = step, total

    def remaining(self, now: float) -> int | None:
        if self.step >= self.total or self.last_update is None or self.seconds_per_step is None:
            return None
        age = max(0, now - self.last_update)
        if age > max(10, self.seconds_per_step * 3):
            return None
        estimate = (self.total - self.step) * self.seconds_per_step - age
        return max(1, ceil(estimate))
