"""Check finite level graphs with automatic, permanent pickups. Python 3.8+."""
import json
import sys
from collections import defaultdict, deque


def require(ok, label):
    if not ok:
        raise ValueError(label)


def name(x):
    return isinstance(x, str) and bool(x.strip())


def names(xs):
    return isinstance(xs, list) and all(map(name, xs))


def check(data, limit=50000):
    require(isinstance(data, dict) and set(data) == {"nodes", "edges", "goals", "start"},
            "expected nodes, edges, goals, start")
    nodes, edges = data["nodes"], data["edges"]
    start, goals = data["start"], data["goals"]
    require(isinstance(nodes, dict) and all(name(k) and names(v) for k, v in nodes.items()), "nodes")
    require(name(start) and start in nodes, "start")
    require(names(goals) and goals and set(goals) <= nodes.keys(), "goals")
    require(isinstance(edges, list), "edges")
    exits = defaultdict(list)
    for edge in edges:
        require(isinstance(edge, list) and len(edge) == 3, "edge")
        a, b, keys = edge
        require(name(a) and a in nodes and name(b) and b in nodes and names(keys), repr(edge))
        exits[a].append((b, frozenset(keys)))

    initial = (start, frozenset(nodes[start]))
    queue = deque([initial])
    parent = {initial: None}
    reverse = defaultdict(set)
    wins = []
    while queue:
        state = queue.popleft()
        room, flags = state
        if room in goals:
            wins.append(state)
            continue
        for dest, needs in exits[room]:
            if needs <= flags:
                nxt = (dest, flags.union(nodes[dest]))
                reverse[nxt].add(state)
                if nxt not in parent:
                    require(len(parent) < limit, "state limit exceeded")
                    parent[nxt] = state
                    queue.append(nxt)

    safe = set(wins)
    queue.extend(wins)
    while queue:
        for prev in reverse[queue.popleft()]:
            if prev not in safe:
                safe.add(prev)
                queue.append(prev)

    def path(state):
        route = []
        while state is not None:
            route.append(state[0])
            state = parent[state]
        return route[::-1]

    bad = next((s for s in parent if s not in safe), None)
    return {"states": len(parent), "winning_route": path(wins[0]) if wins else [],
            "unreachable": sorted(nodes.keys() - {s[0] for s in parent}),
            "trapped_states": len(parent) - len(safe), "trap_route": path(bad),
            "trap_flags": sorted(bad[1]) if bad else []}


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: python3 routes.py graph.json")
        with open(sys.argv[1], encoding="utf-8") as source:
            report = check(json.load(source))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(int(bool(report["trapped_states"])))
