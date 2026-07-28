import json
import os
import re
import subprocess
from datetime import datetime, timezone

import frontmatter


DEFAULT_MANAGED_SETTINGS_PATH = "/Library/Application Support/ClaudeCode/managed-settings.json"


def enumerate_settings_files(
    project_dir: str, managed_path: str | None = None
) -> list[dict]:
    paths = []
    managed_settings = managed_path or DEFAULT_MANAGED_SETTINGS_PATH
    user_settings = os.path.expanduser("~/.claude/settings.json")
    project_settings = os.path.join(project_dir, ".claude", "settings.json")
    local_settings = os.path.join(project_dir, ".claude", "settings.local.json")

    if os.path.exists(managed_settings):
        paths.append({"path": managed_settings, "level": "managed"})
    if os.path.exists(user_settings):
        paths.append({"path": user_settings, "level": "user"})
    if os.path.exists(project_settings):
        paths.append({"path": project_settings, "level": "project"})
    if os.path.exists(local_settings):
        paths.append({"path": local_settings, "level": "local"})
    return paths


def read_settings_precedence(project_dir: str, managed_path: str | None = None) -> dict:
    result = {}
    files = enumerate_settings_files(project_dir, managed_path)
    # ARCH decision 9: managed > local > project > user. Apply lowest
    # priority first so a later `.update()` from a higher-priority file
    # wins; managed policy is applied last and always wins.
    priority = {"user": 0, "project": 1, "local": 2, "managed": 3}
    files.sort(key=lambda f: priority.get(f["level"], -1))
    for entry in files:
        try:
            with open(entry["path"], encoding="utf-8") as f:
                data = json.load(f)
            result.update(data)
        except (json.JSONDecodeError, OSError):
            continue
    return result


def get_enabled_plugins(settings: dict) -> dict[str, bool]:
    return settings.get("enabledPlugins", {}) or {}


def _read_skill_description(skill_path: str) -> str:
    try:
        post = frontmatter.load(skill_path)
    except (OSError, ValueError, UnicodeDecodeError):
        return ""
    return str(post.get("description", "") or "")


def enumerate_project_skills(project_dir: str) -> list[dict]:
    skills = []
    skills_dir = os.path.join(project_dir, ".claude", "skills")
    if not os.path.isdir(skills_dir):
        return skills
    for name in sorted(os.listdir(skills_dir)):
        skill_path = os.path.join(skills_dir, name, "SKILL.md")
        if os.path.isfile(skill_path):
            skills.append(
                {
                    "name": name,
                    "source": "project",
                    "path": skill_path,
                    "plugin": None,
                    "description": _read_skill_description(skill_path),
                    "type": "skill",
                }
            )
    return skills


def enumerate_user_skills() -> list[dict]:
    skills = []
    user_dir = os.path.expanduser("~/.claude/skills")
    if not os.path.isdir(user_dir):
        return skills
    for name in sorted(os.listdir(user_dir)):
        skill_path = os.path.join(user_dir, name, "SKILL.md")
        if os.path.isfile(skill_path):
            skills.append(
                {
                    "name": name,
                    "source": "user",
                    "path": skill_path,
                    "plugin": None,
                    "description": _read_skill_description(skill_path),
                    "type": "skill",
                }
            )
    return skills


def enumerate_plugin_skills(settings: dict) -> list[dict]:
    skills = []
    plugins = get_enabled_plugins(settings)
    if not plugins:
        return skills
    marketplace = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
    install_locations = {}
    if os.path.exists(marketplace):
        try:
            with open(marketplace, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
        for plugin_name, info in data.items():
            loc = info.get("installLocation", "") or ""
            if loc:
                install_locations[plugin_name] = loc
    for plugin_key in plugins:
        name = plugin_key.split("@")[0] if "@" in plugin_key else plugin_key
        loc = install_locations.get(plugin_key, install_locations.get(name, ""))
        if not loc:
            continue
        _scan_plugin_location(loc, plugin_key, skills)
    return skills


def _scan_plugin_location(loc: str, plugin_key: str, skills: list):
    dir_layout = os.path.join(loc, "skills")
    if os.path.isdir(dir_layout):
        for sname in sorted(os.listdir(dir_layout)):
            spath = os.path.join(dir_layout, sname, "SKILL.md")
            if os.path.isfile(spath):
                skills.append(
                    {
                        "name": sname,
                        "source": "plugin",
                        "path": spath,
                        "plugin": plugin_key,
                        "description": _read_skill_description(spath),
                        "type": "skill",
                    }
                )
    plugin_dir_layout = os.path.join(loc, "plugins")
    if os.path.isdir(plugin_dir_layout):
        for pname in sorted(os.listdir(plugin_dir_layout)):
            pskills = os.path.join(plugin_dir_layout, pname, "skills")
            if os.path.isdir(pskills):
                for sname in sorted(os.listdir(pskills)):
                    spath = os.path.join(pskills, sname, "SKILL.md")
                    if os.path.isfile(spath):
                        skills.append(
                            {
                                "name": sname,
                                "source": "plugin",
                                "path": spath,
                                "plugin": plugin_key,
                                "description": _read_skill_description(spath),
                                "type": "skill",
                            }
                        )


def enumerate_plugin_agents(settings: dict) -> list[dict]:
    agents = []
    plugins = get_enabled_plugins(settings)
    if not plugins:
        return agents
    marketplace = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
    install_locations = {}
    if os.path.exists(marketplace):
        try:
            with open(marketplace, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
        for plugin_name, info in data.items():
            loc = info.get("installLocation", "") or ""
            if loc:
                install_locations[plugin_name] = loc
    for plugin_key in plugins:
        name = plugin_key.split("@")[0] if "@" in plugin_key else plugin_key
        loc = install_locations.get(plugin_key, install_locations.get(name, ""))
        if not loc:
            continue
        dir_layout = os.path.join(loc, "agents")
        if os.path.isdir(dir_layout):
            for aname in sorted(os.listdir(dir_layout)):
                apath = os.path.join(dir_layout, aname, "AGENT.md")
                if os.path.isfile(apath):
                    agents.append(
                        {
                            "name": aname,
                            "source": "plugin",
                            "path": apath,
                            "plugin": plugin_key,
                            "type": "agent",
                        }
                    )
        plugin_dir_layout = os.path.join(loc, "plugins")
        if os.path.isdir(plugin_dir_layout):
            for pname in sorted(os.listdir(plugin_dir_layout)):
                pagents = os.path.join(plugin_dir_layout, pname, "agents")
                if os.path.isdir(pagents):
                    for aname in sorted(os.listdir(pagents)):
                        apath = os.path.join(pagents, aname, "AGENT.md")
                        if os.path.isfile(apath):
                            agents.append(
                                {
                                    "name": aname,
                                    "source": "plugin",
                                    "path": apath,
                                    "plugin": plugin_key,
                                    "type": "agent",
                                }
                            )
    return agents


def enumerate_plugin_hooks(settings: dict) -> list[dict]:
    hooks = []
    plugins = get_enabled_plugins(settings)
    if not plugins:
        return hooks
    marketplace = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
    install_locations = {}
    if os.path.exists(marketplace):
        try:
            with open(marketplace, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
        for plugin_name, info in data.items():
            loc = info.get("installLocation", "") or ""
            if loc:
                install_locations[plugin_name] = loc
    for plugin_key in plugins:
        name = plugin_key.split("@")[0] if "@" in plugin_key else plugin_key
        loc = install_locations.get(plugin_key, install_locations.get(name, ""))
        if not loc:
            continue
        _scan_plugin_hooks(loc, plugin_key, hooks)
    return hooks


def _scan_plugin_hooks(loc: str, plugin_key: str, hooks: list):
    hooks_file = os.path.join(loc, "hooks.json")
    if os.path.exists(hooks_file):
        try:
            with open(hooks_file, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            return
        for h in data if isinstance(data, list) else data.get("hooks", []):
            hooks.append(
                {
                    "plugin": plugin_key,
                    "event": h.get("event", ""),
                    "description": h.get("description", ""),
                    "type": "hook",
                }
            )


def enumerate_project_agents(project_dir: str) -> list[dict]:
    agents = []
    agents_dir = os.path.join(project_dir, ".claude", "agents")
    if not os.path.isdir(agents_dir):
        return agents
    for fname in sorted(os.listdir(agents_dir)):
        if fname.endswith(".md"):
            path = os.path.join(agents_dir, fname)
            agents.append(
                {
                    "name": os.path.splitext(fname)[0],
                    "source": "project",
                    "path": path,
                    "plugin": None,
                    "type": "agent",
                }
            )
    return agents


def enumerate_user_agents() -> list[dict]:
    agents = []
    user_dir = os.path.expanduser("~/.claude/agents")
    if not os.path.isdir(user_dir):
        return agents
    for fname in sorted(os.listdir(user_dir)):
        if fname.endswith(".md"):
            path = os.path.join(user_dir, fname)
            agents.append(
                {
                    "name": os.path.splitext(fname)[0],
                    "source": "user",
                    "path": path,
                    "plugin": None,
                    "type": "agent",
                }
            )
    return agents


def enumerate_project_commands(project_dir: str) -> list[dict]:
    commands = []
    commands_dir = os.path.join(project_dir, ".claude", "commands")
    if not os.path.isdir(commands_dir):
        return commands
    for fname in sorted(os.listdir(commands_dir)):
        if fname.endswith(".md"):
            path = os.path.join(commands_dir, fname)
            commands.append(
                {
                    "name": os.path.splitext(fname)[0],
                    "source": "project",
                    "path": path,
                    "plugin": None,
                    "type": "command",
                }
            )
    return commands


def enumerate_user_commands() -> list[dict]:
    commands = []
    user_dir = os.path.expanduser("~/.claude/commands")
    if not os.path.isdir(user_dir):
        return commands
    for fname in sorted(os.listdir(user_dir)):
        if fname.endswith(".md"):
            path = os.path.join(user_dir, fname)
            commands.append(
                {
                    "name": os.path.splitext(fname)[0],
                    "source": "user",
                    "path": path,
                    "plugin": None,
                    "type": "command",
                }
            )
    return commands


def enumerate_plugin_commands(settings: dict) -> list[dict]:
    commands = []
    plugins = get_enabled_plugins(settings)
    if not plugins:
        return commands
    marketplace = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
    install_locations = {}
    if os.path.exists(marketplace):
        try:
            with open(marketplace, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
        for plugin_name, info in data.items():
            loc = info.get("installLocation", "") or ""
            if loc:
                install_locations[plugin_name] = loc
    for plugin_key in plugins:
        name = plugin_key.split("@")[0] if "@" in plugin_key else plugin_key
        loc = install_locations.get(plugin_key, install_locations.get(name, ""))
        if not loc:
            continue
        dir_layout = os.path.join(loc, "commands")
        if os.path.isdir(dir_layout):
            for cname in sorted(os.listdir(dir_layout)):
                cpath = os.path.join(dir_layout, cname, "COMMAND.md")
                if os.path.isfile(cpath):
                    commands.append(
                        {
                            "name": cname,
                            "source": "plugin",
                            "path": cpath,
                            "plugin": plugin_key,
                            "type": "command",
                        }
                    )
        plugin_dir_layout = os.path.join(loc, "plugins")
        if os.path.isdir(plugin_dir_layout):
            for pname in sorted(os.listdir(plugin_dir_layout)):
                pcmds = os.path.join(plugin_dir_layout, pname, "commands")
                if os.path.isdir(pcmds):
                    for cname in sorted(os.listdir(pcmds)):
                        cpath = os.path.join(pcmds, cname, "COMMAND.md")
                        if os.path.isfile(cpath):
                            commands.append(
                                {
                                    "name": cname,
                                    "source": "plugin",
                                    "path": cpath,
                                    "plugin": plugin_key,
                                    "type": "command",
                                }
                            )
    return commands


def parse_native_flags(help_text: str) -> list[str]:
    """Parse the flags out of a `claude --help` transcript.

    Only lines that look like option definitions are considered (leading
    whitespace then one or more `-x, --long` tokens). Trailing punctuation
    and bracketed argument placeholders are stripped, and combined
    `-c, --foo` definitions are split into both flags.
    """
    flags: list[str] = []
    flag_token = re.compile(r"^-{1,2}[A-Za-z][A-Za-z0-9-]*$")
    for line in help_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("-"):
            continue
        # only the option-definition portion, before the description
        head = re.split(r"\s{2,}", stripped, maxsplit=1)[0]
        for token in head.split(","):
            token = token.strip().rstrip(".:;)")
            token = token.split()[0] if token.split() else ""
            if token and flag_token.match(token) and token not in flags:
                flags.append(token)
    return flags


# Claude Code's own slash commands are not reliably listed in `claude --help`
# output across versions; the set is hardcoded rather than scraped from
# whatever text happens to start with "/" (which produced garbage matches
# against unrelated prose and example paths).
KNOWN_SLASH_COMMANDS = ["/insights"]


def enumerate_native_flags(claude_bin: str | None = None) -> dict:
    claude_bin = claude_bin or os.environ.get("AGENTIFY_CLAUDE_BIN", "claude")
    result = {"flags": [], "slash_commands": list(KNOWN_SLASH_COMMANDS)}
    try:
        r = subprocess.run(
            [claude_bin, "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        result["flags"] = parse_native_flags(r.stdout)
    except (subprocess.SubprocessError, OSError):
        pass
    return result


def enumerate_skill_overrides(settings: dict) -> dict[str, str]:
    return settings.get("skillOverrides", {}) or {}


def _parse_last_used(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(ts[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def skill_listing_score(count: int, last_used: str, now: datetime) -> float:
    """score = usageCount * max(0.5 ** (daysSinceLastUse / 7), 0.1); 0 if never used."""
    if not count:
        return 0.0
    dt = _parse_last_used(last_used)
    if dt is None:
        days_since = 0.0
    else:
        days_since = max((now - dt).total_seconds() / 86400.0, 0.0)
    return count * max(0.5 ** (days_since / 7.0), 0.1)


def compute_listing_budget_rank(
    skills: list[dict],
    skill_usage: dict[str, dict],
    budget_chars: int = 1536,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    scored = []
    for s in skills:
        name = s["name"]
        is_builtin = s.get("source") == "builtin"
        usage = skill_usage.get(name, {})
        count = usage.get("usageCount", 0) or 0
        last_used = usage.get("lastUsedAt", "") or ""
        desc_chars = len(s.get("description", "") or "")
        scored.append(
            {
                "name": name,
                "score": skill_listing_score(count, last_used, now),
                "desc_chars": desc_chars,
                "is_builtin": is_builtin,
            }
        )

    # builtins are exempt: always shown in full, never counted against budget.
    rankable = [s for s in scored if not s["is_builtin"]]
    rankable.sort(key=lambda x: x["score"], reverse=True)

    chars_used = 0
    demoted = []
    for s in rankable:
        if chars_used + s["desc_chars"] <= budget_chars:
            chars_used += s["desc_chars"]
        else:
            demoted.append(s["name"])

    # over budget always reports "priority" (matches ARCH/Plan 0-C and
    # trigger.diagnose_result's mode=="priority" check) regardless of
    # whether some or all rankable skills were demoted.
    mode = "priority" if demoted else "fits"

    return {
        "chars_used": chars_used,
        "budget_chars": budget_chars,
        "mode": mode,
        "demoted": demoted,
    }


def _get_enabled_plugin_locations(settings: dict) -> dict[str, str]:
    plugins = get_enabled_plugins(settings)
    if not plugins:
        return {}
    marketplace = os.path.expanduser("~/.claude/plugins/known_marketplaces.json")
    install_locations = {}
    if os.path.exists(marketplace):
        try:
            with open(marketplace, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
        for plugin_name, info in data.items():
            loc = info.get("installLocation", "") or ""
            if loc:
                install_locations[plugin_name] = loc
    locations = {}
    for plugin_key in plugins:
        name = plugin_key.split("@")[0] if "@" in plugin_key else plugin_key
        loc = install_locations.get(plugin_key, install_locations.get(name, ""))
        if loc:
            locations[plugin_key] = loc
    return locations


def _read_plugin_manifest(loc: str) -> dict:
    for manifest_name in ("plugin.json", os.path.join(".claude-plugin", "plugin.json")):
        path = os.path.join(loc, manifest_name)
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f) or {}
            except (json.JSONDecodeError, OSError):
                pass
    return {}


def enumerate_plugin_lsps(settings: dict) -> list[dict]:
    lsps = []
    locations = _get_enabled_plugin_locations(settings)
    for plugin_key, loc in locations.items():
        lsp_file = os.path.join(loc, ".lsp.json")
        if os.path.exists(lsp_file):
            try:
                with open(lsp_file, encoding="utf-8") as f:
                    data = json.load(f)
                lsps.append({
                    "plugin": plugin_key,
                    "source": "plugin",
                    "config": data,
                    "type": "lsp"
                })
            except (json.JSONDecodeError, OSError):
                pass
        manifest = _read_plugin_manifest(loc)
        if "lspServers" in manifest:
            lsps.append({
                "plugin": plugin_key,
                "source": "plugin",
                "config": manifest["lspServers"],
                "type": "lsp"
            })
    return lsps


def enumerate_plugin_monitors(settings: dict) -> list[dict]:
    monitors = []
    locations = _get_enabled_plugin_locations(settings)
    for plugin_key, loc in locations.items():
        mon_file = os.path.join(loc, "monitors", "monitors.json")
        if os.path.exists(mon_file):
            try:
                with open(mon_file, encoding="utf-8") as f:
                    data = json.load(f)
                monitors.append({
                    "plugin": plugin_key,
                    "source": "plugin",
                    "config": data,
                    "type": "monitor"
                })
            except (json.JSONDecodeError, OSError):
                pass
        manifest = _read_plugin_manifest(loc)
        if "experimental" in manifest and isinstance(manifest["experimental"], dict):
            if "monitors" in manifest["experimental"]:
                monitors.append({
                    "plugin": plugin_key,
                    "source": "plugin",
                    "config": manifest["experimental"]["monitors"],
                    "type": "monitor"
                })
    return monitors


def enumerate_plugin_themes(settings: dict) -> list[dict]:
    themes = []
    locations = _get_enabled_plugin_locations(settings)
    for plugin_key, loc in locations.items():
        themes_dir = os.path.join(loc, "themes")
        if os.path.isdir(themes_dir):
            theme_files = sorted(os.listdir(themes_dir))
            if theme_files:
                themes.append({
                    "plugin": plugin_key,
                    "source": "plugin",
                    "files": theme_files,
                    "type": "theme"
                })
        manifest = _read_plugin_manifest(loc)
        if "experimental" in manifest and isinstance(manifest["experimental"], dict):
            if "themes" in manifest["experimental"]:
                themes.append({
                    "plugin": plugin_key,
                    "source": "plugin",
                    "config": manifest["experimental"]["themes"],
                    "type": "theme"
                })
    return themes


def enumerate_plugin_user_configs(settings: dict) -> list[dict]:
    configs = []
    locations = _get_enabled_plugin_locations(settings)
    for plugin_key, loc in locations.items():
        manifest = _read_plugin_manifest(loc)
        if "userConfig" in manifest:
            configs.append({
                "plugin": plugin_key,
                "source": "plugin",
                "config": manifest["userConfig"],
                "type": "user_config"
            })
    return configs
