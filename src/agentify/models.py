from pydantic import BaseModel


class VerificationResult(BaseModel):
    passed: bool
    configured: bool = True
    failures: list[str] = []


class CoverageWindow(BaseModel):
    from_: str
    to: str
    sessions: int


class SkillInfo(BaseModel):
    name: str
    source: str
    plugin: str | None = None
    path: str | None = None
    fires: int = 0
    invocation: dict[str, int] = {}
    firing_mode: str = "unknown"
    listing: str = "unknown"
    override: str | bool | None = None
    fixable_by: list[str] = []


class NativeInventory(BaseModel):
    flags: list[str] = []
    slash_commands: list[str] = []


class ListingBudget(BaseModel):
    chars_used: int = 0
    budget_chars: int = 0
    mode: str = "unknown"


class CensusResult(BaseModel):
    schema_version: str = "agentify.census/1"
    generated_at: str = ""
    coverage: CoverageWindow | None = None
    skills: list[SkillInfo] = []
    agents: list[SkillInfo] = []
    commands: list[dict] = []
    hooks: list[dict] = []
    lsps: list[dict] = []
    monitors: list[dict] = []
    themes: list[dict] = []
    user_configs: list[dict] = []
    native: NativeInventory = NativeInventory()
    listing_budget: ListingBudget = ListingBudget()
    warnings: list[str] = []


class TranscriptEntry(BaseModel):
    session_id: str = ""
    cwd: str = ""
    messages: list[dict] = []
    tool_calls: list[str] = []
    attributions: list[dict] = []
    timestamp: str = ""


class SkillUsageEntry(BaseModel):
    usage_count: int = 0
    last_used_at: str = ""
    ambiguous: bool = False


class FiringRecord(BaseModel):
    skill_name: str
    mode: str = "unknown"
    gap_tool_calls: int = -1
    preceding_message: str = ""
    session_id: str = ""
    timestamp: str = ""
