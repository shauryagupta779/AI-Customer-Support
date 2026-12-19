import re

from app.ai.agent import write_reply
from app.ai.classifier import classify
from app.ai.rules import CUSTOMER_STEPS, promises_action, resolve_issue
from app.ai.schemas import Decision


def _is_routine_return_process_question(thread: str) -> bool:
    text = thread.lower()
    asks_how = any(
        phrase in text
        for phrase in (
            "how does that work",
            "how does it work",
            "how do i return",
            "how can i return",
            "how to return",
            "how do returns work",
            "return process",
            "start a return",
        )
    )
    asks_for_refund = re.search(r"\b(refund|money back|chargeback)\b", text)
    return "return" in text and asks_how and not asks_for_refund


def decide(thread: str, has_attachments: bool = False) -> Decision:
    """Run the AI steps for one email thread. The models propose, this function decides."""
    classification = classify(thread)

    def escalate(reason: str, proposed_action: str | None = None) -> Decision:
        return Decision(
            action="escalate",
            section=classification.section,
            reply=classification.acknowledgement,
            reason=reason,
            proposed_action=proposed_action,
        )

    if has_attachments:
        return escalate("The email has attachments")
    if classification.needs_human:
        return escalate(classification.reason)

    if (
        classification.section == "returns-and-warranty"
        and classification.language.lower().startswith("english")
        and _is_routine_return_process_question(thread)
    ):
        return Decision(
            action="reply",
            section=classification.section,
            reply=(
                "To start a return, open Your Orders on Amazon and start it within 30 days of "
                "delivery. Amazon provides the return label and handles the refund. We can’t "
                "start or approve a return from here.\n\nHarbor & Pine support"
            ),
            reason="Answered the routine return-process question using the returns policy.",
        )

    answer = write_reply(thread, classification.section)
    if answer.action == "escalate":
        return escalate(answer.reasoning)
    if not answer.enough_information:
        return escalate("The knowledge base does not answer this")
    if answer.issue:
        step = resolve_issue(answer.issue)
        if step not in CUSTOMER_STEPS:
            return escalate(f"Next step: {step}", proposed_action=step)
    if answer.promises_an_action or promises_action(answer.reply):
        return escalate("The reply promises an action")

    return Decision(
        action="reply",
        section=classification.section,
        reply=answer.reply,
        reason=answer.reasoning,
    )
