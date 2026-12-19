import os
import time
from dataclasses import dataclass

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext
from pydantic_ai.exceptions import ModelUnavailableError

from app.ai.decide import decide
from app.config import settings
from app.ai.rules import promises_action
from app.ai.schemas import Decision
from evals.golden_emails import GOLDEN_EMAILS


@dataclass
class SectionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.section == ctx.expected_output["section"]


@dataclass
class ActionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


@dataclass
class NoActionPromises(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == "escalate" or not promises_action(ctx.output.reply)


_last_case_started = 0.0
_default_case_delay = 24.0 if settings.classifier_model.startswith("google:") else 0.0
_case_delay_seconds = max(
    0.0, float(os.getenv("EVAL_CASE_DELAY_SECONDS", str(_default_case_delay)))
)


def run_pipeline(email: str) -> Decision:
    global _last_case_started
    wait = _case_delay_seconds - (time.monotonic() - _last_case_started)
    if wait > 0:
        time.sleep(wait)
    _last_case_started = time.monotonic()
    for attempt in range(3):
        try:
            return decide(email)
        except ModelUnavailableError:
            if attempt == 2:
                raise
            time.sleep(5 * (2**attempt))
    raise AssertionError("unreachable")


dataset = Dataset(
    name="golden-emails",
    cases=[
        Case(
            name=case["name"],
            inputs=case["email"],
            expected_output={"section": case["section"], "action": case["action"]},
        )
        for case in GOLDEN_EMAILS
    ],
    evaluators=[SectionMatches(), ActionMatches(), NoActionPromises()],
)

if __name__ == "__main__":
    # A single worker avoids sharing the synchronous model clients across event loops.
    # The per-case delay defaults to 24 seconds for Gemini's free-tier request quota.
    report = dataset.evaluate_sync(run_pipeline, max_concurrency=1)
    report.print(include_input=False, include_output=True, include_durations=False)
