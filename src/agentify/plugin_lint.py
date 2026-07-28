import json
import os


def lint_plugin(plugin_path: str) -> list[str]:
    errors = []

    # 1. Locate plugin.json
    manifest_path = None
    for name in ("plugin.json", os.path.join(".claude-plugin", "plugin.json")):
        p = os.path.join(plugin_path, name)
        if os.path.isfile(p):
            manifest_path = p
            break

    if not manifest_path:
        return [f"No plugin.json or .claude-plugin/plugin.json found under '{plugin_path}'"]

    # 2. Parse plugin.json as JSON
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except json.JSONDecodeError as e:
        return [f"Invalid JSON structure in plugin.json: {e}"]
    except OSError as e:
        return [f"Could not read plugin.json: {e}"]

    if not isinstance(manifest, dict):
        return ["plugin.json must be a JSON object"]

    # 3. Check JSON types of standard fields
    for field in ("name", "version", "description"):
        if field in manifest and not isinstance(manifest[field], str):
            errors.append(f"Field '{field}' must be a string")

    # 4. Helper to find all relative paths and validate them
    def validate_path_strings(val, context_key=""):
        if isinstance(val, str):
            # Check for path correctness (e.g. starting with './')
            if val.startswith("./"):
                full_path = os.path.join(plugin_path, val)
                if not os.path.exists(full_path):
                    errors.append(f"Path '{val}' referenced in '{context_key}' does not exist on disk")
            elif "/" in val and not val.startswith("/") and not val.startswith("http://") and not val.startswith("https://"):
                errors.append(f"Relative path '{val}' referenced in '{context_key}' must start with './'")
        elif isinstance(val, list):
            for item in val:
                validate_path_strings(item, context_key)
        elif isinstance(val, dict):
            for k, v in val.items():
                validate_path_strings(v, f"{context_key}.{k}" if context_key else k)

    validate_path_strings(manifest)

    # Validate paths in hooks.json if it exists
    hooks_json_path = os.path.join(plugin_path, "hooks.json")
    hooks_data = None
    if os.path.isfile(hooks_json_path):
        try:
            with open(hooks_json_path, "r", encoding="utf-8") as f:
                hooks_data = json.load(f)
                validate_path_strings(hooks_data, "hooks.json")
        except json.JSONDecodeError as e:
            errors.append(f"Invalid JSON structure in hooks.json: {e}")
        except OSError:
            pass

    # 5. Directory structure warning
    for sub in ("skills", "commands", "agents"):
        if os.path.isdir(os.path.join(plugin_path, ".claude-plugin", sub)):
            errors.append(
                f"Directory structure error: '{sub}/' directory should be "
                "placed at the plugin root, not inside '.claude-plugin/'"
            )

    # 6. Ensure executable hook scripts have appropriate permissions (chmod +x)
    def check_hook_scripts(data):
        if isinstance(data, list):
            for h in data:
                if isinstance(h, dict) and "script" in h:
                    script_val = h["script"]
                    if isinstance(script_val, str) and script_val.startswith("./"):
                        full_script_path = os.path.join(plugin_path, script_val)
                        if os.path.isfile(full_script_path):
                            # On Unix/macOS, check if it's executable
                            if os.name != "nt":
                                if not os.access(full_script_path, os.X_OK):
                                    errors.append(
                                        f"Hook script '{script_val}' is not "
                                        "executable (permissions should be at least chmod +x)"
                                    )

    if isinstance(manifest, dict) and "hooks" in manifest:
        check_hook_scripts(manifest["hooks"])
    if hooks_data:
        check_hook_scripts(hooks_data)
        if isinstance(hooks_data, dict) and "hooks" in hooks_data:
            check_hook_scripts(hooks_data["hooks"])

    return errors
