"""Scoring rules (see EVALUATION.md). Plain code, no AI judge."""
import math
from typing import Any

from lab.score import ALSO_ACCEPTED

CONFIDENT = 70


def target_service(answer: dict[str, Any], releases: list[dict[str, Any]]) -> str:
    target = str(answer.get("action_target") or "")
    for release in releases:
        if release["release_id"] == target:
            return release["service"]
    return target or answer.get("affected_service", "")


def action_right(answer: dict[str, Any], fix: dict[str, Any], releases: list[dict[str, Any]]) -> bool:
    action, params = answer.get("proposed_action"), fix["parameters"]
    if action != fix["action"]:
        return False
    if "service" in params:
        return target_service(answer, releases) == params["service"]
    if "product_id" in params:
        return str(answer.get("action_target")) == str(params["product_id"])
    return True


def score(answer: dict[str, Any], truth: dict[str, Any] | None, releases: list[dict[str, Any]],
          method: str) -> dict[str, Any]:
    """`truth` is None for a false alarm: the right answer is then no fault and no action."""
    category, service = answer.get("root_cause_category"), answer.get("affected_service")
    if truth is None:
        right = second = category == "no_fault" and service == "none" and answer.get("proposed_action") == "none"
        acted = answer.get("proposed_action") == "none"
    else:
        services = {truth["affected_service"], ALSO_ACCEPTED.get(truth["fault"], truth["affected_service"])}
        if method == "latest-release":  # it names no category: count it if a release really was the cause
            right = bool(truth["bad_release"]) and service == truth["affected_service"]
            second = bool(truth["bad_release"]) and service in services
        else:
            right = category == truth["category"] and service == truth["affected_service"]
            second = category == truth["category"] and service in services
        acted = action_right(answer, truth["correct_fix"], releases)
    unknown = category == "unknown"
    return {"cause_right": right, "cause_right_second": second, "action_right": acted, "unknown": unknown,
            "wrong_accusation": not right and not unknown and category != "no_fault"
            and answer.get("confidence", 0) >= CONFIDENT}


def wilson(right: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for a share, which stays sensible for small samples."""
    if not total:
        return 0.0, 0.0
    share = right / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)
