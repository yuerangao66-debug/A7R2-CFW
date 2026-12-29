"""Compare three registered model paths using the published 4.01 data only."""

import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TARGETS = ("T00F", "T0E3", "T133")


def load_table(name, columns):
    result = {}
    with (DATA / name).open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            key = tuple(row[col] for col in columns)
            if key in result:
                raise ValueError(f"Duplicate key in {name}: {key}")
            result[key] = row
    return result


def load_trees():
    return {key: row for (key,), row in load_table("trees.tsv", ("tree",)).items()}


def load_flags():
    pairs = load_table("requests.tsv", ("held", "requested"))
    if any(row["flag"] not in ("0", "1") for row in pairs.values()):
        raise ValueError("Unexpected request flag")
    return {(int(x), int(y)): int(row["flag"]) for (x, y), row in pairs.items()}


def path_to(trees, leaf):
    seen = set()
    chain = []
    while leaf:
        if leaf in seen:
            raise ValueError(f"Cycle at {leaf}")
        if leaf not in trees:
            raise ValueError(f"Unlisted node {leaf}")
        seen.add(leaf)
        chain.append(leaf)
        leaf = trees[leaf]["parent"]
    if not chain or chain[-1] != "T001":
        raise ValueError("Path must start at ROOT")
    return list(reversed(chain))


def common_prefix(paths):
    if not paths:
        raise ValueError("Expected at least one path")
    prefix = []
    for level in zip(*paths):
        if len(set(level)) != 1:
            break
        prefix.append(level[0])
    return prefix


def main():
    trees = load_trees()
    paths = [path_to(trees, leaf) for leaf in TARGETS]
    prefix = common_prefix(paths)
    print(f"{len(prefix)} common nodes through {trees[prefix[-1]]['name']} ({prefix[-1]})")
    for path in paths:
        tail = " -> ".join(trees[x]["name"] for x in path[len(prefix):])
        print(f"{path[-1]} ({len(path)} nodes)  {tail}")
    flags = load_flags()
    ids = sorted({i for pair in flags for i in pair})
    print("\nScalar requests. Rows = held, columns = requested. 1 passes this check.")
    print("     " + " ".join(f"{i:3}" for i in ids))
    for i in ids:
        print(f"{i:3}  " + " ".join(f"{flags[i, j]:3}" for j in ids))
    print("Registration and request checks alone cannot establish runtime concurrency.")


if __name__ == "__main__":
    main()
