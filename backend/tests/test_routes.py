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


def test_assessment_demo_route_is_exposed():
    from main import app

    paths = {route.path for route in app.routes}
    assert "/demo" in paths


def test_assessment_demo_credentials_are_login_schema_valid():
    from app.schemas.auth import LoginRequest

    login = LoginRequest(email="demo@finpilot.ai", password="DemoPass123!")
    assert str(login.email) == "demo@finpilot.ai"


def test_portfolio_slashless_alias_is_exposed_for_codespaces_proxy():
    from main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/portfolios" in paths
    assert "/api/v1/portfolios/" in paths
