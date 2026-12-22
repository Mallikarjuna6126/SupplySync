"""Pydantic request and response schemas for the SupplySync AI REST API."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SimulationOverrides(BaseModel):
    """Optional judge-configurable scenario parameters."""

    max_rounds: Optional[int] = Field(default=None, ge=1, le=30)
    supplier_stock: Optional[int] = Field(default=None, ge=0, le=10000)
    supplier_production_cost: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    supplier_reservation_price: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    manufacturer_requirement: Optional[int] = Field(default=None, ge=1, le=10000)
    manufacturer_capacity: Optional[int] = Field(default=None, ge=1, le=10000)
    manufacturer_cost: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    essential_demand: Optional[int] = Field(default=None, ge=0, le=10000)
    standard_demand: Optional[int] = Field(default=None, ge=0, le=10000)
    discretionary_demand: Optional[int] = Field(default=None, ge=0, le=10000)


class CreateSimulationRequest(BaseModel):
    """Request body for POST /api/simulations."""

    scenario_key: str = Field(
        default="sudden_shortage",
        description="Preset key: normal_supply, sudden_shortage, or cost_demand_disruption",
    )
    name: Optional[str] = Field(default=None, max_length=160)
    overrides: Optional[SimulationOverrides] = None


class ApplyShockRequest(BaseModel):
    """Request body for POST /api/simulations/{id}/shock."""

    new_stock: int = Field(
        ...,
        ge=0,
        le=10000,
        description="Reduced supplier raw-material inventory level",
    )
    reason: str = Field(
        default="Sudden supplier raw-material shortage",
        max_length=300,
    )
