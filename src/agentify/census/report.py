from datetime import datetime, timezone

from agentify.models import (
    CensusResult,
    SkillInfo,
    NativeInventory,
    ListingBudget,
    CoverageWindow,
)


def build_census(
    project_dir: str,
    corpus_root: str | None = None,
    transcript_attributions: dict | None = None,
    coverage: dict | None = None,
    merged_usage: dict | None = None,
    skill_overrides: dict | None = None,
    native: dict | None = None,
    project_skills: list | None = None,
    user_skills: list | None = None,
    plugin_skills: list | None = None,
    project_agents: list | None = None,
    user_agents: list | None = None,
    plugin_agents: list | None = None,
    project_commands: list | None = None,
    user_commands: list | None = None,
    plugin_commands: list | None = None,
    plugin_hooks: list | None = None,
    budget: dict | None = None,
    warnings: list | None = None,
    exclude_cwd: str | None = None,
    sessions: list | None = None,
) -> CensusResult:
    now = datetime.now(timezone.utc).isoformat()
    result = CensusResult(generated_at=now)
    result.native = NativeInventory(
        flags=native.get("flags", []) if native else [],
        slash_commands=native.get("slash_commands", []) if native else [],
    )
    if coverage:
        result.coverage = CoverageWindow(
            from_=coverage.get("from", ""),
            to=coverage.get("to", ""),
            sessions=coverage.get("sessions", 0),
        )
    if budget:
        result.listing_budget = ListingBudget(
            chars_used=budget.get("chars_used", 0),
            budget_chars=budget.get("budget_chars", 0),
            mode=budget.get("mode", "unknown"),
        )
    all_skills = (project_skills or []) + (user_skills or []) + (plugin_skills or [])
    seen = set()
    from agentify.census.classify import classify_firing_mode
    for s in all_skills:
        name = s["name"]
        if name in seen:
            continue
        seen.add(name)
        fires = len((transcript_attributions or {}).get(name, []))
        override = (skill_overrides or {}).get(name, None)
        fixable = []
        if s["source"] in ("project", "user"):
            fixable.append("rewrite")
        fixable.append("override")
        
        # Classify firing mode using classify_firing_mode
        firing_mode = "unknown"
        if sessions is not None:
            firing_mode = classify_firing_mode(
                name,
                (transcript_attributions or {}).get(name, []),
                sessions
            )
        elif fires == 0:
            firing_mode = "never"
            
        skill_info = SkillInfo(
            name=name,
            source=s["source"],
            plugin=s.get("plugin"),
            path=s.get("path"),
            fires=fires,
            invocation={"user": 0, "model": 0, "unclassifiable": 0},
            firing_mode=firing_mode,
            listing="full",
            override=override,
            fixable_by=fixable,
        )
        result.skills.append(skill_info)
    all_agents = (project_agents or []) + (user_agents or []) + (plugin_agents or [])
    seen_agents = set()
    for a in all_agents:
        name = a["name"]
        if name in seen_agents:
            continue
        seen_agents.add(name)
        result.agents.append(
            SkillInfo(
                name=name,
                source=a["source"],
                plugin=a.get("plugin"),
                path=a.get("path"),
            )
        )
    all_commands = (project_commands or []) + (user_commands or []) + (plugin_commands or [])
    seen_commands = set()
    for c in all_commands:
        name = c["name"]
        if name in seen_commands:
            continue
        seen_commands.add(name)
        result.commands.append(
            SkillInfo(
                name=name,
                source=c["source"],
                plugin=c.get("plugin"),
                path=c.get("path"),
            )
        )
    for h in plugin_hooks or []:
        result.hooks.append(h)
    if warnings:
        result.warnings = warnings
    return result


def render_status_text(result: CensusResult) -> str:
    lines = []
    if result.coverage:
        c = result.coverage
        lines.append(
            f"Coverage: {c.from_} to {c.to}, {c.sessions} sessions"
        )
    lines.append("")
    lines.append(f"{'SKILL':<25} {'SOURCE':<18} {'FIRED':<8} {'LISTING':<12}")
    lines.append("-" * 63)
    for s in result.skills:
        lines.append(
            f"{s.name:<25} {s.source:<18} {s.fires:<8} {s.listing:<12}"
        )
    if result.hooks:
        lines.append("")
        lines.append("PLUGIN HOOKS:")
        for h in result.hooks:
            lines.append(
                f"  {h.get('plugin', '?')}: {h.get('description', h.get('event', '?'))}"
            )
    if result.warnings:
        lines.append("")
        lines.append("WARNINGS:")
        for w in result.warnings:
            lines.append(f"  - {w}")
    lb = result.listing_budget
    lines.append(
        f"\nlisting: {lb.chars_used} chars vs {lb.budget_chars} budget — {lb.mode}"
    )
    return "\n".join(lines)


def status_human(project_dir: str, census: CensusResult) -> str:
    header = "SKILLS                SOURCE           FIRED  LISTING     FIXABLE BY"
    sep = "-" * len(header)
    rows = []
    for s in census.skills:
        fixable = " | ".join(s.fixable_by) if s.fixable_by else "—"
        rows.append(
            f"{s.name:<20} {s.source:<16} {str(s.fires):<6} {s.listing:<12} {fixable}"
        )
    return "\n".join([header, sep] + rows)


def status_json(census: CensusResult) -> str:
    return census.model_dump_json(indent=2)
