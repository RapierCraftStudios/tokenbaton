"""Check draft isolation and concurrent edits using the existing project context."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import tempfile
from concurrent.futures import ThreadPoolExecutor

with tempfile.TemporaryDirectory() as home:
    os.environ["TOKENBATON_HOME"] = home
    os.environ["TOKENBATON_TMUX_SOCKET"] = "baton-workspace-test-none"
    path = Path(__file__).resolve().parents[1] / "bin/tokenbaton-board-web"
    loader = importlib.machinery.SourceFileLoader("board_test", str(path))
    board = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(board)
    project = {"key": "p1234"}
    board.cop_draft({"version": 0, "text": "main"})
    with board.cop_in(project):
        assert board.cop_draft() == {"version": 0, "text": ""}
        board.cop_draft({"version": 0, "text": "project"})
    with board.cop_in({"key": "p1235"}):
        assert board.cop_draft()["text"] == ""

    def edit(text):
        with board.cop_in(project):
            return board.cop_draft({"version": 1, "text": text})

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(edit, ["phone", "desktop"]))
    assert sum(bool(r.get("conflict")) for r in results) == 1
    assert results[0]["text"] == results[1]["text"]
    with board.cop_in(project):
        assert board.cop_draft() == {"version": 2, "text": results[0]["text"]}
        assert board.cop_draft({"version": 2, "text": ""})["text"] == ""
    assert board.cop_draft()["text"] == "main"
    print("PASS isolated drafts, concurrent edits, reload and clearing")
