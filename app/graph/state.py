from typing import TypedDict


class PipelineState(TypedDict, total=False):
    idea: str
    architecture: str
    code: str
    review_score: int
    review_feedback: str
    tests: str
    symbolic_report: dict   # RuleReport.to_dict() from symbolic_validator_node
    similar_past_projects: list  # search results from memory_search_node
    final_output: dict
    retry_count: int
    max_retries: int
    task_id: str            # pipeline taskId from Node.js — used as socket.io room key
    callback_url: str       # Node.js endpoint that receives progress POSTs
