"""Pydantic 数据模型：题目与元素知识卡的入库校验。"""
from __future__ import annotations

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .refdata import canonical_category, get_by_number, get_by_name, get_by_symbol


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        key = item.strip().lower()
        if item and item.strip() and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


# ---------------------------------------------------------------- 题目


class Hint(Base):
    level: int = Field(ge=1)
    text: str
    cost: int = Field(default=10, ge=0)

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        if not v:
            raise ValueError("提示正文不能为空")
        return v


class PresetQuestion(Base):
    id: str
    text: str
    answer: Literal["yes", "no", "irrelevant", "both"]

    @field_validator("id", "text")
    @classmethod
    def _nonempty(cls, v: str) -> str:
        if not v:
            raise ValueError("不能为空")
        return v

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if len(v) > 64:
            raise ValueError("预设问题 id 过长")
        return v


class Answer(Base):
    symbol: Optional[str] = None
    name: Optional[str] = None
    atomicNumber: Optional[int] = None
    aliases: list[str] = Field(default_factory=list)

    @field_validator("atomicNumber", mode="before")
    @classmethod
    def _number(cls, v: Any) -> Any:
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
        if v == "":
            return None
        return v

    @field_validator("aliases")
    @classmethod
    def _aliases(cls, v: list[str]) -> list[str]:
        return _dedupe(v)

    @model_validator(mode="after")
    def _resolve(self) -> "Answer":
        refs: list[dict] = []
        if self.symbol:
            ref = get_by_symbol(self.symbol)
            if not ref:
                raise ValueError(f"未知元素符号：{self.symbol}")
            refs.append(ref)
        if self.atomicNumber is not None:
            ref = get_by_number(self.atomicNumber)
            if not ref:
                raise ValueError(f"未知原子序数：{self.atomicNumber}")
            refs.append(ref)
        if self.name:
            ref = get_by_name(self.name)
            if not ref:
                raise ValueError(f"未知元素名称：{self.name}")
            refs.append(ref)
        if not refs:
            raise ValueError("answer 至少提供 symbol、name 或 atomicNumber 之一")
        base = refs[0]
        for ref in refs[1:]:
            if ref["symbol"] != base["symbol"]:
                raise ValueError("answer 的 symbol/name/atomicNumber 指向了不同元素")
        self.symbol = base["symbol"]
        self.name = base["zh"]
        self.atomicNumber = base["z"]
        return self


class Scoring(Base):
    base: int = Field(default=100, ge=0)
    wrongGuessPenalty: int = Field(default=5, ge=0)
    maxAttempts: int = Field(default=0, ge=0)


class QuestionInput(Base):
    id: str
    title: str
    surface: list[str]
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    tags: list[str] = Field(default_factory=list)
    relatedElements: list[str] = Field(default_factory=list)
    hints: list[Hint] = Field(default_factory=list)
    presetQuestions: list[PresetQuestion] = Field(default_factory=list)
    answer: Answer
    explanation: list[str]
    cardUnlock: Literal["after_solve", "public"] = "after_solve"
    scoring: Scoring = Field(default_factory=Scoring)
    status: Literal["published", "draft"] = "published"
    source: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _coerce_text(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            for key in ("surface", "explanation"):
                if isinstance(data.get(key), str):
                    data[key] = [data[key]]
            if data.get("surface") is None:
                data.pop("surface", None)
            if data.get("explanation") is None:
                data.pop("explanation", None)
        return data

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", v):
            raise ValueError("id 只能包含字母、数字、下划线和连字符，长度 1~64，且以字母或数字开头")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        if not v:
            raise ValueError("标题不能为空")
        if len(v) > 200:
            raise ValueError("标题不能超过 200 字")
        return v

    @field_validator("surface", "explanation")
    @classmethod
    def _blocks(cls, v: list[str]) -> list[str]:
        out = [s.strip() for s in v if isinstance(s, str) and s.strip()]
        if not out:
            raise ValueError("不能为空")
        return out

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return _dedupe(v)

    @field_validator("relatedElements")
    @classmethod
    def _related(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for raw in v:
            ref = get_by_symbol(raw)
            if not ref:
                raise ValueError(f"relatedElements 包含未知元素符号：{raw}")
            if ref["symbol"] not in out:
                out.append(ref["symbol"])
        return out

    @model_validator(mode="after")
    def _cross(self) -> "QuestionInput":
        self.hints = sorted(self.hints, key=lambda h: h.level)
        levels = [h.level for h in self.hints]
        if levels != list(range(1, len(levels) + 1)):
            raise ValueError("hints 的 level 必须从 1 开始连续递增且不重复")
        seen: set[str] = set()
        for q in self.presetQuestions:
            if q.id in seen:
                raise ValueError(f"presetQuestions 的 id 重复：{q.id}")
            seen.add(q.id)
        if self.source is not None and not self.source.strip():
            self.source = None
        return self


# ---------------------------------------------------------------- 元素知识卡


class PhysicalProperty(Base):
    label: str
    value: str
    note: Optional[str] = None


class ChemicalProperty(Base):
    label: str
    description: str


class Reaction(Base):
    reactants: str = ""
    conditions: str = ""
    phenomena: str = ""
    equation: str = ""
    valenceChange: str = ""
    note: Optional[str] = None

    @model_validator(mode="after")
    def _not_empty(self) -> "Reaction":
        if not (self.reactants or self.equation or self.phenomena):
            raise ValueError("reaction 至少需要 reactants、equation 或 phenomena 之一")
        return self


class Compound(Base):
    name: str
    formula: str
    note: Optional[str] = None


class ExtraField(Base):
    key: str
    label: str
    value: str
    order: int = 0


class Source(Base):
    title: str
    url: Optional[str] = None
    note: Optional[str] = None


class ElementCardInput(Base):
    symbol: str
    name: str
    atomicNumber: int
    period: int
    group: Optional[int] = None
    block: Literal["s", "p", "d", "f"]
    category: str
    summary: str
    aliases: list[str] = Field(default_factory=list)
    physicalProperties: list[PhysicalProperty] = Field(default_factory=list)
    commonValences: list[str] = Field(default_factory=list)
    chemicalProperties: list[ChemicalProperty] = Field(default_factory=list)
    reactions: list[Reaction] = Field(default_factory=list)
    compounds: list[Compound] = Field(default_factory=list)
    occurrence: list[str] = Field(default_factory=list)
    preparation: list[str] = Field(default_factory=list)
    uses: list[str] = Field(default_factory=list)
    competitionPoints: list[str] = Field(default_factory=list)
    pitfalls: list[str] = Field(default_factory=list)
    memoryTips: list[str] = Field(default_factory=list)
    extraFields: list[ExtraField] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    status: Literal["published", "draft"] = "published"

    @field_validator("atomicNumber", "period", "group", mode="before")
    @classmethod
    def _int_or_none(cls, v: Any) -> Any:
        if v in ("", "-", "null", "None"):
            return None
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            return int(v.strip())
        return v

    @field_validator("summary")
    @classmethod
    def _summary(cls, v: str) -> str:
        if not v:
            raise ValueError("一句话概述不能为空")
        return v

    @field_validator("aliases", "commonValences", "occurrence", "preparation", "uses", "competitionPoints", "pitfalls", "memoryTips", "tags")
    @classmethod
    def _strlist(cls, v: list[str]) -> list[str]:
        return _dedupe(v)

    @model_validator(mode="after")
    def _cross(self) -> "ElementCardInput":
        ref = None
        if self.symbol:
            ref = get_by_symbol(self.symbol)
            if not ref:
                raise ValueError(f"未知元素符号：{self.symbol}")
            if self.atomicNumber != ref["z"]:
                raise ValueError(f"符号 {self.symbol} 与原子序数 {self.atomicNumber} 不匹配（应为 {ref['z']}）")
        else:
            ref = get_by_number(self.atomicNumber)
            if not ref:
                raise ValueError(f"未知原子序数：{self.atomicNumber}")
        assert ref is not None
        if self.period != ref["period"]:
            raise ValueError(f"周期与基准表不一致（{self.symbol} 应为第 {ref['period']} 周期）")
        if self.block != ref["block"]:
            raise ValueError(f"区与基准表不一致（{self.symbol} 应为 {ref['block']} 区）")
        if ref["group"] is None:
            if self.group not in (None, 3):
                raise ValueError(f"族与基准表不一致（{self.symbol} 的族不适用，可填 null 或 3）")
        elif self.group != ref["group"]:
            raise ValueError(f"族与基准表不一致（{self.symbol} 应为第 {ref['group']} 族）")
        cat = canonical_category(self.category)
        if not cat or cat != ref["category"]:
            raise ValueError(f"类别与基准表不一致（{self.symbol} 应为 {ref['category']}）")

        name_ok = False
        ref_name = get_by_name(self.name)
        if ref_name and ref_name["symbol"] == ref["symbol"]:
            name_ok = True
        if not name_ok:
            for alias in self.aliases:
                a = get_by_name(alias)
                if a and a["symbol"] == ref["symbol"]:
                    name_ok = True
                    break
        if not name_ok:
            raise ValueError(f"名称与基准表不一致（{self.symbol} 应为 {ref['zh']}）")

        self.symbol = ref["symbol"]
        self.name = ref["zh"]
        self.atomicNumber = ref["z"]
        self.group = ref["group"]
        self.category = cat
        return self


class BatchRequest(BaseModel):
    """批量上传请求的顶层结构。"""
    mode: Literal["upsert", "create_only"] = "upsert"
    items: list[Any]
    dryRun: bool = False
