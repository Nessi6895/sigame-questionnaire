SIMPLE = "simple"
STAKE = "stake"
STAKE_ALL = "stakeAll"
SECRET = "secret"
SECRET_PUBLIC_PRICE = "secretPublicPrice"
SECRET_NO_QUESTION = "secretNoQuestion"
NO_RISK = "noRisk"

QUESTION_TYPES = {
    SIMPLE: "Обычный",
    STAKE: "Ставка",
    STAKE_ALL: "Ставка на всех",
    SECRET: "Секрет",
    SECRET_PUBLIC_PRICE: "Секрет (открытая цена)",
    SECRET_NO_QUESTION: "Секрет без вопроса",
    NO_RISK: "Без риска",
}

SECRET_TYPES = {SECRET, SECRET_PUBLIC_PRICE}
DEFAULT_QUESTION_TYPE = SIMPLE

SELECTION_ANY = "any"
SELECTION_EXCEPT_CURRENT = "exceptCurrent"

SELECTION_MODES = {
    SELECTION_ANY: "Любой",
    SELECTION_EXCEPT_CURRENT: "Кроме текущего",
}
