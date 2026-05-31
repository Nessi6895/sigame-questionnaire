from app.model.errors import ValidationError
from app.constants.question_types import (
    NO_RISK,
    SECRET,
    SECRET_NO_QUESTION,
    SECRET_PUBLIC_PRICE,
    SIMPLE,
    STAKE,
    STAKE_ALL,
)
from app.model.domain import (
    NoRiskQuestion,
    Question,
    SecretNoQuestionQuestion,
    SecretPublicPriceQuestion,
    SecretQuestion,
    SecretSettings,
    SimpleQuestion,
    StakeAllQuestion,
    StakeQuestion,
)


def question_xml_type(question: Question) -> str:
    match question:
        case SimpleQuestion():
            return SIMPLE
        case StakeQuestion():
            return STAKE
        case StakeAllQuestion():
            return STAKE_ALL
        case NoRiskQuestion():
            return NO_RISK
        case SecretQuestion():
            return SECRET
        case SecretPublicPriceQuestion():
            return SECRET_PUBLIC_PRICE
        case SecretNoQuestionQuestion():
            return SECRET_NO_QUESTION
        case _:
            raise ValidationError("Unknown question variant")


def question_secret_settings(question: Question) -> SecretSettings | None:
    match question:
        case SecretQuestion(secret=secret) | SecretPublicPriceQuestion(secret=secret):
            return secret
        case _:
            return None


def is_secret_form_question(question: Question) -> bool:
    return isinstance(question, (SecretQuestion, SecretPublicPriceQuestion))


def is_secret_no_question(question: Question) -> bool:
    return isinstance(question, SecretNoQuestionQuestion)


def create_question(
    question_type: str,
    *,
    question_id: int,
    price: int,
    order_index: int,
    content_items: list | None = None,
    answers: list | None = None,
    secret: SecretSettings | None = None,
) -> Question:
    common = {
        "id": question_id,
        "price": price,
        "order_index": order_index,
        "content_items": list(content_items or []),
        "answers": list(answers or []),
    }
    match question_type:
        case _ if question_type == SIMPLE:
            return SimpleQuestion(**common)
        case _ if question_type == STAKE:
            return StakeQuestion(**common)
        case _ if question_type == STAKE_ALL:
            return StakeAllQuestion(**common)
        case _ if question_type == NO_RISK:
            return NoRiskQuestion(**common)
        case _ if question_type == SECRET:
            return SecretQuestion(**common, secret=secret or SecretSettings())
        case _ if question_type == SECRET_PUBLIC_PRICE:
            return SecretPublicPriceQuestion(
                **common, secret=secret or SecretSettings()
            )
        case _ if question_type == SECRET_NO_QUESTION:
            return SecretNoQuestionQuestion(**common)
        case _:
            raise ValidationError(f"Unsupported question type: {question_type}")


def rebuild_question(
    existing: Question,
    question_type: str,
    price: int,
    secret: SecretSettings | None = None,
) -> Question:
    return create_question(
        question_type,
        question_id=existing.id,
        price=price,
        order_index=existing.order_index,
        content_items=existing.content_items,
        answers=existing.answers,
        secret=secret,
    )


def secret_settings_from_form(
    theme: str | None,
    price_min: int | None,
    price_max: int | None,
    price_step: int | None,
    selection_mode: str | None,
) -> SecretSettings:
    return SecretSettings(
        theme=theme,
        price_min=price_min,
        price_max=price_max,
        price_step=price_step,
        selection_mode=selection_mode,
    )
