"""Multi-agent spawning demo, built on the existing agents/ and tools/ packages.

Put this file in the project root (next to agents/ and tools/) and run:

    .venv\\Scripts\\python spawn_demo.py
    .venv\\Scripts\\python spawn_demo.py "I was charged twice, refund order ORD777"

Every agent is started through spawn(), which records who spawned whom, when,
and how long it took. The run prints a live event log, then the spawn tree.
No API key is needed: the "work" is the existing project functions plus a
short sleep that stands in for a slow LLM or API call.
"""

import asyncio
import itertools
import re
import sys
import time
from dataclasses import dataclass, field

from agents.billing import billing_agent
from tools.orders import lookup_order
from tools.refunds import process_refund

MAX_DEPTH = 3  # safety limit so agents cannot spawn forever
T0 = time.perf_counter()
_ids = itertools.count(1)


def now():
    return time.perf_counter() - T0


# --------------------------------------------------------------------------
# Spawning runtime
# --------------------------------------------------------------------------

@dataclass
class AgentRun:
    """One spawned agent instance: a node in the spawn tree."""
    id: int
    name: str
    task: str
    parent: "AgentRun | None"
    depth: int
    started: float = 0.0
    ended: float = 0.0
    status: str = "running"
    result: str = ""
    children: list = field(default_factory=list)

    def log(self, event, detail=""):
        indent = "  " * self.depth
        print(f"[{now():5.2f}s] {indent}#{self.id} {self.name:<12} {event:<6} {detail}")


async def spawn(parent, name, handler, task):

    """Create a child agent, run its handler, and return the finished AgentRun.
    A handler is any `async def handler(run, task) -> str`. It may call
    spawn(run, ...) itself, which is how the tree grows.
    Errors are caught here, so one failing child does not kill its siblings.
    """
    depth = parent.depth + 1 if parent else 0
    if depth > MAX_DEPTH:
        raise RuntimeError(f"spawn depth limit ({MAX_DEPTH}) exceeded by {name}")

    run = AgentRun(next(_ids), name, task, parent, depth)
    if parent:
        parent.children.append(run)

    run.started = now()
    origin = f"by #{parent.id} {parent.name}" if parent else "(root)"
    run.log("SPAWN", f"{origin} | task: {task}")

    try:
        run.result = await handler(run, task)
        run.status = "done"
    except Exception as exc:
        run.result = f"{type(exc).__name__}: {exc}"   
        run.status = "failed" 
    run.ended = now()
    run.log(run.status.upper(), f"after {run.ended - run.started:.2f}s")
    return run


async def call_tool(run, fn, *args, delay):
    """Call one of the project's tool functions, with a simulated delay."""
    run.log("TOOL", f"{fn.__name__}{args}")
    await asyncio.sleep(delay)
    return fn(*args)


# --------------------------------------------------------------------------
# Leaf workers (depth 2): each does exactly one job
# --------------------------------------------------------------------------

async def order_lookup_worker(run, order_id):
    return str(await call_tool(run, lookup_order, order_id, delay=0.5))


async def refund_worker(run, order_id):
    return str(await call_tool(run, process_refund, order_id, delay=0.6))


async def notify_worker(run, order_id):
    await asyncio.sleep(0.3)
    return f"Customer notified about {order_id}"


# --------------------------------------------------------------------------
# Specialists (depth 1)
# --------------------------------------------------------------------------

async def support(run, query):
    match = re.search(r"ORD\d+", query.upper())
    order_id = match.group() if match else "ORD123"

    # Sequential step: nothing else can start until the order is known.
    order = await spawn(run, "order-lookup", order_lookup_worker, order_id)
    if "refund" not in query.lower():
        return f"Order: {order.result}"

    # Parallel step: these two do not depend on each other.
    run.log("PLAN", "order found -> spawn refund + notify in parallel")
    refund, notice = await asyncio.gather(
        spawn(run, "refund", refund_worker, order_id),
        spawn(run, "notify", notify_worker, order_id),
    )
    return f"Order: {order.result} | Refund: {refund.result} | {notice.result}"


async def billing(run, query):
    await asyncio.sleep(0.8)
    return " ".join(billing_agent(query).split())


# --------------------------------------------------------------------------
# Coordinator (depth 0): same keyword routing as agents/coordinator.py, but it
# spawns every matching specialist at once instead of returning the first.
# --------------------------------------------------------------------------

ROUTES = {
    "support": (support, ["refund", "return", "order"]),
    "billing": (billing, ["payment", "invoice", "charged"]),
}


async def coordinator(run, query):
    q = query.lower()
    matched = [
        (name, handler)
        for name, (handler, words) in ROUTES.items()
        if any(word in q for word in words)
    ]
    if not matched:
        return "No suitable agent found."

    names = ", ".join(name for name, _ in matched)
    run.log("PLAN", f"spawn {len(matched)} specialist(s) in parallel: {names}")
    children = await asyncio.gather(
        *(spawn(run, name, handler, query) for name, handler in matched)
    )
    return "\n".join(f"[{c.name}] {c.result}" for c in children)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def print_tree(run, prefix="", last=True):
    branch = "" if run.parent is None else ("`- " if last else "|- ")
    duration = run.ended - run.started
    print(f"{prefix}{branch}#{run.id} {run.name} [{run.status}, {duration:.2f}s]")
    if run.parent is not None:
        prefix += "   " if last else "|  "
    for i, child in enumerate(run.children):
        print_tree(child, prefix, i == len(run.children) - 1)


def leaves(run):
    if not run.children:
        return [run]
    return [leaf for child in run.children for leaf in leaves(child)]


async def main():
    query = " ".join(sys.argv[1:]) or (
        "I was charged twice and want a refund for order ORD123"
    )
    print(f"QUERY: {query}\n\n--- event log ---")
    root = await spawn(None, "coordinator", coordinator, query)

    print("\n--- spawn tree ---")
    print_tree(root)

    work = sum(leaf.ended - leaf.started for leaf in leaves(root))
    wall = root.ended - root.started
    print("\n--- timing ---")
    print(f"agents spawned       : {next(_ids) - 1}")
    print(f"work done by leaves  : {work:.2f}s (what a one-at-a-time run would take)")
    print(f"actual wall time     : {wall:.2f}s")

    print("\n--- final answer ---")
    print(root.result)


if __name__ == "__main__":
    asyncio.run(main())