import random


def schedule_probes(
    skills: list[dict],
    transcript_attributions: dict,
    merged_usage: dict,
    max_runs: int | None = None,
    budget_minutes: int | None = None,
    dry_run: bool = False,
    sessions: list | None = None,
) -> dict:
    from agentify.census.classify import classify_firing_mode
    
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
