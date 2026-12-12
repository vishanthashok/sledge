from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator

Tag = Literal["SOURCED", "CALCULATED", "ASSUMED", "USER_PROVIDED", "NOT_FOUND"]
ProgressStep = Literal["subject", "comps", "math", "verify", "draft"]
RunMode = Literal["linear", "agent"]
AgentName = Literal[
    "planner",
    "comps_hunter",
    "defects_hunter",
    "market_hunter",
    "redteam",
    "judge",
]
AgentAction = Literal["thinking", "tool_call", "found", "attack", "rebut", "verdict"]
ValueImpact = Literal["lower", "higher", "neutral"]


class Value(BaseModel):
    value: Optional[Union[int, float, str]] = None
    tag: Tag = "NOT_FOUND"
    source_url: Optional[str] = None
    formula: Optional[str] = None
    note: Optional[str] = None

    @classmethod
    def not_found(cls, note: Optional[str] = None) -> "Value":
        return cls(value=None, tag="NOT_FOUND", source_url=None, formula=None, note=note)

    @classmethod
    def user_provided(
        cls, value: Union[int, float, str], note: Optional[str] = None
    ) -> "Value":
        return cls(
            value=value,
            tag="USER_PROVIDED",
            source_url=None,
            formula=None,
            note=note,
        )

    @classmethod
    def sourced(
        cls,
        value: Union[int, float, str],
        source_url: str,
        note: Optional[str] = None,
    ) -> "Value":
        return cls(
            value=value,
            tag="SOURCED",
            source_url=source_url,
            formula=None,
            note=note,
        )

    @classmethod
    def calculated(
        cls,
        value: Union[int, float],
        formula: str,
        note: Optional[str] = None,
    ) -> "Value":
        return cls(
            value=value,
            tag="CALCULATED",
            source_url=None,
            formula=formula,
            note=note,
        )

    @classmethod
    def assumed(
        cls,
        value: Union[int, float, str],
        note: Optional[str] = None,
    ) -> "Value":
        return cls(
            value=value,
            tag="ASSUMED",
            source_url=None,
            formula=None,
            note=note,
        )


class NoticeInput(BaseModel):
    proposed_market_value: Optional[float] = None
    proposed_appraised_value: Optional[float] = None
    last_year_appraised_value: Optional[float] = None
    homestead: Optional[bool] = None
    sqft: Optional[float] = None
    year_built: Optional[int] = None
    beds: Optional[float] = None
    baths: Optional[float] = None


class SledgeRequest(BaseModel):
    address: str = ""
    notice: Optional[NoticeInput] = None
    tax_rate: Optional[float] = None
    demo: Optional[str] = None
    mode: RunMode = "linear"


class SubjectProperty(BaseModel):
    address: str
    property_id: Optional[Union[Value, str]] = None
    sqft: Value = Field(default_factory=Value.not_found)
    year_built: Value = Field(default_factory=Value.not_found)
    beds: Value = Field(default_factory=Value.not_found)
    baths: Value = Field(default_factory=Value.not_found)
    lot_size: Value = Field(default_factory=Value.not_found)
    tcad_market_value: Value = Field(default_factory=Value.not_found)
    tcad_appraised_value: Value = Field(default_factory=Value.not_found)


class Comp(BaseModel):
    address: str
    price: Value
    sold_date: Optional[str] = None
    sqft: float
    beds: Optional[float] = None
    baths: Optional[float] = None
    price_per_sqft: float
    source_url: str
    weak: bool = False
    weak_reason: Optional[str] = None


class Analysis(BaseModel):
    gap_percent: Optional[float] = None
    median_price_per_sqft: Value
    indicated_value: Value
    proposed_value: Value
    requested_value: Value
    tax_rate: Value
    est_annual_savings: Value
    worth_filing: bool
    homestead_cap_flag: bool
    homestead_cap_note: Optional[str] = None
    win_probability_band: Optional[str] = None


class ProtestDraft(BaseModel):
    summary: str
    grounds: str
    talking_points: list[str]
    how_to_file: str
    full_text_markdown: str


class SourceItem(BaseModel):
    title: str
    url: str


class WarRoomEvidence(BaseModel):
    agent: str
    claim: str
    value_impact: ValueImpact
    number: Optional[Union[int, float, str]] = None
    source_url: str
    quote: str
    judge_score: Optional[int] = None

    @field_validator("value_impact", mode="before")
    @classmethod
    def _normalize_value_impact(cls, v: object) -> str:
        s = str(v or "").strip().lower()
        if s in ("lower", "higher", "neutral"):
            return s
        if "low" in s or "reduc" in s or "down" in s:
            return "lower"
        if "high" in s or "increas" in s or "up" in s:
            return "higher"
        return "neutral"


class WarRoomAttack(BaseModel):
    target_claim: str
    attack: str
    source_url: Optional[str] = None
    rebuttal: Optional[str] = None
    conceded: bool = False


class WarRoomVerdict(BaseModel):
    kept_comp_addresses: list[str] = Field(default_factory=list)
    win_probability_low: int = 0
    win_probability_high: int = 0
    reasoning: str = ""


class WarRoomStats(BaseModel):
    tool_calls: int = 0
    pages_read: int = 0
    agents: int = 0
    seconds: float = 0.0


class WarRoomResult(BaseModel):
    plan: str
    evidence: list[WarRoomEvidence] = Field(default_factory=list)
    attacks: list[WarRoomAttack] = Field(default_factory=list)
    verdict: WarRoomVerdict
    stats: WarRoomStats


class FilingDeskItem(BaseModel):
    value: Optional[str] = None
    source_url: Optional[str] = None
    note: Optional[str] = None


class FilingDesk(BaseModel):
    property_id: Optional[str] = None
    online_protest_url: Optional[Union[FilingDeskItem, str]] = None
    online_protest_source_url: Optional[str] = None
    mailing_address: Optional[Union[FilingDeskItem, str]] = None
    mailing_address_source_url: Optional[str] = None
    deadline: Optional[Union[FilingDeskItem, str]] = None
    deadline_date: Optional[str] = None
    deadline_source_url: Optional[str] = None
    source_url: Optional[str] = None


HearingPreference = Literal["in_person", "phone", "affidavit"]


class PacketOwnerInfo(BaseModel):
    full_name: str = ""
    mailing_address: str = ""
    phone: str = ""
    email: str = ""
    hearing_preference: HearingPreference = "in_person"


class SledgeResult(BaseModel):
    subject: SubjectProperty
    comps: list[Comp]
    analysis: Analysis
    defects: Optional[list[str]] = None
    verifier_issues: list[str]
    protest: ProtestDraft
    sources: list[SourceItem]
    filing_desk: Optional[FilingDesk] = None
    war_room: Optional[WarRoomResult] = None


class PacketRequest(BaseModel):
    property_id: str = ""
    owner: PacketOwnerInfo
    result: SledgeResult


class PacketSection(BaseModel):
    title: str
    pages: int
    description: Optional[str] = None


class PacketResponse(BaseModel):
    filename: str
    total_pages: int
    sections: list[PacketSection]
    pdf_url: Optional[str] = None
    pdf_base64: Optional[str] = None
    note: Optional[str] = None


class ProgressEvent(BaseModel):
    type: Literal["progress"] = "progress"
    step: ProgressStep
    message: str


class AgentEvent(BaseModel):
    stats: Optional[dict[str, int]] = None
    type: Literal["agent"] = "agent"
    agent: AgentName
    action: AgentAction
    detail: str
    url: Optional[str] = None


class ResultEvent(BaseModel):
    type: Literal["result"] = "result"
    data: SledgeResult


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message: str


MailClass = Literal["certified_return_receipt", "certified", "first_class"]


class MailSendRequest(BaseModel):
    property_id: str = ""
    owner: PacketOwnerInfo
    result: SledgeResult
    recipient_address: Optional[str] = None
    mail_class: MailClass = "certified_return_receipt"
    signature_confirmed: bool = False


class MailSendResponse(BaseModel):
    status: Literal["queued", "dry_run"]
    provider: Literal["lob_live", "lob_test", "dry_run"]
    letter_id: str
    tracking_number: str
    mail_class: MailClass
    recipient_address: str
    return_address: str
    total_pages: int
    expected_delivery_date: str
    preview_url: Optional[str] = None
    note: str
