"""Typed, persistence-independent contract for venue layout templates.

Coordinates are normalized to the inclusive [0, 1] canvas range. The origin is
the top-left corner, x increases to the right, and y increases downward.
Dimensions are fractions of the canvas. Angles are degrees in [0, 360), with
positive rotation clockwise. Geometry bounds must fit inside the normalized
canvas.
"""

from math import cos, isclose, radians, sin
from typing import Annotated, Literal, Protocol, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    ValidationError,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError


_EPSILON = 1e-9

NormalizedCoordinate = Annotated[
    float,
    Field(ge=0, le=1, allow_inf_nan=False),
]
NormalizedDimension = Annotated[
    float,
    Field(gt=0, le=1, allow_inf_nan=False),
]
AngleDegrees = Annotated[
    float,
    Field(ge=0, lt=360, allow_inf_nan=False),
]
Identifier = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    ),
]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _OrderedElement(Protocol):
    order: int


class NormalizedPoint(ContractModel):
    x: NormalizedCoordinate
    y: NormalizedCoordinate


def _ensure_points_in_canvas(points: list[tuple[float, float]]) -> None:
    if any(
        x < -_EPSILON or x > 1 + _EPSILON
        or y < -_EPSILON or y > 1 + _EPSILON
        for x, y in points
    ):
        raise ValueError("geometry must fit inside the normalized canvas [0, 1]")


class RectangleGeometry(ContractModel):
    shape: Literal["rectangle"]
    center: NormalizedPoint
    width: NormalizedDimension
    height: NormalizedDimension
    rotation_deg: AngleDegrees = 0

    @model_validator(mode="after")
    def validate_bounds(self) -> "RectangleGeometry":
        angle = radians(self.rotation_deg)
        half_width = self.width / 2
        half_height = self.height / 2
        extent_x = abs(cos(angle)) * half_width + abs(sin(angle)) * half_height
        extent_y = abs(sin(angle)) * half_width + abs(cos(angle)) * half_height
        _ensure_points_in_canvas([
            (self.center.x - extent_x, self.center.y - extent_y),
            (self.center.x + extent_x, self.center.y + extent_y),
        ])
        return self


class CircleGeometry(ContractModel):
    shape: Literal["circle"]
    center: NormalizedPoint
    radius: NormalizedDimension

    @model_validator(mode="after")
    def validate_bounds(self) -> "CircleGeometry":
        _ensure_points_in_canvas([
            (self.center.x - self.radius, self.center.y - self.radius),
            (self.center.x + self.radius, self.center.y + self.radius),
        ])
        return self


class PolygonGeometry(ContractModel):
    shape: Literal["polygon"]
    points: list[NormalizedPoint] = Field(min_length=3)

    @model_validator(mode="after")
    def validate_area(self) -> "PolygonGeometry":
        points = [(point.x, point.y) for point in self.points]
        if len(set(points)) < 3:
            raise ValueError("polygon must contain at least three distinct points")

        area_twice = sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
        )
        if isclose(area_twice, 0, abs_tol=_EPSILON):
            raise ValueError("polygon points must enclose a non-zero area")
        return self


class PolylineGeometry(ContractModel):
    shape: Literal["polyline"]
    points: list[NormalizedPoint] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_path(self) -> "PolylineGeometry":
        points = [(point.x, point.y) for point in self.points]
        if any(first == second for first, second in zip(points, points[1:])):
            raise ValueError("consecutive polyline points must be distinct")
        return self


class ArcGeometry(ContractModel):
    shape: Literal["arc"]
    center: NormalizedPoint
    inner_radius: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] = 0
    outer_radius: NormalizedDimension
    start_angle_deg: AngleDegrees
    end_angle_deg: AngleDegrees
    clockwise: bool = True

    @model_validator(mode="after")
    def validate_arc(self) -> "ArcGeometry":
        if self.inner_radius >= self.outer_radius:
            raise ValueError("inner_radius must be smaller than outer_radius")

        if isclose(self.start_angle_deg, self.end_angle_deg, abs_tol=_EPSILON):
            raise ValueError("arc start and end angles must be different")

        if self.clockwise:
            sweep = (self.end_angle_deg - self.start_angle_deg) % 360
            progress = lambda angle: (angle - self.start_angle_deg) % 360
        else:
            sweep = (self.start_angle_deg - self.end_angle_deg) % 360
            progress = lambda angle: (self.start_angle_deg - angle) % 360

        angles = [self.start_angle_deg, self.end_angle_deg]
        angles.extend(
            angle
            for angle in (0, 90, 180, 270)
            if progress(angle) <= sweep + _EPSILON
        )
        boundary_points = [
            (
                self.center.x + cos(radians(angle)) * self.outer_radius,
                self.center.y + sin(radians(angle)) * self.outer_radius,
            )
            for angle in angles
        ]
        _ensure_points_in_canvas(boundary_points)
        return self


GeometryValue = Annotated[
    Union[
        RectangleGeometry,
        CircleGeometry,
        PolygonGeometry,
        PolylineGeometry,
        ArcGeometry,
    ],
    Field(discriminator="shape"),
]


class TemplateGeometry(RootModel[GeometryValue]):
    """One supported geometry primitive, selected by its `shape` discriminator."""


AreaGeometryTypes = (
    RectangleGeometry,
    CircleGeometry,
    PolygonGeometry,
    ArcGeometry,
)


class TemplateMetadata(ContractModel):
    key: str = Field(
        min_length=3,
        max_length=80,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=40)
    sport: str = Field(min_length=1, max_length=40)
    description: str | None = Field(default=None, max_length=255)
    schema_version: str = Field(default="1.0", min_length=1, max_length=20)

    @field_validator("name", "category", "sport")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("value must not be blank")
        return normalized

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class TemplateSurface(ContractModel):
    id: Identifier
    name: str = Field(min_length=1, max_length=100)
    order: int = Field(ge=0)
    geometry: TemplateGeometry

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("surface name must not be blank")
        return normalized

    @field_validator("geometry")
    @classmethod
    def require_area_geometry(cls, geometry: TemplateGeometry) -> TemplateGeometry:
        if not isinstance(geometry.root, AreaGeometryTypes):
            raise ValueError("surface geometry must describe an area")
        return geometry


class TemplateSeat(ContractModel):
    id: Identifier
    number: int = Field(gt=0)
    order: int = Field(ge=0)
    position: NormalizedPoint
    orientation_deg: AngleDegrees = 0


class TemplateRow(ContractModel):
    id: Identifier
    label: str = Field(min_length=1, max_length=20)
    order: int = Field(ge=0)
    geometry: TemplateGeometry
    seats: list[TemplateSeat] = Field(min_length=1)

    @field_validator("label")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("row label must not be blank")
        return normalized

    @field_validator("geometry")
    @classmethod
    def require_polyline(cls, geometry: TemplateGeometry) -> TemplateGeometry:
        if not isinstance(geometry.root, PolylineGeometry):
            raise ValueError("row geometry must be a polyline")
        return geometry


class TemplateSector(ContractModel):
    id: Identifier
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    order: int = Field(ge=0)
    surface_id: Identifier
    geometry: TemplateGeometry
    rows: list[TemplateRow] = Field(min_length=1)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("sector code must not be blank")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("sector name must not be blank")
        return normalized

    @field_validator("geometry")
    @classmethod
    def require_area_geometry(cls, geometry: TemplateGeometry) -> TemplateGeometry:
        if not isinstance(geometry.root, AreaGeometryTypes):
            raise ValueError("sector geometry must describe an area")
        return geometry

    @computed_field
    @property
    def capacity(self) -> int:
        return sum(len(row.seats) for row in self.rows)


def _raise_contract_errors(
    title: str,
    issues: list[tuple[tuple[str | int, ...], object, str]],
) -> None:
    if not issues:
        return

    raise ValidationError.from_exception_data(
        title,
        [
            {
                "type": PydanticCustomError(
                    "template_contract",
                    "{message}",
                    {"message": message},
                ),
                "loc": location,
                "input": value,
            }
            for location, value, message in issues
        ],
    )


class VenueTemplate(ContractModel):
    schema_version: str = Field(default="1.0", min_length=1, max_length=20)
    metadata: TemplateMetadata
    canvas_width: int = Field(gt=0)
    canvas_height: int = Field(gt=0)
    coordinate_system: Literal["normalized-top-left-v1"] = "normalized-top-left-v1"
    surfaces: list[TemplateSurface] = Field(min_length=1)
    sectors: list[TemplateSector] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_identifiers_and_references(self) -> "VenueTemplate":
        issues: list[tuple[tuple[str | int, ...], object, str]] = []
        seen_ids: dict[str, tuple[str | int, ...]] = {}

        def register(identifier: str, location: tuple[str | int, ...]) -> None:
            if identifier in seen_ids:
                issues.append((
                    location,
                    identifier,
                    f"identifier duplicates the value at {seen_ids[identifier]}",
                ))
            else:
                seen_ids[identifier] = location

        def validate_unique_orders(
            entries: list[_OrderedElement],
            location: tuple[str | int, ...],
        ) -> None:
            seen_orders: set[int] = set()
            for index, entry in enumerate(entries):
                order = entry.order
                if order in seen_orders:
                    issues.append((
                        (*location, index, "order"),
                        order,
                        "presentation order must be unique within its collection",
                    ))
                seen_orders.add(order)

        surface_ids = {surface.id for surface in self.surfaces}
        validate_unique_orders(self.surfaces, ("surfaces",))
        for surface_index, surface in enumerate(self.surfaces):
            register(surface.id, ("surfaces", surface_index, "id"))

        validate_unique_orders(self.sectors, ("sectors",))
        sector_codes: set[str] = set()
        for sector_index, sector in enumerate(self.sectors):
            sector_path = ("sectors", sector_index)
            register(sector.id, (*sector_path, "id"))

            if sector.code in sector_codes:
                issues.append((
                    (*sector_path, "code"),
                    sector.code,
                    "sector code must be unique within a template",
                ))
            sector_codes.add(sector.code)

            if sector.surface_id not in surface_ids:
                issues.append((
                    (*sector_path, "surface_id"),
                    sector.surface_id,
                    "sector references an unknown surface",
                ))

            row_labels: set[str] = set()
            validate_unique_orders(sector.rows, (*sector_path, "rows"))
            for row_index, row in enumerate(sector.rows):
                row_path = (*sector_path, "rows", row_index)
                register(row.id, (*row_path, "id"))

                if row.label in row_labels:
                    issues.append((
                        (*row_path, "label"),
                        row.label,
                        "row label must be unique within its sector",
                    ))
                row_labels.add(row.label)

                seat_numbers: set[int] = set()
                validate_unique_orders(
                    row.seats,
                    (*row_path, "seats"),
                )
                for seat_index, seat in enumerate(row.seats):
                    seat_path = (*row_path, "seats", seat_index)
                    register(seat.id, (*seat_path, "id"))

                    if seat.number in seat_numbers:
                        issues.append((
                            (*seat_path, "number"),
                            seat.number,
                            "seat number must be unique within its row",
                        ))
                    seat_numbers.add(seat.number)

        _raise_contract_errors(type(self).__name__, issues)
        return self

    @computed_field
    @property
    def capacity(self) -> int:
        return sum(sector.capacity for sector in self.sectors)
