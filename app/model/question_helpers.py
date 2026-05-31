from app.constants.content_types import PURPOSE_ANSWER, PURPOSE_QUESTION
from app.model.domain import QuestionBase, QuestionContentItem


def question_content_items(question: QuestionBase) -> list[QuestionContentItem]:
    return sorted(
        (item for item in question.content_items if item.purpose == PURPOSE_QUESTION),
        key=lambda item: item.order_index,
    )


def answer_content_items(question: QuestionBase) -> list[QuestionContentItem]:
    return sorted(
        (item for item in question.content_items if item.purpose == PURPOSE_ANSWER),
        key=lambda item: item.order_index,
    )
