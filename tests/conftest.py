import os

os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_SESSION_TOKEN", "testing")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")


# ---------------------------------------------------------------------------
# The product has NO hardcoded listings: its catalogue comes from live sources.
# Tests must never hit the network, so the aggregator is replaced by a tiny
# fixture with the same shape the real sources produce.
# ---------------------------------------------------------------------------
import pytest


def _fx(source, ext, title, company, category, jtype, location="Bengaluru, India",
        remote="On-site", skills=("python",), days_left=20, verified=True):
    return {
        "external_id": f"{source}-{ext}", "source": source, "type": jtype, "title": title,
        "company": company, "category": category, "skills": list(skills), "location": location,
        "remote_type": remote, "employment_type": "Internship" if jtype == "INTERNSHIP" else "Full-time",
        "experience_level": "Entry" if jtype == "INTERNSHIP" else "Mid", "salary_min": None,
        "salary_max": None, "salary_currency": "INR", "is_verified": verified,
        "apply_url": f"https://example.com/{source}/{ext}", "description": f"{title} at {company}.",
        "age_days": 1, "days_left": days_left, "live": True,
    }


FIXTURE_ITEMS = [
    _fx("t", 1, "AI Engineer", "Acme AI", "AI Engineer", "JOB", skills=("python", "llm")),
    _fx("t", 2, "Software Engineer Intern", "Beta", "Internships", "INTERNSHIP"),
    _fx("t", 3, "Smart Hackathon", "Gamma", "Hackathons", "HACKATHON", remote="Remote"),
    _fx("t", 4, "Backend Engineer", "Delta", "Backend Engineer", "JOB", skills=("go", "sql")),
    _fx("t", 5, "Frontend Engineer", "Epsilon", "Frontend Engineer", "JOB", skills=("react",)),
    _fx("t", 6, "Applied Research Event", "Zeta", "Events", "EVENT"),
    _fx("t", 7, "Research Fellowship", "Eta", "Fellowships", "FELLOWSHIP"),
    _fx("t", 8, "Research Program", "Theta", "Research", "RESEARCH"),
    _fx("t", 9, "Innovation Lab Residency", "Iota", "Innovation Labs", "INNOVATION_LAB"),
]


@pytest.fixture(autouse=True)
def _offline_live_feed(monkeypatch):
    import importlib

    for mod in ("opportunities_live",):
        try:
            m = importlib.import_module(f"api.{mod}")
        except ImportError:  # pragma: no cover
            m = importlib.import_module(mod)
        monkeypatch.setattr(m, "fetch_all", lambda force=False, deadline=20.0: (list(FIXTURE_ITEMS), {"fixture": len(FIXTURE_ITEMS)}))
    yield
