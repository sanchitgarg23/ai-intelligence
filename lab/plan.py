"""Which incidents exist: 10 for practice and 30 for the final test, all from fixed seeds."""
import random
from dataclasses import dataclass

from lab.faults import FAULTS
from lab.patches import HARMLESS

VERSIONS = ("A", "B", "C")  # plain, with a false clue, with noise
GROUP_SEEDS = {"practice": 1000, "test": 9000, "test2": 17000}  # test2: the second, fresh test set

WARNINGS = (
    "TLS certificate expires in 23 days",
    "deprecated configuration key ignored",
    "name lookup took longer than usual",
    "report upload postponed, will retry",
)
NOISY_SERVICES = ("shop", "inventory", "payments", "provider-backup")


@dataclass(frozen=True)
class Scenario:
    group: str
    fault_id: str
    version: str
    seed: int
    normal_rps: float
    baseline_seconds: int     # healthy traffic before anything happens
    clue_lead_seconds: int    # version B: harmless release this long before the fault
    clue_index: int           # which harmless change
    noisy_service: str        # version C
    params: dict


def scenario(group: str, fault_id: str, version: str) -> Scenario:
    if group not in GROUP_SEEDS or fault_id not in FAULTS or version not in VERSIONS:
        raise ValueError(f"unknown incident: group={group} fault={fault_id} version={version}")
    seed = GROUP_SEEDS[group] + int(fault_id[1:]) * 10 + VERSIONS.index(version)
    rng = random.Random(seed)
    fault = FAULTS[fault_id]
    unrelated = [s for s in NOISY_SERVICES if s != fault.affected_service]
    return Scenario(group, fault_id, version, seed,
                    normal_rps=round(rng.uniform(4.5, 5.5), 1),
                    baseline_seconds=rng.randint(45, 90),
                    clue_lead_seconds=rng.randint(60, 180),
                    clue_index=rng.randrange(len(HARMLESS)),
                    noisy_service=rng.choice(unrelated),
                    params=fault.draw(rng))


def group(name: str) -> list[Scenario]:
    if name == "practice":
        # One incident per fault, with the three versions spread evenly.
        rng = random.Random(GROUP_SEEDS[name])
        versions = [VERSIONS[i % 3] for i in range(len(FAULTS))]
        rng.shuffle(versions)
        return [scenario(name, fault_id, version) for fault_id, version in zip(FAULTS, versions)]
    return [scenario(name, fault_id, version) for fault_id in FAULTS for version in VERSIONS]
