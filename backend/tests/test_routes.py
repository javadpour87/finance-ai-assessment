def test_investment_strategy_routes_are_exposed():
    from main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/agents/investment-strategy" in paths
    assert "/agents/investment-strategy" in paths
