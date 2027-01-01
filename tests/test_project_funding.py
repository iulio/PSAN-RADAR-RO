import pytest
from fastapi import HTTPException

import database
import projects_pipeline as projects


@pytest.fixture
def create(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "SQLITE_DB_PATH", tmp_path / "projects.db")
    monkeypatch.setattr(
        projects,
        "_lookup_uat_metadata",
        lambda _: {
            "uat_name": "Example",
            "county": "Example",
            "priority_tier": "HIGH",
            "population": 100,
        },
    )
    database.init_command_center_db()

    def create_project(csr):
        return projects.create_project(
            projects.ProjectCreate(
                title="Example",
                project_lead="Test",
                siruta=123,
                estimated_capex_eur=100,
                csr_funded_eur=csr,
            )
        )

    return create_project


def test_overfunded_project(create):
    with pytest.raises(HTTPException) as error:
        create(101)
    assert error.value.status_code == 422
    assert create(100).grant_requested_eur == 0


@pytest.mark.parametrize(
    "changes",
    [{"csr_funded_eur": 101}, {"estimated_capex_eur": 39}, {"grant_requested_eur": -1}],
)
def test_partial_update_validates_stored_funding(create, changes):
    project = create(40)
    with pytest.raises(HTTPException) as error:
        projects.update_project(project.project_id, projects.ProjectUpdate(**changes))
    assert error.value.status_code == 422
