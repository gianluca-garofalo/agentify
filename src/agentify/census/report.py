from datetime import datetime, timezone

from agentify.census.classify import (
    classify_firing_mode,
    classify_invocations,
    classify_listing_status,
)
from agentify.models import (
    CensusResult,
    SkillInfo,
    NativeInventory,
    ListingBudget,
    CoverageWindow,
)


import json

def _estimate_tokens(data) -> int:
    # 1 token is roughly 4 characters
    char_len = len(json.dumps(data))
    return max(1, char_len // 4)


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
    plugin_lsps: list | None = None,
    plugin_monitors: list | None = None,
    plugin_themes: list | None = None,
    plugin_user_configs: list | None = None,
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

        firing_mode = "unknown"
        invocation = {"user": 0, "model": 0, "unclassifiable": 0}
        if sessions is not None:
            fire_records = (transcript_attributions or {}).get(name, [])
            firing_mode = classify_firing_mode(name, fire_records, sessions)
            invocation = classify_invocations(name, fire_records, sessions)
        elif fires == 0:
            firing_mode = "never"

        is_builtin = s["source"] == "builtin"
        usage_entry = (merged_usage or {}).get(name, {})
        listing = classify_listing_status(name, usage_entry, budget or {}, is_builtin)

        skill_info = SkillInfo(
            name=name,
            source=s["source"],
            plugin=s.get("plugin"),
            path=s.get("path"),
            fires=fires,
            invocation=invocation,
            firing_mode=firing_mode,
            listing=listing,
            override=override,
            fixable_by=fixable,
        )
        result.skills.append(skill_info)

    # fired-but-absent: attributed in transcripts but not backed by any
    # enumerated project/user/plugin skill file. This may mean the skill was
    # removed, or that it is a builtin — Claude Code's compiled-in skills
    # have no file surface, so their count and names cannot be enumerated
    # (see Plan 2 A4); we do not fabricate a builtin list here.
    fired_but_absent = []
    for name, records in (transcript_attributions or {}).items():
        if name in seen:
            continue
        seen.add(name)
        fired_but_absent.append(name)
        fires = len(records)
        firing_mode = "unknown"
        invocation = {"user": 0, "model": 0, "unclassifiable": 0}
        if sessions is not None:
            firing_mode = classify_firing_mode(name, records, sessions)
            invocation = classify_invocations(name, records, sessions)
        elif fires == 0:
            firing_mode = "never"
        result.skills.append(
            SkillInfo(
                name=name,
                source="fired-but-absent",
                plugin=None,
                path=None,
                fires=fires,
                invocation=invocation,
                firing_mode=firing_mode,
                listing="hidden",
                override=(skill_overrides or {}).get(name),
                fixable_by=[],
            )
        )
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
    for lsp in plugin_lsps or []:
        result.lsps.append(lsp)
    for m in plugin_monitors or []:
        result.monitors.append(m)
    for t in plugin_themes or []:
        result.themes.append(t)
    for uc in plugin_user_configs or []:
        result.user_configs.append(uc)

    all_warnings = list(warnings or [])
    if fired_but_absent:
        all_warnings.append(
            "fired in transcripts but no longer installed anywhere: "
            + ", ".join(sorted(fired_but_absent))
            + " (removed, or a builtin — builtins have no file and cannot be"
            " enumerated; use skillOverrides to control them)"
        )
    if all_warnings:
        result.warnings = all_warnings
    return result


_TABLE_HEADER = f"{'SKILL':<22} {'SOURCE':<18} {'FIRED':<7} {'LISTING':<11} FIXABLE BY"


def _render_skill_row(s: SkillInfo) -> str:
    fixable = " | ".join(s.fixable_by) if s.fixable_by else "—"
    return f"{s.name:<22} {s.source:<18} {s.fires:<7} {s.listing:<11} {fixable}"


def _render_section(title: str, skills: list[SkillInfo]) -> list[str]:
    lines = [title, _TABLE_HEADER, "-" * len(_TABLE_HEADER)]
    if not skills:
        lines.append("  (none)")
    else:
        lines.extend(_render_skill_row(s) for s in skills)
    return lines


def render_status_text(census: CensusResult, *, team: bool = False) -> str:
    lines = []
    if census.coverage:
        c = census.coverage
        lines.append(
            f"Coverage: {c.from_} to {c.to}, {c.sessions} sessions"
            " (Claude Code deletes session files after cleanupPeriodDays,"
            " default 30 days — these counts reflect roughly that window,"
            " not all-time usage)"
        )
    else:
        lines.append("Coverage: no transcript history found")
    lines.append("")

    # THIS PROJECT (this repo's own skills) vs YOUR MACHINE (everything
    # machine-global: user skills, plugins, builtins, fired-but-absent).
    project_skills = [s for s in census.skills if s.source == "project"]
    machine_skills = [s for s in census.skills if s.source != "project"]

    lines.extend(_render_section("THIS PROJECT", project_skills))
    lines.append("")
    lines.extend(_render_section("YOUR MACHINE", machine_skills))
    lines.append("")

    fired_at_least_once = [s for s in census.skills if s.fires > 0]
    total = len(census.skills)
    lines.append(
        f"Healthy: {len(fired_at_least_once)}/{total} skills have fired at least once"
        " (known passively, from deduplicated transcript attributions — no probe run)."
    )

    if census.hooks:
        lines.append("")
        lines.append("PLUGIN HOOKS:")
        for h in census.hooks:
            lines.append(
                f"  {h.get('plugin', '?')}: {h.get('description', h.get('event', '?'))}"
            )
    if census.lsps:
        lines.append("")
        lines.append("LSP SERVERS:")
        for item in census.lsps:
            tokens = _estimate_tokens(item.get("config"))
            lines.append(
                f"  {item.get('plugin', '?')}: inline lspServers/config ({tokens} tokens est.)"
            )
    if census.monitors:
        lines.append("")
        lines.append("BACKGROUND MONITORS:")
        for item in census.monitors:
            tokens = _estimate_tokens(item.get("config"))
            lines.append(
                f"  {item.get('plugin', '?')}: inline experimental.monitors/config ({tokens} tokens est.)"
            )
    if census.themes:
        lines.append("")
        lines.append("THEMES:")
        for item in census.themes:
            if "files" in item:
                files_str = ", ".join(item["files"])
                lines.append(f"  {item.get('plugin', '?')}: themes/ ({files_str})")
            else:
                tokens = _estimate_tokens(item.get("config"))
                lines.append(f"  {item.get('plugin', '?')}: inline experimental.themes ({tokens} tokens est.)")
    if census.user_configs:
        lines.append("")
        lines.append("USER CONFIGURATION SCHEMAS:")
        for item in census.user_configs:
            tokens = _estimate_tokens(item.get("config"))
            lines.append(
                f"  {item.get('plugin', '?')}: userConfig ({tokens} tokens est.)"
            )
    if census.warnings:
        lines.append("")
        lines.append("WARNINGS:")
        for w in census.warnings:
            lines.append(f"  - {w}")
    lb = census.listing_budget
    lines.append(
        f"\nlisting: {lb.chars_used} chars vs {lb.budget_chars} budget — {lb.mode}"
    )

    if team:
        lines.append("")
        lines.append("TEAM POLICY (committable .claude/settings.json skillOverrides):")
        overridden = [s for s in project_skills if s.override is not None]
        if not overridden:
            lines.append("  (no skillOverrides set on project skills)")
        else:
            for s in overridden:
                lines.append(f"  {s.name}: {_render_override_value(s.override)}")

    return "\n".join(lines)


def _render_override_value(value: str | bool | None) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value)


def render_list(census: CensusResult) -> str:
    lines = ["SKILLS"]
    if not census.skills:
        lines.append("  (none)")
    for s in census.skills:
        invocable = s.source in ("project", "user", "plugin")
        invoke = f"/{s.name}" if invocable else f"{s.name} (model-invoked only)"
        lines.append(f"  {s.name:<22} {s.source:<18} invoke: {invoke}")

    lines.append("")
    lines.append("COMMANDS")
    if not census.commands:
        lines.append("  (none)")
    for c in census.commands:
        name = c.get("name") if isinstance(c, dict) else getattr(c, "name", "?")
        source = c.get("source") if isinstance(c, dict) else getattr(c, "source", "?")
        lines.append(f"  /{name:<21} {source}")

    return "\n".join(lines)


def status_json(census: CensusResult) -> str:
    return census.model_dump_json(indent=2)
