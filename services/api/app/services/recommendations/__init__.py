"""Business recommendation engine and grounded Gemini explainer."""

from app.services.recommendations.engine import generate_recommendations
from app.services.recommendations.gemini_explainer import generate_grounded_explanations

__all__ = ["generate_grounded_explanations", "generate_recommendations"]
