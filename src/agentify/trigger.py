import random

from agentify.census.classify import classify_firing_mode
from agentify.census.inventory import compute_listing_budget_rank
from agentify.memory.store import write_entry
from agentify.memory.vocab import load_vocabulary
from agentify.probes import build_probe_prompt, cached_result, probe_cache_key, write_cache
from agentify.sandbox import run_probe


# Plan 3 quota discipline: "a positive probe takes 31-45 seconds". Used only
# to turn --budget-minutes into a probe-count cap before anything runs.
ESTIMATED_PROBE_SECONDS = 40

CONTROL_PROMPT = "What is 2 + 2?"


def schedule_probes(
    skills: list[dict],
    transcript_attributions: dict,
    merged_usage: dict,
    max_runs: int | None = None,
    budget_minutes: int | None = None,
    dry_run: bool = False,
    sessions: list | None = None,
) -> dict:
    filtered_skills = []
    skipped_count = 0
    for s in skills:
        name = s["name"]
        firing_mode = s.get("firing_mode")
        if not firing_mode and sessions is not None:
            firing_mode = classify_firing_mode(
                name,
                transcript_attributions.get(name, []),
                sessions
            )
        if firing_mode == "state":
            skipped_count += 1
            continue
        filtered_skills.append(s)

    never_fired = []
    has_fired = []
    for s in filtered_skills:
        name = s["name"]
        fires = len(transcript_attributions.get(name, []))
        if fires == 0:
            never_fired.append(s)
        else:
            has_fired.append(s)
    cohort_pool = never_fired + [s for s in has_fired if s["name"] in merged_usage]
    probes = []
    for s in cohort_pool[:max_runs] if max_runs else cohort_pool:
        probes.append({
            "skill": s["name"],
            "arm": "cohort",
            "tier": 2,
            "expected": "fire",
        })
    solo_candidates = [p for p in probes if p["expected"] == "fire"]
    for s in solo_candidates[:3]:
        probes.append({
            "skill": s["skill"],
            "arm": "solo",
            "tier": 2,
            "expected": "fire",
        })
    random.shuffle(probes)

    warnings = []
    if skipped_count > 0:
        warnings.append(f"Skipped {skipped_count} state-triggered skills for safety")

    return {
        "total_probes": len(probes),
        "cohort_probes": len([p for p in probes if p["arm"] == "cohort"]),
        "solo_probes": len([p for p in probes if p["arm"] == "solo"]),
        "passive_answered": len(has_fired),
        "probes": probes[:5] if dry_run else probes,
        "warnings": warnings,
    }


def classify_skill_from_history(
    skill_name: str,
    fire_events: list[dict],
    sessions: list[dict],
    description: str = "",
) -> str:
    if not fire_events:
        if "after" in description.lower() or "when" in description.lower():
            return "state"
        return "never"
    return "prompt"


def diagnose_result(
    skill_name: str,
    solo_fires: int,
    solo_total: int,
    cohort_fires: int,
    cohort_total: int,
    budget_info: dict,
) -> dict:
    if solo_total > 0 and solo_fires == 0:
        return {"diagnosis": "broken description", "fix": "rewrite"}
    if budget_info.get("mode") == "priority":
        return {"diagnosis": "demoted by listing budget", "fix": "free space with skillOverrides"}
    if solo_fires > 0 and cohort_fires == 0:
        return {"diagnosis": "out-competed", "fix": "narrow competitor"}
    return {"diagnosis": "working", "fix": None}


def _classify(skill: dict, attributions: dict, sessions: list) -> str:
    firing_mode = skill.get("firing_mode")
    if firing_mode:
        return firing_mode
    return classify_firing_mode(skill["name"], attributions.get(skill["name"], []), sessions)


def _split_by_mode(
    skills: list[dict], attributions: dict, sessions: list
) -> tuple[list[dict], list[dict], list[dict]]:
    """Split skills into (testable, state_skipped, passive_answered).

    state_skipped skills are never probed -- they were not validly tested
    by a prompt (Plan 3's safety guardrail). passive_answered skills have
    real organic fires already, so the corpus outranks the sandbox and no
    probe is scheduled for them either. What remains (testable minus
    passive_answered) is the probe pool -- the residue, per Plan 3.
    """
    testable = []
    state_skipped = []
    passive_answered = []
    for s in skills:
        mode = _classify(s, attributions, sessions)
        if mode == "state":
            state_skipped.append(s)
            continue
        testable.append(s)
        if len(attributions.get(s["name"], [])) > 0:
            passive_answered.append(s)
    return testable, state_skipped, passive_answered


def _probe_pool(testable: list[dict], passive_answered: list[dict]) -> list[dict]:
    passive_names = {s["name"] for s in passive_answered}
    return [s for s in testable if s["name"] not in passive_names]


def _skill_as_probe_target(skill: dict) -> dict:
    return {
        "name": skill["name"],
        "description": skill.get("description", ""),
        "body": skill.get("body", skill.get("description", "")),
        "type": skill.get("type", "skill"),
        "path": skill.get("path"),
    }


def _build_probe(
    name: str,
    skill: dict,
    project_dir: str,
    organic_openers: dict[str, list[str]] | None,
) -> dict:
    if skill.get("type") == "agent":
        return {"prompt": f"@{name} hello", "tier": 1}
    vocabulary = load_vocabulary(project_dir, name)
    openers = (organic_openers or {}).get(name)
    return build_probe_prompt(
        name,
        skill.get("body", skill.get("description", "")),
        vocabulary=vocabulary,
        organic_openers=openers,
    )


def run_trigger_test(
    *,
    skills: list[dict],
    attributions: dict,
    usage: dict,
    sessions: list,
    dry_run: bool,
    max_runs: int | None = None,
    budget_minutes: int | None = None,
    claude_bin: str = "claude",
    project_dir: str = ".",
    cache_dir: str | None = None,
    organic_openers: dict[str, list[str]] | None = None,
) -> dict:
    """The real `agentify test` engine (Plan 3).

    Dry-run is passive-first and never launches `claude`: it reports what
    the transcripts already answer for free versus what a live run would
    have to probe. Live drives the sandbox (`sandbox.run_probe`) in a
    cohort-primary schedule, emits the collision matrix, runs a solo arm
    only for skills that fired 0/n in cohort, asserts the control arm is
    clean, honors --max-runs/--budget-minutes with an honest report of
    what was dropped, reuses the content-addressed probe cache, and writes
    every verdict to memory/tests/.
    """
    testable, state_skipped, passive_answered = _split_by_mode(skills, attributions, sessions)
    probe_pool = _probe_pool(testable, passive_answered)

    warnings = []
    if state_skipped:
        warnings.append(
            f"{len(state_skipped)} state-triggered skill(s) were not tested "
            "(not validly testable by a prompt probe): "
            + ", ".join(s["name"] for s in state_skipped)
        )

    if dry_run:
        return {
            "dry_run": True,
            "would_probe": [s["name"] for s in probe_pool],
            "passive_answered": [s["name"] for s in passive_answered],
            "state_skipped": [s["name"] for s in state_skipped],
            "probe_count": len(probe_pool),
            "estimated_wall_clock_s": len(probe_pool) * ESTIMATED_PROBE_SECONDS,
            "upper_bound_caveat": (
                "Probes use --allowedTools Skill (forced-choice); scores are an "
                "upper bound on real-world firing."
            ),
            "warnings": warnings,
        }

    cohort_targets = [_skill_as_probe_target(s) for s in testable]
    budget_info = compute_listing_budget_rank(cohort_targets, usage)

    dropped = []
    ordered_pool = list(probe_pool)
    random.shuffle(ordered_pool)  # Plan 3: randomise probe order
    if max_runs is not None and len(ordered_pool) > max_runs:
        dropped.extend(s["name"] for s in ordered_pool[max_runs:])
        ordered_pool = ordered_pool[:max_runs]
    if budget_minutes is not None:
        budget_cap = max(int(budget_minutes * 60 // ESTIMATED_PROBE_SECONDS), 0)
        if len(ordered_pool) > budget_cap:
            dropped.extend(s["name"] for s in ordered_pool[budget_cap:])
            ordered_pool = ordered_pool[:budget_cap]

    cache_dir = cache_dir or ".agentify/cache/probes"

    control_result = run_probe(CONTROL_PROMPT, claude_bin=claude_bin)
    control_clean = not control_result["fired"]
    if not control_clean:
        warnings.append(
            "control arm fired ("
            + ", ".join(control_result["skills"])
            + ") -- the sandbox is leaking and these scores are unreliable"
        )

    collision_matrix: dict[str, list[str]] = {}
    cohort_fires: dict[str, int] = {}
    probe_tiers: dict[str, int] = {}
    subagent_diagnostics_map: dict[str, dict] = {}

    for skill in ordered_pool:
        name = skill["name"]
        probe = _build_probe(name, skill, project_dir, organic_openers)
        prompt = probe["prompt"]
        probe_tiers[name] = probe["tier"]
        key = probe_cache_key(
            skill.get("description", ""),
            skill.get("body", ""),
            [t["name"] for t in cohort_targets],
            usage,
            prompt,
        )
        cached = cached_result(cache_dir, key)
        if cached is not None:
            probe_result = cached
        else:
            is_subagent = skill.get("type") == "agent"
            disallowed_tools = []
            max_turns = None
            if is_subagent and skill.get("path"):
                import os
                if os.path.isfile(skill["path"]):
                    try:
                        import frontmatter
                        post = frontmatter.load(skill["path"])
                        disallowed_tools = post.get("disallowedTools", []) or []
                        max_turns = post.get("maxTurns")
                    except Exception:
                        pass
            probe_result = run_probe(
                prompt,
                claude_bin=claude_bin,
                skill_usage=usage,
                project_skills=cohort_targets,
                is_subagent=is_subagent,
                disallowed_tools=disallowed_tools,
                max_turns=max_turns,
            )
            write_cache(cache_dir, key, probe_result)

        fired_skills = probe_result.get("skills", [])
        collision_matrix[name] = fired_skills
        cohort_fires[name] = 1 if name in fired_skills else 0
        if skill.get("type") == "agent":
            subagent_diagnostics_map[name] = probe_result.get("subagent_diagnostics", {})

    zero_in_cohort = [s for s in ordered_pool if cohort_fires.get(s["name"]) == 0]
    solo_results = {}
    for skill in zero_in_cohort:
        name = skill["name"]
        prompt = _build_probe(name, skill, project_dir, organic_openers)["prompt"]
        probe_result = run_probe(
            prompt,
            claude_bin=claude_bin,
            skill_usage=usage,
            project_skills=[_skill_as_probe_target(skill)],
        )
        solo_results[name] = 1 if name in probe_result.get("skills", []) else 0

    diagnoses = {}
    for skill in ordered_pool:
        name = skill["name"]
        cohort_fired = cohort_fires.get(name, 0)
        if name in solo_results:
            diagnosis = diagnose_result(
                name, solo_results[name], 1, cohort_fired, 1, budget_info
            )
        else:
            diagnosis = {"diagnosis": "working", "fix": None}
        diagnoses[name] = diagnosis

        entry_status = "accepted" if diagnosis["diagnosis"] == "working" else "rejected"
        write_entry(
            project_dir,
            f"tests/{name}",
            "test",
            f"Trigger test for `{name}`\n\n"
            f"tier: {probe_tiers.get(name)}\n"
            f"cohort fired: {bool(cohort_fired)}\n"
            f"collision: {collision_matrix.get(name, [])}\n"
            f"diagnosis: {diagnosis['diagnosis']}\n",
            status=entry_status,
            sources=[{"session": "", "line": 0}],
        )

    return {
        "dry_run": False,
        "control_clean": control_clean,
        "collision_matrix": collision_matrix,
        "cohort_fires": cohort_fires,
        "solo_fires": solo_results,
        "diagnoses": diagnoses,
        "probe_tiers": probe_tiers,
        "subagent_diagnostics": subagent_diagnostics_map,
        "passive_answered": [s["name"] for s in passive_answered],
        "state_skipped": [s["name"] for s in state_skipped],
        "dropped": dropped,
        "budget_info": budget_info,
        "n": len(ordered_pool),
        "warnings": warnings,
    }
