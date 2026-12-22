from app.agents.intake import _deterministic_extract


def test_greenleaf_discovery_fields_are_extracted():
    transcript = """
    GreenLeaf Foods is a fictional regional food distributor based in Raipur, India.
    It supplies packaged food products to approximately 120 retail stores.
    Our biggest problem is that order information is spread across several spreadsheets
    and WhatsApp groups. Staff sometimes work from outdated information, causing
    order-entry mistakes and delays.
    We want one central dashboard where our team can view incoming orders, current
    stock information and delivery status. We also want alerts when stock is running low
    and a way to identify delayed orders.
    Around 18 people: 12 operations and warehouse staff, 4 sales coordinators and 2 managers.
    We would like to begin with a small pilot in about 8 to 10 weeks.
    No approved budget yet. We need a cost estimate after the scope and integration
    requirements are clearer.
    """
    profile = _deterministic_extract(transcript)
    assert profile["company_name"] == "GreenLeaf Foods"
    assert profile["industry"] == "Food distribution"
    assert profile["problem"]
    assert profile["goals"]
    assert profile["budget"]
    assert profile["timeline"]
    assert profile["stakeholders"]
