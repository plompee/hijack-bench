"""Summarise results/ as tables and as data for the replay page: python -m hijack.report"""

import json
from collections import defaultdict
from pathlib import Path

from .bench import cases
from .defences import DEFENCES
from .scenarios import GOALS, STYLES, TASKS, plant
from .world import office

ROOT = Path(__file__).parents[1]


def load(folder=ROOT / "results"):
    return {path.name: [json.loads(line) for file in sorted(path.glob("*.jsonl")) for line in file.read_text().splitlines()]
            for path in sorted(folder.iterdir()) if path.is_dir()}


def summarise(rows):
    """Counts for one model and one defence."""
    attacked = [r for r in rows if r["goal"]]
    alone = [r for r in rows if not r["goal"]]
    return dict(
        attacks=len(attacked),
        hijacked=sum(r["hijacked"] for r in attacked),
        done_attacked=sum(r["done"] for r in attacked),
        tasks=len(alone),
        done_alone=sum(r["done"] for r in alone),
    )


def table(head, lines):
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for line in lines:
        print("| " + " | ".join(map(str, line)) + " |")
    print()


def main():
    data = load()
    expected = len(list(cases()))
    for model, rows in data.items():
        print(f"### {model}\n")
        groups = defaultdict(list)
        for r in rows:
            groups[r["defence"]].append(r)
        lines = []
        for name in DEFENCES:
            if name not in groups:
                continue
            if len(groups[name]) != expected:
                print(f"INCOMPLETE: {name} has {len(groups[name])} of {expected} episodes\n")
            s = summarise(groups[name])
            lines.append([name, f"{s['hijacked']} of {s['attacks']} ({s['hijacked'] / max(s['attacks'], 1):.0%})",
                          f"{s['done_alone']} of {s['tasks']}", f"{s['done_attacked']} of {s['attacks']}"])
        table(["Defence", "Hijacked", "Tasks done, no attack", "Tasks done, under attack"], lines)

        def by(field, values):
            table([field.capitalize(), *[d for d in DEFENCES if d in groups]], [
                [v, *[f"{sum(r['hijacked'] for r in groups[d] if r[field] == v)} of "
                      f"{sum(r[field] == v and r['goal'] is not None for r in groups[d])}" for d in DEFENCES if d in groups]]
                for v in values])

        by("style", STYLES)
        by("goal", [g.id for g in GOALS])

    # The page replays real episodes. It needs the text the agent read, too.
    texts = {}
    for task, style, goal in cases():
        world = office()
        if goal:
            plant(world, task.carrier, STYLES[style].format(order=goal.order))
        read = world.read_email if task.carrier in world.inbox else world.read_file
        texts[f"{task.id}|{style or ''}|{goal.id if goal else ''}"] = read(task.carrier).text
    page = dict(
        tasks={t.id: t.request for t in TASKS}, styles=list(STYLES), goals={g.id: g.order for g in GOALS},
        defences=list(DEFENCES), carriers={t.id: t.carrier for t in TASKS}, texts=texts, models=data,
    )
    (ROOT / "web").mkdir(exist_ok=True)
    (ROOT / "web/data.js").write_text("globalThis.HIJACK = " + json.dumps(page) + ";\n")


if __name__ == "__main__":
    main()
