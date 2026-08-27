def test_investment_strategy_routes_are_exposed():
    from main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/agents/investment-strategy" in paths
    assert "/agents/investment-strategy" in paths


def test_exact_assessment_route_is_visible_in_openapi():
    from main import app

    openapi_paths = app.openapi()["paths"]
    assert "/agents/investment-strategy" in openapi_paths
    assert "post" in openapi_paths["/agents/investment-strategy"]
