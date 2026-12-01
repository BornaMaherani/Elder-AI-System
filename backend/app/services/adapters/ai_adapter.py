from abc import ABC, abstractmethod
from typing import Any, Dict, List

from app.core.config import settings

NON_MEDICAL_DISCLAIMER = (
    "صرفاً جهت هماهنگی مراقبت — این سیستم جایگزین تشخیص پزشکی یا تصمیم درمانی نیست."
)

FORBIDDEN_MEDICAL_TERMS = ("تشخیص", "تجویز", "دوز دارو", "نسخه", "diagnose", "prescribe", "dosage")


class MedicalSafetyViolation(ValueError):
    pass


class AIAdapter(ABC):
    @abstractmethod
    def extract_and_rank_caregivers(
        self, natural_need: str, caregivers: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    def summarize_daily_reports(self, reports: List[str]) -> str:
        pass

    @abstractmethod
    def analyze_reviews(self, comments: List[str]) -> Dict[str, Any]:
        pass


class MockAIAdapter(AIAdapter):
    def _check_safety_guardrail(self, text: str) -> None:
        lowered = text.lower()
        if any(term in lowered for term in FORBIDDEN_MEDICAL_TERMS):
            raise MedicalSafetyViolation(
                f"درخواست تشخیص پزشکی یا تجویز دارو مجاز نیست (BR-14). {NON_MEDICAL_DISCLAIMER}"
            )

    def extract_and_rank_caregivers(
        self, natural_need: str, caregivers: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        self._check_safety_guardrail(natural_need)

        if not settings.AI_SERVICE_AVAILABLE:
            return {
                "fallback_mode": True,
                "disclaimer": NON_MEDICAL_DISCLAIMER,
                "extracted_criteria": {"raw_query": natural_need},
                "candidates": caregivers,
            }

        tokens = [t.strip("،,. ") for t in natural_need.split() if len(t.strip("،,. ")) > 2]
        ranked = []
        for cg in caregivers:
            searchable = f"{cg.get('skills', '')} {cg.get('approx_zone', '')} {cg.get('available_slots', '')}".lower()
            matches = sum(1 for tok in tokens if tok.lower() in searchable)
            score = min(98, 55 + matches * 12)
            ranked.append({**cg, "match_score": score})

        ranked.sort(key=lambda item: item["match_score"], reverse=True)
        return {
            "fallback_mode": False,
            "disclaimer": NON_MEDICAL_DISCLAIMER,
            "extracted_criteria": {"keywords": tokens[:6]},
            "candidates": ranked,
        }

    def summarize_daily_reports(self, reports: List[str]) -> str:
        if not reports:
            return "هنوز گزارشی ثبت نشده است."
        if not settings.AI_SERVICE_AVAILABLE:
            return "سرویس خلاصه‌ساز موقتاً در دسترس نیست؛ گزارش‌های خام در ادامه نمایش داده شده‌اند."
        combined = " | ".join(reports[-5:])
        return f"خلاصه هوشمند ({len(reports)} گزارش): {combined[:280]}... [{NON_MEDICAL_DISCLAIMER}]"

    def analyze_reviews(self, comments: List[str]) -> Dict[str, Any]:
        if len(comments) < 3:
            return {
                "sufficient_data": False,
                "message": "تعداد نظرات برای استخراج الگوی پرتکرار کافی نیست (حداقل ۳ نظر لازم است).",
                "raw_comments": comments,
            }
        return {
            "sufficient_data": True,
            "strengths": ["برخورد محترمانه و صبورانه", "یادآوری منظم داروها"],
            "weaknesses": ["نیاز به اطلاع‌رسانی سریع‌تر در تغییر برنامه"],
            "recurring_issues": ["تأخیر ترافیکی در ساعات اوج"],
        }
