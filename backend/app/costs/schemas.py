from pydantic import BaseModel


class AdjustmentResult(BaseModel):
    name: str
    amount_cents: int


class ApuCalculation(BaseModel):
    component_totals_cents: list[int]
    direct_cost_cents: int


class BudgetCalculation(BaseModel):
    direct_cents: int
    adjustments: list[AdjustmentResult]
    total_cents: int
