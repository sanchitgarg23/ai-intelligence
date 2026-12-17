"""Practice table: compares saved answers with the truth. Only practice incidents are ever scored here."""
from typing import Any

from lab.incident import reveal

# For each fault: acceptable categories and acceptable services.
ACCEPTED = {
    "F01": ({"resource_leak"}, {"payments"}),
    "F02": ({"inefficient_code"}, {"shop"}),
    "F03": ({"configuration_error"}, {"payments"}),
    "F04": ({"configuration_error"}, {"shop"}),
    "F05": ({"resource_leak"}, {"inventory"}),
    "F06": ({"capacity_overload"}, {"inventory", "shop"}),
    "F07": ({"dependency_outage"}, {"redis"}),
    "F08": ({"database_contention"}, {"inventory", "postgres"}),
    "F09": ({"external_dependency_degraded"}, {"provider-primary"}),
    "F10": ({"bad_data"}, {"inventory"}),
}

# The evaluation's second score accepts one extra service for these faults; its strict score accepts none.
ALSO_ACCEPTED = {"F06": "shop", "F08": "postgres"}


def score(result: dict[str, Any]) -> dict[str, Any]:
    truth = reveal(result["incident_id"])
    if truth["group"] != "practice":
        raise ValueError("only practice incidents may be looked at before the final evaluation")
    categories, services = ACCEPTED[truth["fault"]]
    correct = result["root_cause_category"] in categories and result["affected_service"] in services
    return {"incident": result["incident_id"], "fault": truth["fault"], "version": truth["version"],
            "said": f"{result['root_cause_category']} / {result['affected_service']}",
            "truth": f"{sorted(categories)[0]} / {truth['affected_service']}",
            "cause_right": correct, "action_right": result["proposed_action"] == truth["correct_fix"]["action"],
            "confidence": result["confidence"], "status": result["status"],
            "tool_calls": result["tool_calls"], "tokens": result["prompt_tokens"] + result["completion_tokens"]}


def table(rows: list[dict[str, Any]]) -> str:
    lines = ["| Incident | Fault | Ver | Agent said | Truth | Cause | Action | Conf | Calls | Tokens |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['incident']} | {r['fault']} | {r['version']} | {r['said']} | {r['truth']} | "
                     f"{'RIGHT' if r['cause_right'] else 'wrong'} | {'RIGHT' if r['action_right'] else 'wrong'} | "
                     f"{r['confidence']} | {r['tool_calls']} | {r['tokens']} |")
    right = sum(r["cause_right"] for r in rows)
    actions = sum(r["action_right"] for r in rows)
    return "\n".join(lines) + f"\n\nCause right: {right} of {len(rows)}. Action right: {actions} of {len(rows)}."
