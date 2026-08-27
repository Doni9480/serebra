from datetime import UTC, datetime, timedelta

from backend.db.models import Event


def _vacancy(company: str, number: int, published_at: datetime, title: str) -> dict:
    return {
        "external_id": f"{company}-{number}",
        "title": title,
        "description": f"{title}, Docker",
        "url": f"https://jobs.example.test/{company}/{number}",
        "published_at": published_at.isoformat(),
    }


def test_company_comparison_uses_one_aligned_period(client, db_session):
    alpha_id = client.post(
        "/api/v1/companies",
        json={"name": "Alpha Compare", "domain": "alpha-compare.example"},
    ).json()["id"]
    beta_id = client.post(
        "/api/v1/companies",
        json={"name": "Beta Compare", "domain": "beta-compare.example"},
    ).json()["id"]
    anchor = datetime(2026, 8, 27, 12, tzinfo=UTC)
    alpha_vacancies = [
        _vacancy("alpha", 1, anchor - timedelta(days=40), "Python Backend Engineer"),
        _vacancy("alpha", 2, anchor - timedelta(days=5), "Python Backend Engineer"),
        _vacancy("alpha", 3, anchor, "Python ML Engineer"),
    ]
    beta_vacancies = [
        _vacancy("beta", 1, anchor - timedelta(days=45), "Go Backend Engineer"),
        _vacancy("beta", 2, anchor - timedelta(days=35), "Go Backend Engineer"),
        _vacancy("beta", 3, anchor - timedelta(days=2), "Go Backend Engineer"),
    ]
    for company_id, name, vacancies in (
        (alpha_id, "alpha", alpha_vacancies),
        (beta_id, "beta", beta_vacancies),
    ):
        response = client.post(
            f"/api/v1/companies/{company_id}/vacancies/import",
            json={
                "source": {
                    "platform": "Careers",
                    "url": f"https://{name}.example/jobs",
                },
                "vacancies": vacancies,
                "recalculate_days": 30,
            },
        )
        assert response.status_code == 201, response.text

    db_session.add_all(
        [
            Event(
                company_id=alpha_id,
                event_type="github_release",
                event_date=anchor - timedelta(days=days),
                properties={"source_url": f"https://github.com/alpha/release-{days}"},
                confidence=0.95,
            )
            for days in (1, 2, 40)
        ]
        + [
            Event(
                company_id=alpha_id,
                event_type="github_push",
                event_date=anchor - timedelta(hours=hours),
                properties={"source_url": "https://github.com/alpha/repository"},
                confidence=0.85,
            )
            for hours in (1, 2)
        ]
    )
    db_session.commit()

    response = client.get(
        f"/api/v1/compare/companies?company_ids={alpha_id}&company_ids={beta_id}&days=30"
    )
    assert response.status_code == 200, response.text
    comparison = response.json()
    assert comparison["period_end"] == anchor.isoformat().replace("+00:00", "Z")
    alpha, beta = comparison["companies"]
    assert alpha["company_id"] == alpha_id
    assert alpha["hiring"] == {
        "current_count": 2,
        "previous_count": 1,
        "change_percent": 100.0,
    }
    assert alpha["github_releases"]["current_count"] == 2
    assert alpha["github_releases"]["previous_count"] == 1
    assert alpha["github_push_activity"]["current_count"] == 2
    assert alpha["technologies"][0]["name"] == "Python"
    assert beta["hiring"]["current_count"] == 1
    assert beta["hiring"]["previous_count"] == 2


def test_comparison_dashboard_is_served(client):
    response = client.get("/compare")
    assert response.status_code == 200
    assert "Сравнение компаний" in response.text
    assert "/static/comparison.js" in response.text
