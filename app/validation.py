from app.constants.content_types import CONTENT_PURPOSES, CONTENT_TYPES
from app.model import ValidationError
from app.constants.question_types import QUESTION_TYPES, SELECTION_MODES
from app.model import (
    Question,
    SecretNoQuestionQuestion,
    SecretPublicPriceQuestion,
    SecretQuestion,
    question_content_items,
)


def validate_question_type(question_type: str) -> None:
    if question_type not in QUESTION_TYPES:
        raise ValidationError(f"Unsupported question type: {question_type}")


def validate_selection_mode(mode: str | None) -> None:
    if mode is not None and mode not in SELECTION_MODES:
        raise ValidationError("selectionMode must be 'any' or 'exceptCurrent'")


def validate_secret_price_range(secret: object) -> None:
    fields = (
        secret.price_min,
        secret.price_max,
        secret.price_step,
    )
    if all(value is None for value in fields):
        return
    if any(value is None for value in fields):
        raise ValidationError("Secret price range requires min, max and step")
    if secret.price_min > secret.price_max:
        raise ValidationError("Secret price min must be <= max")
    if secret.price_step <= 0:
        raise ValidationError("Secret price step must be > 0")


def validate_content_item_purpose(purpose: str) -> None:
    if purpose not in CONTENT_PURPOSES:
        raise ValidationError(f"Unsupported content purpose: {purpose}")


def validate_content_item_type(content_type: str) -> None:
    if content_type not in CONTENT_TYPES:
        raise ValidationError(f"Unsupported content type: {content_type}")


def validate_question(question: Question) -> None:
    match question:
        case SecretQuestion(secret=secret) | SecretPublicPriceQuestion(secret=secret):
            validate_selection_mode(secret.selection_mode)
            validate_secret_price_range(secret)
        case _:
            pass

    has_question_content = bool(question_content_items(question))

    if not isinstance(question, SecretNoQuestionQuestion):
        if not has_question_content:
            raise ValidationError("Question requires at least one question content item")
        if not question.answers:
            raise ValidationError("Question requires at least one right answer")


def validate_package(package) -> None:
    for rnd in package.rounds:
        for theme in rnd.themes:
            for question in theme.questions:
                validate_question(question)
