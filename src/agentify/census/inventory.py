import json
import os
import subprocess


def enumerate_settings_files(project_dir: str) -> list[dict]:
    paths = []
    user_settings = os.path.expanduser("~/.claude/settings.json")
    project_settings = os.path.join(project_dir, ".claude", "settings.json")
    local_settings = os.path.join(project_dir, ".claude", "settings.local.json")

    if os.path.exists(user_settings):
        paths.append({"path": user_settings, "level": "user"})
    if os.path.exists(project_settings):
        paths.append({"path": project_settings, "level": "project"})
    if os.path.exists(local_settings):
        paths.append({"path": local_settings, "level": "local"})
    return paths


def read_settings_precedence(project_dir: str) -> dict:
    result = {}
    files = enumerate_settings_files(project_dir)
    levels = {"managed": 0, "local": 1, "project": 2, "user": 3}
    files.sort(key=lambda f: levels.get(f["level"], 99))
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
                                }
                            )
    return commands


def enumerate_native_flags() -> dict:
    result = {"flags": [], "slash_commands": []}
    try:
        r = subprocess.run(
            ["claude", "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        for line in r.stdout.splitlines():
            line = line.strip()
            if line.startswith("-"):
                flag = line.split()[0]
                if flag not in result["flags"]:
                    result["flags"].append(flag)
            elif line.startswith("/"):
                cmd = line.split()[0]
                if cmd not in result["slash_commands"]:
                    result["slash_commands"].append(cmd)
    except (subprocess.SubprocessError, FileNotFoundError):
        pass
    # Ensure known native commands are included (may not appear in all --help versions)
    known_commands = ["/insights"]
    for cmd in known_commands:
        if cmd not in result["slash_commands"]:
            result["slash_commands"].append(cmd)
    return result


def enumerate_skill_overrides(settings: dict) -> dict[str, str]:
    return settings.get("skillOverrides", {}) or {}


def compute_listing_budget_rank(
    skills: list[dict],
    skill_usage: dict[str, dict],
    budget_chars: int = 1536,
):
    budget_mode = "fits"
    chars_used = 0
    scored = []
    for s in skills:
        name = s["name"]
        usage = skill_usage.get(name, {})
        count = usage.get("usageCount", 0) or 0
        last_used = usage.get("lastUsedAt", "")
        scored.append({"name": name, "count": count, "last_used": last_used})
    scored_sorted = sorted(scored, key=lambda x: x["count"], reverse=True)
    for s in scored_sorted:
        desc_chars = 100
        if chars_used + desc_chars > budget_chars:
            budget_mode = "priority"
            break
        chars_used += desc_chars
    if chars_used == 0:
        budget_mode = "fits"
    return {
        "chars_used": chars_used,
        "budget_chars": budget_chars,
        "mode": budget_mode,
    }
