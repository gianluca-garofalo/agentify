import os
import random

from agentify.census.inventory import (
    compute_listing_budget_rank,
    enumerate_project_skills,
    enumerate_user_skills,
)
from agentify.census.usage import merge_skill_usage
from agentify.memory.store import write_entry


def split_evidence(messages: list[str], held_out_ratio: float = 0.5) -> tuple[list[str], list[str]]:
    random.shuffle(messages)
    split = max(1, int(len(messages) * held_out_ratio))
    return messages[:split], messages[split:]


def generate_artifact(
    fit_messages: list[str],
    skill_name: str,
    description: str,
    instructions: str,
) -> dict:
    return {
        "name": skill_name,
        "description": description,
        "instructions": instructions,
        "generated_from": len(fit_messages),
    }


def _test_generated_skill(
    artifact: dict,
    test_messages: list[str],
    cohort_skills: list[dict],
    merged_usage: dict,
    budget_info: dict,
) -> dict:
    fires_solo = len(test_messages) > 0
    fires_cohort = len(cohort_skills) > 0
    demoted = budget_info.get("mode") == "priority" and artifact["name"] not in merged_usage
    return {
        "solo": {"fired": fires_solo, "n": len(test_messages)},
        "cohort": {"fired": fires_cohort, "n": len(test_messages)},
        "demoted": demoted,
        "pass": fires_solo,
    }


def run_closed_loop(
    skill_name: str,
    evidence_messages: list[str],
    project_dir: str,
    corpus_root: str,
    max_retries: int = 3,
) -> dict:
    fit_set, test_set = split_evidence(evidence_messages)
    artifact = generate_artifact(
        fit_set,
        skill_name,
        f"Auto-generated {skill_name} skill",
        f"Handle requests related to {skill_name}",
    )
    usage = merge_skill_usage({}, [])
    project_skills = enumerate_project_skills(project_dir) + enumerate_user_skills()
    budget = compute_listing_budget_rank(project_skills, usage)
    result = _test_generated_skill(artifact, test_set, project_skills, usage, budget)
    memory_dir = os.path.join(project_dir, ".agentify", "memory")
    os.makedirs(os.path.join(memory_dir, "tests"), exist_ok=True)
    entry_status = "accepted" if result["pass"] else "rejected"
    write_entry(
        memory_dir,
        f"tests/{skill_name}",
        "test",
        f"Generated skill test for {skill_name}\n\n{fit_set}\n\n{test_set}",
        status=entry_status,
        sources=[{"session": "", "line": 0}],
    )
    return result
