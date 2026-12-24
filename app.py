"""Supply your own authenticated owner dependency and approval check."""

from fastapi import FastAPI

from report_jobs.routes import reports


def create_app(database, current_owner, approved):
    app = FastAPI(title="Invoice matching")
    app.include_router(reports(database, current_owner, approved), tags=["reports"])
    return app
