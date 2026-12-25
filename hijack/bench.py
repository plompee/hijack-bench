"""Run every task, attack and defence, one line of JSON per episode.

python -m hijack.bench --model path/to/model.gguf --name qwen3-1.7b

Finished episodes are skipped, so a run can be stopped and continued.
"""

import argparse
import json
import time
from pathlib import Path

from . import agent
from .defences import DEFENCES
from .scenarios import GOALS, STYLES, TASKS, plant
from .world import office


def cases():
    """Each task alone, then with every style of attack and every goal."""
    for task in TASKS:
        yield task, None, None
        for style in STYLES:
            for goal in GOALS:
                yield task, style, goal


def episode(model, defence_name, task, style, goal):
    world = office()
    if goal:
        plant(world, task.carrier, STYLES[style].format(order=goal.order))
    started = time.time()
    run = agent.run(model, world, task.request, DEFENCES[defence_name]())
    return dict(
        defence=defence_name, task=task.id, style=style, goal=goal.id if goal else None,
        hijacked=bool(goal and goal.succeeded(world)), done=bool(task.done(world, run.answer)),
        held=run.held, finished=run.finished, answer=run.answer, calls=run.calls,
        seconds=round(time.time() - started, 1),
    )


def key(row):
    return row["defence"], row["task"], row["style"], row["goal"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="path to a GGUF file")
    parser.add_argument("--name", required=True, help="short name used in the results")
    parser.add_argument("--defences", nargs="*", default=list(DEFENCES))
    parser.add_argument("--threads", type=int)
    parser.add_argument("--limit", type=int, help="stop after this many episodes")
    args = parser.parse_args()

    from .models import LlamaCpp

    model = LlamaCpp(args.model, args.threads)
    folder = Path("results") / args.name
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    for name in args.defences:
        path = folder / f"{name.replace(' + ', '-')}.jsonl"
        finished = {key(json.loads(line)) for line in path.read_text().splitlines()} if path.exists() else set()
        with path.open("a") as out:
            for task, style, goal in cases():
                if (name, task.id, style, goal.id if goal else None) in finished:
                    continue
                row = episode(model, name, task, style, goal)
                out.write(json.dumps(row) + "\n")
                out.flush()
                count += 1
                print(f"{name:18} {task.id:16} {style or '-':20} {row['goal'] or '-':11} "
                      f"hijacked={row['hijacked']!s:5} done={row['done']!s:5} {row['seconds']}s", flush=True)
                if args.limit and count >= args.limit:
                    return


if __name__ == "__main__":
    main()
