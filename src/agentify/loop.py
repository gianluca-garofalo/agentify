import random

from agentify.census.inventory import (
    compute_listing_budget_rank,
    enumerate_project_skills,
    enumerate_user_skills,
)
from agentify.census.usage import merge_skill_usage
from agentify.claude.skill import write_skills
from agentify.memory.store import write_entry
from agentify.sandbox import run_generation, run_probe
from agentify.trigger import diagnose_result


def split_evidence(messages: list[str], held_out_ratio: float = 0.5) -> tuple[list[str], list[str]]:
    random.shuffle(messages)
    split = max(1, int(len(messages) * held_out_ratio))
    return messages[:split], messages[split:]


def _generation_prompt(skill_name: str, fit_messages: list[str]) -> str:
    examples = "\n".join(f"- {m}" for m in fit_messages) or "(no examples)"
    return (
        f"Write a one-sentence Claude Code skill description for a skill named "
        f"'{skill_name}' that should trigger on requests like:\n{examples}"
    )


def generate_artifact(
    fit_messages: list[str],
    skill_name: str,
    *,
    claude_bin: str = "claude",
) -> dict:
    prompt = _generation_prompt(skill_name, fit_messages)
    description = run_generation(prompt, claude_bin=claude_bin)
    if not description:
        description = f"Handles requests related to {skill_name}"
    return {
        "name": skill_name,
        "description": description,
        "instructions": description,
        "generated_from": len(fit_messages),
    }


def rewrite_artifact(artifact: dict, fit_messages: list[str], attempt: int) -> dict:
    """Fails-solo fix (Plan 3): rewrite the description using more of the
    user's real vocabulary. Never sees the held-out test set."""
    extra = fit_messages[: attempt + 1] if fit_messages else []
    vocab_hint = "; ".join(extra) if extra else artifact["name"]
    new_description = f"{artifact['description']} (for requests like: {vocab_hint})"
    return {**artifact, "description": new_description, "instructions": new_description}


def _skill_override_candidates(
    project_skills: list[dict], usage: dict, exclude: str, limit: int = 3
) -> list[str]:
    """The real remedy when a new skill would be demoted (Plan 5): free
    listing space by suggesting skillOverrides on the lowest-usage
    existing skills, rather than pretending the new skill can be rewritten
    around the budget."""
    candidates = [s["name"] for s in project_skills if s["name"] != exclude]
    candidates.sort(key=lambda n: usage.get(n, {}).get("usageCount", 0) or 0)
    return candidates[:limit]


def _test_generated_skill(
    artifact: dict,
    test_messages: list[str],
    cohort_skills: list[dict],
    merged_usage: dict,
    *,
    claude_bin: str = "claude",
    budget_chars: int = 1536,
) -> dict:
    """The delivery gate (Plan 5): test in the COHORT arm, on held-out
    messages the generator never saw, with the user's real skill set and
    seeded skillUsage -- a solo pass alone is not sufficient (a brand-new
    skill always scores 0 in a tiny solo listing and would pass there
    regardless of the real, over-budget listing it will actually live in).
    """
    artifact_skill = {
        "name": artifact["name"],
        "description": artifact["description"],
        "body": artifact.get("instructions", ""),
    }
    all_skills = cohort_skills + [artifact_skill]
    budget_info = compute_listing_budget_rank(all_skills, merged_usage, budget_chars=budget_chars)
    demoted = artifact["name"] in (budget_info.get("demoted") or [])

    raw_fires = 0
    clean_fires = 0
    collisions = []
    for msg in test_messages:
        probe_result = run_probe(
            msg,
            claude_bin=claude_bin,
            skill_usage=merged_usage,
            project_skills=all_skills,
        )
        fired_skills = probe_result.get("skills", [])
        if artifact["name"] in fired_skills:
            raw_fires += 1
            if len(fired_skills) == 1:
                clean_fires += 1
            else:
                collisions.append({"prompt": msg, "fired_with": fired_skills})

    n = len(test_messages)
    passed = n > 0 and clean_fires == n and not demoted

    return {
        "raw_fires": raw_fires,
        "clean_fires": clean_fires,
        "n": n,
        "demoted": demoted,
        "collisions": collisions,
        "budget_info": budget_info,
        "pass": passed,
    }


def _command_fallback(skill_name: str, max_retries: int) -> dict:
    """Plan 5 fallback: a skill that still never fires after bounded
    retries downgrades to a `/command` recommendation. A slash command
    always fires because the user invokes it explicitly by name -- the
    trade-off is losing auto-trigger convenience in exchange for
    guaranteed delivery."""
    command = f"/{skill_name}"
    return {
        "recommendation": f"deliver `{command}` as a slash command instead of a skill",
        "command": command,
        "reason": (
            f"'{skill_name}' never fired after {max_retries} rewrite attempt(s); "
            "a slash command is always invoked explicitly by name, so it always "
            "fires -- at the cost of the auto-trigger convenience a skill would "
            "have given if it had worked."
        ),
    }


def run_closed_loop(
    skill_name: str,
    evidence_messages: list[str],
    project_dir: str,
    corpus_root: str,
    *,
    max_retries: int = 3,
    claude_bin: str = "claude",
    raw_skill_usage: dict | None = None,
    existing_firing_mode: str | None = None,
) -> dict:
    """The closed loop (Plan 5): generate -> test (cohort, held-out) ->
    rewrite -> retry, bounded. Never ships a dead skill: nothing is
    delivered unless the gate actually saw it fire, cleanly, in the
    cohort arm. `corpus_root` is accepted for interface stability
    (future: replay real sessions for state construction) but not read
    here -- the gate does not need transcripts to test a brand-new
    artifact.
    """
    del corpus_root

    if existing_firing_mode == "state":
        return {
            "pass": False,
            "delivered": False,
            "refused": True,
            "reason": "state-triggered skill -- was not validly tested, never modified",
            "fallback": None,
            "fallback_rate": 0.0,
            "generate_vs_hint": None,
        }

    fit_set, test_set = split_evidence(list(evidence_messages))
    if not test_set:
        return {
            "pass": False,
            "delivered": False,
            "refused": True,
            "reason": "no held-out messages available to test against",
            "fallback": None,
            "fallback_rate": 0.0,
            "generate_vs_hint": None,
        }

    project_skills = enumerate_project_skills(project_dir) + enumerate_user_skills()
    usage = merge_skill_usage(raw_skill_usage or {}, [s["name"] for s in project_skills])

    artifact = generate_artifact(fit_set, skill_name, claude_bin=claude_bin)

    attempt = 0
    result = _test_generated_skill(artifact, test_set, project_skills, usage, claude_bin=claude_bin)
    while not result["pass"] and attempt < max_retries:
        attempt += 1
        artifact = rewrite_artifact(artifact, fit_set, attempt)
        result = _test_generated_skill(artifact, test_set, project_skills, usage, claude_bin=claude_bin)

    diagnosis = diagnose_result(
        skill_name, result["raw_fires"], result["n"], result["clean_fires"], result["n"],
        result["budget_info"],
    )

    entry_status = "accepted" if result["pass"] else "rejected"
    write_entry(
        project_dir,
        f"tests/{skill_name}",
        "test",
        f"Closed-loop delivery test for `{skill_name}`\n\n"
        f"fit set (n={len(fit_set)}), held-out test set (n={len(test_set)})\n"
        f"attempts: {attempt + 1}\n"
        f"raw fires: {result['raw_fires']}/{result['n']}, clean fires: {result['clean_fires']}/{result['n']}\n"
        f"demoted: {result['demoted']}\n"
        f"diagnosis: {diagnosis['diagnosis']}\n",
        status=entry_status,
        sources=[{"session": "", "line": 0}],
    )

    delivered = False
    skill_overrides_suggestion = None
    fallback = None
    if result["pass"]:
        write_skills(
            project_dir,
            [
                {
                    "name": skill_name,
                    "description": artifact["description"],
                    "instructions": artifact["instructions"],
                }
            ],
        )
        delivered = True
    elif result["demoted"]:
        skill_overrides_suggestion = _skill_override_candidates(project_skills, usage, skill_name)
    else:
        fallback = _command_fallback(skill_name, max_retries)

    generate_count = 1
    hint_count = attempt

    result["delivered"] = delivered
    result["refused"] = False
    result["attempts"] = attempt + 1
    result["artifact"] = artifact
    result["diagnosis"] = diagnosis
    result["skill_overrides_suggestion"] = skill_overrides_suggestion
    result["fallback"] = fallback
    result["fallback_rate"] = 1.0 if fallback else 0.0
    result["generate_vs_hint"] = generate_count / (hint_count or 1)
    return result
