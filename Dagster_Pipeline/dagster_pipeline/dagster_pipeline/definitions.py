# definitions.py
from dagster import Definitions, load_assets_from_modules
from dagster_pipeline import assets
from .assets import postgres_resource

defs = Definitions(
    assets=load_assets_from_modules([assets]),
    resources={
        "postgres": postgres_resource
    }
)
