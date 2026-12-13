from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal['published', 'draft', 'archived']


class DocumentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    title: str = Field(min_length=2, max_length=100)
    summary: str = Field(min_length=5, max_length=250)
    category: str = Field(min_length=2, max_length=30)
    tags: list[str] = Field(default_factory=list, max_length=8)
    content: str = Field(min_length=20, max_length=100_000)
    status: Status = 'published'

    @field_validator('tags')
    @classmethod
    def clean_tags(cls, tags: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(tag.strip() for tag in tags))
        if any(not tag or len(tag) > 30 for tag in cleaned):
            raise ValueError('标签不能为空，且每个标签最多 30 个字符')
        return cleaned


class DocumentUpdate(DocumentInput):
    expected_version: int = Field(ge=1)


class DocumentSummary(BaseModel):
    id: str
    title: str
    summary: str
    category: str
    tags: list[str]
    status: Status
    version: int
    source: str
    created_at: str
    updated_at: str


class Document(DocumentSummary):
    content: str


class DocumentList(BaseModel):
    items: list[DocumentSummary]
    total: int


class CategoryCount(BaseModel):
    name: str
    count: int


class Statistics(BaseModel):
    total: int
    published: int
    draft: int
    archived: int
    categories: list[CategoryCount]
