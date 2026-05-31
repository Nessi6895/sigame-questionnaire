from dataclasses import dataclass, field
from datetime import datetime

from app.constants.content_types import DEFAULT_PLACEMENT


@dataclass
class QuestionContentItem:
    id: int
    purpose: str
    type: str
    value: str
    order_index: int
    is_ref: bool = False
    placement: str = DEFAULT_PLACEMENT
    duration: int | None = None
    wait_for_finish: bool = True


@dataclass
class Answer:
    id: int
    text: str


@dataclass
class QuestionBase:
    id: int
    price: int
    order_index: int
    content_items: list[QuestionContentItem] = field(default_factory=list)
    answers: list[Answer] = field(default_factory=list)


@dataclass
class SimpleQuestion(QuestionBase):
    pass


@dataclass
class StakeQuestion(QuestionBase):
    pass


@dataclass
class StakeAllQuestion(QuestionBase):
    pass


@dataclass
class NoRiskQuestion(QuestionBase):
    pass


@dataclass
class SecretSettings:
    theme: str | None = None
    price_min: int | None = None
    price_max: int | None = None
    price_step: int | None = None
    selection_mode: str | None = None


@dataclass
class SecretQuestion(QuestionBase):
    secret: SecretSettings = field(default_factory=SecretSettings)


@dataclass
class SecretPublicPriceQuestion(QuestionBase):
    secret: SecretSettings = field(default_factory=SecretSettings)


@dataclass
class SecretNoQuestionQuestion(QuestionBase):
    pass


Question = (
    SimpleQuestion
    | StakeQuestion
    | StakeAllQuestion
    | NoRiskQuestion
    | SecretQuestion
    | SecretPublicPriceQuestion
    | SecretNoQuestionQuestion
)


@dataclass
class Theme:
    id: int
    name: str
    order_index: int
    questions: list[Question] = field(default_factory=list)


@dataclass
class Round:
    id: int
    name: str
    type: str
    order_index: int
    themes: list[Theme] = field(default_factory=list)


@dataclass
class Package:
    id: int
    name: str
    language: str
    created_at: datetime
    publisher: str | None = None
    difficulty: str | None = None
    rounds: list[Round] = field(default_factory=list)
