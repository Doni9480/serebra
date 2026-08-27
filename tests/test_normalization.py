from backend.services.company_normalization import company_identity_key, normalize_company_name
from backend.services.normalization import normalize_vacancy


def test_rule_based_vacancy_normalization():
    result = normalize_vacancy(
        title="Sr. Python Backend Engineer",
        description="Build APIs with FastAPI, PostgreSQL, Redis, Docker and AWS. Remote role.",
        supplied_title=None,
        supplied_seniority=None,
        supplied_skills=None,
        supplied_department=None,
        supplied_remote_type=None,
    )

    assert result.title == "Backend Developer"
    assert result.seniority == "Senior"
    assert result.department == "Engineering"
    assert result.remote_type == "Remote"
    assert result.skills == ["AWS", "Docker", "FastAPI", "PostgreSQL", "Python", "Redis"]


def test_short_go_token_is_not_extracted_from_regular_words():
    result = normalize_vacancy(
        title="Marketing Manager",
        description="Grow the organization and coordinate goals.",
        supplied_title=None,
        supplied_seniority=None,
        supplied_skills=None,
        supplied_department=None,
        supplied_remote_type=None,
    )

    assert "Go" not in result.skills


def test_company_names_get_a_conservative_identity_key():
    assert normalize_company_name("  ЗАО  «Банк Компаньон»  ") == 'ЗАО "Банк Компаньон"'
    assert company_identity_key("ЗАО «Банк Компаньон»") == company_identity_key(
        'зао "Банк Компаньон"'
    )
    assert company_identity_key("Red Petroleum") == company_identity_key("Redpetroleum")
