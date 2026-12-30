"""核验版独立体验入口。仅供本机合成资料试用。"""
import argparse
from pathlib import Path

from .agent_preview import _configure, serve, tool_run
from .agent_samples import SamplePlanner
from .decision_samples import DecisionLab, resolve_decision


def page():
    return Path(__file__).with_name("agent_lab.html").read_text(encoding="utf-8")


class Progress:
    def __init__(self, state):
        self.task = state["task_id"]
        self.stream = state["is_stream"]
        self.current = None

    def __call__(self, label):
        from knowledge.processor.query_process.base import BaseNode
        from knowledge.utils.task_utils import add_running_task, add_done_task

        if self.current:
            add_done_task(self.task, self.current)
        self.current = label
        if label:
            add_running_task(self.task, label)
        if self.stream:
            BaseNode._push_progress(self.task)


class VerifiedHost:
    def stream(self, state):
        from knowledge.processor.query_process.agent.service import DecisionService

        run, progress = tool_run(state), Progress(state)
        service = DecisionService(run, SamplePlanner(), progress=progress)
        result = service.respond(resolve_decision(state["original_query"]))
        run.check()
        progress(None)
        yield {"answer_output": {"answer": result.text, "outcome": result.code}}


def create_preview(patch, origin):
    return _configure(patch, origin, VerifiedHost(), page, lab_factory=DecisionLab)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="本机核验体验")
    parser.add_argument("--port", type=int, default=18764)
    parser.add_argument("--lifetime", type=int, default=3600)
    args = parser.parse_args()
    serve(create_preview, args.port, args.lifetime)
