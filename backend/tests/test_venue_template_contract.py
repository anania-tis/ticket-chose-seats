from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.modules.venues.template_contracts import (
    ArcGeometry,
    CircleGeometry,
    PolygonGeometry,
    PolylineGeometry,
    RectangleGeometry,
    TemplateGeometry,
    VenueTemplate,
)


def valid_template_data() -> dict:
    return {
        "metadata": {
            "key": "example-basketball-layout",
            "name": "Example Basketball Layout",
            "category": "sports",
            "sport": "basketball",
        },
        "canvas_width": 1200,
        "canvas_height": 900,
        "surfaces": [
            {
                "id": "court",
                "name": "Court",
                "order": 0,
                "geometry": {
                    "shape": "rectangle",
                    "center": {"x": 0.5, "y": 0.5},
                    "width": 0.3,
                    "height": 0.2,
                },
            }
        ],
        "sectors": [
            {
                "id": "sector-east",
                "code": "E",
                "name": "East",
                "order": 0,
                "surface_id": "court",
                "geometry": {
                    "shape": "polygon",
                    "points": [
                        {"x": 0.65, "y": 0.3},
                        {"x": 0.95, "y": 0.3},
                        {"x": 0.95, "y": 0.7},
                        {"x": 0.65, "y": 0.7},
                    ],
                },
                "rows": [
                    {
                        "id": "east-row-a",
                        "label": "A",
                        "order": 0,
                        "geometry": {
                            "shape": "polyline",
                            "points": [
                                {"x": 0.7, "y": 0.4},
                                {"x": 0.9, "y": 0.4},
                            ],
                        },
                        "seats": [
                            {
                                "id": "east-a-1",
                                "number": 1,
                                "order": 0,
                                "position": {"x": 0.75, "y": 0.4},
                                "orientation_deg": 90,
                            },
                            {
                                "id": "east-a-2",
                                "number": 2,
                                "order": 1,
                                "position": {"x": 0.85, "y": 0.4},
                                "orientation_deg": 90,
                            },
                        ],
                    }
                ],
            }
        ],
    }


def error_locations(error: ValidationError) -> set[tuple[str | int, ...]]:
    return {item["loc"] for item in error.errors()}


def test_valid_template_calculates_capacity_from_seats():
    template = VenueTemplate.model_validate(valid_template_data())

    assert template.capacity == 2
    assert template.sectors[0].capacity == 2
    assert template.model_dump()["capacity"] == 2


def test_capacity_cannot_be_supplied_as_source_of_truth():
    data = valid_template_data()
    data["capacity"] = 500

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("capacity",) in error_locations(error.value)


def test_sector_without_rows_is_invalid():
    data = valid_template_data()
    data["sectors"][0]["rows"] = []

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("sectors", 0, "rows") in error_locations(error.value)


def test_row_without_seats_is_invalid():
    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"] = []

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("sectors", 0, "rows", 0, "seats") in error_locations(error.value)


def test_identifiers_must_be_unique_across_template_elements():
    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][1]["id"] = "east-row-a"

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert (
        "sectors", 0, "rows", 0, "seats", 1, "id"
    ) in error_locations(error.value)


def test_sector_codes_must_be_unique_after_normalization():
    data = valid_template_data()
    second_sector = deepcopy(data["sectors"][0])
    second_sector["id"] = "sector-west"
    second_sector["code"] = "e"
    second_sector["name"] = "West"
    data["sectors"].append(second_sector)

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("sectors", 1, "code") in error_locations(error.value)


def test_presentation_order_must_be_unique_within_each_collection():
    data = valid_template_data()
    second_sector = deepcopy(data["sectors"][0])
    second_sector["id"] = "sector-west"
    second_sector["code"] = "W"
    second_sector["name"] = "West"
    data["sectors"].append(second_sector)

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("sectors", 1, "order") in error_locations(error.value)


def test_sector_must_reference_an_existing_surface():
    data = valid_template_data()
    data["sectors"][0]["surface_id"] = "missing-surface"

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("sectors", 0, "surface_id") in error_locations(error.value)


def test_seat_number_must_be_positive_and_unique_per_row():
    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][0]["number"] = 0

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert (
        "sectors", 0, "rows", 0, "seats", 0, "number"
    ) in error_locations(error.value)

    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][1]["number"] = 1
    with pytest.raises(ValidationError) as duplicate_error:
        VenueTemplate.model_validate(data)

    assert (
        "sectors", 0, "rows", 0, "seats", 1, "number"
    ) in error_locations(duplicate_error.value)


def test_coordinates_must_be_finite_and_normalized():
    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][0]["position"]["x"] = 1.1

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert any("x" in location for location in error_locations(error.value))

    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][0]["position"]["x"] = float("nan")
    with pytest.raises(ValidationError):
        VenueTemplate.model_validate(data)


def test_geometry_extent_must_fit_canvas():
    data = valid_template_data()
    data["surfaces"][0]["geometry"]["center"]["x"] = 0.9

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert ("surfaces", 0, "geometry", "rectangle") in error_locations(error.value)


def test_seat_orientation_must_be_in_supported_range():
    data = valid_template_data()
    data["sectors"][0]["rows"][0]["seats"][0]["orientation_deg"] = 360

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert any(
        "orientation_deg" in location
        for location in error_locations(error.value)
    )


def test_unsupported_geometry_shape_has_field_path():
    data = valid_template_data()
    data["surfaces"][0]["geometry"] = {
        "shape": "triangle",
        "points": [
            {"x": 0.1, "y": 0.1},
            {"x": 0.2, "y": 0.1},
            {"x": 0.1, "y": 0.2},
        ],
    }

    with pytest.raises(ValidationError) as error:
        VenueTemplate.model_validate(data)

    assert any(
        "geometry" in location
        for location in error_locations(error.value)
    )


@pytest.mark.parametrize(
    ("geometry_data", "expected_type"),
    [
        (
            {
                "shape": "rectangle",
                "center": {"x": 0.5, "y": 0.5},
                "width": 0.2,
                "height": 0.1,
            },
            RectangleGeometry,
        ),
        (
            {
                "shape": "circle",
                "center": {"x": 0.5, "y": 0.5},
                "radius": 0.2,
            },
            CircleGeometry,
        ),
        (
            {
                "shape": "polygon",
                "points": [
                    {"x": 0.1, "y": 0.1},
                    {"x": 0.3, "y": 0.1},
                    {"x": 0.2, "y": 0.3},
                ],
            },
            PolygonGeometry,
        ),
        (
            {
                "shape": "polyline",
                "points": [
                    {"x": 0.1, "y": 0.1},
                    {"x": 0.3, "y": 0.3},
                ],
            },
            PolylineGeometry,
        ),
        (
            {
                "shape": "arc",
                "center": {"x": 0.5, "y": 0.5},
                "inner_radius": 0.1,
                "outer_radius": 0.2,
                "start_angle_deg": 0,
                "end_angle_deg": 90,
            },
            ArcGeometry,
        ),
    ],
)
def test_supported_geometry_variants(geometry_data, expected_type):
    geometry = TemplateGeometry.model_validate(geometry_data)

    assert isinstance(geometry.root, expected_type)
