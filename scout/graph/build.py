"""Wires nodes and edges into the compiled graph.

Persistence: in-memory by default. With SCOUT_PERSIST=1 both the checkpointer (paused
runs) and the Store (user preferences) live in one SQLite file, so a server restart
doesn't lose a run that's waiting on the user."""

import sqlite3

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from scout import config
from scout.graph import edges, nodes
from scout.graph.state import State


def builder() -> StateGraph:
    g = StateGraph(State)
    g.add_node("load_prefs", nodes.load_prefs)
    g.add_node("assess", nodes.assess)
    g.add_node("clarify", nodes.clarify)
    g.add_node("plan", nodes.plan)
    g.add_node("review_plan", nodes.review_plan)
    g.add_node("fetch", nodes.fetch)
    g.add_node("filter", nodes.filter_relevant)
    g.add_node("broaden", nodes.broaden)
    g.add_node("extract_batch", nodes.extract_batch)
    g.add_node("analyse", nodes.analyse)
    g.add_node("write_brief", nodes.write_brief)
    g.add_node("finish", nodes.finish)

    g.add_edge(START, "load_prefs")
    g.add_edge("load_prefs", "assess")
    g.add_conditional_edges("assess", edges.route_after_assess, ["clarify", "plan"])
    g.add_edge("clarify", "assess")
    g.add_conditional_edges("plan", edges.route_after_plan, ["review_plan", "fetch"])
    g.add_edge("review_plan", "fetch")
    g.add_edge("fetch", "filter")
    g.add_conditional_edges("filter", edges.route_after_filter, ["broaden", "extract_batch", "analyse"])
    g.add_edge("broaden", "fetch")
    g.add_edge("extract_batch", "analyse")
    g.add_edge("analyse", "write_brief")
    g.add_edge("write_brief", "finish")
    g.add_edge("finish", END)
    return g


def persistence():
    if not config.PERSIST:
        return MemorySaver(), InMemoryStore()
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.store.sqlite import SqliteStore

    # One file, two connections: the saver and the store manage transactions
    # differently and trip over each other on a shared connection.
    def conn():
        return sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)

    saver, store = SqliteSaver(conn()), SqliteStore(conn())
    saver.setup()
    store.setup()
    return saver, store


def build(checkpointer=None, store=None):
    if checkpointer is None or store is None:
        cp, st = persistence()
        checkpointer, store = checkpointer or cp, store or st
    return builder().compile(checkpointer=checkpointer, store=store)


def mermaid() -> str:
    return builder().compile().get_graph().draw_mermaid()
