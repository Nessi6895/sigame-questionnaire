from datetime import UTC, datetime

from fastapi import HTTPException

from app.constants.content_types import (
    CONTENT_TEXT,
    DEFAULT_PLACEMENT,
    MEDIA_CONTENT_TYPES,
    PURPOSE_ANSWER,
    PURPOSE_QUESTION,
)
from app.fs import (
    create_package_dir,
    remove_media_file,
    remove_package_dir,
    save_imported_media_files,
    save_media_file,
)
from app.importer import SiqImportError, parse_siq
from app.model import (
    Answer,
    Package,
    Question,
    QuestionContentItem,
    Round,
    Theme,
    create_question,
    rebuild_question,
    secret_settings_from_form,
)
from app.constants.question_types import SECRET, SECRET_PUBLIC_PRICE
from app.model import ValidationError
from app.constants.round_types import DEFAULT_ROUND_TYPE, ROUND_TYPES
from app.validation import (
    validate_content_item_purpose,
    validate_content_item_type,
    validate_package,
    validate_question,
    validate_question_type,
    validate_selection_mode,
)


class PackageStore:
    def __init__(self) -> None:
        self._packages: dict[int, Package] = {}
        self._next_id = 1

    def _new_id(self) -> int:
        value = self._next_id
        self._next_id += 1
        return value

    def _raise_validation(self, error: ValidationError) -> None:
        raise HTTPException(status_code=400, detail=str(error))

    def list_packages(self) -> list[Package]:
        return sorted(
            self._packages.values(),
            key=lambda package: package.created_at,
            reverse=True,
        )

    def get_package(self, package_id: int) -> Package:
        package = self._packages.get(package_id)
        if package is None:
            raise HTTPException(status_code=404, detail="Package not found")
        return package

    def import_package(
        self, siq_bytes: bytes, fallback_name: str | None = None
    ) -> Package:
        try:
            package, media_files = parse_siq(siq_bytes, fallback_name=fallback_name)
        except SiqImportError as error:
            raise HTTPException(status_code=400, detail=str(error))

        package_id = self._new_id()
        package.id = package_id
        package.created_at = datetime.now(UTC)
        save_imported_media_files(package_id, media_files)

        for rnd in package.rounds:
            rnd.id = self._new_id()
            for theme in rnd.themes:
                theme.id = self._new_id()
                for question in theme.questions:
                    question.id = self._new_id()
                    for item in question.content_items:
                        item.id = self._new_id()
                    for answer in question.answers:
                        answer.id = self._new_id()

        self._packages[package_id] = package
        return package

    def create_package(
        self,
        name: str,
        publisher: str | None,
        language: str,
        difficulty: str | None,
    ) -> Package:
        package = Package(
            id=self._new_id(),
            name=name,
            publisher=publisher,
            language=language,
            difficulty=difficulty,
            created_at=datetime.now(UTC),
        )
        self._packages[package.id] = package
        create_package_dir(package.id)
        return package

    def update_package(
        self,
        package_id: int,
        name: str,
        publisher: str | None,
        language: str,
        difficulty: str | None,
    ) -> Package:
        package = self.get_package(package_id)
        package.name = name
        package.publisher = publisher
        package.language = language
        package.difficulty = difficulty
        return package

    def delete_package(self, package_id: int) -> None:
        package = self.get_package(package_id)
        for rnd in package.rounds:
            for theme in rnd.themes:
                for question in theme.questions:
                    self._cleanup_question_files(package_id, question)
        del self._packages[package_id]
        remove_package_dir(package_id)

    def add_round(self, package_id: int, name: str, round_type: str) -> Round:
        if round_type not in ROUND_TYPES:
            round_type = DEFAULT_ROUND_TYPE
        package = self.get_package(package_id)
        rnd = Round(
            id=self._new_id(),
            name=name,
            type=round_type,
            order_index=len(package.rounds),
        )
        package.rounds.append(rnd)
        return rnd

    def add_theme(self, package_id: int, round_id: int, name: str) -> Theme:
        rnd = self._find_round(self.get_package(package_id), round_id)
        theme = Theme(id=self._new_id(), name=name, order_index=len(rnd.themes))
        rnd.themes.append(theme)
        return theme

    def add_question(
        self,
        package_id: int,
        theme_id: int,
        price: int,
        question_type: str,
        secret_theme: str | None = None,
        secret_price_min: int | None = None,
        secret_price_max: int | None = None,
        secret_price_step: int | None = None,
        secret_selection_mode: str | None = None,
    ) -> Question:
        try:
            validate_question_type(question_type)
            validate_selection_mode(secret_selection_mode)
        except ValidationError as error:
            self._raise_validation(error)

        theme = self._find_theme(self.get_package(package_id), theme_id)
        secret = None
        if question_type in (SECRET, SECRET_PUBLIC_PRICE):
            secret = secret_settings_from_form(
                secret_theme,
                secret_price_min,
                secret_price_max,
                secret_price_step,
                secret_selection_mode,
            )
        question = create_question(
            question_type,
            question_id=self._new_id(),
            price=price,
            order_index=len(theme.questions),
            secret=secret,
        )
        theme.questions.append(question)
        return question

    def save_question(
        self,
        package_id: int,
        theme_id: int,
        *,
        question_id: int | None,
        order_index: int,
        price: int,
        question_type: str,
        question_text: str,
        answer_texts: list[str],
        secret_theme: str | None = None,
        secret_price_min: int | None = None,
        secret_price_max: int | None = None,
        secret_price_step: int | None = None,
        secret_selection_mode: str | None = None,
        pending_media: list[tuple[str, str, bytes]] | None = None,
    ) -> Question:
        try:
            validate_question_type(question_type)
            validate_selection_mode(secret_selection_mode)
        except ValidationError as error:
            self._raise_validation(error)

        package = self.get_package(package_id)
        theme = self._find_theme(package, theme_id)
        secret = None
        if question_type in (SECRET, SECRET_PUBLIC_PRICE):
            secret = secret_settings_from_form(
                secret_theme,
                secret_price_min,
                secret_price_max,
                secret_price_step,
                secret_selection_mode,
            )

        if question_id is not None:
            existing = self._find_question(package, question_id)
            question = rebuild_question(existing, question_type, price, secret=secret)
            question.order_index = order_index
            preserved_items = [
                item
                for item in existing.content_items
                if not (
                    item.purpose == PURPOSE_QUESTION and item.type == CONTENT_TEXT
                )
            ]
        else:
            question = create_question(
                question_type,
                question_id=self._new_id(),
                price=price,
                order_index=order_index,
                secret=secret,
            )
            preserved_items = []

        question.content_items = list(preserved_items)
        stripped_text = question_text.strip()
        if stripped_text:
            question.content_items.append(
                QuestionContentItem(
                    id=self._new_id(),
                    purpose=PURPOSE_QUESTION,
                    type=CONTENT_TEXT,
                    value=stripped_text,
                    order_index=0,
                    placement=DEFAULT_PLACEMENT,
                )
            )

        for content_type, filename, data in pending_media or []:
            self.append_media_content_item(
                package_id,
                question,
                PURPOSE_QUESTION,
                content_type,
                filename,
                data,
            )

        question.answers = [
            Answer(id=self._new_id(), text=text.strip())
            for text in answer_texts
            if text.strip()
        ]

        try:
            validate_question(question)
        except ValidationError as error:
            self._raise_validation(error)

        if question_id is not None:
            self._cleanup_orphaned_files(
                package_id, existing.content_items, question.content_items
            )
            old_theme = self._find_theme_for_question(package, question_id)
            if old_theme.id != theme.id:
                old_theme.questions = [
                    entry for entry in old_theme.questions if entry.id != question_id
                ]
                theme.questions.append(question)
            else:
                theme.questions = [
                    question if entry.id == question_id else entry
                    for entry in theme.questions
                ]
        else:
            theme.questions.append(question)

        return question

    def append_media_content_item(
        self,
        package_id: int,
        question: Question,
        purpose: str,
        content_type: str,
        filename: str,
        data: bytes,
        *,
        placement: str = DEFAULT_PLACEMENT,
        duration: int | None = None,
        wait_for_finish: bool = True,
    ) -> QuestionContentItem:
        if content_type not in MEDIA_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail="Not a media content type")
        try:
            validate_content_item_purpose(purpose)
            validate_content_item_type(content_type)
        except ValidationError as error:
            self._raise_validation(error)

        path = save_media_file(package_id, content_type, filename, data)
        order_index = sum(
            1 for item in question.content_items if item.purpose == purpose
        )
        item = QuestionContentItem(
            id=self._new_id(),
            purpose=purpose,
            type=content_type,
            value=path,
            is_ref=True,
            placement=placement,
            duration=duration,
            wait_for_finish=wait_for_finish,
            order_index=order_index,
        )
        question.content_items.append(item)
        return item

    def add_media_content_item(
        self,
        package_id: int,
        question_id: int,
        purpose: str,
        content_type: str,
        filename: str,
        data: bytes,
        *,
        placement: str = DEFAULT_PLACEMENT,
        duration: int | None = None,
        wait_for_finish: bool = True,
    ) -> QuestionContentItem:
        question = self._find_question(self.get_package(package_id), question_id)
        return self.append_media_content_item(
            package_id,
            question,
            purpose,
            content_type,
            filename,
            data,
            placement=placement,
            duration=duration,
            wait_for_finish=wait_for_finish,
        )

    def add_content_item(
        self,
        package_id: int,
        question_id: int,
        purpose: str,
        content_type: str,
        value: str,
        is_ref: bool,
        placement: str,
        duration: int | None,
        wait_for_finish: bool,
    ) -> QuestionContentItem:
        try:
            validate_content_item_purpose(purpose)
            validate_content_item_type(content_type)
        except ValidationError as error:
            self._raise_validation(error)

        question = self._find_question(self.get_package(package_id), question_id)
        order_index = sum(
            1 for item in question.content_items if item.purpose == purpose
        )
        item = QuestionContentItem(
            id=self._new_id(),
            purpose=purpose,
            type=content_type,
            value=value,
            is_ref=is_ref,
            placement=placement,
            duration=duration,
            wait_for_finish=wait_for_finish,
            order_index=order_index,
        )
        question.content_items.append(item)
        return item

    def replace_content_item_media(
        self,
        package_id: int,
        question_id: int,
        item_id: int,
        filename: str,
        content: bytes,
    ) -> QuestionContentItem:
        question = self._find_question(self.get_package(package_id), question_id)
        item = next(
            (entry for entry in question.content_items if entry.id == item_id),
            None,
        )
        if item is None:
            raise HTTPException(status_code=404, detail="Content item not found")
        if item.type not in MEDIA_CONTENT_TYPES:
            raise HTTPException(
                status_code=400, detail="Only media content items can be replaced"
            )
        if item.is_ref:
            remove_media_file(package_id, item.value)
        item.value = save_media_file(package_id, item.type, filename, content)
        item.is_ref = True
        return item

    def delete_content_item(
        self, package_id: int, question_id: int, item_id: int
    ) -> None:
        question = self._find_question(self.get_package(package_id), question_id)
        item = next(
            (entry for entry in question.content_items if entry.id == item_id),
            None,
        )
        if item is None:
            raise HTTPException(status_code=404, detail="Content item not found")
        if item.is_ref and item.type in MEDIA_CONTENT_TYPES:
            remove_media_file(package_id, item.value)
        question.content_items = [
            entry for entry in question.content_items if entry.id != item_id
        ]

    def delete_round(self, package_id: int, round_id: int) -> None:
        package = self.get_package(package_id)
        rnd = self._find_round(package, round_id)
        for theme in rnd.themes:
            for question in theme.questions:
                self._cleanup_question_files(package_id, question)
        package.rounds = [r for r in package.rounds if r.id != round_id]

    def delete_theme(self, package_id: int, theme_id: int) -> None:
        package = self.get_package(package_id)
        theme = self._find_theme(package, theme_id)
        for question in theme.questions:
            self._cleanup_question_files(package_id, question)
        rnd = self._find_round_for_theme(package, theme_id)
        rnd.themes = [t for t in rnd.themes if t.id != theme_id]

    def delete_question(self, package_id: int, question_id: int) -> None:
        package = self.get_package(package_id)
        question = self._find_question(package, question_id)
        self._cleanup_question_files(package_id, question)
        theme = self._find_theme_for_question(package, question_id)
        theme.questions = [q for q in theme.questions if q.id != question_id]

    def validate_for_export(self, package_id: int) -> Package:
        package = self.get_package(package_id)
        try:
            validate_package(package)
        except ValidationError as error:
            self._raise_validation(error)
        return package

    def _cleanup_question_files(self, package_id: int, question: Question) -> None:
        for item in question.content_items:
            if item.is_ref and item.type in MEDIA_CONTENT_TYPES:
                remove_media_file(package_id, item.value)

    def _cleanup_orphaned_files(
        self,
        package_id: int,
        old_items: list[QuestionContentItem],
        new_items: list[QuestionContentItem],
    ) -> None:
        old_refs = {
            item.value
            for item in old_items
            if item.is_ref and item.type in MEDIA_CONTENT_TYPES
        }
        new_refs = {
            item.value
            for item in new_items
            if item.is_ref and item.type in MEDIA_CONTENT_TYPES
        }
        for ref in old_refs - new_refs:
            remove_media_file(package_id, ref)

    def _find_round_for_theme(self, package: Package, theme_id: int) -> Round:
        for rnd in package.rounds:
            for theme in rnd.themes:
                if theme.id == theme_id:
                    return rnd
        raise HTTPException(status_code=404, detail="Theme not found")

    def _find_theme_for_question(self, package: Package, question_id: int) -> Theme:
        for rnd in package.rounds:
            for theme in rnd.themes:
                for question in theme.questions:
                    if question.id == question_id:
                        return theme
        raise HTTPException(status_code=404, detail="Question not found")

    def _find_round(self, package: Package, round_id: int) -> Round:
        for rnd in package.rounds:
            if rnd.id == round_id:
                return rnd
        raise HTTPException(status_code=404, detail="Round not found")

    def _find_theme(self, package: Package, theme_id: int) -> Theme:
        for rnd in package.rounds:
            for theme in rnd.themes:
                if theme.id == theme_id:
                    return theme
        raise HTTPException(status_code=404, detail="Theme not found")

    def _find_question(self, package: Package, question_id: int) -> Question:
        for rnd in package.rounds:
            for theme in rnd.themes:
                for question in theme.questions:
                    if question.id == question_id:
                        return question
        raise HTTPException(status_code=404, detail="Question not found")


store = PackageStore()
