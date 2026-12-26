"""Entry point: `uvicorn core.main:build_app --factory`."""

from fastapi import FastAPI

from core.app import create_app
from core.config import load_settings


def build_app() -> FastAPI:
    return create_app(load_settings())
