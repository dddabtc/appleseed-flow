"""Structured clarification loop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass
class ClarificationResult:
    clarified_intent: str
    questions: list[str]
    answers: list[str]
    rounds: int
    complete: bool


class Clarifier:
    def __init__(self, question_fn: Callable[[str, list[str], list[str]], str | None]):
        self.question_fn = question_fn

    def run(self, intent: str, max_rounds: int = 5) -> ClarificationResult:
        questions: list[str] = []
        answers: list[str] = []
        current = intent.strip()
        for round_idx in range(max_rounds):
            question = self.question_fn(current, questions, answers)
            if not question:
                return ClarificationResult(current, questions, answers, round_idx, True)
            questions.append(question)
            answer = f"answer_to: {question}"
            answers.append(answer)
            current = f"{current}\nQ: {question}\nA: {answer}".strip()
        return ClarificationResult(current, questions, answers, max_rounds, False)
