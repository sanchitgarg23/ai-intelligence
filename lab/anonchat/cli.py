"""`python run.py <command> --app anonchat` for the commands that need the app's lifecycle."""
import argparse
import json
import random

from lab import incident
from lab.anonchat import run as lab
from lab.anonchat.faults import FAULTS


def up(_: argparse.Namespace) -> None:
    lab.up()
    print("The copy is up, on a closed network. Chat server: http://localhost:13002  Prometheus: http://localhost:19090")


def down(_: argparse.Namespace) -> None:
    lab.down()


def reset(_: argparse.Namespace) -> None:
    lab.reset()
    print("The copy is clean again.")


def status(_: argparse.Namespace) -> None:
    spec, world = lab.app().spec, lab.app().connector.world()
    numbers = world.numbers()
    for number in spec.health:
        value = numbers.get(number["key"])
        print(f"{number['label']}:", "no data" if value is None else f"{value:.3f}")
    print(f"Open incident: {world.open_incident() or 'none'}")


def break_(args: argparse.Namespace) -> None:
    if not args.random and args.fault not in FAULTS:
        raise ValueError(f"use --random, or --fault with one of: {', '.join(FAULTS)}")
    fault_id = random.SystemRandom().choice(sorted(FAULTS)) if args.random else args.fault
    answer = lab.create(fault_id, "practice", lambda text: print(text, flush=True))
    lab.record(answer["incident_id"])
    print(f"\nALERT. Incident id: {answer['incident_id']}\nThen: python run.py investigate "
          f"{answer['incident_id']} --app anonchat\nThe answer: python run.py reveal {answer['incident_id']} --app anonchat")


def reveal(args: argparse.Namespace) -> None:
    print(json.dumps(incident.reveal(args.incident_id), indent=2))


def eval_(_: argparse.Namespace) -> None:
    from lab.anonchat import evaluate
    evaluate.evaluate()


def report(_: argparse.Namespace) -> None:
    from lab.anonchat import evaluate
    print(evaluate.report())


COMMANDS = {"up": up, "down": down, "reset": reset, "status": status, "break": break_, "reveal": reveal,
            "eval": eval_, "report": report}
NEEDS_TEAM = ("eval",)
