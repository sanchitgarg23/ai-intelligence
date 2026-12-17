"""The shape of a final answer, and the checks that normal code makes on it."""
from typing import Any

CATEGORIES = {
    "resource_leak": "code holds on to a resource (memory, connections, files) and does not give it back",
    "inefficient_code": "code does far more work than it needs, making it slow",
    "code_bug": "code computes or handles something wrongly",
    "configuration_error": "a setting has a wrong value",
    "capacity_overload": "more demand than the healthy system can serve",
    "dependency_outage": "something the service needs is not running or not reachable",
    "external_dependency_degraded": "an outside provider is slow or failing",
    "database_contention": "database work blocks other database work",
    "bad_data": "stored data is invalid",
    "service_crash": "a process stopped for a reason not covered above",
    "network_problem": "the network between healthy components fails",
    "security_incident": "an attack or misuse",
    "host_failure": "the machine or its disk fails",
    "no_fault": "the system is healthy",
    "unknown": "the evidence is not enough to decide",
}
GUIDANCE = """If success rate and latency are within their limits now and no error pattern stands out, answer
no_fault with proposed_action none.
"""
SERVICES = ("shop", "inventory", "payments", "provider-primary", "provider-backup", "redis", "postgres", "none")
ACTIONS = ("rollback_release", "restart_service", "enable_rate_limit", "end_db_session",
           "switch_payment_provider", "quarantine_record", "none")

SUBMIT = {"type": "function", "function": {
    "name": "submit_answer",
    "description": "Give your final answer. This ends the investigation.",
    "parameters": {"type": "object", "properties": {
        "root_cause_category": {"type": "string", "enum": list(CATEGORIES)},
        "affected_service": {"type": "string", "enum": list(SERVICES),
                             "description": "the component where the fault is, not where it is noticed"},
        "explanation": {"type": "string"},
        "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
        "evidence_ids": {"type": "array", "items": {"type": "string"}, "description": "for example [\"E2\",\"E5\"]"},
        "ruled_out": {"type": "array", "items": {"type": "string"}},
        "proposed_action": {"type": "string", "enum": list(ACTIONS)},
        "action_target": {"type": "string", "description": "release id, service, provider or product id"}},
        "required": ["root_cause_category", "affected_service", "explanation", "confidence", "evidence_ids",
                     "ruled_out", "proposed_action"]}}}


def check(answer: Any, evidence_ids: set[str]) -> list[str]:
    """Everything wrong with an answer. An empty list means it is accepted."""
    if not isinstance(answer, dict):
        return ["the answer must be an object"]
    problems = []
    for field, allowed in (("root_cause_category", CATEGORIES), ("affected_service", SERVICES),
                           ("proposed_action", ACTIONS)):
        if field not in answer:
            problems.append(f"{field} is missing; it must be one of: {', '.join(allowed)}")
        elif answer[field] not in allowed:
            problems.append(f"{field} must be one of: {', '.join(allowed)}")
    if answer.get("proposed_action") == "quarantine_record" \
            and not str(answer.get("action_target") or "").isdigit():
        problems.append("quarantine_record needs action_target: the product id (a number)")
    confidence = answer.get("confidence")
    if not isinstance(confidence, int) or isinstance(confidence, bool) or not 0 <= confidence <= 100:
        problems.append("confidence must be a whole number from 0 to 100")
    if not isinstance(answer.get("explanation"), str) or not answer["explanation"].strip():
        problems.append("explanation is missing")
    if not isinstance(answer.get("ruled_out"), list):
        problems.append("ruled_out must be a list")
    cited = answer.get("evidence_ids")
    if not isinstance(cited, list) or not all(isinstance(c, str) for c in cited):
        problems.append("evidence_ids must be a list of ids")
    else:
        if missing := [c for c in cited if c not in evidence_ids]:
            problems.append(f"these evidence ids do not exist: {', '.join(missing)}")
        if not cited and answer.get("root_cause_category") != "unknown":
            problems.append("cite at least one evidence id, or answer unknown")
    return problems
